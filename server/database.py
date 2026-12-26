"""Database settings shared by FastAPI and Alembic."""

import os
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    url = os.getenv("OBSERVER_DATABASE_URL") or dotenv_values(ENV_FILE).get("OBSERVER_DATABASE_URL")
    if not url or not url.startswith("postgresql+psycopg://"):
        raise ValueError("Set OBSERVER_DATABASE_URL in .env (see .env.example)")
    return create_engine(
        url, pool_size=3, max_overflow=0, pool_timeout=3,
        pool_pre_ping=True, connect_args={"connect_timeout": 3},
    )


def database_ready() -> bool:
    try:
        with get_engine().connect() as connection:
            # Check access to all five tables without reading any user records.
            connection.execute(text(
                "SELECT 1 FROM users, projects, sources, observations, sessions LIMIT 0"
            ))
        return True
    except (SQLAlchemyError, ValueError, OSError):
        return False
