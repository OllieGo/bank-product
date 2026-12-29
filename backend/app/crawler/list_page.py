"""列表页解析与翻页。

列表页 URL 形如：
  https://xinxipilu.chinawealth.com.cn/queryMenu/prodType?cpmc=&fxjg={发行机构}&cpdjbm=
"""

import re
from urllib.parse import quote

from app.core.logging import get_logger
from app.core.notices import LIST_URL_TEMPLATE
from app.crawler.browser import InterceptionError
from app.crawler.parser import (
    LIST_HEADER_ALIASES,
    REG_CODE_RE,
    clean_value,
    match_headers,
    normalize_risk_level,
)

logger = get_logger(__name__)

_LIST_FIELDS = (
    "product_name",
    "product_reg_code",
    "issuer",
    "risk_level",
    "investment_type",
    "operation_mode",
    "term_type",
    "status",
)


def build_list_url(issuer: str) -> str:
    return LIST_URL_TEMPLATE.format(issuer=quote(issuer))


def _extract_reg_code(text: str | None) -> str | None:
    if not text:
        return None
    match = REG_CODE_RE.search(text)
    return match.group(0) if match else None


def _extract_reg_code_from_links(links: list[str]) -> str | None:
    for link in links:
        match = re.search(r"prodRegCode=([A-Za-z0-9]+)", link or "")
        if match:
            return match.group(1)
    return None


def parse_list_rows(dump: dict, issuer: str) -> list[dict]:
    """从页面结构里找到“产品列表”表格并逐行抽取；一行都解析不出则返回空列表。"""
    for table in dump.get("tables") or []:
        mapping = match_headers(table.get("headers") or [], LIST_HEADER_ALIASES)
        if "product_name" not in mapping or "product_reg_code" not in mapping:
            continue

        rows: list[dict] = []
        for raw_row in table.get("rows") or []:
            cells = raw_row.get("cells") or []

            def cell(field: str) -> str | None:
                index = mapping.get(field)
                if index is None or index >= len(cells):
                    return None
                return clean_value(cells[index])

            name = cell("product_name")
            reg_code = _extract_reg_code(cell("product_reg_code")) or _extract_reg_code_from_links(
                raw_row.get("links") or []
            )
            if not name or not reg_code:
                continue

            rows.append(
                {
                    "product_name": name,
                    "product_reg_code": reg_code,
                    "issuer": cell("issuer") or issuer,
                    "risk_level": normalize_risk_level(cell("risk_level")),
                    "investment_type": cell("investment_type"),
                    "operation_mode": cell("operation_mode"),
                    "term_type": cell("term_type"),
                    "status": cell("status"),
                    "_risk_level_raw": cell("risk_level"),
                }
            )

        if rows:
            logger.info("列表页解析到 %s 行产品", len(rows))
            return rows

    return []


_NEXT_SELECTORS = (
    "a.next",
    "li.next a",
    ".pagination .next",
    ".el-pagination .btn-next",
    "[title='下一页']",
    "button.next",
)


async def goto_next_page(browser) -> bool:
    """点击“下一页”；没有可用翻页控件或已禁用时返回 False。"""
    page = browser.page
    candidates = [page.locator(selector) for selector in _NEXT_SELECTORS]
    candidates.append(page.get_by_text("下一页", exact=True))

    for locator in candidates:
        try:
            if await locator.count() == 0:
                continue
            element = locator.first
            if not await element.is_visible():
                continue
            if await element.get_attribute("disabled") is not None:
                return False
            classes = await element.get_attribute("class") or ""
            if "disabled" in classes:
                return False

            await browser.polite_wait()
            await element.click()
            try:
                await page.wait_for_load_state("networkidle", timeout=8000)
            except Exception:  # noqa: BLE001 - 等待超时后按已渲染内容继续解析
                await page.wait_for_timeout(800)
            return True
        except InterceptionError:
            raise
        except Exception:  # noqa: BLE001 - 该选择器不可用，换下一个
            continue

    return False