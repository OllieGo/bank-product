"""定时任务服务：预置、增删改查、立即执行。"""

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.models import ScheduledJob, TaskType
from app.schemas.crawl import CrawlFilters, CrawlTaskCreate
from app.schemas.scheduled_job import ScheduledJobCreate, ScheduledJobUpdate
from app.services import crawl_service

logger = get_logger(__name__)

# 预置 4 条：覆盖"多机构轮询"与三家机构的增量抓取，时间错峰避免排队冲突
PRESET_JOBS: list[dict[str, Any]] = [
    {
        "name": "多机构轮询",
        "task_type": TaskType.SWEEP,
        "issuer": None,
        "filters": {"max_issuers": 1, "max_products": 8},
        "cron_hours": "2,14",
    },
    {
        "name": "招银理财-增量",
        "task_type": TaskType.INCREMENT,
        "issuer": "招银理财有限责任公司",
        "filters": {"max_pages": 3, "max_products": 8},
        "cron_hours": "6",
    },
    {
        "name": "杭银理财-增量",
        "task_type": TaskType.INCREMENT,
        "issuer": "杭银理财有限责任公司",
        "filters": {"max_pages": 3, "max_products": 8},
        "cron_hours": "8",
    },
    {
        "name": "浙银理财-增量",
        "task_type": TaskType.INCREMENT,
        "issuer": "浙银理财有限责任公司",
        "filters": {"max_pages": 3, "max_products": 8},
        "cron_hours": "10",
    },
]


def parse_hours(cron_hours: str | None) -> list[int]:
    """把 "2,14" 解析成 [2, 14]；非法值忽略，全空返回 []。"""
    hours: list[int] = []
    for item in (cron_hours or "").split(","):
        item = item.strip()
        if not item.isdigit():
            continue
        hour = int(item)
        if 0 <= hour <= 23 and hour not in hours:
            hours.append(hour)
    return sorted(hours)


def _normalize_cron(cron_hours: str | None) -> str | None:
    hours = parse_hours(cron_hours)
    return ",".join(str(hour) for hour in hours) if hours else None


def _check_issuer(task_type: str, issuer: str | None) -> str | None:
    name = (issuer or "").strip() or None
    if task_type != TaskType.SWEEP and not name:
        raise ValidationError("非 SWEEP 任务必须填写发行机构全称")
    if name is not None and len(name) < 2:
        raise ValidationError("发行机构名称至少 2 个字符")
    return name


async def ensure_presets(session: AsyncSession) -> None:
    """空表时写入预置定时任务（仅首次）。"""
    total = await session.scalar(select(func.count()).select_from(ScheduledJob)) or 0
    if total:
        return
    for item in PRESET_JOBS:
        session.add(
            ScheduledJob(
                name=item["name"],
                task_type=item["task_type"],
                issuer=item["issuer"],
                filters_json=item["filters"],
                cron_hours=item["cron_hours"],
                interval_hours=12,
                enabled=True,
            )
        )
    await session.commit()
    logger.info("已写入 %s 条预置定时任务", len(PRESET_JOBS))


async def list_jobs(session: AsyncSession) -> list[ScheduledJob]:
    result = await session.execute(select(ScheduledJob).order_by(ScheduledJob.id))
    return list(result.scalars().all())


async def get_job(session: AsyncSession, job_id: int) -> ScheduledJob:
    job = await session.get(ScheduledJob, job_id)
    if job is None:
        raise NotFoundError(f"定时任务 {job_id} 不存在", code="SCHEDULED_JOB_NOT_FOUND")
    return job


async def _check_name(session: AsyncSession, name: str, exclude_id: int | None = None) -> str:
    cleaned = name.strip()
    if not cleaned:
        raise ValidationError("任务名称不能为空")
    existing = await session.scalar(select(ScheduledJob).where(ScheduledJob.name == cleaned))
    if existing is not None and existing.id != exclude_id:
        raise ConflictError(f"定时任务名称「{cleaned}」已存在")
    return cleaned


async def create_job(session: AsyncSession, payload: ScheduledJobCreate) -> ScheduledJob:
    job = ScheduledJob(
        name=await _check_name(session, payload.name),
        task_type=payload.task_type,
        issuer=_check_issuer(payload.task_type, payload.issuer),
        filters_json=payload.filters.model_dump(exclude_none=True) if payload.filters else None,
        cron_hours=_normalize_cron(payload.cron_hours),
        interval_hours=payload.interval_hours,
        enabled=payload.enabled,
    )
    session.add(job)
    await session.commit()
    await session.refresh(job)
    logger.info("定时任务已创建 id=%s name=%s", job.id, job.name)
    return job


async def update_job(
    session: AsyncSession, job_id: int, payload: ScheduledJobUpdate
) -> ScheduledJob:
    job = await get_job(session, job_id)
    data = payload.model_dump(exclude_unset=True)

    if "name" in data and data["name"] is not None:
        job.name = await _check_name(session, data["name"], exclude_id=job.id)
    if "task_type" in data and data["task_type"] is not None:
        job.task_type = data["task_type"]
    if "issuer" in data:
        job.issuer = data["issuer"]
    job.issuer = _check_issuer(job.task_type, job.issuer)
    if "filters" in data:
        filters = data["filters"]
        job.filters_json = filters if isinstance(filters, dict) else None
    if "cron_hours" in data:
        job.cron_hours = _normalize_cron(data["cron_hours"])
    if "interval_hours" in data and data["interval_hours"] is not None:
        job.interval_hours = data["interval_hours"]
    if "enabled" in data and data["enabled"] is not None:
        job.enabled = data["enabled"]

    await session.commit()
    await session.refresh(job)
    logger.info("定时任务已更新 id=%s enabled=%s", job.id, job.enabled)
    return job


async def delete_job(session: AsyncSession, job_id: int) -> None:
    job = await get_job(session, job_id)
    await session.delete(job)
    await session.commit()
    logger.info("定时任务已删除 id=%s name=%s", job_id, job.name)


def build_task_payload(job: ScheduledJob) -> CrawlTaskCreate:
    return CrawlTaskCreate(
        issuer=job.issuer,
        task_type=job.task_type,
        filters=CrawlFilters(**(job.filters_json or {})),
    )


async def run_now(session: AsyncSession, job: ScheduledJob, worker) -> int:
    """立即执行一次，返回产生的 crawl_task id。"""
    if not job.enabled:
        raise ValidationError("定时任务已停用，请先启用再执行")
    task = await crawl_service.create_task(
        session, build_task_payload(job), scheduled_job_id=job.id
    )
    job.last_task_id = task.id
    job.last_run_at = datetime.now()
    await session.commit()
    if worker is not None:
        await worker.submit(task.id)
    return task.id


async def list_runs(
    session: AsyncSession, job_id: int, page: int, page_size: int
) -> dict[str, Any]:
    await get_job(session, job_id)
    return await crawl_service.list_tasks(
        session, page, page_size, scheduled_job_id=job_id
    )


async def last_run_statuses(
    session: AsyncSession, task_ids: list[int]
) -> dict[int, str]:
    """批量取最近一次执行的状态，供列表页展示。"""
    from app.models import CrawlTask

    if not task_ids:
        return {}
    rows = (
        await session.execute(
            select(CrawlTask.id, CrawlTask.status).where(CrawlTask.id.in_(task_ids))
        )
    ).all()
    return {row[0]: row[1] for row in rows}


def serialize_job(
    job: ScheduledJob,
    *,
    next_run_at: str | None = None,
    scheduler_enabled: bool = True,
    last_run_status: str | None = None,
) -> dict[str, Any]:
    def fmt(value: datetime | None) -> str | None:
        return value.strftime("%Y-%m-%d %H:%M:%S") if value else None

    hours = parse_hours(job.cron_hours)
    schedule_text = (
        "每天 " + " / ".join(f"{hour}:05" for hour in hours)
        if hours
        else f"每 {job.interval_hours} 小时"
    )
    return {
        "id": job.id,
        "name": job.name,
        "task_type": job.task_type,
        "issuer": job.issuer,
        "filters": job.filters_json,
        "cron_hours": job.cron_hours,
        "interval_hours": job.interval_hours,
        "schedule_text": schedule_text,
        "enabled": job.enabled,
        "last_task_id": job.last_task_id,
        "last_run_at": fmt(job.last_run_at),
        "last_run_status": last_run_status,
        "next_run_at": next_run_at if job.enabled and scheduler_enabled else None,
        "scheduler_enabled": scheduler_enabled,
    }
