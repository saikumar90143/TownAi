from datetime import datetime
from typing import Any
from uuid import UUID

from geoalchemy2 import Geography
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.shared.models import UUIDTimestampMixin


class Town(UUIDTimestampMixin, Base):
    __tablename__ = "towns"

    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_te: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state_code: Mapped[str] = mapped_column(String(16), nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, default="IN")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    default_locale: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    center_point: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326), nullable=False
    )
    boundary: Mapped[Any | None] = mapped_column(
        Geography(geometry_type="MULTIPOLYGON", srid=4326), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    areas: Mapped[list["Area"]] = relationship(back_populates="town")


class Area(UUIDTimestampMixin, Base):
    __tablename__ = "areas"
    __table_args__ = (
        UniqueConstraint("town_id", "slug", name="uq_areas_town_slug"),
        Index("ix_areas_town_active", "town_id", "is_active"),
    )

    town_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("towns.id", ondelete="RESTRICT"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_te: Mapped[str | None] = mapped_column(String(120), nullable=True)
    pincode: Mapped[str | None] = mapped_column(String(12), nullable=True, index=True)
    center_point: Mapped[Any | None] = mapped_column(
        Geography(geometry_type="POINT", srid=4326), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    town: Mapped[Town] = relationship(back_populates="areas")
