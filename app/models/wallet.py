from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._common import TimestampMixin


class Wallet(Base):
    __tablename__ = "wallets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    balance_millimes: Mapped[int] = mapped_column(Integer, default=0)  # cache of the ledger
    savings_millimes: Mapped[int] = mapped_column(Integer, default=0)

    user: Mapped["User"] = relationship(back_populates="wallet")  # noqa: F821


class WalletTransaction(TimestampMixin, Base):
    """Append-only ledger."""

    __tablename__ = "wallet_transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    wallet_id: Mapped[int] = mapped_column(ForeignKey("wallets.id"), index=True)
    type: Mapped[str] = mapped_column(String(16))
    # sale_credit|withdraw|transfer_in|transfer_out|bill|topup|savings_in|savings_out|
    # insurance|advance_in|advance_repay
    amount_millimes: Mapped[int] = mapped_column(Integer)  # signed
    ref_type: Mapped[str | None] = mapped_column(String(16))
    ref_id: Mapped[int | None] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(160))


class Bill(Base):
    """Simulated."""

    __tablename__ = "bills"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(12))  # STEG|SONEDE|Ooredoo|TT|Orange
    ref: Mapped[str] = mapped_column(String(40))
    amount_millimes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(8), default="due")  # due|paid
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)


class SavingsGoal(TimestampMixin, Base):
    __tablename__ = "savings_goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    target_millimes: Mapped[int] = mapped_column(Integer)
    saved_millimes: Mapped[int] = mapped_column(Integer, default=0)
    monthly_plan_millimes: Mapped[int | None] = mapped_column(Integer)
    deadline: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default="active")  # active|done|opened (cha9a9a broken at the goal)
    kind: Mapped[str] = mapped_column(String(16), default="other")  # moto|cart|phone|family|house|health|other

    @property
    def pct(self) -> int:
        return min(100, round(100 * self.saved_millimes / self.target_millimes)) if self.target_millimes else 0
