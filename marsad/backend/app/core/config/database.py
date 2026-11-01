"""Settings group: the database."""

from pydantic import field_validator
from pydantic_settings import BaseSettings


class DatabaseSettings(BaseSettings):
    """PostgreSQL + pgvector, async driver."""

    # Database (PostgreSQL + pgvector, async driver)
    database_url: str
    database_echo: bool = False

    @field_validator("database_url")
    @classmethod
    def _async_postgres_url(cls, value: str) -> str:
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must use the postgresql+asyncpg:// scheme")
        return value
