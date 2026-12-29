"""快照关联抓取任务：记录快照由哪个任务产生

Revision ID: 0004_snapshot_task
Revises: 0003_issuer_verify
Create Date: 2026-12-29
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_snapshot_task"
down_revision = "0003_issuer_verify"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "crawl_snapshot",
        sa.Column("task_id", sa.BigInteger(), nullable=True, comment="产生该快照的 crawl_task.id"),
    )
    op.create_index("idx_snapshot_task", "crawl_snapshot", ["task_id"])


def downgrade() -> None:
    op.drop_index("idx_snapshot_task", table_name="crawl_snapshot")
    op.drop_column("crawl_snapshot", "task_id")
