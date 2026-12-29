"""入库逻辑：产品/份额 upsert、原始快照落库。

缺失字段不编造：
- 页面未披露（None）时不覆盖数据库中已有的真实披露值
- 只有当基准原文发生变化时，才重新写入 low/high/mid（允许重新落为 NULL）
"""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.crawler.parser import looks_like_label_container
from app.models import CrawlSnapshot, Issuer, Product, ProductShare
from app.models.issuer import VerifyStatus

logger = get_logger(__name__)

PRODUCT_FIELDS = (
    "product_name",
    "product_code",
    "issuer",
    "risk_level",
    "investment_type",
    "operation_mode",
    "term_type",
    "status",
    "start_date",
    "end_date",
)

SHARE_TEXT_FIELDS = ("benchmark_text", "benchmark_reason")
SHARE_NUMERIC_FIELDS = ("benchmark_low", "benchmark_high", "benchmark_mid")


def _to_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value)).quantize(Decimal("0.0001"))


async def get_or_create_issuer(session: AsyncSession, name: str | None) -> Issuer | None:
    """按发行机构全称 get-or-create，返回 issuer 记录。"""
    if not name:
        return None
    issuer = await session.scalar(select(Issuer).where(Issuer.name == name))
    if issuer is None:
        issuer = Issuer(name=name, platform_name=name)
        session.add(issuer)
        await session.flush()
    return issuer


async def resolve_issuer_id(session: AsyncSession, name: str | None) -> int | None:
    issuer = await get_or_create_issuer(session, name)
    return issuer.id if issuer else None


async def record_issuer_verification(
    session: AsyncSession,
    name: str,
    *,
    status: str,
    platform_name: str | None = None,
    note: str | None = None,
) -> None:
    """回写发行机构的平台披露主体校验结果。"""
    issuer = await get_or_create_issuer(session, name)
    if issuer is None:
        return
    issuer.verify_status = status
    issuer.verified_at = datetime.now()
    if status == VerifyStatus.OK and platform_name:
        issuer.platform_name = platform_name
    if note is not None:
        issuer.note = note
    await session.flush()


async def upsert_product(
    session: AsyncSession, fields: dict, source_url: str, raw_json: dict
) -> Product:
    now = datetime.now()
    reg_code = fields["product_reg_code"]
    product = await session.get(Product, reg_code)

    if product is None:
        product = Product(
            product_reg_code=reg_code,
            product_name=fields["product_name"],
            source_url=source_url,
            raw_json=raw_json,
            first_seen_at=now,
            last_fetched_at=now,
        )
        session.add(product)
    else:
        product.last_fetched_at = now
        product.source_url = source_url
        product.raw_json = raw_json

    for field in PRODUCT_FIELDS:
        value = fields.get(field)
        if value is None:
            continue
        # 详情页可能把「发行机构: 登记编码: …」这类标签容器当值解析出来，不能覆盖正确机构名
        if field == "issuer" and looks_like_label_container(value):
            continue
        setattr(product, field, value)

    if product.issuer and not looks_like_label_container(product.issuer):
        product.issuer_id = await resolve_issuer_id(session, product.issuer)

    await session.flush()
    return product


def _apply_share(row: ProductShare, share: dict) -> None:
    new_text = share.get("benchmark_text")
    text_changed = new_text is not None and new_text != row.benchmark_text

    for field in SHARE_TEXT_FIELDS:
        value = share.get(field)
        if value is not None:
            setattr(row, field, value)

    has_numbers = share.get("benchmark_low") is not None or share.get("benchmark_high") is not None
    if text_changed:
        # 基准原文变化 → 按新文本重新落数值（解析不出就是 NULL）
        for field in SHARE_NUMERIC_FIELDS:
            setattr(row, field, _to_decimal(share.get(field)))
    elif has_numbers and row.benchmark_mid is None:
        # 原文未变但此前解析失败，现在能解析出区间 → 补齐
        for field in SHARE_NUMERIC_FIELDS:
            setattr(row, field, _to_decimal(share.get(field)))


async def upsert_shares(session: AsyncSession, reg_code: str, shares: list[dict]) -> None:
    if not shares:
        return

    result = await session.execute(
        select(ProductShare).where(ProductShare.product_reg_code == reg_code)
    )
    existing = {row.share_code: row for row in result.scalars().all()}

    for share in shares:
        share_code = share.get("share_code") or "DEFAULT"
        row = existing.get(share_code)
        if row is None:
            row = ProductShare(product_reg_code=reg_code, share_code=share_code)
            session.add(row)
            existing[share_code] = row
        _apply_share(row, share)

    await session.flush()


async def save_snapshot(
    session: AsyncSession,
    *,
    reg_code: str | None,
    source_url: str,
    dump: dict,
    page_type: str,
    task_id: int | None = None,
) -> None:
    payload = {"page_type": page_type, **dump}
    session.add(
        CrawlSnapshot(
            task_id=task_id,
            product_reg_code=reg_code,
            source_url=source_url,
            snapshot_json=payload,
            fetched_at=datetime.now(),
        )
    )
    await session.flush()