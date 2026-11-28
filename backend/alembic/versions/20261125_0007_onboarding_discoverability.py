"""Add onboarding wizard fields, tags, business_tags, service areas, and dynamic attribute metadata.

Revision ID: 20261125_0007
Revises: 20261125_0006
Create Date: 2026-11-25 11:06:00+05:30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261125_0007"
down_revision: str | None = "20261125_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TYPE catalog_item_type ADD VALUE IF NOT EXISTS 'specialty'")

    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE tag_status AS ENUM ('approved', 'pending', 'rejected', 'inactive');
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
        """
    )
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE business_tag_status AS ENUM ('approved', 'pending', 'rejected');
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
        """
    )

    # Extend businesses
    op.add_column("businesses", sa.Column("email", sa.String(length=255), nullable=True))
    op.add_column(
        "businesses",
        sa.Column("onboarding_step", sa.SmallInteger(), nullable=False, server_default="1"),
    )
    op.add_column(
        "businesses",
        sa.Column(
            "has_physical_premises", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
    )
    op.add_column("businesses", sa.Column("price_range", sa.String(length=32), nullable=True))
    op.add_column(
        "businesses",
        sa.Column(
            "payment_methods",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.alter_column("businesses", "location", nullable=True)
    op.create_check_constraint(
        "ck_businesses_onboarding_step",
        "businesses",
        "onboarding_step >= 1 AND onboarding_step <= 4",
    )
    op.create_check_constraint(
        "ck_businesses_published_location",
        "businesses",
        "status != 'published' OR has_physical_premises = false OR location IS NOT NULL",
    )

    # Extend category_attributes
    op.add_column(
        "category_attributes",
        sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "category_attributes",
        sa.Column(
            "validation_rules",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "category_attributes",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )

    # Extend business_media
    op.add_column(
        "business_media",
        sa.Column(
            "storage_provider", sa.String(length=32), nullable=False, server_default="local"
        ),
    )
    op.add_column("business_media", sa.Column("width_px", sa.Integer(), nullable=True))
    op.add_column("business_media", sa.Column("height_px", sa.Integer(), nullable=True))
    op.add_column(
        "business_media",
        sa.Column("is_private", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )

    # Create tags table
    tag_status_enum = postgresql.ENUM(
        "approved", "pending", "rejected", "inactive", name="tag_status", create_type=False
    )
    op.create_table(
        "tags",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False, unique=True),
        sa.Column("name_en", sa.String(length=120), nullable=False),
        sa.Column("name_te", sa.String(length=120), nullable=True),
        sa.Column(
            "transliterations",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("normalized_key", sa.String(length=160), nullable=False, unique=True),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", tag_status_enum, nullable=False, server_default="approved"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_by_user_id",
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
    )
    op.create_index(
        "ix_tags_category_status_active", "tags", ["category_id", "status", "is_active"]
    )

    # Create business_tags table
    business_tag_status_enum = postgresql.ENUM(
        "approved", "pending", "rejected", name="business_tag_status", create_type=False
    )
    op.create_table(
        "business_tags",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "tag_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tags.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "town_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("towns.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", business_tag_status_enum, nullable=False, server_default="approved"),
        sa.Column(
            "created_by_user_id",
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
        sa.UniqueConstraint("business_id", "tag_id", name="uq_business_tags_business_tag"),
    )
    op.create_index(
        "ix_business_tags_tag_town_status", "business_tags", ["tag_id", "town_id", "status"]
    )
    op.create_index("ix_business_tags_business_status", "business_tags", ["business_id", "status"])

    # Create business_service_areas table
    op.create_table(
        "business_service_areas",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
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
            "area_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("areas.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("radius_km", sa.Numeric(5, 2), nullable=True),
        sa.Column("notes", sa.String(length=255), nullable=True),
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
        sa.CheckConstraint(
            "radius_km IS NULL OR (radius_km > 0 AND radius_km <= 100)",
            name="ck_business_service_areas_radius",
        ),
    )
    op.create_index(
        "uq_business_service_areas_business_area",
        "business_service_areas",
        ["business_id", "area_id"],
        unique=True,
        postgresql_where=sa.text("area_id IS NOT NULL"),
    )
    op.create_index(
        "ix_business_service_areas_town_area", "business_service_areas", ["town_id", "area_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_business_service_areas_town_area", table_name="business_service_areas")
    op.drop_index("uq_business_service_areas_business_area", table_name="business_service_areas")
    op.drop_table("business_service_areas")

    op.drop_index("ix_business_tags_business_status", table_name="business_tags")
    op.drop_index("ix_business_tags_tag_town_status", table_name="business_tags")
    op.drop_table("business_tags")

    op.drop_index("ix_tags_category_status_active", table_name="tags")
    op.drop_table("tags")

    op.drop_column("business_media", "is_private")
    op.drop_column("business_media", "height_px")
    op.drop_column("business_media", "width_px")
    op.drop_column("business_media", "storage_provider")

    op.drop_column("category_attributes", "is_active")
    op.drop_column("category_attributes", "validation_rules")
    op.drop_column("category_attributes", "is_required")

    op.drop_constraint("ck_businesses_published_location", "businesses", type_="check")
    op.drop_constraint("ck_businesses_onboarding_step", "businesses", type_="check")
    op.alter_column("businesses", "location", nullable=False)
    op.drop_column("businesses", "payment_methods")
    op.drop_column("businesses", "price_range")
    op.drop_column("businesses", "has_physical_premises")
    op.drop_column("businesses", "onboarding_step")
    op.drop_column("businesses", "email")

    op.execute("DROP TYPE IF EXISTS business_tag_status")
    op.execute("DROP TYPE IF EXISTS tag_status")
