from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._common import TimestampMixin


class Sale(TimestampMixin, Base):
    __tablename__ = "sales"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_uuid: Mapped[str] = mapped_column(String(36), unique=True)  # idempotency
    point_id: Mapped[int] = mapped_column(ForeignKey("collection_points.id"), index=True)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    channel: Mapped[str] = mapped_column(String(10), default="point")  # point|phone|offline|paper
    status: Mapped[str] = mapped_column(String(24), default="draft")
    # draft|pending_confirmation|confirmed|flagged|rejected (admin, fraud)|cancelled (no penalty)|declared|refused
    total_millimes: Mapped[int] = mapped_column(Integer, default=0)
    payment_method: Mapped[str | None] = mapped_column(String(8))  # cash|wallet
    paid: Mapped[bool] = mapped_column(Boolean, default=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)  # when the collector really got the money
    risk_score: Mapped[float | None] = mapped_column(Float)
    risk_level: Mapped[str | None] = mapped_column(String(8))  # low|medium|high
    risk_reasons: Mapped[list | None] = mapped_column(JSON)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)
    # sale declared by the collector from his phone (channel=phone, status=declared)
    note: Mapped[str | None] = mapped_column(String(300))  # collector's message
    point_note: Mapped[str | None] = mapped_column(String(300))  # refusal reason / agent remark
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    # the point's wallet could not pay everything: what the collector chose (partial|wait|cash|elsewhere),
    # how much is already paid, the deadline, and the waiting bonus the point paid on top
    fallback: Mapped[str | None] = mapped_column(String(10))
    paid_millimes: Mapped[int] = mapped_column(Integer, default=0)
    due_at: Mapped[datetime | None] = mapped_column(DateTime)
    wait_fee_millimes: Mapped[int] = mapped_column(Integer, default=0)
    overdue_noted: Mapped[bool] = mapped_column(Boolean, default=False)

    items: Mapped[list["SaleItem"]] = relationship(cascade="all, delete-orphan")
    participants: Mapped[list["SaleParticipant"]] = relationship(cascade="all, delete-orphan")


class SaleItem(Base):
    __tablename__ = "sale_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("sales.id"), index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"))
    weight_g: Mapped[int] = mapped_column(Integer)
    price_per_kg_millimes: Mapped[int] = mapped_column(Integer)
    amount_millimes: Mapped[int] = mapped_column(Integer)
    photo_path: Mapped[str | None] = mapped_column(String(200))
    photo_hash: Mapped[str | None] = mapped_column(String(32), index=True)  # perceptual hash (reuse detection)
    ai_material: Mapped[str | None] = mapped_column(String(12))  # what the AI sees in the photo
    ai_conf: Mapped[float | None] = mapped_column(Float)
    declared_weight_g: Mapped[int | None] = mapped_column(Integer)  # what the collector declared


class SaleParticipant(Base):
    __tablename__ = "sale_participants"

    id: Mapped[int] = mapped_column(primary_key=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("sales.id"), index=True)
    collector_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    share_pct: Mapped[int] = mapped_column(Integer, default=100)  # duo = 50/50
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)
    confirm_method: Mapped[str | None] = mapped_column(String(8))  # pin|phone
