# SeatFlow — Concurrency & Transaction Safety

## Core invariant

```
active_holds + confirmed_bookings <= capacity
available = capacity - active_holds - confirmed_bookings
```

Both `active_holds` and `confirmed_bookings` are computed inside a transaction that holds an
event-level row lock. Inventory is never a cached counter column.

Selected seat labels are stored with each hold. The availability endpoint reports occupied labels
from unexpired active holds and confirmed bookings. A new hold checks each requested label while
holding the same event-row lock used by the aggregate capacity check. Cancellation and expiration
remove labels from the occupied set; confirming a hold transfers the same labels to its booking.

## The lock protocol (every inventory-changing endpoint)

1. `BEGIN`
2. `SELECT * FROM events WHERE id = :event_id FOR UPDATE`  — acquire event-row lock
3. `SELECT clock_timestamp()` — database wall time *after* acquiring the lock (`now()` is fixed at transaction start and can be stale after lock waits)
4. Expire eligible holds for this event:
   `UPDATE holds SET status='EXPIRED', updated_at=:db_time
    WHERE event_id=:event_id AND status='ACTIVE' AND expires_at <= :db_time`
5. `active_holds = SUM(quantity) FROM holds WHERE event_id=? AND status='ACTIVE' AND expires_at > :db_time`
6. `confirmed_bookings = SUM(quantity) FROM bookings WHERE event_id=? AND status='CONFIRMED'`
7. `available = capacity - active_holds - confirmed_bookings`
8. If `requested_quantity > available`: rollback / raise 409 insufficient inventory
9. Apply the mutation (create hold / flip hold ACTIVE→CONFIRMED / cancel)
10. [Confirmation only] insert idempotency record
11. `COMMIT`

**Lock order: Event → Hold → Booking/idempotency records.** Always lock the event first; never
take locks in a different order → deadlock-free. No inventory-changing endpoint bypasses this
protocol.

Operations covered: `POST /api/events/{event_id}/holds`, `POST /api/holds/{hold_id}/confirm`,
`DELETE /api/holds/{hold_id}`, `DELETE /api/bookings/{booking_id}`, capacity changes, and event
status changes. Only `PUBLISHED` events accept new holds or first-time confirmations. A
confirmation replay with an already persisted idempotency key still returns its original booking
after the event is later cancelled or archived. Existing active holds on a cancelled event remain
allocated until expiry; they cannot be newly confirmed.

The background worker follows the same lock order: it claims one eligible event row with
`FOR UPDATE SKIP LOCKED`, then claims and updates a bounded batch of that event's expired holds.
This prevents the worker from taking a hold lock before the event lock. Expiration affects
availability by timestamp immediately; worker status updates are cleanup and never double-release
inventory.

## Why READ COMMITTED is safe

`READ COMMITTED` gives each statement a fresh snapshot, but serialization for inventory comes from
the explicit `SELECT ... FOR UPDATE` on the event row, not from snapshot isolation. Every
inventory-changing transaction acquires the same event-row lock before reading counts and writing,
so two transactions cannot both observe `available >= qty` and both commit:

- Txn A locks event E, computes available, creates hold, commits.
- Txn B blocks on the event lock until A commits, then (READ COMMITTED fresh snapshot) re-reads
  counts and sees the reduced availability. If insufficient, it raises 409.

Phantom holds on other events are irrelevant — lock and counts are scoped to one `event_id`.

## Unique-constraint conflicts & retries

`idempotency_records` has `UNIQUE (user_id, idempotency_key)`. Confirmations for the same hold
are serialized on the event lock, so the second concurrent identical confirmation runs *after*
the first commits, finds the idempotency record, and returns the original booking — no conflict
is expected in practice. As belt-and-suspenders, an insert `unique_violation` is caught: the
transaction re-reads the existing idempotency record and returns the stored result (matching
fingerprint → 200; different fingerprint → 409).

Client retry after a successful commit but lost HTTP response: same key + same payload returns the
stored booking (200); same key + different payload returns 409.

## Isolation anomalies avoided

- Lost updates: prevented by the event-row write lock.
- Double spending / overselling: prevented by the count-then-write under the lock.
- Lock-wait clock drift: avoided by reading `clock_timestamp()` only after the event lock is held;
  PostgreSQL `now()` is transaction-start time and may predate a long lock wait.

## Deadlock avoidance

All code paths acquire locks in the single global order **Event → Hold → Booking/idempotency**.
Because the event lock is always taken first and held for the whole transaction, no two
transactions can hold locks that the other needs in a conflicting order.
