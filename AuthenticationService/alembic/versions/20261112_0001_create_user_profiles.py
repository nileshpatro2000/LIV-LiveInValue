"""Create profile.user_profiles owned by Authentication Service.

Revision ID: 20261112_0001
Revises:
Create Date: 2026-11-12
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261112_0001"
down_revision = None
branch_labels = None
depends_on = None

app_role = postgresql.ENUM(
    "TENANT",
    "OWNER",
    "ADMIN",
    name="app_role",
    schema="profile",
    create_type=False,
)
account_status = postgresql.ENUM(
    "ACTIVE",
    "SUSPENDED",
    "DEACTIVATED",
    name="account_status",
    schema="profile",
    create_type=False,
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.execute("CREATE SCHEMA IF NOT EXISTS profile")
    op.execute(
        "DO $$ BEGIN CREATE TYPE profile.app_role AS ENUM "
        "('TENANT','OWNER','ADMIN'); EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )
    op.execute(
        "DO $$ BEGIN CREATE TYPE profile.account_status AS ENUM "
        "('ACTIVE','SUSPENDED','DEACTIVATED'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )
    op.create_table(
        "user_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", postgresql.CITEXT(), nullable=False, unique=True),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("profile_image_path", sa.Text(), nullable=True),
        sa.Column("role", app_role, nullable=False),
        sa.Column(
            "account_status",
            account_status,
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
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
        schema="profile",
    )


def downgrade() -> None:
    op.drop_table("user_profiles", schema="profile")
