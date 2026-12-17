"""SQLAlchemy database engine and session lifecycle (SQLite & Supabase/PostgreSQL ready)."""

from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Base declarative class for all E.V.A SQL models."""


def normalize_db_url(raw_url: str) -> str:
    url = (raw_url or "").strip()
    if not url:
        return "sqlite:///./eva_vvce.db"
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    if "supabase." in url and "sslmode=" not in url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}sslmode=require"
    return url


def _build_engine(url: str):
    is_sqlite = url.startswith("sqlite")
    connect_args = {"check_same_thread": False} if is_sqlite else {"connect_timeout": 6}
    eng = create_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
    )
    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return eng


settings = get_settings()
db_url = normalize_db_url(settings.database_url)
engine = _build_engine(db_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def reconfigure_database(new_raw_url: str):
    """Hot-swap SQLAlchemy engine & SessionLocal to a newly configured database URL (e.g., Supabase)."""
    global engine, db_url
    new_url = normalize_db_url(new_raw_url)
    new_engine = _build_engine(new_url)
    old_engine = engine
    engine = new_engine
    db_url = new_url
    SessionLocal.configure(bind=new_engine)
    old_engine.dispose()
    get_settings.cache_clear()
    return new_engine


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Context manager for scripts/services outside FastAPI requests."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db(target_engine=None) -> None:
    """Create all SQL tables if they do not exist yet."""
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=target_engine or engine)
