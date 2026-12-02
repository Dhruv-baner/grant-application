"""Database access. SQLAlchemy keeps SQLite on a laptop and Postgres when hosted a change of address, not of code."""
import time
from functools import lru_cache
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import DeclarativeBase, Session
from sqlalchemy.pool import NullPool

from .config import get_settings


class Base(DeclarativeBase):
    pass


def normalize_url(url: str) -> str:
    """Hosts hand out postgres:// or postgresql:// addresses. This app uses the psycopg 3 driver."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def build_engine(url: str) -> Engine:
    url = normalize_url(url)
    if url.startswith("sqlite"):
        if url.startswith("sqlite:///./"):
            try:
                Path(url.removeprefix("sqlite:///./")).parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass       # a read-only disk: the connection will fail later, and /health reports it
        return create_engine(url, future=True, connect_args={"check_same_thread": False})
    # Serverless: every request may be a new process, so keep no pool of our own (the host's pooler does that), and
    # never use server-side prepared statements, which a transaction pooler (PgBouncer) cannot handle.
    return create_engine(url, future=True, poolclass=NullPool, connect_args={"prepare_threshold": None})


@lru_cache(maxsize=4)
def _engine_for(url: str) -> Engine:
    return build_engine(url)


def get_engine() -> Engine:
    return _engine_for(get_settings().database_url)


_ready: set[str] = set()


def ensure_tables() -> None:
    """Creates any missing tables, once per process. Safe to call on every request, and safe if two processes start at once."""
    url = get_settings().database_url
    if url in _ready:
        return
    from . import storage  # noqa: F401  (registers the tables)

    last: Exception | None = None
    for attempt in range(4):
        try:
            Base.metadata.create_all(get_engine())
            _ready.add(url)
            return
        except DBAPIError as err:                      # for example two cold starts creating the same table
            last = err
            time.sleep(0.3 * (attempt + 1))
    raise last  # type: ignore[misc]


def init_db() -> None:
    ensure_tables()


def get_session() -> Iterator[Session]:
    ensure_tables()
    with Session(get_engine()) as session:
        yield session


def database_ok() -> bool:
    """True if we can open the database and run a trivial query."""
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
