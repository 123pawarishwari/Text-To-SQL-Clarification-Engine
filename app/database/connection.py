"""Engine for the READ-ONLY application user."""
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.config import get_settings


class DatabaseError(Exception):
    """Any database problem, with a message that is safe to show to users."""


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    url = settings.database_url.get_secret_value()
    if not url:
        raise DatabaseError("DATABASE_URL is not set. Copy .env.example to .env and edit it.")
    return create_engine(
        url,
        pool_pre_ping=True,
        connect_args={
            "connect_timeout": 5,
            # Applied by PostgreSQL itself to every session of this app.
            "options": (
                f"-c statement_timeout={int(settings.query_timeout_ms)} "
                "-c default_transaction_read_only=on"
            ),
        },
    )
