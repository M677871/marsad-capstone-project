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

from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.features.admin.dto.account_dto import (
    AccountResponse,
    AccountUpdateRequest,
    PartnerCreateRequest,
    PasswordChangeRequest,
)
from app.features.admin.enums.admin_enums import PlatformAccountKind
from app.features.admin.models.platform_admin import PlatformAdmin
from app.features.admin.repositories import platform_admin_repository
from app.features.admin.validators.account_validators import (
    require_a_change,
    require_current_password,
    require_email_not_taken,
    require_not_university_email,
    require_password_attempt_admitted,
)
from app.features.auth import hash_password, verify_password
from app.shared.rate_limit import FailureRateLimiter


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
        adder = await platform_admin_repository.get(session, viewer.added_by_id)
        if adder is not None:
            names[adder.id] = _label(adder)
    return describe(viewer, viewer=viewer, names=names)


async def _require_free_email(session: AsyncSession, email: str) -> None:
    require_email_not_taken(await platform_admin_repository.by_email(session, email) is not None)
    require_not_university_email(
        await platform_admin_repository.email_belongs_to_university_user(session, email)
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
    platform_admin_repository.add(session, partner)
    await session.commit()
    await platform_admin_repository.refresh(session, partner)
    return describe(partner, viewer=creator, names={creator.id: _label(creator)})


async def _check_current_password(
    account: PlatformAdmin, password: SecretStr | None, limiter: FailureRateLimiter
) -> None:
    key = f"account|{account.id}"
    require_password_attempt_admitted(limiter.admit(key))
    require_current_password(
        password is not None
        and await run_in_threadpool(
            verify_password, password.get_secret_value(), account.password_hash
        )
    )
    limiter.reset(key)


async def update_my_account(
    session: AsyncSession,
    account: PlatformAdmin,
    body: AccountUpdateRequest,
    limiter: FailureRateLimiter,
) -> AccountResponse:
    new_email = body.email if body.email is not None and body.email != account.email else None
    require_a_change("display_name" in body.model_fields_set, new_email)
    if new_email is not None:
        await _check_current_password(account, body.current_password, limiter)
        await _require_free_email(session, new_email)
        account.email = new_email
    if "display_name" in body.model_fields_set:
        account.display_name = body.display_name
    await session.commit()
    await platform_admin_repository.refresh(session, account)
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
