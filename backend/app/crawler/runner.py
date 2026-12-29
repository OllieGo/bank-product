"""爬虫任务编排：issuer 驱动 → 列表翻页 → 详情抓取 → 入库 → 快照 → 任务统计。

任务类型：
- LIST_DETAIL：只抓列表页（快速校验页面结构/机构名称是否正确）
- FULL      ：列表 + 详情全量覆盖
- INCREMENT ：列表 + 详情，但跳过 CRAWL_INCREMENTAL_HOURS 内已抓取的产品
- SWEEP     ：按 issuer 表轮询多个机构（机构间冷却、最久未抓优先、抓前校验平台披露主体）
"""

import asyncio
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings as default_settings
from app.core.logging import get_logger
from app.crawler.browser import BrowserSession, CrawlError, InterceptionError
from app.crawler.detail_page import build_detail_url, parse_detail
from app.crawler.list_page import build_list_url, goto_next_page, parse_list_rows
from app.crawler.parser import dump_page
from app.crawler.store import record_issuer_verification, save_snapshot, upsert_product, upsert_shares
from app.db.session import AsyncSessionLocal
from app.models import CrawlTask, Issuer, Product, TaskStatus, TaskType
from app.models.issuer import VerifyStatus

logger = get_logger(__name__)

MAX_ERROR_MESSAGE = 4000
MAX_FAILURE_SAMPLES = 20


@dataclass
class Stats:
    total: int = 0
    success: int = 0
    fail: int = 0
    failures: list[str] = field(default_factory=list)

    def add_failure(self, key: str, reason: str) -> None:
        self.fail += 1
        if len(self.failures) < MAX_FAILURE_SAMPLES:
            self.failures.append(f"{key}: {reason}")

    @property
    def error_message(self) -> str | None:
        if not self.failures:
            return None
        return "; ".join(self.failures)[:MAX_ERROR_MESSAGE]


async def run_crawl_task(task_id: int) -> None:
    """执行一个爬虫任务。异常全部收敛为任务状态，不向调用方抛出。"""
    async with AsyncSessionLocal() as session:
        task = await session.get(CrawlTask, task_id)
        if task is None:
            logger.error("任务 %s 不存在，跳过", task_id)
            return

        params = task.params_json or {}
        stats = Stats()

        task.status = TaskStatus.RUNNING
        task.started_at = datetime.now()
        await session.commit()
        logger.info(
            "任务 %s 开始：type=%s issuer=%s params=%s", task.id, task.task_type, task.issuer, params
        )

        error_msg: str | None = None
        try:
            async with BrowserSession(default_settings) as browser:
                if task.task_type == TaskType.SWEEP:
                    await _sweep_issuers(browser, session, task, stats, params)
                elif task.issuer:
                    await _crawl_list(browser, session, task, stats, task.issuer, params)
                else:
                    raise CrawlError("任务缺少发行机构（issuer）参数")
        except InterceptionError as exc:
            error_msg = f"已中止（命中访问限制）：{exc}"
            logger.error("任务 %s %s", task.id, error_msg)
        except CrawlError as exc:
            error_msg = f"已中止（抓取异常）：{exc}"
            logger.error("任务 %s %s", task.id, error_msg)
        except Exception as exc:  # noqa: BLE001 - 未预期异常也要落到任务状态
            error_msg = f"已中止（未预期异常）：{exc}"
            logger.exception("任务 %s 未预期异常", task.id)

        if error_msg is None:
            if stats.fail == 0:
                status = TaskStatus.SUCCESS
            elif stats.success == 0:
                status = TaskStatus.FAILED
                error_msg = stats.error_message
            else:
                status = TaskStatus.PARTIAL
                error_msg = stats.error_message
        else:
            status = TaskStatus.FAILED

        await _finish(session, task, status, stats, error_msg)
        logger.info(
            "任务 %s 结束：status=%s total=%s success=%s fail=%s",
            task.id,
            status,
            stats.total,
            stats.success,
            stats.fail,
        )


async def _finish(
    session: AsyncSession, task: CrawlTask, status: str, stats: Stats, error_msg: str | None
) -> None:
    task.status = status
    task.finished_at = datetime.now()
    task.total_count = stats.total
    task.success_count = stats.success
    task.fail_count = stats.fail
    task.error_msg = error_msg
    await session.commit()


async def _commit_progress(session: AsyncSession, task: CrawlTask, stats: Stats) -> None:
    task.total_count = stats.total
    task.success_count = stats.success
    task.fail_count = stats.fail
    if stats.failures:
        task.error_msg = stats.error_message
    await session.commit()


# ------------------------------------------------------------------ SWEEP：多机构轮询


async def _sweep_issuers(
    browser: BrowserSession, session: AsyncSession, task: CrawlTask, stats: Stats, params: dict
) -> None:
    """按 issuer 表轮询：最久未抓优先、跳过校验失败的机构、机构之间冷却。"""
    max_issuers = int(params.get("max_issuers") or 5)
    interval_cutoff = datetime.now() - timedelta(hours=default_settings.crawl_issuer_interval_hours)

    issuers = (
        (
            await session.execute(
                select(Issuer)
                .where(Issuer.is_active.is_(True))
                .where(Issuer.verify_status != VerifyStatus.NO_DATA)
                .where(or_(Issuer.last_crawled_at.is_(None), Issuer.last_crawled_at <= interval_cutoff))
                .order_by(Issuer.last_crawled_at.is_(None).desc(), Issuer.last_crawled_at.asc())
                .limit(max_issuers)
            )
        )
        .scalars()
        .all()
    )

    if not issuers:
        logger.info("任务 %s 没有到期的发行机构需要轮询", task.id)
        return

    logger.info("任务 %s 本次轮询机构：%s", task.id, [item.name for item in issuers])

    for index, issuer in enumerate(issuers):
        if index > 0 and default_settings.crawl_issuer_cooldown_sec > 0:
            logger.info("机构间冷却 %s 秒", default_settings.crawl_issuer_cooldown_sec)
            await asyncio.sleep(default_settings.crawl_issuer_cooldown_sec)

        display_name = issuer.platform_name or issuer.name
        rows = await _verify_issuer(browser, session, task, issuer.name, display_name)
        if rows is None:
            continue

        await _crawl_list(browser, session, task, stats, display_name, params, preloaded=rows)
        issuer.last_crawled_at = datetime.now()
        await session.commit()


async def _verify_issuer(
    browser: BrowserSession,
    session: AsyncSession,
    task: CrawlTask,
    issuer_name: str,
    display_name: str,
) -> tuple[dict, list[dict]] | None:
    """抓前校验：用 1 次列表请求确认该名称在平台能查到产品；连续两次空结果判定为 NO_DATA。

    返回 (页面结构, 产品行) 供后续直接复用，避免重复请求。
    """
    for attempt in (1, 2):
        await browser.goto(build_list_url(display_name))
        dump = await dump_page(browser.page)
        list_url = dump.get("url") or build_list_url(display_name)
        await save_snapshot(
            session,
            reg_code=None,
            source_url=list_url,
            dump=dump,
            page_type="LIST",
            task_id=task.id,
        )
        rows = parse_list_rows(dump, display_name)
        if rows:
            await record_issuer_verification(
                session, issuer_name, status=VerifyStatus.OK, platform_name=display_name
            )
            await session.commit()
            logger.info("机构校验通过：%s（%s 行）", issuer_name, len(rows))
            return dump, rows

        if attempt == 1 and default_settings.crawl_issuer_cooldown_sec > 0:
            logger.warning("机构 %s 首查无结果，冷却后复核一次", issuer_name)
            await asyncio.sleep(default_settings.crawl_issuer_cooldown_sec)

    await record_issuer_verification(
        session,
        issuer_name,
        status=VerifyStatus.NO_DATA,
        note="平台连续两次未返回该名称的产品：可能不是平台的披露主体全称（如招商银行 → 招银理财子公司），请核对后修改名称",
    )
    await session.commit()
    logger.warning("机构校验未通过，已标记 NO_DATA：%s", issuer_name)
    stats_note = f"issuer:{issuer_name}: 校验未通过（平台无该名称产品），请核对披露主体全称"
    if not task.error_msg:
        task.error_msg = stats_note
        await session.commit()
    return None


# ------------------------------------------------------------------ 单机构抓取


async def _crawl_list(
    browser: BrowserSession,
    session: AsyncSession,
    task: CrawlTask,
    stats: Stats,
    issuer: str,
    params: dict,
    preloaded: tuple[dict, list[dict]] | None = None,
) -> None:
    max_pages = int(params.get("max_pages") or default_settings.crawl_max_pages)
    max_pages = min(max_pages, default_settings.crawl_max_pages)
    max_products = int(params.get("max_products") or 0)
    risk_filter = (params.get("risk_level") or "").strip().upper() or None
    inv_filter = (params.get("investment_type") or "").strip() or None
    cutoff = datetime.now() - timedelta(hours=default_settings.crawl_incremental_hours)
    incremental = task.task_type in (TaskType.INCREMENT, TaskType.SWEEP) or bool(
        params.get("incremental")
    )

    seen: set[str] = set()
    page_index = 0
    processed = 0  # 本机构本次已处理产品数（SWEEP 下 max_products 按机构计）

    while page_index < max_pages:
        if page_index == 0 and preloaded is not None:
            dump, rows = preloaded
        else:
            if page_index == 0:
                await browser.goto(build_list_url(issuer))
            elif not await goto_next_page(browser):
                logger.info("任务 %s 无更多列表页，翻页结束", task.id)
                break
            dump = await dump_page(browser.page)
            list_url = dump.get("url") or build_list_url(issuer)
            # 先落快照再判断解析结果，页面改版/被拦截时才有原始结构可校准
            await save_snapshot(
                session,
                reg_code=None,
                source_url=list_url,
                dump=dump,
                page_type="LIST",
                task_id=task.id,
            )
            await _save_html(browser, page_index + 1, None)
            rows = parse_list_rows(dump, issuer)

        page_index += 1
        if not rows:
            if page_index == 1:
                raise CrawlError(
                    "列表页未解析到任何产品行：可能页面为「无结果/需精确查询」状态，"
                    "或站点对访问频率做了限制（站点会返回空结果而非报错）。"
                    "请稍后重试并降低 CRAWL_RATE_PER_SEC（如 0.5），"
                    "字段结构变化时可查看 crawl_snapshot 校准解析规则"
                )
            break

        logger.info("任务 %s 第 %s 页解析到 %s 行（机构 %s）", task.id, page_index, len(rows), issuer)

        page_all_fresh = True
        for row in rows:
            if max_products and processed >= max_products:
                logger.info("任务 %s 机构 %s 已达到产品数上限 %s，停止该机构抓取", task.id, issuer, max_products)
                return

            reg_code = row["product_reg_code"]
            if reg_code in seen:
                continue
            seen.add(reg_code)

            if risk_filter and (row.get("risk_level") or "").upper() != risk_filter:
                continue
            if inv_filter and inv_filter not in (row.get("investment_type") or ""):
                continue

            fresh = incremental and await _is_fresh(session, reg_code, cutoff)
            if not fresh:
                page_all_fresh = False
            else:
                logger.info("增量模式跳过 %s（%s 内已抓取）", reg_code, default_settings.crawl_incremental_hours)
                continue

            stats.total += 1
            processed += 1
            try:
                if task.task_type == TaskType.LIST_DETAIL:
                    await _save_list_row(session, row, issuer)
                else:
                    await _crawl_detail(browser, session, row, task.id)
                stats.success += 1
            except InterceptionError:
                raise
            except Exception as exc:  # noqa: BLE001 - 单产品失败不终止整批
                logger.warning("产品 %s 抓取失败：%s", reg_code, exc)
                stats.add_failure(reg_code, str(exc))

            await _commit_progress(session, task, stats)

        # 增量模式：整页产品都已在窗口内抓过 → 不再翻页
        if incremental and rows and page_all_fresh:
            logger.info("任务 %s 第 %s 页全部为近期已抓取产品，停止翻页", task.id, page_index)
            return


async def _is_fresh(session: AsyncSession, reg_code: str, cutoff: datetime) -> bool:
    product = await session.get(Product, reg_code)
    return bool(product and product.last_fetched_at and product.last_fetched_at >= cutoff)


async def _save_list_row(session: AsyncSession, row: dict, issuer: str) -> None:
    fields = {
        "product_reg_code": row.get("product_reg_code"),
        "product_name": row.get("product_name"),
        "issuer": row.get("issuer") or issuer,
        "risk_level": row.get("risk_level"),
        "investment_type": row.get("investment_type"),
        "operation_mode": row.get("operation_mode"),
        "term_type": row.get("term_type"),
        "status": row.get("status"),
    }
    raw = {"page": "LIST", "list_row": {k: v for k, v in row.items() if not k.startswith("_")}}
    await upsert_product(session, fields, build_list_url(issuer), raw)


async def _crawl_detail(
    browser: BrowserSession,
    session: AsyncSession,
    row: dict,
    task_id: int | None = None,
) -> None:
    reg_code = row["product_reg_code"]
    detail_url = build_detail_url(reg_code)

    await browser.goto(detail_url)
    dump = await dump_page(browser.page)
    fields, shares = parse_detail(dump, row)

    raw = {
        "page": "DETAIL",
        "source_url": detail_url,
        "pairs": dump.get("pairs"),
        "list_row": {k: v for k, v in row.items() if not k.startswith("_")},
        "share_count": len(shares),
        "synthetic_share_code": any(share.get("synthetic_share_code") for share in shares),
    }

    await upsert_product(session, fields, detail_url, raw)
    await upsert_shares(session, reg_code, shares)
    await save_snapshot(
        session,
        reg_code=reg_code,
        source_url=detail_url,
        dump=dump,
        page_type="DETAIL",
        task_id=task_id,
    )
    await _save_html(browser, 0, reg_code)


async def _save_html(browser: BrowserSession, page_index: int, reg_code: str | None) -> None:
    """可选：把原始 HTML 落盘，便于页面改版时人工比对（默认关闭）。"""
    if not default_settings.save_html:
        return
    try:
        os.makedirs(default_settings.snapshot_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d%H%M%S")
        suffix = reg_code or f"list-p{page_index}"
        path = os.path.join(default_settings.snapshot_dir, f"{stamp}_{suffix}.html")
        content = await browser.page.content()
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
    except Exception:  # noqa: BLE001 - 落盘失败不影响抓取
        logger.warning("HTML 落盘失败", exc_info=True)