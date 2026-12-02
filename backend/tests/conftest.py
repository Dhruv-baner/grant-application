import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import storage  # noqa: F401  (registers the tables)
from app.api.calculate import get_current_year
from app.db import Base, get_session
from app.main import app


@pytest.fixture
def client():
    """A test client with its own empty in-memory database and the year fixed at 2026."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)

    def session_override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_current_year] = lambda: 2026
    yield TestClient(app)
    app.dependency_overrides.clear()
    engine.dispose()
