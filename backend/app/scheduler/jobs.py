"""定时调度：按 scheduled_job 表动态注册/重排 APScheduler 任务。

调度开关仍由 ENABLE_SCHEDULER 控制：关闭时不会自动触发，但页面上的
「立即执行」不受影响。数据库中的任务由 /api/scheduled-jobs 增删改，
每次变更后调用 reload_jobs() 重排即可，无需重启。
"""

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import settings
from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal
from app.services import crawl_service, scheduled_job_service

logger = get_logger(__name__)

JOB_ID_PREFIX = "scheduled-job-"

_scheduler: AsyncIOScheduler | None = None
_worker = None


def _job_id(job_id: int) -> str:
    return f"{JOB_ID_PREFIX}{job_id}"


def _build_trigger(job):
    hours = scheduled_job_service.parse_hours(job.cron_hours)
    if hours:
        return CronTrigger(hour=",".join(str(hour) for hour in hours), minute=5), "整点"
    return IntervalTrigger(hours=job.interval_hours), "间隔"


async def _execute(job_id: int) -> None:
    async with AsyncSessionLocal() as session:
        try:
            job = await scheduled_job_service.get_job(session, job_id)
            if not job.enabled:
                logger.info("定时任务 %s 已停用，跳过本次触发", job_id)
                return
            task_id = await scheduled_job_service.run_now(session, job, _worker)
            logger.info("定时任务 %s（%s）已入队任务 #%s", job_id, job.name, task_id)
        except Exception:  # noqa: BLE001 - 单次触发失败不能拖垮调度器
            logger.exception("定时任务 %s 触发失败", job_id)


def scheduler_enabled() -> bool:
    return _scheduler is not None


async def reload_jobs() -> None:
    """清空已注册的定时任务并按库中最新配置重排（增删改、启停后调用）。"""
    if _scheduler is None:
        return
    for job in _scheduler.get_jobs():
        if job.id.startswith(JOB_ID_PREFIX):
            _scheduler.remove_job(job.id)

    async with AsyncSessionLocal() as session:
        jobs = await scheduled_job_service.list_jobs(session)

    count = 0
    for job in jobs:
        if not job.enabled:
            continue
        trigger, kind = _build_trigger(job)
        _scheduler.add_job(
            _execute,
            trigger=trigger,
            args=[job.id],
            id=_job_id(job.id),
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        count += 1
    logger.info("定时任务已重排：启用 %s 条（共 %s 条）", count, len(jobs))


def next_run_at(job_id: int) -> str | None:
    if _scheduler is None:
        return None
    job = _scheduler.get_job(_job_id(job_id))
    if job is None or job.next_run_time is None:
        return None
    return job.next_run_time.strftime("%Y-%m-%d %H:%M:%S")


async def start_scheduler(worker) -> AsyncIOScheduler | None:
    global _scheduler, _worker
    if not settings.enable_scheduler:
        logger.info("定时调度未启用（ENABLE_SCHEDULER=false），定时任务页仍可手动执行")
        return None

    _worker = worker
    _scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")
    _scheduler.start()
    await reload_jobs()
    return _scheduler


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
