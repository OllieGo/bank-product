"""筛选项服务：为前端筛选下拉提供去重值 + 计数。"""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Issuer, Product
from app.services.product_service import STATUS_OPTIONS, notices, status_condition

SORT_LABELS = [
    {"value": "benchmark_mid_desc", "label": "业绩比较基准中值 从高到低（非实际收益）"},
    {"value": "benchmark_mid_asc", "label": "业绩比较基准中值 从低到高（非实际收益）"},
    {"value": "start_date_desc", "label": "起始日期 从新到旧"},
    {"value": "start_date_asc", "label": "起始日期 从旧到新"},
    {"value": "end_date_desc", "label": "结束日期 从远到近"},
    {"value": "end_date_asc", "label": "结束日期 从近到远"},
    {"value": "last_fetched_at_desc", "label": "最后抓取时间 从新到旧"},
    {"value": "last_fetched_at_asc", "label": "最后抓取时间 从旧到新"},
]


async def _distinct_counts(session: AsyncSession, column) -> list[dict[str, Any]]:
    rows = (
        await session.execute(
            select(column, func.count())
            .where(column.is_not(None))
            .where(column != "")
            .group_by(column)
            .order_by(func.count().desc())
        )
    ).all()
    return [{"value": value, "count": count} for value, count in rows if value]


async def _issuer_options(session: AsyncSession) -> list[dict[str, Any]]:
    """发行机构下拉取自 issuer 表（与 product 关联），按名称排序。"""
    rows = (
        await session.execute(
            select(Issuer.id, Issuer.name, func.count(Product.product_reg_code))
            .outerjoin(Product, Product.issuer_id == Issuer.id)
            .group_by(Issuer.id, Issuer.name)
            .order_by(Issuer.name)
        )
    ).all()
    return [{"id": issuer_id, "value": name, "count": count} for issuer_id, name, count in rows]


async def _status_options(session: AsyncSession) -> list[dict[str, Any]]:
    """状态筛选项按当前时间与起止日期推算（抓取的 status 仅为瞬时值，历史产品不刷新）。"""
    options: list[dict[str, Any]] = []
    for label in STATUS_OPTIONS:
        condition = status_condition(label)
        count = (
            await session.scalar(select(func.count()).select_from(Product).where(condition)) or 0
        )
        options.append({"value": label, "count": count})
    return options


async def get_filters(session: AsyncSession) -> dict[str, Any]:
    return {
        "issuers": await _issuer_options(session),
        "risk_levels": await _distinct_counts(session, Product.risk_level),
        "investment_types": await _distinct_counts(session, Product.investment_type),
        "term_types": await _distinct_counts(session, Product.term_type),
        "statuses": await _status_options(session),
        "sort_options": SORT_LABELS,
        "notices": notices(),
    }