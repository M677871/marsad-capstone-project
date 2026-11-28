"""Platform Admin accounts: list them, add a partner, and change your own account.

Every account has the same access. The rules that matter:
- any account may add a partner;
- an account may change only itself; there is no route that changes, or removes, another one;
- changing your email or password needs your current password, checked through a failure
  limiter that counts on arrival (D-SEC-1), with bcrypt off the event loop (D-SEC-2);
- changing your password ends every session issued before it (the guard compares the token's
  issue time with password_changed_at), and the caller gets a fresh token.
"""

from datetime import datetime

from fastapi.concurrency import run_in_threadpool
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import FailureRateLimiter, hash_password, verify_password
from app.core.enums import PlatformAccountKind
from app.core.errors import APIError
from app.core.identity.models.platform_admin import PlatformAdmin
from app.features.admin.dto.account_dto import (
    AccountResponse,
    AccountUpdateRequest,
    PartnerCreateRequest,
    PasswordChangeRequest,
)
from app.features.admin.repositories import platform_admin_repository


def describe(
    account: PlatformAdmin, *, viewer: PlatformAdmin, names: dict[object, str]
) -> AccountResponse:
    response = AccountResponse.model_validate(account)
    response.added_by = names.get(account.added_by_id) if account.added_by_id else None
    response.is_you = account.id == viewer.id
    return response


def _label(account: PlatformAdmin) -> str:
    return account.display_name or account.email


async def list_accounts(session: AsyncSession, viewer: PlatformAdmin) -> list[AccountResponse]:
    accounts = await platform_admin_repository.all_in_creation_order(session)
    names: dict[object, str] = {account.id: _label(account) for account in accounts}
    return [describe(account, viewer=viewer, names=names) for account in accounts]


async def my_account(session: AsyncSession, viewer: PlatformAdmin) -> AccountResponse:
    names: dict[object, str] = {}
    if viewer.added_by_id is not None:
        adder = await session.get(PlatformAdmin, viewer.added_by_id)
        if adder is not None:
            names[adder.id] = _label(adder)
    return describe(viewer, viewer=viewer, names=names)


async def _require_free_email(session: AsyncSession, email: str) -> None:
    if await platform_admin_repository.by_email(session, email) is not None:
        raise APIError(409, "email_taken", "Another account already signs in with this email")
    if await platform_admin_repository.email_belongs_to_university_user(session, email):
        raise APIError(
            409,
            "email_of_university_user",
            "A university user signs in with this email. A platform account with the same "
            "email would stop them signing in, so choose another one.",
        )


async def add_partner(
    session: AsyncSession, creator: PlatformAdmin, body: PartnerCreateRequest, *, bcrypt_rounds: int
) -> AccountResponse:
    await _require_free_email(session, body.email)
    password_hash = await run_in_threadpool(
        hash_password, body.password.get_secret_value(), bcrypt_rounds
    )
    partner = PlatformAdmin(
        email=body.email,
        display_name=body.display_name,
        password_hash=password_hash,
        kind=PlatformAccountKind.PARTNER,
        added_by_id=creator.id,
    )
    session.add(partner)
    await session.commit()
    await session.refresh(partner)
    return describe(partner, viewer=creator, names={creator.id: _label(creator)})


async def _check_current_password(
    account: PlatformAdmin, password: SecretStr | None, limiter: FailureRateLimiter
) -> None:
    key = f"account|{account.id}"
    if not limiter.admit(key):
        raise APIError(429, "too_many_attempts", "Too many wrong passwords. Try again later.")
    if password is None or not await run_in_threadpool(
        verify_password, password.get_secret_value(), account.password_hash
    ):
        raise APIError(403, "wrong_password", "Your current password is not correct")
    limiter.reset(key)


async def update_my_account(
    session: AsyncSession,
    account: PlatformAdmin,
    body: AccountUpdateRequest,
    limiter: FailureRateLimiter,
) -> AccountResponse:
    new_email = body.email if body.email is not None and body.email != account.email else None
    if "display_name" not in body.model_fields_set and new_email is None:
        raise APIError(422, "nothing_to_change", "Provide a new name or a new email")
    if new_email is not None:
        await _check_current_password(account, body.current_password, limiter)
        await _require_free_email(session, new_email)
        account.email = new_email
    if "display_name" in body.model_fields_set:
        account.display_name = body.display_name
    await session.commit()
    await session.refresh(account)
    return await my_account(session, account)


async def change_my_password(
    session: AsyncSession,
    account: PlatformAdmin,
    body: PasswordChangeRequest,
    limiter: FailureRateLimiter,
    *,
    bcrypt_rounds: int,
    now: datetime,
) -> None:
    await _check_current_password(account, body.current_password, limiter)
    account.password_hash = await run_in_threadpool(
        hash_password, body.new_password.get_secret_value(), bcrypt_rounds
    )
    # Whole seconds, like a token's issue time: a token issued from now on is never older.
    account.password_changed_at = now.replace(microsecond=0)
    await session.commit()
