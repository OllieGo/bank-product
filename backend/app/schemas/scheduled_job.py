"""定时任务请求模型。"""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.crawl import CrawlFilters

TaskTypeLiteral = Literal["LIST_DETAIL", "FULL", "INCREMENT", "SWEEP"]


class ScheduledJobCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64, description="任务名称，唯一")
    task_type: TaskTypeLiteral = "INCREMENT"
    issuer: str | None = Field(default=None, max_length=255, description="非 SWEEP 必填")
    filters: CrawlFilters | None = None
    cron_hours: str | None = Field(
        default=None, max_length=64, description="每天触发的整点，如 2,14（留空则按间隔触发）"
    )
    interval_hours: int = Field(default=12, ge=1, le=168, description="间隔小时数")
    enabled: bool = True


class ScheduledJobUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    task_type: TaskTypeLiteral | None = None
    issuer: str | None = Field(default=None, max_length=255)
    filters: CrawlFilters | None = None
    cron_hours: str | None = Field(default=None, max_length=64)
    interval_hours: int | None = Field(default=None, ge=1, le=168)
    enabled: bool | None = None
