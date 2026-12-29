"""发行机构表：与产品一对多关联；同时记录“平台披露主体校验”状态与轮询时间。"""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class VerifyStatus:
    UNVERIFIED = "UNVERIFIED"  # 尚未校验
    OK = "OK"  # 该名称在平台可查到产品
    NO_DATA = "NO_DATA"  # 连续两次查询无结果：名称可能不是平台披露主体（如招商银行 → 招银理财）
    MISMATCH = "MISMATCH"  # 查到的发行机构与登记名称不一致


class Issuer(Base):
    __tablename__ = "issuer"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, comment="发行机构全称")
    platform_name: Mapped[str | None] = mapped_column(String(255), comment="平台实际披露主体全称")
    verify_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=VerifyStatus.UNVERIFIED
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_crawled_at: Mapped[datetime | None] = mapped_column(DateTime)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    products = relationship("Product", back_populates="issuer_ref")