"""Create a disposable organizer account for the browser integration run."""

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.auth import UserRegister
from app.services.auth import register_user
import app.models.booking  # noqa: F401
import app.models.event  # noqa: F401
import app.models.hold  # noqa: F401
import app.models.idempotency  # noqa: F401
import app.models.rate_limit  # noqa: F401


async def main() -> None:
    email = os.environ["SEATFLOW_E2E_ORGANIZER_EMAIL"]
    password = os.environ["SEATFLOW_E2E_ORGANIZER_PASSWORD"]
    if not 8 <= len(password) <= 128:
        raise SystemExit("E2E organizer password must contain 8 to 128 characters")
    await register_user(UserRegister(
        full_name="SeatFlow E2E Organizer",
        email=email,
        password=password,
        role="ORGANIZER",
    ))


if __name__ == "__main__":
    asyncio.run(main())
