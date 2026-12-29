"""产品表：产品级披露信息。product_reg_code 为业务主键。"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, Date, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Product(Base):
    __tablename__ = "product"

    product_reg_code: Mapped[str] = mapped_column(String(64), primary_key=True)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    product_code: Mapped[str | None] = mapped_column(String(64))
    issuer: Mapped[str | None] = mapped_column(String(255))
    issuer_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("issuer.id"))
    risk_level: Mapped[str | None] = mapped_column(String(16))
    investment_type: Mapped[str | None] = mapped_column(String(64))
    operation_mode: Mapped[str | None] = mapped_column(String(64))
    term_type: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str | None] = mapped_column(String(32))
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    source_url: Mapped[str] = mapped_column(String(512), nullable=False)
    raw_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    last_fetched_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    shares = relationship(
        "ProductShare",
        back_populates="product",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    issuer_ref = relationship("Issuer", back_populates="products", lazy="selectin")