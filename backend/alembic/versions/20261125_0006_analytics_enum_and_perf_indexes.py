"""Add analytics event enum values and public discovery performance indexes.

Revision ID: 20261125_0006
Revises: 20261124_0005
Create Date: 2026-11-25 00:40:00+05:30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261125_0006"
down_revision: str | None = "20261124_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # PostgreSQL allows adding enum values idempotently via IF NOT EXISTS
    op.execute("ALTER TYPE analytics_event_type ADD VALUE IF NOT EXISTS 'search_impression'")
    op.execute("ALTER TYPE analytics_event_type ADD VALUE IF NOT EXISTS 'offer_click'")
    op.execute("ALTER TYPE analytics_event_type ADD VALUE IF NOT EXISTS 'subscription_conversion'")

    # Composite covering indexes for public town discovery, freshness sort, and active offers
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_businesses_town_published_updated
        ON businesses (town_id, updated_at DESC)
        WHERE status = 'published' AND deleted_at IS NULL
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_offers_town_active_expires
        ON offers (town_id, ends_at)
        WHERE status = 'active'
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_offers_town_active_expires")
    op.execute("DROP INDEX IF EXISTS ix_businesses_town_published_updated")
    # Note: PostgreSQL does not support removing individual enum values in-place.
