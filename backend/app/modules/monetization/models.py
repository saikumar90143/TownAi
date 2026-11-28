from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.shared.models import UUIDTimestampMixin


class SubscriptionStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    CAPTURED = "captured"
    FAILED = "failed"
    REFUNDED = "refunded"


class InvoiceStatus(StrEnum):
    ISSUED = "issued"
    PAID = "paid"
    VOID = "void"


class CampaignPlacementType(StrEnum):
    SEARCH_TOP = "search_top"
    CATEGORY_TOP = "category_top"
    HOMEPAGE_FEATURED = "homepage_featured"


class CampaignStatus(StrEnum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    PAYMENT_PENDING = "payment_pending"
    ACTIVE = "active"
    PAUSED = "paused"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class PlacementStatus(StrEnum):
    PENDING_APPROVAL = "pending_approval"
    ACTIVE = "active"
    PAUSED = "paused"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


SENTINEL_SUBCATEGORY_UUID = UUID("00000000-0000-0000-0000-000000000000")


class SubscriptionPlan(UUIDTimestampMixin, Base):
    __tablename__ = "subscription_plans"
    __table_args__ = (
        CheckConstraint("duration_days > 0", name="ck_subscription_plans_duration_positive"),
        CheckConstraint("base_price_paise >= 0", name="ck_subscription_plans_price_non_negative"),
    )

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_te: Mapped[str | None] = mapped_column(String(120), nullable=True)
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False)
    base_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    features: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)


class Subscription(UUIDTimestampMixin, Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ck_subscriptions_date_range"),
        Index("ix_subscriptions_town_status", "town_id", "status"),
        Index("ix_subscriptions_business_status", "business_id", "status"),
    )

    town_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("towns.id", ondelete="RESTRICT"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    plan_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("subscription_plans.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[SubscriptionStatus] = mapped_column(
        Enum(
            SubscriptionStatus,
            name="subscription_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=SubscriptionStatus.PENDING,
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    auto_renew: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Payment(UUIDTimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount_paise >= 0", name="ck_payments_amount_non_negative"),
        Index("ix_payments_subscription_status", "subscription_id", "status"),
        Index("ix_payments_town_status", "town_id", "status"),
    )

    town_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("towns.id", ondelete="RESTRICT"), nullable=False
    )
    subscription_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("subscriptions.id", ondelete="RESTRICT"), nullable=False
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_payment_id: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, name="payment_status", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=PaymentStatus.PENDING,
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class Invoice(UUIDTimestampMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint("amount_paise >= 0", name="ck_invoices_amount_non_negative"),
        Index("ix_invoices_business_created", "business_id", "created_at"),
    )

    town_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("towns.id", ondelete="RESTRICT"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    subscription_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("subscriptions.id", ondelete="RESTRICT"), nullable=False
    )
    payment_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("payments.id", ondelete="SET NULL"),
        unique=True,
        nullable=True,
    )
    invoice_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    status: Mapped[InvoiceStatus] = mapped_column(
        Enum(InvoiceStatus, name="invoice_status", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=InvoiceStatus.ISSUED,
    )
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WebhookEvent(UUIDTimestampMixin, Base):
    """Persisted payment webhook events for strict idempotency and auditability."""

    __tablename__ = "webhook_events"
    __table_args__ = (Index("ix_webhook_events_provider_type", "provider", "event_type"),)

    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    event_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    signature_valid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SponsoredCampaign(UUIDTimestampMixin, Base):
    """Time-bound sponsored placement campaigns with impression/click analytics."""

    __tablename__ = "sponsored_campaigns"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ck_sponsored_campaigns_date_range"),
        Index(
            "ix_sponsored_campaigns_town_status_dates",
            "town_id",
            "status",
            "starts_at",
            "ends_at",
        ),
        Index("ix_sponsored_campaigns_business_id", "business_id"),
    )

    town_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("towns.id", ondelete="RESTRICT"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    category_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    subcategory_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    subscription_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True
    )
    payment_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("payments.id", ondelete="SET NULL"), nullable=True
    )
    allow_parent_fallback: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    placement_type: Mapped[CampaignPlacementType] = mapped_column(
        Enum(
            CampaignPlacementType,
            name="campaign_placement_type",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=CampaignPlacementType.SEARCH_TOP,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[CampaignStatus] = mapped_column(
        Enum(
            CampaignStatus,
            name="campaign_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=CampaignStatus.PENDING_APPROVAL,
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    approved_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    impressions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    clicks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class CampaignPlacement(UUIDTimestampMixin, Base):
    """Admin-approved sponsored slot (positions 1-5) per town + category (+ subcategory)."""

    __tablename__ = "campaign_placements"
    __table_args__ = (
        CheckConstraint("position >= 1 AND position <= 5", name="ck_campaign_placements_position"),
        CheckConstraint("ends_at > starts_at", name="ck_campaign_placements_date_range"),
        Index(
            "ix_campaign_placements_lookup",
            "town_id",
            "category_id",
            "subcategory_id",
            "status",
            "starts_at",
            "ends_at",
        ),
        Index("ix_campaign_placements_business_status", "business_id", "status"),
    )

    campaign_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("sponsored_campaigns.id", ondelete="CASCADE"),
        nullable=False,
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    town_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("towns.id", ondelete="RESTRICT"), nullable=False
    )
    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    subcategory_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    scope_subcategory_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False, default=SENTINEL_SUBCATEGORY_UUID
    )
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[PlacementStatus] = mapped_column(
        Enum(
            PlacementStatus,
            name="placement_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=PlacementStatus.PENDING_APPROVAL,
    )
    approved_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
