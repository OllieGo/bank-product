"""份额表：份额级业绩比较基准。与产品代码 product_code 严格分开建模。"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ProductShare(Base):
    __tablename__ = "product_share"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    product_reg_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("product.product_reg_code", ondelete="CASCADE"), nullable=False
    )
    share_code: Mapped[str] = mapped_column(String(64), nullable=False)
    benchmark_text: Mapped[str | None] = mapped_column(Text)
    benchmark_low: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    benchmark_high: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    benchmark_mid: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    benchmark_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    product = relationship("Product", back_populates="shares")