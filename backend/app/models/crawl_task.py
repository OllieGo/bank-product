"""爬虫任务表与任务状态常量。"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TaskType:
    LIST_DETAIL = "LIST_DETAIL"  # 仅抓列表页，不入详情
    FULL = "FULL"  # 列表 + 详情全量覆盖
    INCREMENT = "INCREMENT"  # 列表 + 详情，跳过近期已抓取的产品
    SWEEP = "SWEEP"  # 按 issuer 表轮询多机构（机构间冷却、抓前校验披露主体）


class TaskStatus:
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    PARTIAL = "PARTIAL"

    ACTIVE = (PENDING, RUNNING)
    FINAL = (SUCCESS, FAILED, PARTIAL)


class CrawlTask(Base):
    __tablename__ = "crawl_task"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task_type: Mapped[str] = mapped_column(String(32), nullable=False)
    issuer: Mapped[str | None] = mapped_column(String(255))
    scheduled_job_id: Mapped[int | None] = mapped_column(
        BigInteger, index=True, comment="来源定时任务 id；手动触发为空"
    )
    params_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=TaskStatus.PENDING)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    total_count: Mapped[int] = mapped_column(Integer, default=0)
    success_count: Mapped[int] = mapped_column(Integer, default=0)
    fail_count: Mapped[int] = mapped_column(Integer, default=0)
    error_msg: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())