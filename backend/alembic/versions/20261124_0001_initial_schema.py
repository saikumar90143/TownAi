"""Initial multi-town PostGIS schema

Revision ID: 20261124_0001
Revises:
Create Date: 2026-11-24 22:37:00+00:00
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261124_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ENUM_DEFINITIONS: dict[str, tuple[str, ...]] = {
    "user_role_type": ("resident", "merchant", "town_moderator", "town_admin", "super_admin"),
    "attribute_value_type": ("text", "number", "boolean", "select"),
    "business_status": ("draft", "pending_review", "published", "suspended", "archived"),
    "membership_role": ("owner", "manager", "staff"),
    "media_type": ("photo", "logo", "cover", "document"),
    "media_status": ("processing", "ready", "rejected"),
    "catalog_item_type": ("service", "product"),
    "verification_method": ("phone_otp", "document", "field_visit", "claim"),
    "verification_status": ("pending", "approved", "rejected", "expired"),
    "offer_status": ("draft", "active", "expired", "paused"),
    "review_status": ("pending", "published", "hidden", "rejected"),
    "report_target_type": ("business", "review", "offer"),
    "report_status": ("open", "in_review", "resolved", "dismissed"),
    "subscription_status": ("pending", "active", "past_due", "cancelled", "expired"),
    "payment_status": ("pending", "captured", "failed", "refunded"),
    "analytics_event_type": (
        "profile_view",
        "call_click",
        "whatsapp_click",
        "directions_click",
        "share_click",
        "offer_view",
    ),
}


def _enum(name: str) -> postgresql.ENUM:
    return postgresql.ENUM(*ENUM_DEFINITIONS[name], name=name, create_type=False)


def _uuid_pk() -> sa.Column[sa.UUID]:
    return sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False)


def _timestamps() -> tuple[sa.Column[sa.DateTime], sa.Column[sa.DateTime]]:
    return (
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    bind = op.get_bind()
    for name, values in ENUM_DEFINITIONS.items():
        postgresql.ENUM(*values, name=name).create(bind, checkfirst=True)

    # 1. towns & areas
    op.create_table(
        "towns",
        _uuid_pk(),
        sa.Column("slug", sa.String(80), nullable=False, unique=True),
        sa.Column("name_en", sa.String(120), nullable=False),
        sa.Column("name_te", sa.String(120), nullable=True),
        sa.Column("state_code", sa.String(16), nullable=False),
        sa.Column("country_code", sa.String(2), nullable=False, server_default="IN"),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Asia/Kolkata"),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("default_locale", sa.String(8), nullable=False, server_default="en"),
        sa.Column(
            "center_point",
            geoalchemy2.Geography(geometry_type="POINT", srid=4326),
            nullable=False,
        ),
        sa.Column(
            "boundary",
            geoalchemy2.Geography(geometry_type="MULTIPOLYGON", srid=4326),
            nullable=True,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "settings",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        *_timestamps(),
    )
    op.create_index("ix_towns_slug", "towns", ["slug"])
    op.create_index("ix_towns_is_active", "towns", ["is_active"])

    op.create_table(
        "areas",
        _uuid_pk(),
        sa.Column(
            "town_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("towns.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("name_en", sa.String(120), nullable=False),
        sa.Column("name_te", sa.String(120), nullable=True),
        sa.Column("pincode", sa.String(12), nullable=True),
        sa.Column(
            "center_point",
            geoalchemy2.Geography(geometry_type="POINT", srid=4326),
            nullable=True,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("town_id", "slug", name="uq_areas_town_slug"),
    )
    op.create_index("ix_areas_town_active", "areas", ["town_id", "is_active"])
    op.create_index("ix_areas_pincode", "areas", ["pincode"])

    # 2. users & user_roles
    op.create_table(
        "users",
        _uuid_pk(),
        sa.Column("phone_e164", sa.String(20), nullable=True, unique=True),
        sa.Column("email", sa.String(255), nullable=True, unique=True),
        sa.Column("full_name", sa.String(120), nullable=True),
        sa.Column("preferred_locale", sa.String(8), nullable=False, server_default="en"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "phone_e164 IS NOT NULL OR email IS NOT NULL",
            name="ck_users_contact_required",
        ),
    )
    op.create_index("ix_users_is_active", "users", ["is_active"])

    op.create_table(
        "user_roles",
        _uuid_pk(),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", _enum("user_role_type"), nullable=False),
        sa.Column(
            "town_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("towns.id", ondelete="CASCADE"),
            nullable=True,
        ),
        *_timestamps(),
    )
    op.create_index(
        "uq_user_roles_global",
        "user_roles",
        ["user_id", "role"],
        unique=True,
        postgresql_where=sa.text("town_id IS NULL"),
    )
    op.create_index(
        "uq_user_roles_town",
        "user_roles",
        ["user_id", "role", "town_id"],
        unique=True,
        postgresql_where=sa.text("town_id IS NOT NULL"),
    )
    op.create_index("ix_user_roles_town_role", "user_roles", ["town_id", "role"])

    # 3. categories & category_attributes
    op.create_table(
        "categories",
        _uuid_pk(),
        sa.Column(
            "parent_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("slug", sa.String(80), nullable=False, unique=True),
        sa.Column("name_en", sa.String(120), nullable=False),
        sa.Column("name_te", sa.String(120), nullable=True),
        sa.Column("icon_name", sa.String(64), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_timestamps(),
    )
    op.create_index("ix_categories_parent_sort", "categories", ["parent_id", "sort_order"])
    op.create_index("ix_categories_is_active", "categories", ["is_active"])

    op.create_table(
        "category_attributes",
        _uuid_pk(),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("categories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("label_en", sa.String(120), nullable=False),
        sa.Column("label_te", sa.String(120), nullable=True),
        sa.Column("value_type", _enum("attribute_value_type"), nullable=False),
        sa.Column("options", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("is_filterable", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        *_timestamps(),
        sa.UniqueConstraint("category_id", "key", name="uq_category_attributes_category_key"),
    )

    # 4. businesses & related tables
    op.create_table(
        "businesses",
        _uuid_pk(),
        sa.Column(
            "town_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("towns.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "area_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("areas.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("name_en", sa.String(160), nullable=False),
        sa.Column("name_te", sa.String(160), nullable=True),
        sa.Column("short_description_en", sa.Text(), nullable=True),
        sa.Column("short_description_te", sa.Text(), nullable=True),
        sa.Column("address_line_en", sa.Text(), nullable=True),
        sa.Column("address_line_te", sa.Text(), nullable=True),
        sa.Column("landmark_en", sa.String(160), nullable=True),
        sa.Column("landmark_te", sa.String(160), nullable=True),
        sa.Column("status", _enum("business_status"), nullable=False, server_default="draft"),
        sa.Column("primary_phone", sa.String(20), nullable=True),
        sa.Column("secondary_phone", sa.String(20), nullable=True),
        sa.Column("whatsapp_phone", sa.String(20), nullable=True),
        sa.Column("website_url", sa.String(255), nullable=True),
        sa.Column(
            "location",
            geoalchemy2.Geography(geometry_type="POINT", srid=4326),
            nullable=False,
        ),
        sa.Column(
            "attributes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("town_id", "slug", name="uq_businesses_town_slug"),
    )
    op.create_index(
        "ix_businesses_town_status_verified",
        "businesses",
        ["town_id", "status", "is_verified"],
    )
    op.create_index("ix_businesses_town_area", "businesses", ["town_id", "area_id"])
    op.create_index("ix_businesses_town_phone", "businesses", ["town_id", "primary_phone"])

    op.create_table(
        "business_categories",
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("categories.id", ondelete="RESTRICT"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_business_categories_category_id", "business_categories", ["category_id"])

    op.create_table(
        "business_memberships",
        _uuid_pk(),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", _enum("membership_role"), nullable=False, server_default="owner"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_timestamps(),
        sa.UniqueConstraint("business_id", "user_id", name="uq_business_memberships_business_user"),
    )
    op.create_index("ix_business_memberships_user_id", "business_memberships", ["user_id"])

    op.create_table(
        "business_hours",
        _uuid_pk(),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("day_of_week", sa.SmallInteger(), nullable=False),
        sa.Column("open_time", sa.Time(), nullable=True),
        sa.Column("close_time", sa.Time(), nullable=True),
        sa.Column("is_closed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_24_hours", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_timestamps(),
        sa.CheckConstraint("day_of_week >= 0 AND day_of_week <= 6", name="ck_business_hours_day"),
    )
    op.create_index("ix_business_hours_business_day", "business_hours", ["business_id", "day_of_week"])

    op.create_table(
        "business_media",
        _uuid_pk(),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("media_type", _enum("media_type"), nullable=False, server_default="photo"),
        sa.Column("storage_key", sa.String(512), nullable=False),
        sa.Column("mime_type", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", _enum("media_status"), nullable=False, server_default="processing"),
        sa.Column("is_cover", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        *_timestamps(),
    )
    op.create_index("ix_business_media_business_sort", "business_media", ["business_id", "sort_order"])

    op.create_table(
        "business_services_products",
        _uuid_pk(),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("item_type", _enum("catalog_item_type"), nullable=False),
        sa.Column("name_en", sa.String(160), nullable=False),
        sa.Column("name_te", sa.String(160), nullable=True),
        sa.Column("description_en", sa.Text(), nullable=True),
        sa.Column("description_te", sa.Text(), nullable=True),
        sa.Column("price_paise", sa.Integer(), nullable=True),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        *_timestamps(),
        sa.CheckConstraint(
            "price_paise IS NULL OR price_paise >= 0",
            name="ck_business_services_products_price_non_negative",
        ),
    )
    op.create_index(
        "ix_business_services_products_business_type",
        "business_services_products",
        ["business_id", "item_type"],
    )

    op.create_table(
        "verification_records",
        _uuid_pk(),
        sa.Column(
            "town_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("towns.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "submitted_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "reviewed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("verification_method", _enum("verification_method"), nullable=False),
        sa.Column("status", _enum("verification_status"), nullable=False, server_default="pending"),
        sa.Column("proof_storage_key", sa.String(512), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
    )
    op.create_index(
        "ix_verification_records_town_status", "verification_records", ["town_id", "status"]
    )
    op.create_index(
        "ix_verification_records_business_id", "verification_records", ["business_id"]
    )

    op.create_table(
        "offers",
        _uuid_pk(),
        sa.Column(
            "town_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("towns.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title_en", sa.String(160), nullable=False),
        sa.Column("title_te", sa.String(160), nullable=True),
        sa.Column("description_en", sa.Text(), nullable=True),
        sa.Column("description_te", sa.Text(), nullable=True),
        sa.Column("status", _enum("offer_status"), nullable=False, server_default="draft"),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("ends_at > starts_at", name="ck_offers_date_range"),
    )
    op.create_index(
        "ix_offers_town_status_dates", "offers", ["town_id", "status", "starts_at", "ends_at"]
    )
    op.create_index("ix_offers_business_id", "offers", ["business_id"])

    # 5. reviews, reports, audit_logs
    op.create_table(
        "reviews",
        _uuid_pk(),
        sa.Column(
            "town_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("towns.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "author_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("status", _enum("review_status"), nullable=False, server_default="pending"),
        *_timestamps(),
        sa.CheckConstraint("rating >= 1 AND rating <= 5", name="ck_reviews_rating_range"),
        sa.UniqueConstraint("business_id", "author_user_id", name="uq_reviews_business_author"),
    )
    op.create_index("ix_reviews_business_status", "reviews", ["business_id", "status"])
    op.create_index("ix_reviews_town_status", "reviews", ["town_id", "status"])

    op.create_table(
        "reports",
        _uuid_pk(),
        sa.Column(
            "town_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("towns.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("target_type", _enum("report_target_type"), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "reporter_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reason_code", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", _enum("report_status"), nullable=False, server_default="open"),
        sa.Column(
            "resolved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_reports_town_status", "reports", ["town_id", "status"])
    op.create_index("ix_reports_target", "reports", ["target_type", "target_id"])

    op.create_table(
        "audit_logs",
        _uuid_pk(),
        sa.Column(
            "town_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("towns.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("entity_type", sa.String(64), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("before_state", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("after_state", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_audit_logs_town_created", "audit_logs", ["town_id", "created_at"])
    op.create_index("ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"])

    # 6. subscription_plans, subscriptions, payments
    op.create_table(
        "subscription_plans",
        _uuid_pk(),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("name_en", sa.String(120), nullable=False),
        sa.Column("name_te", sa.String(120), nullable=True),
        sa.Column("duration_days", sa.Integer(), nullable=False),
        sa.Column("base_price_paise", sa.Integer(), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="INR"),
        sa.Column(
            "features",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_timestamps(),
        sa.CheckConstraint("duration_days > 0", name="ck_subscription_plans_duration_positive"),
        sa.CheckConstraint(
            "base_price_paise >= 0", name="ck_subscription_plans_price_non_negative"
        ),
    )
    op.create_index("ix_subscription_plans_is_active", "subscription_plans", ["is_active"])

    op.create_table(
        "subscriptions",
        _uuid_pk(),
        sa.Column(
            "town_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("towns.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("subscription_plans.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", _enum("subscription_status"), nullable=False, server_default="pending"),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("auto_renew", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_timestamps(),
        sa.CheckConstraint("ends_at > starts_at", name="ck_subscriptions_date_range"),
    )
    op.create_index("ix_subscriptions_town_status", "subscriptions", ["town_id", "status"])
    op.create_index("ix_subscriptions_business_status", "subscriptions", ["business_id", "status"])

    op.create_table(
        "payments",
        _uuid_pk(),
        sa.Column(
            "town_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("towns.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "subscription_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("subscriptions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("provider_payment_id", sa.String(128), nullable=True, unique=True),
        sa.Column("status", _enum("payment_status"), nullable=False, server_default="pending"),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        *_timestamps(),
        sa.CheckConstraint("amount_paise >= 0", name="ck_payments_amount_non_negative"),
    )
    op.create_index("ix_payments_subscription_status", "payments", ["subscription_id", "status"])
    op.create_index("ix_payments_town_status", "payments", ["town_id", "status"])

    # 7. analytics_events
    op.create_table(
        "analytics_events",
        _uuid_pk(),
        sa.Column(
            "town_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("towns.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", _enum("analytics_event_type"), nullable=False),
        sa.Column("locale", sa.String(8), nullable=False, server_default="en"),
        sa.Column("session_hash", sa.String(64), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_analytics_events_town_business_time",
        "analytics_events",
        ["town_id", "business_id", "occurred_at"],
    )
    op.create_index(
        "ix_analytics_events_business_type_time",
        "analytics_events",
        ["business_id", "event_type", "occurred_at"],
    )


def downgrade() -> None:
    for table in (
        "analytics_events",
        "payments",
        "subscriptions",
        "subscription_plans",
        "audit_logs",
        "reports",
        "reviews",
        "offers",
        "verification_records",
        "business_services_products",
        "business_media",
        "business_hours",
        "business_memberships",
        "business_categories",
        "businesses",
        "category_attributes",
        "categories",
        "user_roles",
        "users",
        "areas",
        "towns",
    ):
        op.drop_table(table)

    bind = op.get_bind()
    for name in reversed(list(ENUM_DEFINITIONS)):
        postgresql.ENUM(name=name).drop(bind, checkfirst=True)
