from datetime import date

from sqlalchemy import JSON, Boolean, Date, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models._common import TimestampMixin


class Partner(Base):
    __tablename__ = "partners"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(16))  # bank|microfinance|insurer|payment


class Advance(TimestampMixin, Base):
    """Simulated: granted by a microfinance partner, never by Raskl."""

    __tablename__ = "advances"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"))
    forecast_millimes: Mapped[int] = mapped_column(Integer)
    amount_millimes: Mapped[int] = mapped_column(Integer)
    fee_millimes: Mapped[int] = mapped_column(Integer, default=0)
    retain_pct: Mapped[int] = mapped_column(Integer, default=20)
    remaining_millimes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="offered")  # offered|active|repaid|late


class InsuranceContrib(TimestampMixin, Base):
    __tablename__ = "insurance_contribs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("sales.id"))
    millimes: Mapped[int] = mapped_column(Integer)


class ScoreSnapshot(TimestampMixin, Base):
    __tablename__ = "score_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    total: Mapped[int] = mapped_column(Integer)
    confidence: Mapped[float] = mapped_column(Float)
    breakdown: Mapped[list] = mapped_column(JSON, default=list)
    reason: Mapped[str | None] = mapped_column(String(80))  # the event that moved the score


class VoiceLog(TimestampMixin, Base):
    __tablename__ = "voice_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    transcript: Mapped[str] = mapped_column(Text)
    lang_detected: Mapped[str | None] = mapped_column(String(8))
    intent: Mapped[str | None] = mapped_column(String(20))
    entities: Mapped[dict | None] = mapped_column(JSON)
    confidence: Mapped[float | None] = mapped_column(Float)
    ok: Mapped[bool] = mapped_column(Boolean, default=False)


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    sponsor_name: Mapped[str] = mapped_column(String(120))
    governorate: Mapped[str | None] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(160))
    bonus_points: Mapped[int] = mapped_column(Integer)
    start: Mapped[date] = mapped_column(Date)
    end: Mapped[date] = mapped_column(Date)


class AssistantMessage(TimestampMixin, Base):
    """Conversation memory of the assistant (text turns only, per user)."""

    __tablename__ = "assistant_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(10))  # user|assistant
    text: Mapped[str] = mapped_column(Text)
    meta: Mapped[dict | None] = mapped_column(JSON)  # actions / links shown with an assistant turn


class AssistantAction(TimestampMixin, Base):
    """A money action prepared by the assistant: runs only after the user re-enters the PIN."""

    __tablename__ = "assistant_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # bill|topup|withdraw|transfer|save_goal|insurance|advance
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    summary: Mapped[str] = mapped_column(String(240))
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending|done|cancelled|failed
    result: Mapped[str | None] = mapped_column(String(240))
