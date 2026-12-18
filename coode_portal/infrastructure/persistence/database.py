import os
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import DateTime, create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.types import TypeDecorator

ROOT = Path(__file__).resolve().parents[3]
DATABASE_URL = os.environ.get("COODE_DATABASE_URL") or URL.create(
    "sqlite", database=str(ROOT / ".portal-fastapi.sqlite3"),
)


class Base(DeclarativeBase):
    pass


class UtcDateTime(TypeDecorator):
    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(UTC).replace(tzinfo=None) if value is not None else None

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None else None


def utc_now():
    return datetime.now(UTC)


def portal_engine(url):
    engine = create_engine(url)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def enforce_constraints(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
    return engine


engine = portal_engine(DATABASE_URL)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def session():
    with SessionLocal() as connection:
        yield connection
