"""产品查询服务：筛选、排序、分页、详情聚合。

排序口径（MVP）：
- benchmark_mid 排序使用产品所有份额 benchmark_mid 的最大值（降序）/ 最小值（升序）
- benchmark_mid = (benchmark_low + benchmark_high) / 2，任一缺失则为 NULL，排序时恒置后
- 该值不是实际收益，前端必须展示合规提示（文案由后端统一提供）
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.notices import (
    BENCHMARK_NOTICE,
    SORT_NOTICE,
    SOURCE_BASE,
    SOURCE_NOTICE,
    TIMEZONE_NOTE,
    UNDISCLOSED_TEXT,
)
from app.models import CrawlSnapshot, Product, ProductShare

BENCHMARK_MID_RULE = "排序所用中值取该产品所有份额业绩比较基准中值的最大值（升序取最小值）"

SORT_OPTIONS: dict[str, tuple[str, str]] = {
    "benchmark_mid_desc": ("benchmark_mid", "desc"),
    "benchmark_mid_asc": ("benchmark_mid", "asc"),
    "start_date_desc": ("start_date", "desc"),
    "start_date_asc": ("start_date", "asc"),
    "end_date_desc": ("end_date", "desc"),
    "end_date_asc": ("end_date", "asc"),
    "last_fetched_at_desc": ("last_fetched_at", "desc"),
    "last_fetched_at_asc": ("last_fetched_at", "asc"),
}
DEFAULT_SORT = "benchmark_mid_desc"

# 状态筛选口径：库里的 status 只是抓取时刻的瞬时值（历史产品不做全量刷新，不会更新），
# 因此列表筛选改为按当前时间与起始/结束日期推算。
STATUS_PENDING = "待售"
STATUS_ACTIVE = "存续"
STATUS_CLOSED = "已结束"
STATUS_OPTIONS = (STATUS_PENDING, STATUS_ACTIVE, STATUS_CLOSED)


def status_condition(status: str, today: date | None = None):
    """按当前日期与起止日期推算状态的筛选条件；未知状态返回 None。"""
    day = today or date.today()
    if status == STATUS_PENDING:
        return Product.start_date > day
    if status == STATUS_ACTIVE:
        return and_(
            Product.start_date <= day,
            or_(Product.end_date.is_(None), Product.end_date >= day),
        )
    if status == STATUS_CLOSED:
        return Product.end_date < day
    return None


def notices() -> dict[str, Any]:
    return {
        "sort": SORT_NOTICE,
        "benchmark": BENCHMARK_NOTICE,
        "source": SOURCE_NOTICE,
        "source_base": SOURCE_BASE,
        "timezone": TIMEZONE_NOTE,
        "benchmark_mid_rule": BENCHMARK_MID_RULE,
        "undisclosed_text": UNDISCLOSED_TEXT,
    }


def _fmt_dt(value: datetime | None) -> str | None:
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else None


def _fmt_date(value: date | None) -> str | None:
    return value.isoformat() if value else None


def _fmt_num(value: Decimal | float | None) -> float | None:
    return float(value) if value is not None else None


def _serialize_product(
    product: Product,
    *,
    share_count: int | None = None,
    mid_max: Decimal | None = None,
    mid_min: Decimal | None = None,
    low_min: Decimal | None = None,
    high_max: Decimal | None = None,
) -> dict[str, Any]:
    return {
        "product_reg_code": product.product_reg_code,
        "product_name": product.product_name,
        "product_code": product.product_code,
        "issuer": product.issuer,
        "issuer_id": product.issuer_id,
        "risk_level": product.risk_level,
        "investment_type": product.investment_type,
        "operation_mode": product.operation_mode,
        "term_type": product.term_type,
        "status": product.status,
        "start_date": _fmt_date(product.start_date),
        "end_date": _fmt_date(product.end_date),
        "share_count": share_count or 0,
        "benchmark_low": _fmt_num(low_min),
        "benchmark_high": _fmt_num(high_max),
        "benchmark_mid": _fmt_num(mid_max),
        "benchmark_mid_min": _fmt_num(mid_min),
        "source_url": product.source_url,
        "last_fetched_at": _fmt_dt(product.last_fetched_at),
        "first_seen_at": _fmt_dt(product.first_seen_at),
    }


async def list_products(
    session: AsyncSession,
    *,
    issuer: str | None = None,
    risk_level: str | None = None,
    investment_type: str | None = None,
    term_type: str | None = None,
    status: str | None = None,
    keyword: str | None = None,
    sort: str = DEFAULT_SORT,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    if sort not in SORT_OPTIONS:
        sort = DEFAULT_SORT
    field, direction = SORT_OPTIONS[sort]

    conditions = []
    if issuer:
        conditions.append(Product.issuer == issuer)
    if risk_level:
        conditions.append(Product.risk_level == risk_level)
    if investment_type:
        conditions.append(Product.investment_type == investment_type)
    if term_type:
        conditions.append(Product.term_type == term_type)
    if status:
        condition = status_condition(status)
        if condition is not None:
            conditions.append(condition)
    if keyword:
        like = f"%{keyword.strip()}%"
        conditions.append(
            or_(
                Product.product_name.like(like),
                Product.product_reg_code.like(like),
                Product.product_code.like(like),
            )
        )

    aggregate = (
        select(
            ProductShare.product_reg_code.label("reg_code"),
            func.count(ProductShare.id).label("share_count"),
            func.max(ProductShare.benchmark_mid).label("mid_max"),
            func.min(ProductShare.benchmark_mid).label("mid_min"),
            func.min(ProductShare.benchmark_low).label("low_min"),
            func.max(ProductShare.benchmark_high).label("high_max"),
        )
        .group_by(ProductShare.product_reg_code)
        .subquery()
    )

    statement = (
        select(
            Product,
            aggregate.c.share_count,
            aggregate.c.mid_max,
            aggregate.c.mid_min,
            aggregate.c.low_min,
            aggregate.c.high_max,
        )
        .outerjoin(aggregate, aggregate.c.reg_code == Product.product_reg_code)
        .where(*conditions)
    )

    if field == "benchmark_mid":
        column = aggregate.c.mid_max if direction == "desc" else aggregate.c.mid_min
    else:
        column = getattr(Product, field)

    order_clause = column.desc() if direction == "desc" else column.asc()
    statement = statement.order_by(column.is_(None), order_clause, Product.product_reg_code)

    total = await session.scalar(select(func.count()).select_from(Product).where(*conditions)) or 0
    rows = (
        await session.execute(
            statement.offset((page - 1) * page_size).limit(page_size)
        )
    ).all()

    items = [
        _serialize_product(
            product,
            share_count=share_count,
            mid_max=mid_max,
            mid_min=mid_min,
            low_min=low_min,
            high_max=high_max,
        )
        for product, share_count, mid_max, mid_min, low_min, high_max in rows
    ]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "sort": sort,
        "notices": notices(),
    }


async def get_product_detail(session: AsyncSession, reg_code: str) -> dict[str, Any]:
    product = await session.get(Product, reg_code)
    if product is None:
        raise NotFoundError(f"产品 {reg_code} 不存在", code="PRODUCT_NOT_FOUND")

    shares = (
        (
            await session.execute(
                select(ProductShare)
                .where(ProductShare.product_reg_code == reg_code)
                .order_by(ProductShare.share_code)
            )
        )
        .scalars()
        .all()
    )

    snapshot = await session.scalar(
        select(CrawlSnapshot)
        .where(CrawlSnapshot.product_reg_code == reg_code)
        .order_by(CrawlSnapshot.fetched_at.desc(), CrawlSnapshot.id.desc())
        .limit(1)
    )

    mids = [share.benchmark_mid for share in shares if share.benchmark_mid is not None]

    return {
        "product": _serialize_product(
            product,
            share_count=len(shares),
            mid_max=max(mids) if mids else None,
            mid_min=min(mids) if mids else None,
            low_min=min(
                (share.benchmark_low for share in shares if share.benchmark_low is not None),
                default=None,
            ),
            high_max=max(
                (share.benchmark_high for share in shares if share.benchmark_high is not None),
                default=None,
            ),
        ),
        "raw_json": product.raw_json,
        "shares": [
            {
                "share_code": share.share_code,
                "benchmark_text": share.benchmark_text,
                "benchmark_low": _fmt_num(share.benchmark_low),
                "benchmark_high": _fmt_num(share.benchmark_high),
                "benchmark_mid": _fmt_num(share.benchmark_mid),
                "benchmark_reason": share.benchmark_reason,
                "updated_at": _fmt_dt(share.updated_at),
            }
            for share in shares
        ],
        "snapshot": (
            {
                "id": snapshot.id,
                "source_url": snapshot.source_url,
                "fetched_at": _fmt_dt(snapshot.fetched_at),
                "snapshot_json": snapshot.snapshot_json,
            }
            if snapshot
            else None
        ),
        "notices": notices(),
    }