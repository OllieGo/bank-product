"""发行机构增加“平台披露主体校验”与轮询调度字段

Revision ID: 0003_issuer_verify
Revises: 0002_issuer
Create Date: 2026-12-29
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_issuer_verify"
down_revision = "0002_issuer"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("issuer", sa.Column("platform_name", sa.String(length=255), nullable=True, comment="平台实际披露主体全称"))
    op.add_column(
        "issuer",
        sa.Column("verify_status", sa.String(length=16), nullable=False, server_default="UNVERIFIED"),
    )
    op.add_column("issuer", sa.Column("verified_at", sa.DateTime(), nullable=True))
    op.add_column("issuer", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")))
    op.add_column("issuer", sa.Column("last_crawled_at", sa.DateTime(), nullable=True))
    op.add_column("issuer", sa.Column("note", sa.Text(), nullable=True))

    # 已入库的机构默认视为可轮询，校验结果等实际抓取后回写
    op.execute("UPDATE issuer SET platform_name = name WHERE platform_name IS NULL")


def downgrade() -> None:
    op.drop_column("issuer", "note")
    op.drop_column("issuer", "last_crawled_at")
    op.drop_column("issuer", "is_active")
    op.drop_column("issuer", "verified_at")
    op.drop_column("issuer", "verify_status")
    op.drop_column("issuer", "platform_name")