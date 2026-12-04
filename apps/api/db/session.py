"""Database engine and session factory for SQLite (dev) and PostgreSQL (prod)."""

from __future__ import annotations

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from apps.api.db.models import Base


def create_db_engine(database_url: str) -> Engine:
    """Create SQLAlchemy Engine configured appropriately for SQLite or PostgreSQL."""
    connect_args: dict[str, object] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(database_url, connect_args=connect_args, future=True)


def init_db(database_url: str) -> tuple[Engine, sessionmaker[Session]]:
    """Create tables if needed and return (engine, SessionLocal factory)."""
    engine = create_db_engine(database_url)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return engine, factory
