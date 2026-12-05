from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models._common import TimestampMixin


class CollectionPoint(TimestampMixin, Base):
    __tablename__ = "collection_points"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    governorate: Mapped[str] = mapped_column(String(40))
    address: Mapped[str | None] = mapped_column(String(200))
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_by_admin_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    documents_ok: Mapped[bool] = mapped_column(Boolean, default=False)


class Material(Base):
    __tablename__ = "materials"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)  # plastic|metal|cardboard|glass
    name_darija: Mapped[str] = mapped_column(String(40))
    name_fr: Mapped[str] = mapped_column(String(40))
    eco_points_per_kg: Mapped[int] = mapped_column(Integer)  # 10 / 8 / 5 / 4


class PointPrice(Base):
    __tablename__ = "point_prices"

    id: Mapped[int] = mapped_column(primary_key=True)
    point_id: Mapped[int] = mapped_column(ForeignKey("collection_points.id"), index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"))
    price_millimes_per_kg: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
