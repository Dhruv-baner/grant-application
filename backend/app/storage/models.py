from datetime import datetime, timezone
from typing import Optional

from datetime import date

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Enquiry(Base):
    __tablename__ = "enquiries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_name: Mapped[str] = mapped_column(String(200), index=True)
    status: Mapped[str] = mapped_column(String(20), default="drafted")
    intake: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    versions: Mapped[list["DraftVersion"]] = relationship(back_populates="enquiry", order_by="DraftVersion.version")
    events: Mapped[list["AuditEvent"]] = relationship(back_populates="enquiry", order_by="AuditEvent.id")


class DraftVersion(Base):
    """Append-only: a new edit is a new row, and old rows are never changed."""
    __tablename__ = "draft_versions"
    __table_args__ = (UniqueConstraint("enquiry_id", "version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enquiry_id: Mapped[int] = mapped_column(ForeignKey("enquiries.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(20))            # template | ai | consultant
    draft: Mapped[dict] = mapped_column(JSON)
    intake: Mapped[dict] = mapped_column(JSON)                 # the intake this version was built from
    cost_result: Mapped[dict] = mapped_column(JSON)
    eligibility_result: Mapped[dict] = mapped_column(JSON)
    note: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    enquiry: Mapped[Enquiry] = relationship(back_populates="versions")


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enquiry_id: Mapped[int] = mapped_column(ForeignKey("enquiries.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    actor: Mapped[str] = mapped_column(String(100), default="local user (no login yet)")
    action: Mapped[str] = mapped_column(String(50))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)

    enquiry: Mapped[Enquiry] = relationship(back_populates="events")


class AiReview(Base):
    """One AI check of one draft version. Append-only: a new check is a new row, and the latest is shown."""
    __tablename__ = "ai_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enquiry_id: Mapped[int] = mapped_column(ForeignKey("enquiries.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    payload: Mapped[dict] = mapped_column(JSON)


class ResearchRun(Base):
    """One run of the research agent for one enquiry. Append-only. The consultant's choices are kept apart, in ResearchDecision."""
    __tablename__ = "research_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enquiry_id: Mapped[int] = mapped_column(ForeignKey("enquiries.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    payload: Mapped[dict] = mapped_column(JSON)


class ResearchDecision(Base):
    __tablename__ = "research_decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("research_runs.id"), index=True)
    finding_index: Mapped[int] = mapped_column(Integer)
    decision: Mapped[str] = mapped_column(String(12))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AiUsage(Base):
    """AI calls made per day (UTC), for the daily cap."""
    __tablename__ = "ai_usage"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    calls: Mapped[int] = mapped_column(Integer, default=0)


class ResearchExample(Base):
    """A saved real research run that can be replayed. In the database, so it survives on a host with no writable disk."""
    __tablename__ = "research_examples"

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON)
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AiFeedback(Base):
    """A consultant's mark on one AI suggestion. Append-only: the latest mark for a suggestion is the one that counts."""
    __tablename__ = "ai_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enquiry_id: Mapped[int] = mapped_column(ForeignKey("enquiries.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    target: Mapped[str] = mapped_column(String(30))
    ref: Mapped[str] = mapped_column(String(60))
    useful: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)      # None clears an earlier mark
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EvalRun(Base):
    """The last measurement of the AI on the labelled cases, kept in the database so it survives on a host with no writable disk."""
    __tablename__ = "eval_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scope: Mapped[str] = mapped_column(String(10))      # a short code ("frozen", "dev", "all"). Kept at 10 because deployed databases already have this width
    model: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    payload: Mapped[dict] = mapped_column(JSON)


class ScratchEnquiry(Base):
    """An enquiry made for a demo that has not been saved. It belongs to one browser and is removed after a few hours unless it is saved.
    A separate table, not a new column, because a deployed database is never altered: new tables are created, existing ones are left alone."""
    __tablename__ = "scratch_enquiries"

    enquiry_id: Mapped[int] = mapped_column(ForeignKey("enquiries.id"), primary_key=True)
    owner: Mapped[str] = mapped_column(String(40), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
