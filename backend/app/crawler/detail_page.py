"""详情页解析：产品级字段 + 多份额业绩比较基准。

详情页 URL 形如：
  https://xinxipilu.chinawealth.com.cn/queryMenu/prodType/prodTypeDetail?prodRegCode={登记编码}
"""

from app.core.logging import get_logger
from app.core.notices import DETAIL_URL_TEMPLATE
from app.crawler.parser import (
    DETAIL_LABEL_ALIASES,
    SHARE_HEADER_ALIASES,
    clean_value,
    find_value,
    match_headers,
    normalize_risk_level,
    parse_benchmark,
    parse_date,
)

logger = get_logger(__name__)


def build_detail_url(reg_code: str) -> str:
    return DETAIL_URL_TEMPLATE.format(prod_reg_code=reg_code)


def _pick(dump: dict, field: str) -> str | None:
    return clean_value(find_value(dump, DETAIL_LABEL_ALIASES[field]))


def parse_shares(dump: dict) -> list[dict]:
    """定位“份额 + 业绩比较基准”表格，逐行抽取份额级基准。"""
    for table in dump.get("tables") or []:
        mapping = match_headers(table.get("headers") or [], SHARE_HEADER_ALIASES)
        if "share_code" not in mapping:
            continue
        if "benchmark_text" not in mapping:
            continue

        shares: list[dict] = []
        for raw_row in table.get("rows") or []:
            cells = raw_row.get("cells") or []

            def cell(field: str) -> str | None:
                index = mapping.get(field)
                if index is None or index >= len(cells):
                    return None
                return clean_value(cells[index])

            share_code = cell("share_code")
            benchmark_text = cell("benchmark_text")
            if not share_code and not benchmark_text:
                continue
            shares.append(
                {
                    "share_code": share_code,
                    "benchmark_text": benchmark_text,
                    "benchmark_reason": cell("benchmark_reason"),
                }
            )

        if shares:
            logger.info("详情页解析到 %s 个份额", len(shares))
            return shares

    return []


def parse_detail(dump: dict, list_row: dict) -> tuple[dict, list[dict]]:
    """返回 (产品级字段, 份额列表)。缺失字段一律 None。"""
    fields: dict = {
        "product_reg_code": list_row["product_reg_code"],
        "product_name": _pick(dump, "product_name") or list_row.get("product_name"),
        "product_code": _pick(dump, "product_code"),
        "issuer": _pick(dump, "issuer") or list_row.get("issuer"),
        "risk_level": normalize_risk_level(_pick(dump, "risk_level")) or list_row.get("risk_level"),
        "investment_type": _pick(dump, "investment_type") or list_row.get("investment_type"),
        "operation_mode": _pick(dump, "operation_mode") or list_row.get("operation_mode"),
        "term_type": _pick(dump, "term_type") or list_row.get("term_type"),
        "status": _pick(dump, "status") or list_row.get("status"),
        "start_date": parse_date(_pick(dump, "start_date")),
        "end_date": parse_date(_pick(dump, "end_date")),
    }

    shares = parse_shares(dump)

    # 页面未提供份额表格时，如果披露了单一业绩比较基准，则用占位份额代码承载，
    # 并在快照中标记 synthetic_share_code=true，便于事后核对（不虚构份额数量）。
    if not shares:
        benchmark_text = _pick(dump, "benchmark_text")
        if benchmark_text:
            shares = [
                {
                    "share_code": "DEFAULT",
                    "benchmark_text": benchmark_text,
                    "benchmark_reason": _pick(dump, "benchmark_reason"),
                    "synthetic_share_code": True,
                }
            ]

    for share in shares:
        low, high, mid = parse_benchmark(share.get("benchmark_text"))
        share["benchmark_low"] = low
        share["benchmark_high"] = high
        share["benchmark_mid"] = mid

    return fields, shares