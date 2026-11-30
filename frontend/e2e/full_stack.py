"""Browser journey against a running SeatFlow API backed by real PostgreSQL."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import re
import time
import urllib.error
import urllib.request
import uuid
from typing import Any

import asyncpg
from playwright.sync_api import sync_playwright
from sqlalchemy.engine import make_url


API_URL = os.getenv("SEATFLOW_E2E_API_URL", "http://127.0.0.1:8000").rstrip("/")
WEB_URL = os.getenv("SEATFLOW_E2E_WEB_URL", "http://127.0.0.1:5173").rstrip("/")
DB_URL = os.environ["SEATFLOW_E2E_DATABASE_URL"]
ORG_EMAIL = os.environ["SEATFLOW_E2E_ORGANIZER_EMAIL"]
ORG_PASSWORD = os.environ["SEATFLOW_E2E_ORGANIZER_PASSWORD"]
RUN_ID = uuid.uuid4().hex[:10]
BUYER_EMAIL = f"seatflow-e2e-{RUN_ID}@example.com"
BUYER_PASSWORD = f"SeatFlow-{RUN_ID}-Pass"
EVENT_TITLE = f"SeatFlow full-stack journey {RUN_ID}"
CREATED_EVENT_ID = ""
CREATED_BUYER_ID = ""
SCREENSHOT_DIR = os.getenv("SEATFLOW_E2E_SCREENSHOT_DIR")


def api(method: str, path: str, *, payload: dict[str, Any] | None = None,
        token: str | None = None, headers: dict[str, str] | None = None) -> Any:
    request_headers = {"Accept": "application/json"}
    if payload is not None:
        request_headers["Content-Type"] = "application/json"
    if token:
        request_headers["Authorization"] = f"Bearer {token}"
    request_headers.update(headers or {})
    request = urllib.request.Request(
        f"{API_URL}{path}",
        data=json.dumps(payload).encode() if payload is not None else None,
        headers=request_headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.loads(response.read()) if response.status != 204 else None
    except urllib.error.HTTPError as error:
        raise AssertionError(f"API {method} {path} returned {error.code}: {error.read().decode()}") from error


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def capture(page: Any, name: str) -> None:
    if SCREENSHOT_DIR:
        target = Path(SCREENSHOT_DIR)
        target.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(target / f"{name}.png"), full_page=True)


def run_browser_journey() -> tuple[str, str, str, str]:
    global CREATED_EVENT_ID, CREATED_BUYER_ID
    organizer = api("POST", "/api/auth/login", payload={"email": ORG_EMAIL, "password": ORG_PASSWORD})
    organizer_token = organizer["access_token"]
    event_id = ""
    buyer_id = ""
    hold_id = ""
    booking_id = ""
    try:
        with sync_playwright() as playwright:
            launch_options: dict[str, Any] = {"headless": True}
            if os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE"):
                launch_options["executable_path"] = os.environ["PLAYWRIGHT_CHROMIUM_EXECUTABLE"]
            browser = playwright.chromium.launch(**launch_options)
            context = browser.new_context(viewport={"width": 1280, "height": 900})
            page = context.new_page()

            # Create and publish through the organizer's actual React form.
            page.goto(f"{WEB_URL}/login", wait_until="networkidle")
            capture(page, "login-page")
            page.get_by_label("Email address").fill(ORG_EMAIL)
            page.get_by_label("Password", exact=True).fill(ORG_PASSWORD)
            page.get_by_role("button", name="Sign in").click()
            page.wait_for_url(re.compile(r".*/events$"))
            page.get_by_role("link", name="Create event").click()
            page.get_by_label("Event name").fill(EVENT_TITLE)
            page.get_by_label("Seat capacity").fill("1")
            page.get_by_role("button", name="Publish event").click()
            page.wait_for_url(re.compile(r".*/events/[0-9a-f-]+$"))
            event_id = page.url.rsplit("/", 1)[-1]
            CREATED_EVENT_ID = event_id
            page.get_by_role("heading", name=EVENT_TITLE).wait_for()
            event = api("GET", f"/api/events/{event_id}")
            check(event["title"] == EVENT_TITLE and event["available"] == 1,
                  "Organizer event creation did not persist to the API database")
            capture(page, "event-created")

            # Sign out and register a separate customer through the frontend.
            page.get_by_role("button", name="Sign out").click()
            page.goto(f"{WEB_URL}/register", wait_until="networkidle")
            capture(page, "signup-page")
            page.get_by_label("Full name").fill("SeatFlow E2E Buyer")
            page.get_by_label("Email address").fill(BUYER_EMAIL)
            page.get_by_label("Password", exact=True).fill(BUYER_PASSWORD)
            page.get_by_role("button", name="Create account").click()
            page.wait_for_url(re.compile(r".*/events$"))
            buyer_token = page.evaluate("sessionStorage.getItem('seatflow-token')")
            check(bool(buyer_token), "Registration did not restore the signed-in session")
            buyer = api("GET", "/api/auth/me", token=buyer_token)
            buyer_id = buyer["id"]
            CREATED_BUYER_ID = buyer_id
            check(buyer["email"] == BUYER_EMAIL and buyer["role"] == "USER",
                  "Registered account did not match the authenticated API identity")

            # The Create event entry is visible to signed-in users, but attendee
            # accounts must be told why publishing is unavailable.
            page.get_by_role("link", name="Create event").click()
            page.get_by_role("heading", name="Organizer access required").wait_for()
            capture(page, "attendee-access-required")
            page.get_by_role("link", name="Back to events").click()

            # Browse server inventory, request a hold, confirm and inspect history.
            page.goto(f"{WEB_URL}/events", wait_until="networkidle")
            page.get_by_role("link", name=re.compile(re.escape(EVENT_TITLE))).click()
            page.get_by_role("heading", name=EVENT_TITLE).wait_for()
            page.get_by_role("button", name="Seat A1, available").click()
            page.get_by_role("button", name="Hold 1 seat").click()
            page.wait_for_url(f"{WEB_URL}/my-holds")
            page.get_by_role("timer").wait_for()
            capture(page, "active-hold")
            hold_list = api("GET", "/api/me/holds", token=buyer_token)
            hold = next(item for item in hold_list if item["event_id"] == event_id)
            hold_id = hold["id"]
            check(hold["status"] == "ACTIVE" and hold["expires_at"],
                  "The UI hold was not stored with an authoritative expiration")
            check(hold["seat_numbers"] == ["A1"], "The hold did not preserve the seats selected in the UI")
            check(api("GET", f"/api/events/{event_id}/availability")["available"] == 0,
                  "Creating a hold did not reserve the last seat in PostgreSQL")

            confirmation_request: dict[str, str] = {}

            def capture_confirmation(request: Any) -> None:
                if request.method == "POST" and request.url.endswith(f"/api/holds/{hold_id}/confirm"):
                    confirmation_request.update(request.headers)

            page.on("request", capture_confirmation)
            page.get_by_role("button", name="Confirm booking").click()
            page.get_by_role("heading", name="Your seat is accounted for.").wait_for()
            capture(page, "booking-confirmed")
            confirmation = api("GET", "/api/me/bookings", token=buyer_token)
            booking = next(item for item in confirmation if item["event_id"] == event_id)
            booking_id = booking["id"]
            check(booking["seat_numbers"] == ["A1"], "The booking did not preserve its selected seat")
            idempotency_key = confirmation_request.get("idempotency-key")
            check(bool(idempotency_key), "Confirmation did not send its idempotency key")

            # Simulate an uncertain response retry: reuse the exact key via the real API.
            replay = api(
                "POST", f"/api/holds/{hold_id}/confirm", token=buyer_token,
                headers={"Idempotency-Key": idempotency_key},
            )
            check(replay["id"] == booking_id,
                  "Retrying confirmation with the original key did not return the original booking")
            check(api("GET", f"/api/events/{event_id}/availability")["confirmed_bookings"] == 1,
                  "Idempotent retry created more than one confirmed seat")

            # Cancel in the customer UI and confirm inventory is released by the API.
            page.get_by_role("link", name="Bookings", exact=True).click()
            page.once("dialog", lambda dialog: dialog.accept())
            page.get_by_role("button", name="Cancel booking").click()
            page.get_by_text("Booking cancelled. Its seats are available again.").wait_for()
            capture(page, "booking-cancelled")
            final_inventory = api("GET", f"/api/events/{event_id}/availability")
            check(final_inventory["available"] == 1 and final_inventory["confirmed_bookings"] == 0,
                  "Booking cancellation did not return the seat to available inventory")
            cancelled = api("GET", "/api/me/bookings", token=buyer_token)
            check(any(item["id"] == booking_id and item["status"] == "CANCELLED" for item in cancelled),
                  "Cancelled booking is missing from the owner's history")
            browser.close()
            return event_id, buyer_id, hold_id, booking_id
    except Exception:
        raise


async def cleanup(event_id: str, buyer_id: str, organizer_email: str) -> None:
    database_url = make_url(DB_URL)
    connection = await asyncpg.connect(
        host=database_url.host,
        port=database_url.port,
        user=database_url.username,
        password=database_url.password,
        database=database_url.database,
        ssl="require",
    )
    try:
        if event_id:
            await connection.execute("DELETE FROM idempotency_records WHERE user_id = $1::uuid", buyer_id) if buyer_id else None
            await connection.execute("DELETE FROM bookings WHERE event_id = $1::uuid", event_id)
            await connection.execute("DELETE FROM holds WHERE event_id = $1::uuid", event_id)
            await connection.execute("DELETE FROM events WHERE id = $1::uuid", event_id)
        if buyer_id:
            await connection.execute("DELETE FROM users WHERE id = $1::uuid", buyer_id)
        if os.getenv("SEATFLOW_E2E_KEEP_ORGANIZER") != "1":
            await connection.execute("DELETE FROM users WHERE email = $1", organizer_email)
    finally:
        await connection.close()


def main() -> None:
    try:
        _, _, hold_id, booking_id = run_browser_journey()
        check(bool(booking_id), "Browser journey ended before booking confirmation")
        print("PASS: organizer publish, registration, browse, hold, confirmation, idempotent retry, booking cancel and inventory reconciliation")
    finally:
        asyncio.run(cleanup(CREATED_EVENT_ID, CREATED_BUYER_ID, ORG_EMAIL))


if __name__ == "__main__":
    main()
