from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import Boolean, Enum, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.shared.models import UUIDTimestampMixin


class AttributeValueType(StrEnum):
    TEXT = "text"
    NUMBER = "number"
    BOOLEAN = "boolean"
    SELECT = "select"


class TagStatus(StrEnum):
    APPROVED = "approved"
    PENDING = "pending"
    REJECTED = "rejected"
    INACTIVE = "inactive"


class Category(UUIDTimestampMixin, Base):
    __tablename__ = "categories"
    __table_args__ = (Index("ix_categories_parent_sort", "parent_id", "sort_order"),)

    parent_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_te: Mapped[str | None] = mapped_column(String(120), nullable=True)
    icon_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    attributes: Mapped[list["CategoryAttribute"]] = relationship(
        back_populates="category", cascade="all, delete-orphan"
    )


class CategoryAttribute(UUIDTimestampMixin, Base):
    __tablename__ = "category_attributes"
    __table_args__ = (
        UniqueConstraint("category_id", "key", name="uq_category_attributes_category_key"),
    )

    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("categories.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    label_en: Mapped[str] = mapped_column(String(120), nullable=False)
    label_te: Mapped[str | None] = mapped_column(String(120), nullable=True)
    value_type: Mapped[AttributeValueType] = mapped_column(
        Enum(
            AttributeValueType,
            name="attribute_value_type",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
    )
    options: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    is_filterable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    validation_rules: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    category: Mapped[Category] = relationship(back_populates="attributes")


class Tag(UUIDTimestampMixin, Base):
    __tablename__ = "tags"
    __table_args__ = (
        Index("ix_tags_category_status_active", "category_id", "status", "is_active"),
    )

    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_te: Mapped[str | None] = mapped_column(String(120), nullable=True)
    transliterations: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    normalized_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    category_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[TagStatus] = mapped_column(
        Enum(TagStatus, name="tag_status", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=TagStatus.APPROVED,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
