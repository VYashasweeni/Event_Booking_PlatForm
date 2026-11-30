"""HTTP-level IDOR and privilege tests against PostgreSQL-backed services."""

import pytest
from sqlalchemy import text
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_db
import app.db.session as db_session_module
from app.main import app
from app.schemas.auth import UserRegister
from app.services.auth import register_user
from app.utils.security import create_access_token


pytestmark = pytest.mark.asyncio(loop_scope="session")


async def _override_db():
    async with db_session_module.async_session_maker() as session:
        yield session


async def _client() -> AsyncClient:
    app.dependency_overrides[get_db] = _override_db
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _auth(user_id):
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


@pytest.fixture(autouse=True)
def clear_dependency_overrides():
    yield
    app.dependency_overrides.clear()


async def test_api_enforces_ownership_roles_and_private_history(clean_db):
    organizer = await register_user(
        UserRegister(email="api_org@example.com", password="Password123!", role="ORGANIZER")
    )
    other_organizer = await register_user(
        UserRegister(email="api_other_org@example.com", password="Password123!", role="ORGANIZER")
    )
    user_a = await register_user(
        UserRegister(email="api_user_a@example.com", password="Password123!")
    )
    user_b = await register_user(
        UserRegister(email="api_user_b@example.com", password="Password123!")
    )

    async with await _client() as client:
        # Public signup cannot grant privileged roles; authentication response omits hashes.
        registered = await client.post(
            "/api/auth/register",
            json={"email": "api_escalate@example.com", "password": "Password123!", "role": "ORGANIZER"},
        )
        assert registered.status_code == 201
        assert registered.json()["role"] == "USER"
        assert "password_hash" not in registered.json()

        forbidden_create = await client.post(
            "/api/events",
            json={"title": "No role", "capacity": 2},
            headers=_auth(user_a.id),
        )
        assert forbidden_create.status_code == 403

        event_response = await client.post(
            "/api/events",
            json={"title": "Private history event", "capacity": 4},
            headers=_auth(organizer.id),
        )
        assert event_response.status_code == 201
        event_id = event_response.json()["id"]

        denied_patch = await client.patch(
            f"/api/events/{event_id}",
            json={"capacity": 5},
            headers=_auth(other_organizer.id),
        )
        assert denied_patch.status_code == 403

        hold_response = await client.post(
            f"/api/events/{event_id}/holds",
            json={"quantity": 2},
            headers=_auth(user_a.id),
        )
        assert hold_response.status_code == 201
        hold_id = hold_response.json()["id"]

        assert (await client.get(f"/api/holds/{hold_id}", headers=_auth(user_a.id))).status_code == 200
        assert (await client.get(f"/api/holds/{hold_id}", headers=_auth(user_b.id))).status_code == 404

        denied_hold_cancel = await client.delete(
            f"/api/holds/{hold_id}", headers=_auth(user_b.id)
        )
        denied_confirm = await client.post(
            f"/api/holds/{hold_id}/confirm",
            headers={**_auth(user_b.id), "Idempotency-Key": "foreign-hold"},
        )
        assert denied_hold_cancel.status_code == 404
        assert denied_confirm.status_code == 404
        async with db_session_module.async_session_maker() as db:
            hold_status = await db.scalar(
                text("SELECT status FROM holds WHERE id = :id"), {"id": hold_id}
            )
        assert hold_status == "ACTIVE"

        # The history endpoints only reveal the authenticated user's resources.
        private_holds = await client.get("/api/me/holds", headers=_auth(user_b.id))
        private_bookings = await client.get("/api/me/bookings", headers=_auth(user_b.id))
        assert private_holds.json() == []
        assert private_bookings.json() == []

        confirmation = await client.post(
            f"/api/holds/{hold_id}/confirm",
            headers={**_auth(user_a.id), "Idempotency-Key": "owner-confirm"},
        )
        assert confirmation.status_code == 200
        booking_id = confirmation.json()["id"]

        assert (await client.get(f"/api/bookings/{booking_id}", headers=_auth(user_a.id))).status_code == 200
        assert (await client.get(f"/api/bookings/{booking_id}", headers=_auth(user_b.id))).status_code == 404

        denied_booking_cancel = await client.delete(
            f"/api/bookings/{booking_id}", headers=_auth(user_b.id)
        )
        assert denied_booking_cancel.status_code == 404
        async with db_session_module.async_session_maker() as db:
            booking_status = await db.scalar(
                text("SELECT status FROM bookings WHERE id = :id"), {"id": booking_id}
            )
        assert booking_status == "CONFIRMED"
        owner_booking_cancel = await client.delete(
            f"/api/bookings/{booking_id}", headers=_auth(user_a.id)
        )
        assert owner_booking_cancel.status_code == 200

        me = await client.get("/api/auth/me", headers=_auth(user_a.id))
        assert me.status_code == 200
        assert me.json()["id"] == str(user_a.id)
        assert "password_hash" not in me.json()

        unsafe_delete = await client.delete(
            f"/api/events/{event_id}", headers=_auth(organizer.id)
        )
        assert unsafe_delete.status_code == 409

        empty_event = await client.post(
            "/api/events",
            json={"title": "Empty event", "capacity": 1},
            headers=_auth(organizer.id),
        )
        empty_id = empty_event.json()["id"]
        denied_delete = await client.delete(
            f"/api/events/{empty_id}", headers=_auth(other_organizer.id)
        )
        assert denied_delete.status_code == 403
        owner_delete = await client.delete(
            f"/api/events/{empty_id}", headers=_auth(organizer.id)
        )
        assert owner_delete.status_code == 204

        invalid_token = await client.get(
            "/api/me/holds", headers={"Authorization": "Bearer invalid"}
        )
        assert invalid_token.status_code == 401
    app.dependency_overrides.clear()
