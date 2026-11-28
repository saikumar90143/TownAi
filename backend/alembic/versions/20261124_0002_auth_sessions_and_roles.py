"""Add auth_sessions, otp_challenges, password/verification columns, and align RBAC roles

Revision ID: 20261124_0002
Revises: 20261124_0001
Create Date: 2026-11-24 22:45:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261124_0002"
down_revision: str | Sequence[str] | None = "20261124_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_ROLES = (
    "customer",
    "business_owner",
    "business_staff",
    "moderator",
    "admin",
    "super_admin",
)
OLD_ROLES = ("resident", "merchant", "town_moderator", "town_admin", "super_admin")


def upgrade() -> None:
    # Update user_role_type enum safely
    op.execute("ALTER TYPE user_role_type RENAME TO user_role_type_old")
    postgresql.ENUM(*NEW_ROLES, name="user_role_type").create(op.get_bind(), checkfirst=False)
    op.execute(
        """
        ALTER TABLE user_roles
        ALTER COLUMN role TYPE user_role_type
        USING (
            CASE role::text
                WHEN 'resident' THEN 'customer'
                WHEN 'merchant' THEN 'business_owner'
                WHEN 'town_moderator' THEN 'moderator'
                WHEN 'town_admin' THEN 'admin'
                ELSE role::text
            END
        )::user_role_type
        """
    )
    op.execute("DROP TYPE user_role_type_old")

    # Add password_hash and phone_verified_at to users
    op.add_column("users", sa.Column("password_hash", sa.String(255), nullable=True))
    op.add_column(
        "users", sa.Column("phone_verified_at", sa.DateTime(timezone=True), nullable=True)
    )

    # Create auth_sessions
    op.create_table(
        "auth_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("csrf_token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_auth_sessions_user_expires", "auth_sessions", ["user_id", "expires_at"])

    # Create otp_challenges
    op.create_table(
        "otp_challenges",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("phone_e164", sa.String(20), nullable=False),
        sa.Column("purpose", sa.String(32), nullable=False, server_default="login"),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("attempts", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_otp_challenges_phone_created", "otp_challenges", ["phone_e164", "created_at"]
    )


def downgrade() -> None:
    op.drop_table("otp_challenges")
    op.drop_table("auth_sessions")
    op.drop_column("users", "phone_verified_at")
    op.drop_column("users", "password_hash")

    op.execute("ALTER TYPE user_role_type RENAME TO user_role_type_new")
    postgresql.ENUM(*OLD_ROLES, name="user_role_type").create(op.get_bind(), checkfirst=False)
    op.execute(
        """
        ALTER TABLE user_roles
        ALTER COLUMN role TYPE user_role_type
        USING (
            CASE role::text
                WHEN 'customer' THEN 'resident'
                WHEN 'business_owner' THEN 'merchant'
                WHEN 'business_staff' THEN 'merchant'
                WHEN 'moderator' THEN 'town_moderator'
                WHEN 'admin' THEN 'town_admin'
                ELSE role::text
            END
        )::user_role_type
        """
    )
    op.execute("DROP TYPE user_role_type_new")
