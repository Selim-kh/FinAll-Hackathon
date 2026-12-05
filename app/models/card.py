from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._common import TimestampMixin


class Card(TimestampMixin, Base):
    """History follows the user, not the card."""

    __tablename__ = "cards"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)  # B-10452
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    issued_by_point_id: Mapped[int | None] = mapped_column(ForeignKey("collection_points.id"))
    replaced_by_card_id: Mapped[int | None] = mapped_column(ForeignKey("cards.id"))

    user: Mapped["User"] = relationship(back_populates="cards", foreign_keys=[user_id])  # noqa: F821
