"""Provision an organizer without exposing role assignment through public signup."""

import asyncio
from getpass import getpass

from app.schemas.auth import UserRegister
from app.services.auth import register_user


async def main() -> None:
    email = input("Organizer email: ").strip()
    full_name = input("Organizer name: ").strip()
    password = getpass("Password (8-128 characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")
    if len(password) < 8 or len(password) > 128:
        raise SystemExit("Password must be between 8 and 128 characters.")

    user = await register_user(
        UserRegister(
            full_name=full_name,
            email=email,
            password=password,
            role="ORGANIZER",
        )
    )
    print(f"Organizer created: {user.email} ({user.id})")


if __name__ == "__main__":
    asyncio.run(main())
