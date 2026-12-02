"""Database access. SQLAlchemy keeps SQLite today and Postgres later a config change."""
from functools import lru_cache
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session

from .config import get_settings


class Base(DeclarativeBase):
    pass


@lru_cache(maxsize=4)
def _engine_for(url: str) -> Engine:
    kwargs = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if url.startswith("sqlite:///./"):
            Path(url.removeprefix("sqlite:///./")).parent.mkdir(parents=True, exist_ok=True)
    return create_engine(url, future=True, **kwargs)


def get_engine() -> Engine:
    return _engine_for(get_settings().database_url)


def init_db() -> None:
    from . import storage  # noqa: F401  (registers the tables)
    Base.metadata.create_all(get_engine())


def get_session() -> Iterator[Session]:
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
