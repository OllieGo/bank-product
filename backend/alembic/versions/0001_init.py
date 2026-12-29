"""初始化表结构：product / product_share / crawl_task / crawl_snapshot

Revision ID: 0001_init
Revises:
Create Date: 2026-12-29
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_init"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "product",
        sa.Column("product_reg_code", sa.String(length=64), nullable=False, comment="产品登记编码"),
        sa.Column("product_name", sa.String(length=255), nullable=False),
        sa.Column("product_code", sa.String(length=64), nullable=True, comment="产品代码"),
        sa.Column("issuer", sa.String(length=255), nullable=True, comment="发行机构"),
        sa.Column("risk_level", sa.String(length=16), nullable=True, comment="风险等级，如R2"),
        sa.Column("investment_type", sa.String(length=64), nullable=True, comment="投资性质"),
        sa.Column("operation_mode", sa.String(length=64), nullable=True, comment="运作模式"),
        sa.Column("term_type", sa.String(length=64), nullable=True, comment="期限类型"),
        sa.Column("status", sa.String(length=32), nullable=True, comment="产品状态"),
        sa.Column("start_date", sa.Date(), nullable=True, comment="起始日期/成立日"),
        sa.Column("end_date", sa.Date(), nullable=True, comment="结束日期/终止日"),
        sa.Column("source_url", sa.String(length=512), nullable=False),
        sa.Column("raw_json", sa.JSON(), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("last_fetched_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("product_reg_code"),
        comment="银行理财产品（产品级）",
    )
    op.create_index("idx_issuer", "product", ["issuer"])
    op.create_index("idx_risk", "product", ["risk_level"])
    op.create_index("idx_inv_type", "product", ["investment_type"])
    op.create_index("idx_status", "product", ["status"])

    op.create_table(
        "product_share",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("product_reg_code", sa.String(length=64), nullable=False),
        sa.Column("share_code", sa.String(length=64), nullable=False, comment="份额代码"),
        sa.Column("benchmark_text", sa.Text(), nullable=True, comment="业绩比较基准原文"),
        sa.Column("benchmark_low", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("benchmark_high", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("benchmark_mid", sa.Numeric(precision=10, scale=4), nullable=True, comment="(low+high)/2，用于排序"),
        sa.Column("benchmark_reason", sa.Text(), nullable=True, comment="测算依据"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("product_reg_code", "share_code", name="uk_product_share"),
        sa.ForeignKeyConstraint(["product_reg_code"], ["product.product_reg_code"], ondelete="CASCADE"),
        comment="产品份额与业绩比较基准",
    )
    op.create_index("idx_benchmark_mid", "product_share", ["benchmark_mid"])

    op.create_table(
        "crawl_task",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("task_type", sa.String(length=32), nullable=False, comment="LIST_DETAIL/FULL/INCREMENT"),
        sa.Column("issuer", sa.String(length=255), nullable=True),
        sa.Column("params_json", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="PENDING"),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("total_count", sa.Integer(), server_default="0"),
        sa.Column("success_count", sa.Integer(), server_default="0"),
        sa.Column("fail_count", sa.Integer(), server_default="0"),
        sa.Column("error_msg", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        comment="爬虫任务",
    )

    op.create_table(
        "crawl_snapshot",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("product_reg_code", sa.String(length=64), nullable=True),
        sa.Column("source_url", sa.String(length=512), nullable=False),
        sa.Column("snapshot_json", sa.JSON(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        comment="抓取原始快照",
    )
    op.create_index("idx_snapshot_reg", "crawl_snapshot", ["product_reg_code"])


def downgrade() -> None:
    op.drop_index("idx_snapshot_reg", table_name="crawl_snapshot")
    op.drop_table("crawl_snapshot")
    op.drop_table("crawl_task")
    op.drop_index("idx_benchmark_mid", table_name="product_share")
    op.drop_table("product_share")
    op.drop_index("idx_status", table_name="product")
    op.drop_index("idx_inv_type", table_name="product")
    op.drop_index("idx_risk", table_name="product")
    op.drop_index("idx_issuer", table_name="product")
    op.drop_table("product")