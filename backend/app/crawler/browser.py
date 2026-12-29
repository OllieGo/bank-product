"""Playwright 抓取会话。

合规要求（硬约束）：
- 仅访问公开披露页面，不登录、不逆向加密/签名接口
- 请求速率 1–2 req/s（由 RateLimiter 保证），失败指数退避，最多重试 CRAWL_MAX_RETRY 次
- 命中验证码 / 403 / 429 / 访问频繁提示时立即抛出 InterceptionError 终止任务，不做任何绕过
"""

import asyncio
import os
from datetime import datetime

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.ratelimit import RateLimiter, backoff_seconds

logger = get_logger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)

# 命中任意一条即视为被拦截 → 停止任务（含点选/滑块式人机验证，一律不绕过）
BLOCK_MARKERS = (
    "验证码",
    "人机验证",
    "安全验证",
    "滑块",
    "滑动验证",
    "拖动",
    "点击完成验证",
    "访问过于频繁",
    "访问频繁",
    "请稍后再试",
    "访问受限",
    "非法访问",
    "系统繁忙",
    "拒绝访问",
    "Forbidden",
)

BLOCK_STATUS = (401, 403, 429)


class InterceptionError(Exception):
    """站点返回访问限制或验证码：按合规策略停止，不绕过。"""


class CrawlError(Exception):
    """抓取流程异常（重试耗尽、页面结构无法解析等）。"""


class BrowserSession:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.limiter = RateLimiter(settings.rate_per_sec)
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._consecutive_errors = 0

    @property
    def page(self):
        if self._page is None:
            raise CrawlError("浏览器会话尚未启动")
        return self._page

    async def __aenter__(self) -> "BrowserSession":
        from playwright.async_api import async_playwright

        self._playwright = await async_playwright().start()
        launch_options = {"headless": self.settings.crawl_headless}
        if self.settings.crawl_browser_channel:
            launch_options["channel"] = self.settings.crawl_browser_channel
        self._browser = await self._playwright.chromium.launch(**launch_options)
        self._context = await self._browser.new_context(
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
            user_agent=USER_AGENT,
            viewport={"width": 1440, "height": 900},
        )
        self._page = await self._context.new_page()
        self._page.set_default_timeout(self.settings.crawl_timeout_ms)
        logger.info(
            "浏览器已启动 headless=%s rate=%.1f req/s", self.settings.crawl_headless,
            self.settings.rate_per_sec,
        )
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        for closer in (self._context, self._browser):
            try:
                if closer is not None:
                    await closer.close()
            except Exception:  # noqa: BLE001 - 关闭失败不应影响任务收尾
                logger.warning("关闭浏览器资源失败", exc_info=True)
        if self._playwright is not None:
            try:
                await self._playwright.stop()
            except Exception:  # noqa: BLE001
                logger.warning("停止 Playwright 失败", exc_info=True)

    async def polite_wait(self) -> None:
        """在点击翻页等也产生请求的动作前，统一走限速器。"""
        await self.limiter.wait()

    async def goto(self, url: str):
        """限速 + 重试地打开页面；被拦截时立刻抛出 InterceptionError。"""
        last_error: Exception | None = None
        attempts = max(1, self.settings.crawl_max_retry)

        for attempt in range(1, attempts + 1):
            await self.limiter.wait()
            try:
                response = await self.page.goto(
                    url, wait_until="domcontentloaded", timeout=self.settings.crawl_timeout_ms
                )
                status = response.status if response is not None else None
                if status in BLOCK_STATUS:
                    raise InterceptionError(
                        f"HTTP {status}：站点返回访问限制，已按合规策略停止任务，未尝试绕过"
                    )
                # 等待前端渲染
                try:
                    await self.page.wait_for_load_state("networkidle", timeout=8000)
                except Exception:  # noqa: BLE001 - networkidle 超时不影响解析
                    await self.page.wait_for_timeout(500)

                if self.settings.crawl_page_delay_ms:
                    await self.page.wait_for_timeout(self.settings.crawl_page_delay_ms)

                await self._check_blocked()
                self._consecutive_errors = 0
                return self.page

            except InterceptionError:
                raise
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                self._consecutive_errors += 1
                logger.warning(
                    "请求失败 attempt=%s/%s url=%s err=%s", attempt, attempts, url, exc
                )
                if self._consecutive_errors >= 3:
                    raise CrawlError(
                        f"连续 {self._consecutive_errors} 次请求异常，任务中止：{exc}"
                    ) from exc
                if attempt < attempts:
                    await asyncio.sleep(backoff_seconds(attempt))

        raise CrawlError(f"请求失败（已重试 {attempts} 次）：{url}；最后错误：{last_error}")

    async def _check_blocked(self) -> None:
        try:
            body = await self.page.inner_text("body")
        except Exception:  # noqa: BLE001
            return
        if not body:
            return
        compact = body.strip()
        for marker in BLOCK_MARKERS:
            if marker in compact:
                evidence = await self._capture_evidence(marker)
                message = f"页面命中访问限制提示「{marker}」，已按合规策略停止任务，未尝试绕过"
                if evidence:
                    message += f"（截图存证：{evidence}）"
                raise InterceptionError(message)

    async def _capture_evidence(self, marker: str) -> str | None:
        """拦截现场截图存证（只记录，不做任何验证绕过）。"""
        try:
            directory = os.path.join(self.settings.snapshot_dir, "blocked")
            os.makedirs(directory, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d%H%M%S")
            path = os.path.join(directory, f"{stamp}_{marker}.png")
            await self.page.screenshot(path=path, full_page=False)
            logger.warning("命中拦截「%s」，已截图：%s", marker, path)
            return path
        except Exception:  # noqa: BLE001 - 存证失败不影响停止任务
            logger.warning("拦截截图存证失败", exc_info=True)
            return None