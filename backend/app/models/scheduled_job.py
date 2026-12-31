"""定时任务表：页面上可新增/编辑/启停/删除的抓取计划。

频率两种表达（二选一，cron_hours 优先）：
- cron_hours 非空：形如 "2,14"，表示每天这些整点的 5 分各触发一次；
- 为空：按 interval_hours 小时等间隔触发。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ScheduledJob(Base):
    __tablename__ = "scheduled_job"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, comment="任务名称")
    task_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="抓取类型")
    issuer: Mapped[str | None] = mapped_column(String(255), comment="发行机构；SWEEP 为空")
    filters_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, comment="抓取过滤条件")
    cron_hours: Mapped[str | None] = mapped_column(String(64), comment="每天触发的整点，如 2,14")
    interval_hours: Mapped[int] = mapped_column(Integer, default=12, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, comment="停用后不调度")
    last_task_id: Mapped[int | None] = mapped_column(BigInteger, comment="最近一次执行产生的任务 id")
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime, comment="最近一次触发时间")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
