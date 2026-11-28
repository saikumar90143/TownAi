"""Add social_links to businesses and business_invitations table

Revision ID: 20261124_0003
Revises: 20261124_0002
Create Date: 2026-11-24 23:12:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261124_0003"
down_revision: str | Sequence[str] | None = "20261124_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    postgresql.ENUM("pending", "accepted", "revoked", "expired", name="invitation_status").create(
        bind, checkfirst=True
    )

    op.add_column(
        "businesses",
        sa.Column(
            "social_links",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )

    op.create_table(
        "business_invitations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "invited_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("invited_phone_e164", sa.String(20), nullable=True),
        sa.Column("invited_email", sa.String(255), nullable=True),
        sa.Column(
            "role",
            postgresql.ENUM("owner", "manager", "staff", name="membership_role", create_type=False),
            nullable=False,
            server_default="staff",
        ),
        sa.Column(
            "status",
            postgresql.ENUM(
                "pending",
                "accepted",
                "revoked",
                "expired",
                name="invitation_status",
                create_type=False,
            ),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.CheckConstraint(
            "invited_phone_e164 IS NOT NULL OR invited_email IS NOT NULL",
            name="ck_business_invitations_contact_required",
        ),
    )
    op.create_index(
        "ix_business_invitations_business_status",
        "business_invitations",
        ["business_id", "status"],
    )


def downgrade() -> None:
    op.drop_table("business_invitations")
    op.drop_column("businesses", "social_links")
    postgresql.ENUM(name="invitation_status").drop(op.get_bind(), checkfirst=True)
