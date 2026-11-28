"""Add invoices, webhook_events, and sponsored_campaigns tables

Revision ID: 20261124_0005
Revises: 20261124_0004
Create Date: 2026-11-25 00:22:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261124_0005"
down_revision: str | Sequence[str] | None = "20261124_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    postgresql.ENUM("issued", "paid", "void", name="invoice_status").create(bind, checkfirst=True)
    postgresql.ENUM(
        "search_top", "category_top", "homepage_featured", name="campaign_placement_type"
    ).create(bind, checkfirst=True)
    postgresql.ENUM("draft", "active", "paused", "expired", name="campaign_status").create(
        bind, checkfirst=True
    )

    op.create_table(
        "invoices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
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
            "subscription_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("subscriptions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "payment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("payments.id", ondelete="SET NULL"),
            unique=True,
            nullable=True,
        ),
        sa.Column("invoice_number", sa.String(64), unique=True, nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="INR"),
        sa.Column(
            "status",
            postgresql.ENUM("issued", "paid", "void", name="invoice_status", create_type=False),
            nullable=False,
            server_default="issued",
        ),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("amount_paise >= 0", name="ck_invoices_amount_non_negative"),
    )
    op.create_index("ix_invoices_business_created", "invoices", ["business_id", "created_at"])

    op.create_table(
        "webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("event_id", sa.String(128), unique=True, nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("signature_valid", sa.Boolean(), nullable=False),
        sa.Column(
            "payload_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index(
        "ix_webhook_events_provider_type", "webhook_events", ["provider", "event_type"]
    )

    op.create_table(
        "sponsored_campaigns",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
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
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "placement_type",
            postgresql.ENUM(
                "search_top",
                "category_top",
                "homepage_featured",
                name="campaign_placement_type",
                create_type=False,
            ),
            nullable=False,
            server_default="search_top",
        ),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "draft", "active", "paused", "expired", name="campaign_status", create_type=False
            ),
            nullable=False,
            server_default="active",
        ),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("impressions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("clicks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("ends_at > starts_at", name="ck_sponsored_campaigns_date_range"),
    )
    op.create_index(
        "ix_sponsored_campaigns_town_status_dates",
        "sponsored_campaigns",
        ["town_id", "status", "starts_at", "ends_at"],
    )
    op.create_index("ix_sponsored_campaigns_business_id", "sponsored_campaigns", ["business_id"])


def downgrade() -> None:
    op.drop_table("sponsored_campaigns")
    op.drop_table("webhook_events")
    op.drop_table("invoices")
    bind = op.get_bind()
    postgresql.ENUM(name="campaign_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="campaign_placement_type").drop(bind, checkfirst=True)
    postgresql.ENUM(name="invoice_status").drop(bind, checkfirst=True)
