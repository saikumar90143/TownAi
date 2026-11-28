"""Add search_vector, search_text, completeness_score and GIN/B-tree search indexes

Revision ID: 20261124_0004
Revises: 20261124_0003
Create Date: 2026-11-24 23:58:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261124_0004"
down_revision: str | Sequence[str] | None = "20261124_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "businesses",
        sa.Column("completeness_score", sa.SmallInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "businesses",
        sa.Column("search_vector", postgresql.TSVECTOR(), nullable=True),
    )
    op.add_column(
        "businesses",
        sa.Column("search_text", sa.Text(), nullable=False, server_default=""),
    )

    op.create_index(
        "ix_businesses_search_vector_gin",
        "businesses",
        ["search_vector"],
        postgresql_using="gin",
    )
    op.create_index(
        "ix_businesses_search_text_trgm",
        "businesses",
        ["search_text"],
        postgresql_using="gin",
        postgresql_ops={"search_text": "gin_trgm_ops"},
    )
    op.create_index(
        "ix_businesses_attributes_gin",
        "businesses",
        ["attributes"],
        postgresql_using="gin",
    )
    op.create_index(
        "ix_bsp_business_price",
        "business_services_products",
        ["business_id", "is_available", "price_paise"],
    )


def downgrade() -> None:
    op.drop_index("ix_bsp_business_price", table_name="business_services_products")
    op.drop_index("ix_businesses_attributes_gin", table_name="businesses")
    op.drop_index("ix_businesses_search_text_trgm", table_name="businesses")
    op.drop_index("ix_businesses_search_vector_gin", table_name="businesses")
    op.drop_column("businesses", "search_text")
    op.drop_column("businesses", "search_vector")
    op.drop_column("businesses", "completeness_score")
