from datetime import datetime, time
from enum import StrEnum
from typing import Any
from uuid import UUID

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.shared.models import UUIDTimestampMixin


class BusinessStatus(StrEnum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    PUBLISHED = "published"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"


class MembershipRole(StrEnum):
    OWNER = "owner"
    MANAGER = "manager"
    STAFF = "staff"


class MediaType(StrEnum):
    PHOTO = "photo"
    LOGO = "logo"
    COVER = "cover"
    DOCUMENT = "document"


class MediaStatus(StrEnum):
    PROCESSING = "processing"
    READY = "ready"
    REJECTED = "rejected"


class CatalogItemType(StrEnum):
    SERVICE = "service"
    PRODUCT = "product"
    SPECIALTY = "specialty"


class PriceRange(StrEnum):
    BUDGET = "budget"
    MODERATE = "moderate"
    PREMIUM = "premium"
    LUXURY = "luxury"


class BusinessTagStatus(StrEnum):
    APPROVED = "approved"
    PENDING = "pending"
    REJECTED = "rejected"


class VerificationMethod(StrEnum):
    PHONE_OTP = "phone_otp"
    DOCUMENT = "document"
    FIELD_VISIT = "field_visit"
    CLAIM = "claim"


class VerificationStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class OfferStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    EXPIRED = "expired"
    PAUSED = "paused"


class InvitationStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REVOKED = "revoked"
    EXPIRED = "expired"


class Business(UUIDTimestampMixin, Base):
    __tablename__ = "businesses"
    __table_args__ = (
        UniqueConstraint("town_id", "slug", name="uq_businesses_town_slug"),
        CheckConstraint(
            "onboarding_step >= 1 AND onboarding_step <= 4",
            name="ck_businesses_onboarding_step",
        ),
        CheckConstraint(
            "status != 'published' OR has_physical_premises = false OR location IS NOT NULL",
            name="ck_businesses_published_location",
        ),
        Index("ix_businesses_town_status_verified", "town_id", "status", "is_verified"),
        Index("ix_businesses_town_area", "town_id", "area_id"),
        Index("ix_businesses_town_phone", "town_id", "primary_phone"),
    )

    town_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("towns.id", ondelete="RESTRICT"), nullable=False
    )
    area_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("areas.id", ondelete="SET NULL"), nullable=True
    )
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    name_en: Mapped[str] = mapped_column(String(160), nullable=False)
    name_te: Mapped[str | None] = mapped_column(String(160), nullable=True)
    short_description_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    short_description_te: Mapped[str | None] = mapped_column(Text, nullable=True)
    address_line_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    address_line_te: Mapped[str | None] = mapped_column(Text, nullable=True)
    landmark_en: Mapped[str | None] = mapped_column(String(160), nullable=True)
    landmark_te: Mapped[str | None] = mapped_column(String(160), nullable=True)
    status: Mapped[BusinessStatus] = mapped_column(
        Enum(
            BusinessStatus,
            name="business_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=BusinessStatus.DRAFT,
    )
    primary_phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    secondary_phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    whatsapp_phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    website_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    social_links: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False, default=dict)
    onboarding_step: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    has_physical_premises: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    price_range: Mapped[str | None] = mapped_column(String(32), nullable=True)
    payment_methods: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    location: Mapped[Any | None] = mapped_column(
        Geography(geometry_type="POINT", srid=4326), nullable=True
    )
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    completeness_score: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    search_vector: Mapped[Any | None] = mapped_column(TSVECTOR, nullable=True)
    search_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    hours: Mapped[list["BusinessHour"]] = relationship(
        back_populates="business", cascade="all, delete-orphan"
    )
    media: Mapped[list["BusinessMedia"]] = relationship(
        back_populates="business", cascade="all, delete-orphan"
    )
    memberships: Mapped[list["BusinessMembership"]] = relationship(
        back_populates="business", cascade="all, delete-orphan"
    )
    services_products: Mapped[list["BusinessServiceProduct"]] = relationship(
        back_populates="business", cascade="all, delete-orphan"
    )


class BusinessCategory(Base):
    __tablename__ = "business_categories"
    __table_args__ = (Index("ix_business_categories_category_id", "category_id"),)

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        primary_key=True,
    )
    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("categories.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class BusinessMembership(UUIDTimestampMixin, Base):
    __tablename__ = "business_memberships"
    __table_args__ = (
        UniqueConstraint("business_id", "user_id", name="uq_business_memberships_business_user"),
        Index("ix_business_memberships_user_id", "user_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[MembershipRole] = mapped_column(
        Enum(
            MembershipRole,
            name="membership_role",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=MembershipRole.OWNER,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    business: Mapped[Business] = relationship(back_populates="memberships")


class BusinessHour(UUIDTimestampMixin, Base):
    __tablename__ = "business_hours"
    __table_args__ = (
        CheckConstraint("day_of_week >= 0 AND day_of_week <= 6", name="ck_business_hours_day"),
        Index("ix_business_hours_business_day", "business_id", "day_of_week"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    day_of_week: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    open_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    close_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_24_hours: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    business: Mapped[Business] = relationship(back_populates="hours")


class BusinessMedia(UUIDTimestampMixin, Base):
    __tablename__ = "business_media"
    __table_args__ = (Index("ix_business_media_business_sort", "business_id", "sort_order"),)

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    media_type: Mapped[MediaType] = mapped_column(
        Enum(MediaType, name="media_type", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=MediaType.PHOTO,
    )
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    width_px: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height_px: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_private: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[MediaStatus] = mapped_column(
        Enum(MediaStatus, name="media_status", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=MediaStatus.PROCESSING,
    )
    is_cover: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    business: Mapped[Business] = relationship(back_populates="media")


class BusinessServiceProduct(UUIDTimestampMixin, Base):
    __tablename__ = "business_services_products"
    __table_args__ = (
        CheckConstraint(
            "price_paise IS NULL OR price_paise >= 0",
            name="ck_business_services_products_price_non_negative",
        ),
        Index("ix_business_services_products_business_type", "business_id", "item_type"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    item_type: Mapped[CatalogItemType] = mapped_column(
        Enum(
            CatalogItemType,
            name="catalog_item_type",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
    )
    name_en: Mapped[str] = mapped_column(String(160), nullable=False)
    name_te: Mapped[str | None] = mapped_column(String(160), nullable=True)
    description_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_te: Mapped[str | None] = mapped_column(Text, nullable=True)
    price_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    business: Mapped[Business] = relationship(back_populates="services_products")


class VerificationRecord(UUIDTimestampMixin, Base):
    __tablename__ = "verification_records"
    __table_args__ = (
        Index("ix_verification_records_town_status", "town_id", "status"),
        Index("ix_verification_records_business_id", "business_id"),
    )

    town_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("towns.id", ondelete="RESTRICT"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    submitted_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verification_method: Mapped[VerificationMethod] = mapped_column(
        Enum(
            VerificationMethod,
            name="verification_method",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
    )
    status: Mapped[VerificationStatus] = mapped_column(
        Enum(
            VerificationStatus,
            name="verification_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=VerificationStatus.PENDING,
    )
    proof_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Offer(UUIDTimestampMixin, Base):
    __tablename__ = "offers"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ck_offers_date_range"),
        Index("ix_offers_town_status_dates", "town_id", "status", "starts_at", "ends_at"),
        Index("ix_offers_business_id", "business_id"),
    )

    town_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("towns.id", ondelete="RESTRICT"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    title_en: Mapped[str] = mapped_column(String(160), nullable=False)
    title_te: Mapped[str | None] = mapped_column(String(160), nullable=True)
    description_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_te: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[OfferStatus] = mapped_column(
        Enum(OfferStatus, name="offer_status", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=OfferStatus.DRAFT,
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class BusinessInvitation(UUIDTimestampMixin, Base):
    __tablename__ = "business_invitations"
    __table_args__ = (
        CheckConstraint(
            "invited_phone_e164 IS NOT NULL OR invited_email IS NOT NULL",
            name="ck_business_invitations_contact_required",
        ),
        Index("ix_business_invitations_business_status", "business_id", "status"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    invited_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    invited_phone_e164: Mapped[str | None] = mapped_column(String(20), nullable=True)
    invited_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[MembershipRole] = mapped_column(
        Enum(
            MembershipRole,
            name="membership_role",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=MembershipRole.STAFF,
    )
    status: Mapped[InvitationStatus] = mapped_column(
        Enum(
            InvitationStatus,
            name="invitation_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=InvitationStatus.PENDING,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class BusinessTag(UUIDTimestampMixin, Base):
    __tablename__ = "business_tags"
    __table_args__ = (
        UniqueConstraint("business_id", "tag_id", name="uq_business_tags_business_tag"),
        Index("ix_business_tags_tag_town_status", "tag_id", "town_id", "status"),
        Index("ix_business_tags_business_status", "business_id", "status"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    tag_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("tags.id", ondelete="CASCADE"), nullable=False
    )
    town_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("towns.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[BusinessTagStatus] = mapped_column(
        Enum(
            BusinessTagStatus,
            name="business_tag_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=BusinessTagStatus.APPROVED,
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class BusinessServiceArea(UUIDTimestampMixin, Base):
    __tablename__ = "business_service_areas"
    __table_args__ = (
        CheckConstraint(
            "radius_km IS NULL OR (radius_km > 0 AND radius_km <= 100)",
            name="ck_business_service_areas_radius",
        ),
        Index(
            "uq_business_service_areas_business_area",
            "business_id",
            "area_id",
            unique=True,
            postgresql_where=text("area_id IS NOT NULL"),
        ),
        Index("ix_business_service_areas_town_area", "town_id", "area_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    town_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("towns.id", ondelete="RESTRICT"), nullable=False
    )
    area_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("areas.id", ondelete="CASCADE"), nullable=True
    )
    radius_km: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
