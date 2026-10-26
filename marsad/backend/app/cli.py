"""Management commands.

    python -m app.cli create-platform-admin --email admin@example.org
        Prompts for the password (hidden). Use --password-stdin for non-interactive setup.

There are no default credentials anywhere: the first Platform Admin is created with this command.
"""

import argparse
import asyncio
import getpass
import re
import sys

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.database import Database
from app.core.passwords import MAX_PASSWORD_BYTES, hash_password, password_too_long
from app.models import PlatformAdmin

MIN_ADMIN_PASSWORD_LENGTH = 12
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class CommandError(Exception):
    pass


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    first = getpass.getpass("Password: ")
    if first != getpass.getpass("Repeat password: "):
        raise CommandError("Passwords do not match")
    return first


async def create_platform_admin(
    sessionmaker: async_sessionmaker[AsyncSession], *, email: str, password: str, bcrypt_rounds: int
) -> PlatformAdmin:
    email = email.strip().lower()
    if not _EMAIL.match(email):
        raise CommandError("Invalid email address")
    if len(password) < MIN_ADMIN_PASSWORD_LENGTH:
        raise CommandError(f"Password must be at least {MIN_ADMIN_PASSWORD_LENGTH} characters")
    if password_too_long(password):
        raise CommandError(f"Password must be at most {MAX_PASSWORD_BYTES} bytes")

    async with sessionmaker() as session:
        exists = await session.scalar(select(PlatformAdmin).where(PlatformAdmin.email == email))
        if exists is not None:
            raise CommandError(f"A Platform Admin with email {email} already exists")
        admin = PlatformAdmin(email=email, password_hash=hash_password(password, bcrypt_rounds))
        session.add(admin)
        await session.commit()
        return admin


async def _create_platform_admin_command(email: str, password: str) -> PlatformAdmin:
    settings = get_settings()
    database = Database(settings.database_url)
    try:
        return await create_platform_admin(
            database.sessionmaker,
            email=email,
            password=password,
            bcrypt_rounds=settings.bcrypt_rounds,
        )
    finally:
        await database.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-platform-admin", help="Create a Platform Admin account")
    create.add_argument("--email", required=True)
    create.add_argument(
        "--password-stdin", action="store_true", help="Read the password from standard input"
    )
    args = parser.parse_args(argv)

    try:
        if args.command == "create-platform-admin":
            password = _read_password(args.password_stdin)
            admin = asyncio.run(_create_platform_admin_command(args.email, password))
            print(f"Created Platform Admin {admin.email} ({admin.id})")
    except CommandError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
