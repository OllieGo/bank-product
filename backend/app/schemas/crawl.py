"""爬虫任务请求模型。"""

from typing import Literal

from pydantic import BaseModel, Field


class CrawlFilters(BaseModel):
    risk_level: str | None = Field(default=None, description="仅抓取该风险等级，如 R2")
    investment_type: str | None = Field(default=None, description="仅抓取该投资性质，如 固定收益类")
    max_pages: int | None = Field(default=None, ge=1, le=200, description="列表页抓取页数上限")
    max_products: int | None = Field(
        default=None, ge=1, le=2000, description="本次最多抓取的产品数（用于小批量验证，防止误触发大规模抓取）"
    )
    max_issuers: int | None = Field(
        default=None, ge=1, le=200, description="SWEEP 模式下本次最多轮询的机构数"
    )


class CrawlTaskCreate(BaseModel):
    issuer: str | None = Field(default=None, max_length=255, description="发行机构；SWEEP 模式可不填")
    task_type: Literal["LIST_DETAIL", "FULL", "INCREMENT", "SWEEP"] = "FULL"
    filters: CrawlFilters | None = None