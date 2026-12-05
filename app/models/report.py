from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models._common import TimestampMixin


class Report(TimestampMixin, Base):
    """Signalement: collector <-> point, with evidence. Only 'founded' reports affect score and points."""

    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    sale_id: Mapped[int | None] = mapped_column(ForeignKey("sales.id"))
    reason: Mapped[str] = mapped_column(String(24))  # not_paid|wrong_weight|fake_photo|no_material|other
    message: Mapped[str | None] = mapped_column(String(400))
    status: Mapped[str] = mapped_column(String(10), default="open")  # open|founded|unfounded
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    points_cut: Mapped[int] = mapped_column(Integer, default=0)
