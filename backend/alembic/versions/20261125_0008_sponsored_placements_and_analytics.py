"""Add category-based sponsored campaign placements (positions 1-5), btree_gist conflict constraints, and sponsored analytics attribution.

Revision ID: 20261125_0008
Revises: 20261125_0007
Create Date: 2026-11-25 11:32:00+05:30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261125_0008"
down_revision: str | None = "20261125_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # btree_gist enables combining UUID/integer equality with tstzrange overlap in EXCLUDE USING gist
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    # Extend campaign_status enum
    op.execute("ALTER TYPE campaign_status ADD VALUE IF NOT EXISTS 'pending_approval'")
    op.execute("ALTER TYPE campaign_status ADD VALUE IF NOT EXISTS 'payment_pending'")
    op.execute("ALTER TYPE campaign_status ADD VALUE IF NOT EXISTS 'cancelled'")

    # Create placement_status enum
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE placement_status AS ENUM (
                'pending_approval', 'active', 'paused', 'expired', 'cancelled'
            );
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
        """
    )

    # Extend analytics_event_type enum
    op.execute("ALTER TYPE analytics_event_type ADD VALUE IF NOT EXISTS 'sponsored_impression'")
    op.execute("ALTER TYPE analytics_event_type ADD VALUE IF NOT EXISTS 'sponsored_click'")
    op.execute("ALTER TYPE analytics_event_type ADD VALUE IF NOT EXISTS 'website_click'")

    # Extend sponsored_campaigns
    op.add_column(
        "sponsored_campaigns",
        sa.Column(
            "subcategory_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "sponsored_campaigns",
        sa.Column(
            "subscription_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("subscriptions.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "sponsored_campaigns",
        sa.Column(
            "payment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("payments.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "sponsored_campaigns",
        sa.Column(
            "allow_parent_fallback",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "sponsored_campaigns",
        sa.Column(
            "approved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "sponsored_campaigns",
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "sponsored_campaigns",
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("sponsored_campaigns", sa.Column("notes", sa.Text(), nullable=True))

    # Create campaign_placements
    placement_status_enum = postgresql.ENUM(
        "pending_approval",
        "active",
        "paused",
        "expired",
        "cancelled",
        name="placement_status",
        create_type=False,
    )
    op.create_table(
        "campaign_placements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "campaign_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sponsored_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "town_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("towns.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("categories.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "subcategory_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "scope_subcategory_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            server_default=sa.text("'00000000-0000-0000-0000-000000000000'::uuid"),
        ),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            placement_status_enum,
            nullable=False,
            server_default="pending_approval",
        ),
        sa.Column(
            "approved_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("position >= 1 AND position <= 5", name="ck_campaign_placements_position"),
        sa.CheckConstraint("ends_at > starts_at", name="ck_campaign_placements_date_range"),
    )

    op.create_index(
        "ix_campaign_placements_lookup",
        "campaign_placements",
        ["town_id", "category_id", "subcategory_id", "status", "starts_at", "ends_at"],
    )
    op.create_index(
        "ix_campaign_placements_business_status",
        "campaign_placements",
        ["business_id", "status"],
    )

    # DB-level overlap exclusion constraints (prevents concurrent slot collisions and duplicate active business placements)
    op.execute(
        """
        ALTER TABLE campaign_placements
        ADD CONSTRAINT excl_campaign_placements_active_slot
        EXCLUDE USING gist (
            town_id WITH =,
            category_id WITH =,
            scope_subcategory_id WITH =,
            position WITH =,
            tstzrange(starts_at, ends_at, '[)') WITH &&
        ) WHERE (status = 'active')
        """
    )
    op.execute(
        """
        ALTER TABLE campaign_placements
        ADD CONSTRAINT excl_campaign_placements_active_business
        EXCLUDE USING gist (
            town_id WITH =,
            category_id WITH =,
            scope_subcategory_id WITH =,
            business_id WITH =,
            tstzrange(starts_at, ends_at, '[)') WITH &&
        ) WHERE (status = 'active')
        """
    )

    # Extend analytics_events with campaign/placement attribution
    op.add_column(
        "analytics_events",
        sa.Column(
            "campaign_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sponsored_campaigns.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "analytics_events",
        sa.Column(
            "placement_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("campaign_placements.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_analytics_events_campaign_type_time
        ON analytics_events (campaign_id, event_type, occurred_at)
        WHERE campaign_id IS NOT NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_analytics_events_campaign_type_time")
    op.drop_column("analytics_events", "placement_id")
    op.drop_column("analytics_events", "campaign_id")

    op.execute(
        "ALTER TABLE campaign_placements DROP CONSTRAINT IF EXISTS excl_campaign_placements_active_business"
    )
    op.execute(
        "ALTER TABLE campaign_placements DROP CONSTRAINT IF EXISTS excl_campaign_placements_active_slot"
    )
    op.drop_index("ix_campaign_placements_business_status", table_name="campaign_placements")
    op.drop_index("ix_campaign_placements_lookup", table_name="campaign_placements")
    op.drop_table("campaign_placements")

    op.drop_column("sponsored_campaigns", "notes")
    op.drop_column("sponsored_campaigns", "cancelled_at")
    op.drop_column("sponsored_campaigns", "approved_at")
    op.drop_column("sponsored_campaigns", "approved_by_user_id")
    op.drop_column("sponsored_campaigns", "allow_parent_fallback")
    op.drop_column("sponsored_campaigns", "payment_id")
    op.drop_column("sponsored_campaigns", "subscription_id")
    op.drop_column("sponsored_campaigns", "subcategory_id")

    op.execute("DROP TYPE IF EXISTS placement_status")
