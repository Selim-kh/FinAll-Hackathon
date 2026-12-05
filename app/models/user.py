from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._common import TimestampMixin


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(String(16), index=True)  # collector|point|partner|admin
    full_name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(20), unique=True)
    email: Mapped[str | None] = mapped_column(String(120), unique=True)
    pin_hash: Mapped[str | None] = mapped_column(String(100))
    password_hash: Mapped[str | None] = mapped_column(String(100))
    birth_date: Mapped[date | None] = mapped_column(Date)
    id_doc_number: Mapped[str | None] = mapped_column(String(40))
    id_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    governorate: Mapped[str | None] = mapped_column(String(40))
    photo_path: Mapped[str | None] = mapped_column(String(200))
    lang: Mapped[str] = mapped_column(String(8), default="darija")
    referral_code: Mapped[str | None] = mapped_column(String(16), unique=True)
    referred_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    level: Mapped[str] = mapped_column(String(8), default="green")  # green|silver|gold
    status: Mapped[str] = mapped_column(String(10), default="active")  # active|blocked
    heard_from: Mapped[str | None] = mapped_column(String(20))  # how they discovered Raskl
    collector_profile: Mapped[str | None] = mapped_column(String(16))  # main|extra|occasional
    main_goal: Mapped[str | None] = mapped_column(String(16))  # family|equipment|health|debts|project|house
    insurance_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    failed_pin: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime)

    cards: Mapped[list["Card"]] = relationship(back_populates="user", foreign_keys="Card.user_id")  # noqa: F821
    wallet: Mapped["Wallet"] = relationship(back_populates="user", uselist=False)  # noqa: F821

    @property
    def first_name(self) -> str:
        return self.full_name.split()[0] if self.full_name else ""

    @property
    def active_card(self):
        return next((c for c in self.cards if c.active), None)
