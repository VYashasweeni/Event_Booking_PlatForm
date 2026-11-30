import { createContext, FormEvent, useContext, useEffect, useMemo, useState } from "react"
import { Link, NavLink, Navigate, Outlet, Route, Routes, useNavigate, useParams } from "react-router-dom"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { motion } from "framer-motion"
import { ArrowRight, CalendarDays, Eye, EyeOff, ShieldCheck, TicketCheck } from "lucide-react"
import { zodResolver } from "@hookform/resolvers/zod"
import { useForm } from "react-hook-form"
import { z } from "zod"
import { HoldCountdown } from "./components/holds/hold-countdown"

const API_URL = import.meta.env.VITE_API_URL || ""
const TOKEN_KEY = "seatflow-token"
const loginSchema = z.object({ email: z.email(), password: z.string().min(8).max(128) })
const registerSchema = z.object({
  full_name: z.string().trim().min(1, "Enter your name.").max(200, "Name must be 200 characters or fewer."),
  email: z.email(),
  password: z.string().min(8, "Use at least 8 characters.").max(128, "Password must be 128 characters or fewer."),
})
type LoginFormData = z.infer<typeof loginSchema>
type RegisterFormData = z.infer<typeof registerSchema>

type User = { id: string; full_name: string; email: string; role: string; is_active: boolean; created_at: string }
type EventRecord = {
  id: string; organizer_id: string; title: string; description: string | null; capacity: number
  starts_at: string | null; ends_at: string | null; status: string; available: number
  created_at: string; updated_at: string
}
type Hold = {
  id: string; event_id: string; event_title: string | null; user_id: string; quantity: number
  seat_numbers: string[]
  status: "ACTIVE" | "CONFIRMED" | "CANCELLED" | "EXPIRED"; expires_at: string
  confirmed_at: string | null; cancelled_at: string | null; created_at: string
}
type Booking = {
  id: string; hold_id: string; event_id: string; event_title: string | null; quantity: number
  seat_numbers: string[]
  status: "CONFIRMED" | "CANCELLED"; confirmed_at: string; cancelled_at: string | null
  expires_at: string | null; event_starts_at: string | null; created_at: string
}

class ApiError extends Error {
  constructor(message: string, readonly statusCode: number, readonly code?: string) {
    super(message)
    this.name = "ApiError"
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json")
  const token = sessionStorage.getItem(TOKEN_KEY)
  if (token && !headers.has("Authorization")) headers.set("Authorization", `Bearer ${token}`)
  const response = await fetch(`${API_URL}${path}`, { ...init, headers })
  const body = response.status === 204 ? null : await response.json().catch(() => null)
  if (!response.ok) {
    const detail = body?.detail
    const message = typeof detail === "string" ? detail : detail?.message || detail?.code
    throw new ApiError(message || `Request failed (${response.status})`, response.status, detail?.code)
  }
  return body as T
}

type AuthValue = {
  user: User | null; loading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (full_name: string, email: string, password: string) => Promise<void>
  logout: () => void
}
const AuthContext = createContext<AuthValue | null>(null)
function useAuth() {
  const value = useContext(AuthContext)
  if (!value) throw new Error("Auth context is missing")
  return value
}

function App() {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const token = sessionStorage.getItem(TOKEN_KEY)
    if (!token) { setLoading(false); return }
    request<User>("/api/auth/me")
      .then(setUser)
      .catch(() => { sessionStorage.removeItem(TOKEN_KEY); setUser(null) })
      .finally(() => setLoading(false))
  }, [])

  async function login(email: string, password: string) {
    const result = await request<{ access_token: string; token_type: string }>("/api/auth/login", {
      method: "POST", body: JSON.stringify({ email, password }),
    })
    sessionStorage.setItem(TOKEN_KEY, result.access_token)
    setUser(await request<User>("/api/auth/me"))
  }

  async function register(full_name: string, email: string, password: string) {
    await request<User>("/api/auth/register", {
      method: "POST", body: JSON.stringify({ full_name, email, password }),
    })
    await login(email, password)
  }

  function logout() {
    sessionStorage.removeItem(TOKEN_KEY)
    setUser(null)
  }

  const auth = { user, loading, login, register, logout }
  return (
    <AuthContext.Provider value={auth}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<LandingPage />} />
          <Route path="events" element={<EventsPage />} />
          <Route path="events/:eventId" element={<EventPage />} />
          <Route path="login" element={<LoginPage />} />
          <Route path="register" element={<RegisterPage />} />
          <Route path="my-holds" element={<MyHoldsPage />} />
          <Route path="my-bookings" element={<MyBookingsPage />} />
          <Route path="bookings/:bookingId/confirmation" element={<BookingConfirmationPage />} />
          <Route path="profile" element={<ProfilePage />} />
          <Route path="organizer" element={<OrganizerDashboard />} />
          <Route path="organizer/events/new" element={<CreateEventPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </AuthContext.Provider>
  )
}

function Layout() {
  const { user, loading, logout } = useAuth()
  const navigate = useNavigate()
  return (
    <div className="shell">
      <header className="topbar">
        <div className="topbar-inner">
          <Link className="brand" to="/"><span className="brand-mark">S</span> SeatFlow</Link>
          <nav className="nav" aria-label="Main navigation">
            <NavLink to="/events">Discover</NavLink>
            {user && ["ORGANIZER", "ADMIN"].includes(user.role) && <NavLink className="optional" to="/organizer">My events</NavLink>}
            {user && <NavLink className="optional" to="/my-holds">My holds</NavLink>}
            {user && <NavLink className="optional" to="/my-bookings">Bookings</NavLink>}
            {user && <NavLink className="optional" to="/profile">Profile</NavLink>}
          </nav>
          <div className="nav-actions">
            <Link className="button secondary small" to="/organizer/events/new">Create event</Link>
            {loading ? <span className="muted">Loading</span> : user
              ? <button className="button ghost small" onClick={() => { logout(); navigate("/") }}>Sign out</button>
              : <><Link className="button ghost small" to="/login">Sign in</Link><Link className="button small" to="/register">Get started</Link></>}
          </div>
        </div>
      </header>
      <main className="main"><Outlet /></main>
      <footer className="footer">SeatFlow <span>·</span> Every seat accounted for. Every booking guaranteed.</footer>
    </div>
  )
}

function LandingPage() {
  const { user } = useAuth()
  const { data: events = [], isLoading, isError, error } = useQuery({
    queryKey: ["events", "featured"],
    queryFn: () => request<EventRecord[]>("/api/events?limit=6&offset=0"),
    staleTime: 30_000,
  })

  return <>
    <motion.section className="hero landing-hero" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }}>
      <div className="hero-content">
        <span className="eyebrow">Discover · Reserve · Enjoy</span>
        <h1>Your next experience starts with a seat.</h1>
        <p>Discover events, reserve your seats, and book with confidence.</p>
        <div className="hero-actions">
          <Link className="button" to="/events">Explore events <ArrowRight size={16} aria-hidden="true" /></Link>
          <Link className="button secondary" to={user?.role === "ORGANIZER" || user?.role === "ADMIN" ? "/organizer/events/new" : user ? "/profile" : "/login"}>Organize an event</Link>
        </div>
      </div>
    </motion.section>

    <section aria-labelledby="featured-title">
      <div className="section-head"><div><h2 id="featured-title">Find your next plan</h2><p>Events currently available to reserve.</p></div><Link className="text-link" to="/events">All events <ArrowRight size={15} aria-hidden="true" /></Link></div>
      {isLoading ? <EventGridSkeleton />
        : isError ? <Notice message={error instanceof Error ? error.message : "Events could not be loaded."} />
          : events.length === 0 ? <div className="card empty"><h3>No published events yet</h3><p>Check back when organizers publish their next event.</p></div>
            : <div className="grid">{events.slice(0, 3).map((event, i) => <EventCard key={event.id} event={event} index={i} />)}</div>}
    </section>

    <section className="how-section" aria-labelledby="how-title">
      <div className="section-head"><div><h2 id="how-title">A clear path to your seat</h2><p>Every step is backed by the booking service.</p></div></div>
      <div className="how-grid">
        <article className="card how-card"><CalendarDays aria-hidden="true" /><h3>Discover</h3><p>Browse event details and current availability from the server.</p></article>
        <article className="card how-card"><TicketCheck aria-hidden="true" /><h3>Reserve</h3><p>Place a timed hold while you decide, with its expiry shown clearly.</p></article>
        <article className="card how-card"><ShieldCheck aria-hidden="true" /><h3>Confirm</h3><p>Confirm securely. SeatFlow protects each event's limited inventory.</p></article>
      </div>
    </section>
  </>
}

type EventSort = "soonest" | "title" | "availability"
type EventFilter = "all" | "available" | "sold-out"

function EventsPage() {
  const [search, setSearch] = useState("")
  const [sort, setSort] = useState<EventSort>("soonest")
  const [filter, setFilter] = useState<EventFilter>("all")
  const [page, setPage] = useState(1)
  const pageSize = 9
  const { data: events = [], isLoading, isError, error, refetch } = useQuery({
    queryKey: ["events", "list"],
    queryFn: () => request<EventRecord[]>("/api/events?limit=500&offset=0"),
    staleTime: 15_000,
  })
  const matchingEvents = useMemo(() => {
    const term = search.trim().toLocaleLowerCase()
    const filtered = events.filter((event) => {
      const matchesTerm = !term || `${event.title} ${event.description ?? ""}`.toLocaleLowerCase().includes(term)
      const matchesInventory = filter === "all" || (filter === "available" ? event.available > 0 : event.available === 0)
      return matchesTerm && matchesInventory
    })
    return filtered.sort((a, b) => {
      if (sort === "title") return a.title.localeCompare(b.title)
      if (sort === "availability") return b.available - a.available
      const now = Date.now()
      const aTime = a.starts_at ? Date.parse(a.starts_at) : Number.MAX_SAFE_INTEGER
      const bTime = b.starts_at ? Date.parse(b.starts_at) : Number.MAX_SAFE_INTEGER
      return (aTime < now ? Number.MAX_SAFE_INTEGER : aTime) - (bTime < now ? Number.MAX_SAFE_INTEGER : bTime)
    })
  }, [events, filter, search, sort])
  const pageCount = Math.max(1, Math.ceil(matchingEvents.length / pageSize))
  const visibleEvents = matchingEvents.slice((page - 1) * pageSize, page * pageSize)
  useEffect(() => setPage(1), [filter, search, sort])

  return <>
    <section className="discovery-intro"><span className="eyebrow green-eyebrow">SeatFlow events</span><h1>Make room for something memorable.</h1><p>Browse real events and check current seat availability. Counts are snapshots; the server checks inventory again when you request a hold.</p></section>
    <section aria-labelledby="events-title">
      <div className="section-head"><div><h2 id="events-title">Explore events</h2><p>{matchingEvents.length} {matchingEvents.length === 1 ? "event" : "events"} found</p></div><button className="button ghost small" onClick={() => void refetch()} aria-label="Refresh event availability">Refresh</button></div>
      <div className="discovery-controls">
        <div className="field"><label htmlFor="event-search">Search events</label><input id="event-search" type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search by name or description" /></div>
        <div className="field"><label htmlFor="event-filter">Availability</label><select id="event-filter" value={filter} onChange={(e) => setFilter(e.target.value as EventFilter)}><option value="all">All events</option><option value="available">Seats available</option><option value="sold-out">Fully reserved</option></select></div>
        <div className="field"><label htmlFor="event-sort">Sort by</label><select id="event-sort" value={sort} onChange={(e) => setSort(e.target.value as EventSort)}><option value="soonest">Upcoming date</option><option value="title">Event name</option><option value="availability">Most seats available</option></select></div>
      </div>
      {isLoading ? <EventGridSkeleton count={6} />
        : isError ? <div><Notice message={error instanceof Error ? error.message : "Events could not be loaded."} /><button className="button secondary" onClick={() => void refetch()}>Try again</button></div>
          : matchingEvents.length === 0 ? <div className="card empty"><h2>{events.length ? "No matching events" : "Nothing on the calendar yet"}</h2><p>{events.length ? "Change your search or filters to see more events." : "Check back soon when organizers publish events."}</p></div>
            : <>
              <div className="grid">{visibleEvents.map((event, i) => <EventCard key={event.id} event={event} index={(page - 1) * pageSize + i} />)}</div>
              {pageCount > 1 && <nav className="pagination" aria-label="Event pages"><button className="button secondary small" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button><span aria-live="polite">Page {page} of {pageCount}</span><button className="button secondary small" disabled={page === pageCount} onClick={() => setPage(page + 1)}>Next</button></nav>}
            </>}
    </section>
  </>
}

function EventGridSkeleton({ count = 3 }: { count?: number }) {
  return <div className="grid" role="status" aria-label="Loading events">
    {Array.from({ length: count }, (_, index) => <div className="card event-skeleton" key={index} aria-hidden="true">
      <div className="skeleton-block skeleton-art" />
      <div className="event-body"><div className="skeleton-block skeleton-title" /><div className="skeleton-block skeleton-line" /><div className="skeleton-block skeleton-line short" /></div>
    </div>)}
  </div>
}

function EventsPageLegacy() {
  const [events, setEvents] = useState<EventRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  useEffect(() => {
    request<EventRecord[]>("/api/events?limit=100&offset=0")
      .then(setEvents).catch((e: Error) => setError(e.message)).finally(() => setLoading(false))
  }, [])

  return <>
    <section className="hero"><div className="hero-content">
      <span className="eyebrow">✦ Find your next favorite</span>
      <h1>Make room for<br />something memorable.</h1>
      <p>Discover local experiences, save your seats, and spend more time looking forward to it.</p>
    </div></section>
    <div className="section-head"><div><h2>Explore events</h2><p>Fresh plans, picked for you.</p></div><span className="muted">{events.length ? `${events.length} events` : ""}</span></div>
    {loading ? <div className="loading">Finding events…</div> : error ? <Notice message={error} /> : events.length === 0
      ? <div className="card empty"><h2>Nothing on the calendar yet</h2><p>Check back soon for new events.</p></div>
      : <div className="grid">{events.map((event, i) => <EventCard key={event.id} event={event} index={i} />)}</div>}
  </>
}

function EventCard({ event, index }: { event: EventRecord; index: number }) {
  const date = event.starts_at ? new Date(event.starts_at).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) : "Date to be announced"
  return <Link to={`/events/${event.id}`} className="card event-card">
    <div className={`event-art art-${index % 3 + 1}`}><span className="event-category">{event.status === "PUBLISHED" ? "FEATURED EVENT" : event.status}</span></div>
    <div className="event-body"><h3>{event.title}</h3>
      <p className="event-meta">◷ <span>{date}</span></p>
      <p className="event-meta">◎ <span>{event.capacity} total seats</span></p>
      <div className="event-footer"><span className="availability">{event.available} seats available</span><span className="button small">View event →</span></div>
    </div>
  </Link>
}

function EventPage() {
  const { eventId = "" } = useParams()
  const { user } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { data: event, isLoading: loading, error: eventError } = useQuery({
    queryKey: ["event", eventId],
    queryFn: () => request<EventRecord>(`/api/events/${eventId}`),
    enabled: Boolean(eventId),
    refetchInterval: 15_000,
  })
  const { data: availability, error: availabilityError } = useQuery({
    queryKey: ["availability", eventId],
    queryFn: () => request<{ available: number; occupied_seats: string[] }>(`/api/events/${eventId}/availability`),
    enabled: Boolean(eventId),
    refetchInterval: 15_000,
  })
  const [selectedSeats, setSelectedSeats] = useState<string[]>([])
  const [seatPage, setSeatPage] = useState(0)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState("")
  const [error, setError] = useState("")

  async function refresh() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["event", eventId] }),
      queryClient.invalidateQueries({ queryKey: ["availability", eventId] }),
      queryClient.invalidateQueries({ queryKey: ["events"] }),
    ])
  }

  async function reserve(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError(""); setMessage("")
    try {
      await request<Hold>(`/api/events/${eventId}/holds`, { method: "POST", body: JSON.stringify({ quantity: selectedSeats.length, seat_numbers: selectedSeats }) })
      setMessage("Your seats are held for a short time.")
      await refresh()
      await queryClient.invalidateQueries({ queryKey: ["my-holds"] })
      navigate("/my-holds")
    } catch (err) {
      setError((err as Error).message)
      await refresh()
    }
    finally { setBusy(false) }
  }

  function toggleSeat(seat: string) {
    setError("")
    setSelectedSeats((current) => {
      if (current.includes(seat)) return current.filter((item) => item !== seat)
      if (current.length >= 10) {
        setError("Choose up to 10 seats per reservation.")
        return current
      }
      return [...current, seat]
    })
  }

  async function updateEvent(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); if (!event) return
    const form = new FormData(e.currentTarget)
    const startsAt = String(form.get("starts_at") || "")
    const endsAt = String(form.get("ends_at") || "")
    setBusy(true); setError("")
    try {
      const updated = await request<EventRecord>(`/api/events/${event.id}`, { method: "PATCH", body: JSON.stringify({
        title: form.get("title"),
        description: form.get("description"),
        capacity: Number(form.get("capacity")),
        starts_at: startsAt ? new Date(startsAt).toISOString() : null,
        ends_at: endsAt ? new Date(endsAt).toISOString() : null,
      }) })
      queryClient.setQueryData(["event", eventId], updated)
      await refresh()
      setMessage("Event details saved.")
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  async function setEventStatus(status: "PUBLISHED" | "CANCELLED") {
    if (!event) return
    if (status === "CANCELLED" && !window.confirm("Cancel this event? New holds and unconfirmed booking confirmations will stop.")) return
    setBusy(true)
    setError("")
    try {
      const updated = await request<EventRecord>(`/api/events/${event.id}`, { method: "PATCH", body: JSON.stringify({ status }) })
      queryClient.setQueryData(["event", eventId], updated)
      await refresh()
      setMessage(status === "CANCELLED" ? "Event cancelled." : "Event is accepting reservations again.")
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function deleteEvent() {
    if (!event || !window.confirm("Delete this event? Events with reservation history cannot be deleted.")) return
    setBusy(true)
    try { await request<void>(`/api/events/${event.id}`, { method: "DELETE" }); navigate("/events") }
    catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  if (loading) return <div className="loading">Loading event…</div>
  if (eventError && !event) return <Notice message={eventError instanceof Error ? eventError.message : "Event could not be loaded."} />
  if (!event) return <NotFoundPage />
  const seatsAvailable = availability?.available ?? event.available
  const occupiedSeats = new Set(availability?.occupied_seats ?? [])
  const seatsPerPage = 100
  const seatPageCount = Math.max(1, Math.ceil(event.capacity / seatsPerPage))
  const seatStart = seatPage * seatsPerPage
  const visibleSeats = Array.from({ length: Math.min(seatsPerPage, event.capacity - seatStart) }, (_, index) => seatLabel(seatStart + index))
  const ownsEvent = user?.id === event.organizer_id
  const start = event.starts_at ? new Date(event.starts_at).toLocaleString() : "To be announced"
  return <>
    <p><Link className="back-link" to="/events">← All events</Link></p>
    <div className="detail-grid">
      <section>
        <div className="event-art art-2 detail-art"><span className="event-category">{event.status}</span></div>
        <div className="detail-panel card"><span className="eyebrow green-eyebrow">A SeatFlow experience</span><h1 className="detail-title">{event.title}</h1>
          <p className="event-meta">◷ <span>{start}</span></p>
          <p className="detail-description">{event.description || "Join us for this event. Reserve a seat to make sure you don’t miss out."}</p>
          <div className="stat"><span>Capacity</span><strong>{event.capacity}</strong></div>
          <div className="stat"><span>Seats available</span><strong className="green-text">{seatsAvailable}</strong></div>
          {availabilityError && <p className="help-text" role="status">Live availability could not be refreshed; this is the last server-reported count.</p>}
        </div>
      </section>
      <aside className="detail-panel card">
        <h2>Save your spot</h2><p className="muted">Your hold reserves seats while you complete your plans.</p><p className="help-text">Availability can change. SeatFlow checks inventory again when you request a hold.</p>
        {error && <Notice message={error} />}{message && <Notice message={message} success />}
        {event.status === "PUBLISHED" && seatsAvailable > 0 ? <form className="reservation-form" onSubmit={reserve}>
          <div className="seat-map" aria-label="Choose your seats">
            <div className="screen"><span>STAGE / SCREEN</span></div>
            <div className="seat-legend"><span><i className="seat-dot available" /> Available</span><span><i className="seat-dot selected" /> Selected</span><span><i className="seat-dot occupied" /> Reserved</span></div>
            <div className="seat-grid" role="group" aria-label={`Seats ${seatStart + 1} through ${seatStart + visibleSeats.length}`}>
              {visibleSeats.map((seat) => {
                const occupied = occupiedSeats.has(seat)
                const selected = selectedSeats.includes(seat)
                const seatState = selected && occupied ? "selected conflict" : selected ? "selected" : occupied ? "occupied" : "available"
                return <button key={seat} type="button" className={`seat ${seatState}`} disabled={occupied && !selected} aria-pressed={selected} aria-label={`Seat ${seat}${occupied ? ", reserved" : ", available"}${selected ? ", selected, activate to remove" : ""}`} onClick={() => toggleSeat(seat)}>{seat}</button>
              })}
            </div>
            {seatPageCount > 1 && <div className="seat-pagination"><button type="button" className="button secondary small" disabled={!seatPage} onClick={() => setSeatPage((page) => page - 1)}>Previous seats</button><span>Section {seatPage + 1} of {seatPageCount}</span><button type="button" className="button secondary small" disabled={seatPage + 1 >= seatPageCount} onClick={() => setSeatPage((page) => page + 1)}>More seats</button></div>}
          </div>
          <p className="selected-seat-summary" aria-live="polite">{selectedSeats.length ? `Selected: ${selectedSeats.slice().sort().join(", ")}` : "Select seats on the map to continue."}</p>
          <button className="button full-width" disabled={busy || !user || selectedSeats.length === 0}>{busy ? "Reserving…" : user ? `Hold ${selectedSeats.length || "selected"} seat${selectedSeats.length === 1 ? "" : "s"}` : "Sign in to reserve"}</button>
          {!user && <p className="help-text">Create an account or sign in to reserve.</p>}
          <p className="help-text">Choose up to 10 seats. The server validates your exact selection.</p>
        </form> : <p className="sold-out">{event.status === "PUBLISHED" ? "This event is fully reserved right now." : "This event is not accepting reservations."}</p>}
      </aside>
    </div>
    {ownsEvent && <section className="card detail-panel owner-panel"><h2>Manage your event</h2>
      <form className="organizer-edit-form" onSubmit={updateEvent}>
        <div className="field"><label htmlFor="edit-title">Event name</label><input id="edit-title" name="title" maxLength={200} defaultValue={event.title} required /></div>
        <div className="field"><label htmlFor="edit-description">Description</label><textarea id="edit-description" name="description" defaultValue={event.description || ""} /></div>
        <div className="form-columns"><div className="field"><label htmlFor="edit-capacity">Capacity</label><input id="edit-capacity" name="capacity" type="number" min="1" max="2147483647" defaultValue={event.capacity} required /></div>
          <div className="field"><label htmlFor="edit-starts-at">Starts at</label><input id="edit-starts-at" name="starts_at" type="datetime-local" defaultValue={toDateTimeLocal(event.starts_at)} /></div>
          <div className="field"><label htmlFor="edit-ends-at">Ends at</label><input id="edit-ends-at" name="ends_at" type="datetime-local" defaultValue={toDateTimeLocal(event.ends_at)} /></div></div>
        <button className="button secondary" disabled={busy}>{busy ? "Saving…" : "Save changes"}</button>
      </form>
      <div className="organizer-actions">{event.status === "PUBLISHED"
        ? <button className="button danger small" disabled={busy} onClick={() => void setEventStatus("CANCELLED")}>Cancel event</button>
        : <button className="button secondary small" disabled={busy} onClick={() => void setEventStatus("PUBLISHED")}>Publish event</button>}
        <button className="button danger small" disabled={busy} onClick={deleteEvent}>Delete event</button></div>
    </section>}
  </>
}

function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState("")
  const [showPassword, setShowPassword] = useState(false)
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<LoginFormData>({
    resolver: zodResolver(loginSchema),
  })

  const submit = handleSubmit(async ({ email, password }) => {
    setError("")
    try {
      await login(email, password)
      navigate("/events")
    } catch (err) {
      setError((err as Error).message)
    }
  })

  return <section className="card form-card"><span className="eyebrow green-eyebrow">Welcome back</span><h1>Sign in to SeatFlow</h1><p>Pick up where your next great plan begins.</p>
    {error && <Notice message={error} />}
    <form onSubmit={submit} noValidate>
      <div className="field"><label htmlFor="email">Email address</label><input id="email" type="email" autoComplete="email" aria-invalid={Boolean(errors.email)} aria-describedby={errors.email ? "login-email-error" : undefined} {...register("email")} />{errors.email && <span className="field-error" id="login-email-error" role="alert">{errors.email.message}</span>}</div>
      <div className="field"><label htmlFor="password">Password</label><div className="password-input"><input id="password" type={showPassword ? "text" : "password"} autoComplete="current-password" aria-invalid={Boolean(errors.password)} aria-describedby={errors.password ? "login-password-error" : undefined} {...register("password")} /><button type="button" className="password-toggle" onClick={() => setShowPassword((show) => !show)} aria-label={showPassword ? "Hide password" : "Show password"} aria-pressed={showPassword}>{showPassword ? <EyeOff size={18} /> : <Eye size={18} />}</button></div>{errors.password && <span className="field-error" id="login-password-error" role="alert">{errors.password.message}</span>}</div>
      <button className="button full-width" disabled={isSubmitting}>{isSubmitting ? "Signing in…" : "Sign in"}</button>
    </form>
    <div className="form-footer"><span>New to SeatFlow?</span><Link to="/register">Create an account</Link></div>
  </section>
}

function LoginPageLegacy() {
  const { login } = useAuth(); const navigate = useNavigate()
  const [error, setError] = useState(""); const [busy, setBusy] = useState(false)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); const form = new FormData(e.currentTarget)
    setBusy(true); setError("")
    try { await login(String(form.get("email")), String(form.get("password"))); navigate("/events") }
    catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="card form-card"><span className="eyebrow green-eyebrow">Welcome back</span><h1>Sign in to SeatFlow</h1><p>Pick up where your next great plan begins.</p>
    {error && <Notice message={error} />}
    <form onSubmit={submit}><div className="field"><label htmlFor="email">Email address</label><input id="email" name="email" type="email" autoComplete="email" required /></div><div className="field"><label htmlFor="password">Password</label><input id="password" name="password" type="password" autoComplete="current-password" required /></div><button className="button full-width" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button></form>
    <div className="form-footer"><span>New to SeatFlow?</span><Link to="/register">Create an account</Link></div>
  </section>
}

function RegisterPage() {
  const { register: createAccount } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState("")
  const [showPassword, setShowPassword] = useState(false)
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<RegisterFormData>({
    resolver: zodResolver(registerSchema),
  })

  const submit = handleSubmit(async (values) => {
    setError("")
    try {
      await createAccount(values.full_name, values.email, values.password)
      navigate("/events")
    } catch (err) {
      setError((err as Error).message)
    }
  })

  return <section className="card form-card"><span className="eyebrow green-eyebrow">A better way to go out</span><h1>Create your account</h1><p>Save your seats and keep every plan in one place.</p>
    {error && <Notice message={error} />}
    <form onSubmit={submit} noValidate>
      <div className="field"><label htmlFor="full_name">Full name</label><input id="full_name" autoComplete="name" maxLength={200} aria-invalid={Boolean(errors.full_name)} aria-describedby={errors.full_name ? "register-name-error" : undefined} {...register("full_name")} />{errors.full_name && <span className="field-error" id="register-name-error" role="alert">{errors.full_name.message}</span>}</div>
      <div className="field"><label htmlFor="register-email">Email address</label><input id="register-email" type="email" autoComplete="email" aria-invalid={Boolean(errors.email)} aria-describedby={errors.email ? "register-email-error" : undefined} {...register("email")} />{errors.email && <span className="field-error" id="register-email-error" role="alert">{errors.email.message}</span>}</div>
      <div className="field"><label htmlFor="register-password">Password</label><div className="password-input"><input id="register-password" type={showPassword ? "text" : "password"} autoComplete="new-password" aria-invalid={Boolean(errors.password)} aria-describedby={errors.password ? "register-password-error" : "register-password-help"} {...register("password")} /><button type="button" className="password-toggle" onClick={() => setShowPassword((show) => !show)} aria-label={showPassword ? "Hide password" : "Show password"} aria-pressed={showPassword}>{showPassword ? <EyeOff size={18} /> : <Eye size={18} />}</button></div><span className="help-text" id="register-password-help">Use at least 8 characters.</span>{errors.password && <span className="field-error" id="register-password-error" role="alert">{errors.password.message}</span>}</div>
      <button className="button full-width" disabled={isSubmitting}>{isSubmitting ? "Creating account…" : "Create account"}</button>
    </form>
    <div className="form-footer"><span>Already registered?</span><Link to="/login">Sign in</Link></div>
  </section>
}

function RegisterPageLegacy() {
  const { register } = useAuth(); const navigate = useNavigate()
  const [error, setError] = useState(""); const [busy, setBusy] = useState(false)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); const form = new FormData(e.currentTarget)
    setBusy(true); setError("")
    try { await register(String(form.get("full_name")), String(form.get("email")), String(form.get("password"))); navigate("/events") }
    catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="card form-card"><span className="eyebrow green-eyebrow">A better way to go out</span><h1>Create your account</h1><p>Save your seats and keep every plan in one place.</p>
    {error && <Notice message={error} />}
    <form onSubmit={submit}><div className="field"><label htmlFor="full_name">Full name</label><input id="full_name" name="full_name" autoComplete="name" maxLength={200} required /></div><div className="field"><label htmlFor="email">Email address</label><input id="email" name="email" type="email" autoComplete="email" required /></div><div className="field"><label htmlFor="password">Password</label><input id="password" name="password" type="password" autoComplete="new-password" minLength={8} maxLength={128} required /><span className="help-text">Use at least 8 characters.</span></div><button className="button full-width" disabled={busy}>{busy ? "Creating account…" : "Create account"}</button></form>
    <div className="form-footer"><span>Already registered?</span><Link to="/login">Sign in</Link></div>
  </section>
}

function MyHoldsPageLegacy() {
  const { user, loading: authLoading } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [holds, setHolds] = useState<Hold[]>([]); const [loading, setLoading] = useState(true)
  const [error, setError] = useState(""); const [busyId, setBusyId] = useState("")
  async function refresh() {
    if (!user) { setLoading(false); return }
    setLoading(true)
    try { setHolds(await request<Hold[]>("/api/me/holds")); setError("") }
    catch (err) { setError((err as Error).message) }
    finally { setLoading(false) }
  }
  useEffect(() => { if (!authLoading) void refresh() }, [user, authLoading])
  async function handleHoldExpired(eventId: string) {
    await refresh()
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["availability", eventId] }),
      queryClient.invalidateQueries({ queryKey: ["event", eventId] }),
    ])
  }
  async function confirm(holdId: string) {
    setBusyId(holdId); setError("")
    const keyStore = `seatflow-confirm:${holdId}`
    const key = sessionStorage.getItem(keyStore) || crypto.randomUUID()
    sessionStorage.setItem(keyStore, key)
    try {
      const booking = await request<Booking>(`/api/holds/${holdId}/confirm`, { method: "POST", headers: { "Idempotency-Key": key } })
      sessionStorage.removeItem(keyStore)
      await Promise.all([refresh(), queryClient.invalidateQueries({ queryKey: ["my-bookings"] })])
      navigate(`/bookings/${booking.id}/confirmation`)
    } catch (err) {
      if (err instanceof ApiError && err.statusCode < 500) sessionStorage.removeItem(keyStore)
      setError(err instanceof ApiError && err.statusCode >= 500
        ? "We couldn't verify the confirmation response. Retry this hold to check the same request safely."
        : (err as Error).message)
      await refresh()
    }
    finally { setBusyId("") }
  }
  async function cancel(holdId: string) {
    setBusyId(holdId); setError("")
    try { await request<Hold>(`/api/holds/${holdId}`, { method: "DELETE" }); await refresh() }
    catch (err) { setError((err as Error).message) }
    finally { setBusyId("") }
  }
  if (authLoading) return <div className="loading">Loading your account…</div>
  if (!user) return <SignInPrompt title="Your holds are waiting" copy="Sign in to see the seats you’ve reserved." />
  return <><PageHeading title="My holds" copy="Temporary reservations and their expiry times." />{error && <Notice message={error} />}{loading ? <div className="loading">Loading holds…</div> : holds.length ? <div className="list">{holds.map(hold => <article className="card reservation-card" key={hold.id}>
    <div><h3>{hold.event_title || "Event reservation"}</h3><p>{hold.quantity} {hold.quantity === 1 ? "seat" : "seats"} · Reserved {formatDate(hold.created_at)}</p><p>Expires {formatDate(hold.expires_at)}</p></div>
    <div className="reservation-actions"><span className={`badge ${hold.status.toLowerCase()}`}>{hold.status}</span>{hold.status === "ACTIVE" && <><button className="button small" disabled={busyId === hold.id} onClick={() => void confirm(hold.id)}>{busyId === hold.id ? "Working…" : "Confirm booking"}</button><button className="button danger small" disabled={busyId === hold.id} onClick={() => void cancel(hold.id)}>Cancel hold</button></>}</div>
  </article>)}</div> : <EmptyState title="No holds yet" copy="Choose an event and reserve your seats." href="/events" action="Explore events" />}</>
}

function MyHoldsPage() {
  const { user, loading: authLoading } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [busyId, setBusyId] = useState("")
  const [errorMessage, setErrorMessage] = useState("")
  const [successMessage, setSuccessMessage] = useState("")
  const [expiredIds, setExpiredIds] = useState<Set<string>>(() => new Set())
  const { data: holds = [], isLoading, isError, error, refetch } = useQuery({
    queryKey: ["my-holds", user?.id],
    queryFn: () => request<Hold[]>("/api/me/holds"),
    enabled: Boolean(user),
    refetchInterval: (query) => query.state.data?.some((hold) => hold.status === "ACTIVE") ? 10_000 : false,
  })

  async function refreshReservationData(eventId?: string) {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["my-holds", user?.id] }),
      ...(eventId ? [
        queryClient.invalidateQueries({ queryKey: ["availability", eventId] }),
        queryClient.invalidateQueries({ queryKey: ["event", eventId] }),
      ] : []),
    ])
  }

  async function confirm(holdId: string) {
    setBusyId(holdId)
    setErrorMessage("")
    setSuccessMessage("")
    const keyStore = `seatflow-confirm:${holdId}`
    const key = sessionStorage.getItem(keyStore) || crypto.randomUUID()
    sessionStorage.setItem(keyStore, key)
    try {
      const booking = await request<Booking>(`/api/holds/${holdId}/confirm`, {
        method: "POST",
        headers: { "Idempotency-Key": key },
      })
      sessionStorage.removeItem(keyStore)
      await Promise.all([
        refreshReservationData(),
        queryClient.invalidateQueries({ queryKey: ["my-bookings", user?.id] }),
      ])
      navigate(`/bookings/${booking.id}/confirmation`)
    } catch (err) {
      if (err instanceof ApiError && err.statusCode < 500) sessionStorage.removeItem(keyStore)
      setErrorMessage(err instanceof ApiError && err.statusCode >= 500
        ? "We couldn't verify the confirmation response. Retry this hold to check the same request safely."
        : (err as Error).message)
      await refetch()
    } finally {
      setBusyId("")
    }
  }

  async function cancel(hold: Hold) {
    if (!window.confirm("Cancel this hold and release its seats?")) return
    setBusyId(hold.id)
    setErrorMessage("")
    setSuccessMessage("")
    try {
      await request<Hold>(`/api/holds/${hold.id}`, { method: "DELETE" })
      await refreshReservationData(hold.event_id)
      setSuccessMessage("Hold cancelled. Its seats are available again.")
    } catch (err) {
      setErrorMessage((err as Error).message)
    } finally {
      setBusyId("")
    }
  }

  if (authLoading) return <div className="loading" role="status">Loading your account…</div>
  if (!user) return <SignInPrompt title="Your holds are waiting" copy="Sign in to see the seats you've reserved." />
  return <>
    <PageHeading title="My holds" copy="Temporary reservations and their expiry times." />
    {errorMessage && <Notice message={errorMessage} />}
    {successMessage && <Notice message={successMessage} success />}
    {isLoading ? <div className="loading" role="status">Loading holds…</div>
      : isError ? <div><Notice message={error instanceof Error ? error.message : "Your holds could not be loaded."} /><button className="button secondary" onClick={() => void refetch()}>Try again</button></div>
        : holds.length ? <div className="list">{holds.map((hold) => <article className="card reservation-card" key={hold.id}>
          <div>
            <h3><Link to={`/events/${hold.event_id}`}>{hold.event_title || "Event reservation"}</Link></h3>
            <p>{hold.quantity} {hold.quantity === 1 ? "seat" : "seats"} · {hold.seat_numbers?.join(", ") || "Seats assigned"} · Reserved {formatDate(hold.created_at)}</p>
            <p>Expires {formatDate(hold.expires_at)}</p>
            {hold.status === "ACTIVE" && <HoldCountdown expiresAt={hold.expires_at} onExpire={() => { setExpiredIds((current) => new Set(current).add(hold.id)); void refreshReservationData(hold.event_id) }} />}
          </div>
          <div className="reservation-actions">
            <span className={`badge ${hold.status.toLowerCase()}`}>{hold.status}</span>
            {hold.status === "ACTIVE" && <>
              <button className="button small" disabled={busyId === hold.id || expiredIds.has(hold.id)} onClick={() => void confirm(hold.id)}>{busyId === hold.id ? "Confirming…" : "Confirm booking"}</button>
              <button className="button danger small" disabled={busyId === hold.id} onClick={() => void cancel(hold)}>{busyId === hold.id ? "Cancelling…" : "Cancel hold"}</button>
            </>}
            {hold.status === "CONFIRMED" && sessionStorage.getItem(`seatflow-confirm:${hold.id}`) && <button className="button small" disabled={busyId === hold.id || expiredIds.has(hold.id)} onClick={() => void confirm(hold.id)}>{busyId === hold.id ? "Checking…" : "Retry confirmation"}</button>}
          </div>
        </article>)}</div>
          : <EmptyState title="No holds yet" copy="Choose an event and reserve your seats." href="/events" action="Explore events" />}
  </>
}

function MyBookingsPageOld() {
  const { user, loading: authLoading } = useAuth()
  const [bookings, setBookings] = useState<Booking[]>([]); const [loading, setLoading] = useState(true)
  const [error, setError] = useState(""); const [busyId, setBusyId] = useState("")
  async function refresh() {
    if (!user) { setLoading(false); return }
    setLoading(true)
    try { setBookings(await request<Booking[]>("/api/me/bookings")); setError("") }
    catch (err) { setError((err as Error).message) }
    finally { setLoading(false) }
  }
  useEffect(() => { if (!authLoading) void refresh() }, [user, authLoading])
  async function cancel(bookingId: string) {
    if (!window.confirm("Cancel this booking?")) return
    setBusyId(bookingId); setError("")
    try { await request<Booking>(`/api/bookings/${bookingId}`, { method: "DELETE" }); await refresh() }
    catch (err) { setError((err as Error).message) }
    finally { setBusyId("") }
  }
  if (authLoading) return <div className="loading">Loading your account…</div>
  if (!user) return <SignInPrompt title="Your bookings, all together" copy="Sign in to see and manage your confirmed bookings." />
  return <><PageHeading title="My bookings" copy="Your confirmed seats, all in one place." />{error && <Notice message={error} />}{loading ? <div className="loading">Loading bookings…</div> : bookings.length ? <div className="list">{bookings.map(booking => <article className="card reservation-card" key={booking.id}>
    <div><h3>{booking.event_title || "Event booking"}</h3><p>{booking.quantity} {booking.quantity === 1 ? "seat" : "seats"} · Confirmed {formatDate(booking.confirmed_at)}</p><p>Reference {booking.id.slice(0, 8).toUpperCase()}</p></div>
    <div className="reservation-actions"><span className={`badge ${booking.status.toLowerCase()}`}>{booking.status}</span>{booking.status === "CONFIRMED" && <button className="button danger small" disabled={busyId === booking.id} onClick={() => void cancel(booking.id)}>{busyId === booking.id ? "Cancelling…" : "Cancel booking"}</button>}</div>
  </article>)}</div> : <EmptyState title="No bookings yet" copy="When you confirm a hold, your booking will appear here." href="/events" action="Find an event" />}</>
}

function MyBookingsPageLegacy() {
  const { user, loading: authLoading } = useAuth()
  const queryClient = useQueryClient()
  const [busyId, setBusyId] = useState("")
  const [errorMessage, setErrorMessage] = useState("")
  const [successMessage, setSuccessMessage] = useState("")
  const { data: bookings = [], isLoading, isError, error, refetch } = useQuery({
    queryKey: ["my-bookings", user?.id],
    queryFn: () => request<Booking[]>("/api/me/bookings"),
    enabled: Boolean(user),
  })

  async function cancel(booking: Booking) {
    if (!window.confirm("Cancel this booking? The seats will be released.")) return
    setBusyId(booking.id)
    setErrorMessage("")
    setSuccessMessage("")
    try {
      await request<Booking>(`/api/bookings/${booking.id}`, { method: "DELETE" })
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["my-bookings", user?.id] }),
        queryClient.invalidateQueries({ queryKey: ["availability", booking.event_id] }),
        queryClient.invalidateQueries({ queryKey: ["event", booking.event_id] }),
      ])
      setSuccessMessage("Booking cancelled. Its seats are available again.")
    } catch (err) {
      setErrorMessage((err as Error).message)
    } finally {
      setBusyId("")
    }
  }

  if (authLoading) return <div className="loading" role="status">Loading your account…</div>
  if (!user) return <SignInPrompt title="Your bookings, all together" copy="Sign in to see and manage your confirmed bookings." />
  return <>
    <PageHeading title="My bookings" copy="Your confirmed seats, all in one place." />
    {errorMessage && <Notice message={errorMessage} />}
    {successMessage && <Notice message={successMessage} success />}
    {isLoading ? <div className="loading" role="status">Loading bookings…</div>
      : isError ? <div><Notice message={error instanceof Error ? error.message : "Your bookings could not be loaded."} /><button className="button secondary" onClick={() => void refetch()}>Try again</button></div>
        : bookings.length ? <div className="list">{bookings.map((booking) => <article className="card reservation-card" key={booking.id}>
          <div><h3>{booking.event_title || "Event booking"}</h3><p>{booking.quantity} {booking.quantity === 1 ? "seat" : "seats"} · Confirmed {formatDate(booking.confirmed_at)}</p><p>Reference {booking.id.slice(0, 8).toUpperCase()}</p></div>
          <div className="reservation-actions"><span className={`badge ${booking.status.toLowerCase()}`}>{booking.status}</span>{booking.status === "CONFIRMED" && <button className="button danger small" disabled={busyId === booking.id} onClick={() => void cancel(booking)}>{busyId === booking.id ? "Cancelling…" : "Cancel booking"}</button>}</div>
        </article>)}</div>
          : <EmptyState title="No bookings yet" copy="When you confirm a hold, your booking will appear here." href="/events" action="Find an event" />}
  </>
}

function MyBookingsPage() {
  const { user, loading: authLoading } = useAuth()
  const queryClient = useQueryClient()
  const [busyId, setBusyId] = useState("")
  const [errorMessage, setErrorMessage] = useState("")
  const [successMessage, setSuccessMessage] = useState("")
  const { data: bookings = [], isLoading, isError, error, refetch } = useQuery({
    queryKey: ["my-bookings", user?.id],
    queryFn: () => request<Booking[]>("/api/me/bookings"),
    enabled: Boolean(user),
  })

  async function cancel(booking: Booking) {
    if (!window.confirm("Cancel this booking? The seats will be released.")) return
    setBusyId(booking.id)
    setErrorMessage("")
    setSuccessMessage("")
    try {
      await request<Booking>(`/api/bookings/${booking.id}`, { method: "DELETE" })
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["my-bookings", user?.id] }),
        queryClient.invalidateQueries({ queryKey: ["availability", booking.event_id] }),
        queryClient.invalidateQueries({ queryKey: ["event", booking.event_id] }),
      ])
      setSuccessMessage("Booking cancelled. Its seats are available again.")
    } catch (err) {
      setErrorMessage((err as Error).message)
    } finally {
      setBusyId("")
    }
  }

  const upcoming = bookings.filter((booking) => booking.status === "CONFIRMED" && (!booking.event_starts_at || Date.parse(booking.event_starts_at) >= Date.now()))
  const past = bookings.filter((booking) => booking.status === "CONFIRMED" && Boolean(booking.event_starts_at) && Date.parse(booking.event_starts_at!) < Date.now())
  const cancelled = bookings.filter((booking) => booking.status === "CANCELLED")
  const renderGroup = (title: string, items: Booking[]) => items.length > 0 && <section className="booking-group" aria-label={title}>
    <div className="section-head"><div><h2>{title}</h2><p>{items.length} {items.length === 1 ? "booking" : "bookings"}</p></div></div>
    <div className="list">{items.map((booking) => <article className="card reservation-card" key={booking.id}>
      <div><h3>{booking.event_title || "Event booking"}</h3><p>{booking.quantity} {booking.quantity === 1 ? "seat" : "seats"} · {booking.seat_numbers?.join(", ") || "Seats assigned"} · Confirmed {formatDate(booking.confirmed_at)}</p>{booking.event_starts_at && <p>Event date {formatDate(booking.event_starts_at)}</p>}<p>Reference {booking.id.slice(0, 8).toUpperCase()}</p></div>
      <div className="reservation-actions"><span className={`badge ${booking.status.toLowerCase()}`}>{booking.status}</span>{booking.status === "CONFIRMED" && <button className="button danger small" disabled={busyId === booking.id} onClick={() => void cancel(booking)}>{busyId === booking.id ? "Cancelling…" : "Cancel booking"}</button>}</div>
    </article>)}</div>
  </section>

  if (authLoading) return <div className="loading" role="status">Loading your account…</div>
  if (!user) return <SignInPrompt title="Your bookings, all together" copy="Sign in to see and manage your confirmed bookings." />
  return <>
    <PageHeading title="My bookings" copy="Your confirmed seats, all in one place." />
    {errorMessage && <Notice message={errorMessage} />}
    {successMessage && <Notice message={successMessage} success />}
    {isLoading ? <div className="loading" role="status">Loading bookings…</div>
      : isError ? <div><Notice message={error instanceof Error ? error.message : "Your bookings could not be loaded."} /><button className="button secondary" onClick={() => void refetch()}>Try again</button></div>
        : bookings.length ? <>{renderGroup("Upcoming", upcoming)}{renderGroup("Past", past)}{renderGroup("Cancelled", cancelled)}</>
          : <EmptyState title="No bookings yet" copy="When you confirm a hold, your booking will appear here." href="/events" action="Find an event" />}
  </>
}

function BookingConfirmationPage() {
  const { bookingId = "" } = useParams()
  const { data: booking, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["booking", bookingId],
    queryFn: () => request<Booking>(`/api/bookings/${bookingId}`),
    enabled: Boolean(bookingId),
    retry: false,
  })

  if (isLoading) return <div className="loading" role="status">Checking your booking…</div>
  if (isError) return <section className="card empty" role="alert"><h1>We couldn't verify this booking</h1><p>{error instanceof Error ? error.message : "The booking could not be loaded."}</p><button className="button secondary" onClick={() => void refetch()}>Try again</button></section>
  if (!booking) return <NotFoundPage />

  return <section className="card confirmation-card" aria-labelledby="confirmation-title">
    <div className="confirmation-mark" aria-hidden="true"><TicketCheck size={28} /></div>
    <span className="eyebrow green-eyebrow">Booking confirmed</span>
    <h1 id="confirmation-title">Your seat is accounted for.</h1>
    <p className="muted">Confirmation is based on the booking returned by SeatFlow.</p>
    <div className="confirmation-reference"><span>Booking reference</span><strong>{booking.id.toUpperCase()}</strong></div>
    <div className="stat"><span>Event</span><strong>{booking.event_title || "Event booking"}</strong></div>
    <div className="stat"><span>Seats</span><strong>{booking.seat_numbers?.join(", ") || booking.quantity}</strong></div>
    <div className="stat"><span>Confirmed</span><strong>{formatDate(booking.confirmed_at)}</strong></div>
    <div className="confirmation-actions"><Link className="button" to="/my-bookings">View my bookings</Link><Link className="button secondary" to="/events">Browse events</Link></div>
  </section>
}

function ProfilePage() {
  const { user, loading } = useAuth()
  if (loading) return <div className="loading">Loading profile…</div>
  if (!user) return <SignInPrompt title="Your SeatFlow profile" copy="Sign in to view your account details." />
  return <><PageHeading title="Your profile" copy="Account details and access." /><section className="card detail-panel profile-card"><div className="avatar">{user.full_name?.slice(0, 1).toUpperCase() || "S"}</div><h2>{user.full_name || "SeatFlow member"}</h2><p className="muted">{user.email}</p><div className="stat"><span>Account type</span><strong>{user.role}</strong></div><div className="stat"><span>Member since</span><strong>{formatDate(user.created_at)}</strong></div>{user.role === "USER" && <p className="help-text">Organizer access is assigned by the platform. Public registration cannot grant organizer privileges.</p>}</section></>
}

function OrganizerDashboard() {
  const { user, loading: authLoading } = useAuth()
  const { data: events = [], isLoading, isError, error, refetch } = useQuery({
    queryKey: ["events", "organizer", user?.id],
    queryFn: () => request<EventRecord[]>("/api/events?limit=500&offset=0").then((items) => items.filter((event) => event.organizer_id === user?.id)),
    enabled: user !== null && ["ORGANIZER", "ADMIN"].includes(user.role),
    staleTime: 15_000,
  })

  if (authLoading) return <div className="loading" role="status">Loading your account…</div>
  if (!user) return <SignInPrompt title="Manage your events" copy="Sign in with an organizer account to view event inventory." />
  if (!["ORGANIZER", "ADMIN"].includes(user.role)) return <section className="card empty"><h1>Organizer access required</h1><p>Event management is available to organizer accounts.</p></section>

  return <>
    <div className="section-head"><div><h1>My events</h1><p>Published events and their current server-reported inventory.</p></div><Link className="button" to="/organizer/events/new">Create event</Link></div>
    {isLoading ? <div className="loading" role="status">Loading your events…</div>
      : isError ? <div><Notice message={error instanceof Error ? error.message : "Your events could not be loaded."} /><button className="button secondary" onClick={() => void refetch()}>Try again</button></div>
        : events.length ? <div className="list">{events.map((event) => <Link className="card list-row organizer-event-row" to={`/events/${event.id}`} key={event.id}>
          <div><h3>{event.title}</h3><p>{event.starts_at ? formatDate(event.starts_at) : "Date to be announced"} · Capacity {event.capacity}</p></div>
          <div className="organizer-event-meta"><span className="pill">{event.available} seats available</span><ArrowRight size={18} aria-hidden="true" /></div>
        </Link>)}</div>
          : <EmptyState title="No published events yet" copy="Create an event to start sharing it with attendees." href="/organizer/events/new" action="Create event" />}
  </>
}

function CreateEventPage() {
  const { user } = useAuth(); const navigate = useNavigate()
  const [error, setError] = useState(""); const [busy, setBusy] = useState(false)
  if (!user) return <SignInPrompt title="Create an event" copy="Sign in with an organizer account to publish an event." />
  if (!["ORGANIZER", "ADMIN"].includes(user.role)) return <section className="card empty"><h2>Organizer access required</h2><p>This account is registered as an attendee. Ask the project administrator to enable organizer access, then sign in again.</p><Link className="button secondary" to="/events">Back to events</Link></section>
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); const form = new FormData(e.currentTarget); setBusy(true); setError("")
    const starts = String(form.get("starts_at") || "")
    const ends = String(form.get("ends_at") || "")
    try {
      const event = await request<EventRecord>("/api/events", { method: "POST", body: JSON.stringify({
        title: form.get("title"), description: form.get("description"), capacity: Number(form.get("capacity")),
        starts_at: starts ? new Date(starts).toISOString() : null, ends_at: ends ? new Date(ends).toISOString() : null,
      }) })
      navigate(`/events/${event.id}`)
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="card form-card wide"><PageHeading title="Publish an event" copy="Give people something worth showing up for." />{error && <Notice message={error} />}<form onSubmit={submit}>
    <div className="field"><label htmlFor="title">Event name</label><input id="title" name="title" maxLength={200} required /></div>
    <div className="field"><label htmlFor="description">Description</label><textarea id="description" name="description" /></div>
    <div className="form-columns"><div className="field"><label htmlFor="capacity">Seat capacity</label><input id="capacity" name="capacity" type="number" min="1" max="2147483647" required /></div><div className="field"><label htmlFor="starts_at">Starts at</label><input id="starts_at" name="starts_at" type="datetime-local" /></div><div className="field"><label htmlFor="ends_at">Ends at</label><input id="ends_at" name="ends_at" type="datetime-local" /></div></div>
    <button className="button" disabled={busy}>{busy ? "Publishing…" : "Publish event"}</button>
  </form></section>
}

function NotFoundPage() { return <EmptyState title="We couldn’t find that page" copy="It may have moved, or the link may be out of date." href="/events" action="Back to events" /> }
function PageHeading({ title, copy }: { title: string; copy: string }) { return <div className="section-head page-heading"><div><h1>{title}</h1><p>{copy}</p></div></div> }
function Notice({ message, success = false }: { message: string; success?: boolean }) { return <div role="status" className={`alert${success ? " success" : ""}`}>{message}</div> }
function SignInPrompt({ title, copy }: { title: string; copy: string }) { return <div className="card empty"><h2>{title}</h2><p>{copy}</p><Link className="button" to="/login">Sign in</Link></div> }
function EmptyState({ title, copy, href, action }: { title: string; copy: string; href: string; action: string }) { return <div className="card empty"><h2>{title}</h2><p>{copy}</p><Link className="button secondary" to={href}>{action}</Link></div> }
function formatDate(value: string | null | undefined) { return value ? new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "Not set" }
function seatLabel(index: number) {
  let row = Math.floor(index / 10)
  let label = ""
  while (row >= 0) {
    label = String.fromCharCode(65 + (row % 26)) + label
    row = Math.floor(row / 26) - 1
  }
  return `${label}${index % 10 + 1}`
}
function toDateTimeLocal(value: string | null | undefined) {
  if (!value) return ""
  const date = new Date(value)
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
}

export default App
