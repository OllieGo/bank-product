"""定时多机构轮询（默认关闭）。

启用方式：
  ENABLE_SCHEDULER=true
  SCHEDULER_HOURS=2,14          # 只在 2:05、14:05 触发（错峰）；留空则按 SCHEDULER_INTERVAL_HOURS 间隔触发
  SCHEDULER_ISSUERS_PER_TICK=1
  SCHEDULER_MAX_PRODUCTS=8

降频策略：每次只入队 1 个 SWEEP 任务，且每轮只抓 SCHEDULER_ISSUERS_PER_TICK 家机构、
每家最多 SCHEDULER_MAX_PRODUCTS 个产品；轮询对象来自 issuer 表（is_active=true 且校验未失败的机构），
按 last_crawled_at 最久优先，同一机构受 CRAWL_ISSUER_INTERVAL_HOURS 约束不会被频繁重复抓取。
"""

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import settings
from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal
from app.models import TaskType
from app.schemas.crawl import CrawlFilters, CrawlTaskCreate
from app.services import crawl_service

logger = get_logger(__name__)


async def _enqueue_sweep(worker) -> None:
    try:
        async with AsyncSessionLocal() as session:
            task = await crawl_service.create_task(
                session,
                CrawlTaskCreate(
                    task_type=TaskType.SWEEP,
                    filters=CrawlFilters(
                        max_issuers=settings.scheduler_issuers_per_tick,
                        max_products=settings.scheduler_max_products,
                    ),
                ),
            )
        await worker.submit(task.id)
        logger.info("定时多机构轮询任务已入队 id=%s", task.id)
    except Exception:  # noqa: BLE001 - 定时任务失败不能拖垮调度器
        logger.exception("定时多机构轮询任务创建失败")


def start_scheduler(worker) -> AsyncIOScheduler | None:
    if not settings.enable_scheduler:
        return None

    scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")
    hours = settings.scheduler_hour_list
    if hours:
        # 只在这些整点触发（错峰抓取，避开站点访问高峰）
        trigger = CronTrigger(hour=",".join(str(hour) for hour in hours), minute=5)
        schedule_desc = f"每天 {'/'.join(f'{hour}:05' for hour in hours)} 各一轮"
    else:
        trigger = IntervalTrigger(hours=settings.scheduler_interval_hours)
        schedule_desc = f"每 {settings.scheduler_interval_hours} 小时一轮"

    scheduler.add_job(
        _enqueue_sweep,
        trigger=trigger,
        args=[worker],
        id="issuer-sweep",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    logger.info(
        "定时多机构轮询已启动：%s，每轮最多 %s 家机构、每家最多 %s 个产品（对象来自 issuer 表）",
        schedule_desc,
        settings.scheduler_issuers_per_tick,
        settings.scheduler_max_products,
    )
    return scheduler