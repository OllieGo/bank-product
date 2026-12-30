"""新增登录用户表 app_user

Revision ID: 0005_app_user
Revises: 0004_snapshot_task
Create Date: 2026-12-30
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_app_user"
down_revision = "0004_snapshot_task"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "app_user",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False, comment="登录名"),
        sa.Column("password_hash", sa.String(length=255), nullable=False, comment="scrypt 哈希"),
        sa.Column("display_name", sa.String(length=64), nullable=True, comment="展示名"),
        sa.Column(
            "is_active", sa.Boolean(), nullable=False, server_default=sa.text("1"), comment="停用后不可登录"
        ),
        sa.Column("last_login_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username", name="uk_app_user_username"),
        comment="登录用户",
    )


def downgrade() -> None:
    op.drop_table("app_user")
