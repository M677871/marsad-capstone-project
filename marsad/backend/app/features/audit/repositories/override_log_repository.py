from sqlalchemy.ext.asyncio import AsyncSession

from app.features.audit.models.manual_override_log import ManualOverrideLog


def add(session: AsyncSession, entry: ManualOverrideLog) -> None:
    """Stage one audit entry in the caller's transaction; the caller's commit writes it."""
    session.add(entry)
