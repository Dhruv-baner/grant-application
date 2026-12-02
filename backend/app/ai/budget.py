"""A daily cap on AI calls, kept in the database. If a public link is shared widely, this is what stops it spending the key."""
from datetime import date, datetime, timezone
from threading import Lock

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..storage.models import AiUsage
from .client import LLM
from .errors import AIError

RESEARCH_UNITS = 3          # one research run is up to 5 searches, which costs about as much as three ordinary calls


class AIBudgetExceeded(AIError):
    code = "ai_limit"


def today() -> date:
    return datetime.now(timezone.utc).date()


def used(session: Session) -> int:
    row = session.get(AiUsage, today())
    return row.calls if row else 0


def limit() -> int:
    return get_settings().ai_daily_call_limit


def check(session: Session, needed: int) -> None:
    """Refuses before any call is made if the day's allowance would be passed. A limit of 0 means no limit."""
    cap = limit()
    if cap and used(session) + needed > cap:
        raise AIBudgetExceeded(f"The daily AI limit of {cap} calls has been reached. It resets at midnight UTC. "
                               f"Everything except the AI actions still works.")


def record(session: Session, calls: int) -> None:
    if calls <= 0:
        return
    for _ in range(2):
        row = session.get(AiUsage, today())
        try:
            if row:
                row.calls += calls
            else:
                session.add(AiUsage(day=today(), calls=calls))
            session.commit()
            return
        except IntegrityError:                          # two requests created today's row at once: add to it instead
            session.rollback()


class CountingLLM:
    """Wraps the real client and counts every call, including retries, from any thread."""

    def __init__(self, inner: LLM):
        self._inner, self.calls, self._lock = inner, 0, Lock()

    def generate(self, **kwargs) -> str:
        with self._lock:
            self.calls += 1
        return self._inner.generate(**kwargs)
