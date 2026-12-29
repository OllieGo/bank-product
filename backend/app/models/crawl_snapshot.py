"""原始快照表：保存页面抽取的原始 JSON，便于字段回溯与页面改版校准。"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CrawlSnapshot(Base):
    __tablename__ = "crawl_snapshot"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    product_reg_code: Mapped[str | None] = mapped_column(String(64))
    source_url: Mapped[str] = mapped_column(String(512), nullable=False)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())