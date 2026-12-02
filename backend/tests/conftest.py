import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import storage  # noqa: F401  (registers the tables)
from app.api.calculate import get_current_year
from app.db import Base, get_session
from app.main import app


@pytest.fixture(autouse=True)
def never_call_the_real_api(monkeypatch):
    """Tests must never reach the real API, even if the developer's .env holds a live key."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    for name in ("AI_MODEL", "AI_MODEL_JUDGE", "AI_MODEL_CRITIC", "AI_MODEL_WRITER", "AI_MODEL_TRANSLATE", "AI_TIMEOUT_SECONDS"):
        monkeypatch.delenv(name, raising=False)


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
    from app.ai.client import get_llm
    app.dependency_overrides[get_llm] = lambda: None          # AI off unless a test installs a fake
    from app.research.agent import get_researcher
    app.dependency_overrides[get_researcher] = lambda: None
    yield TestClient(app)
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def ai(client):
    """Switches the AI on with a fake model. Usage: llm = ai(FakeLLM(judge=..., critic=...))."""
    from app.ai.client import get_llm

    def install(llm):
        app.dependency_overrides[get_llm] = lambda: llm
        return llm
    return install


@pytest.fixture
def research(client):
    """Switches the research agent on with a fake. Usage: fake = research(FakeResearcher(blocks))."""
    from app.research.agent import get_researcher

    def install(fake):
        app.dependency_overrides[get_researcher] = lambda: fake
        return fake
    return install
