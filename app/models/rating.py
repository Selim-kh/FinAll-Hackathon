from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models._common import TimestampMixin


class Rating(TimestampMixin, Base):
    """After a confirmed sale, each side may rate the other once (1-5 stars). stars=0 = skipped ("ba3d").
    Shown to the other users; never an input of the financial score (subjective, easy to game)."""

    __tablename__ = "ratings"
    __table_args__ = (UniqueConstraint("sale_id", "rater_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("sales.id"), index=True)
    rater_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    stars: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str | None] = mapped_column(String(200))
