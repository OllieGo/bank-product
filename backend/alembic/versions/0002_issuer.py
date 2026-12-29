"""新增发行机构表 issuers，并把 product.issuer 关联到 issuer.id

Revision ID: 0002_issuer
Revises: 0001_init
Create Date: 2026-12-29
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_issuer"
down_revision = "0001_init"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "issuer",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False, comment="发行机构全称"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uk_issuer_name"),
        comment="发行机构",
    )

    op.add_column("product", sa.Column("issuer_id", sa.BigInteger(), nullable=True, comment="所属发行机构"))
    op.create_index("idx_issuer_id", "product", ["issuer_id"])
    op.create_foreign_key("fk_product_issuer", "product", "issuer", ["issuer_id"], ["id"])

    # 用既有产品数据回填发行机构表与关联关系（不新增任何编造数据）
    op.execute(
        "INSERT INTO issuer (name) "
        "SELECT DISTINCT issuer FROM product WHERE issuer IS NOT NULL AND issuer <> ''"
    )
    op.execute("UPDATE product p JOIN issuer i ON p.issuer = i.name SET p.issuer_id = i.id")


def downgrade() -> None:
    op.drop_constraint("fk_product_issuer", "product", type_="foreignkey")
    op.drop_index("idx_issuer_id", table_name="product")
    op.drop_column("product", "issuer_id")
    op.drop_table("issuer")