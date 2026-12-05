from sqlalchemy import Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models._common import TimestampMixin


class PointsLedger(TimestampMixin, Base):
    """Never used in the financial score."""

    __tablename__ = "points_ledger"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(16))  # sale|referral|duo|group|point_onboard|campaign
    status: Mapped[str] = mapped_column(String(10), default="granted")  # pending|granted|cancelled
    ref_id: Mapped[int | None] = mapped_column(Integer)


class EcoLedger(TimestampMixin, Base):
    __tablename__ = "eco_ledger"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    governorate: Mapped[str] = mapped_column(String(40), index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"))
    kg: Mapped[float] = mapped_column(Float)
    eco_points: Mapped[int] = mapped_column(Integer)
    month: Mapped[str] = mapped_column(String(7), index=True)  # 2026-12
    sale_id: Mapped[int | None] = mapped_column(ForeignKey("sales.id"))
