"""爬虫任务服务：创建任务 + 串行队列 worker + 启动自愈。"""

import asyncio
from datetime import datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.crawler.runner import run_crawl_task
from app.db.session import AsyncSessionLocal
from app.models import CrawlTask, TaskStatus, TaskType
from app.schemas.crawl import CrawlTaskCreate

logger = get_logger(__name__)


class CrawlWorker:
    """单 worker 串行队列：同一时刻只有一个抓取任务，避免并发高频请求。"""

    def __init__(self) -> None:
        self._queue: asyncio.Queue[int] = asyncio.Queue()
        self._task: asyncio.Task | None = None
        self._running = False

    async def start(self) -> None:
        if self._task is None:
            self._running = True
            self._task = asyncio.create_task(self._loop(), name="crawl-worker")
            logger.info("爬虫串行队列已启动")

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def submit(self, task_id: int) -> None:
        await self._queue.put(task_id)
        logger.info("任务 %s 已入队", task_id)

    async def _loop(self) -> None:
        while self._running:
            try:
                task_id = await asyncio.wait_for(self._queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            try:
                await run_crawl_task(task_id)
            except Exception:  # noqa: BLE001 - 单任务异常不能打断队列
                logger.exception("任务 %s 执行异常", task_id)
            finally:
                self._queue.task_done()


_create_lock = asyncio.Lock()


async def create_task(
    session: AsyncSession,
    payload: CrawlTaskCreate,
    scheduled_job_id: int | None = None,
) -> CrawlTask:
    issuer = (payload.issuer or "").strip() or None
    if payload.task_type != TaskType.SWEEP and not issuer:
        raise ValidationError("非 SWEEP 任务必须填写发行机构全称")
    if issuer is not None and len(issuer) < 2:
        raise ValidationError("发行机构名称至少 2 个字符")

    async with _create_lock:
        active = await session.scalar(
            select(CrawlTask).where(CrawlTask.status.in_(TaskStatus.ACTIVE)).limit(1)
        )
        if active is not None:
            raise ConflictError(
                f"已有进行中的任务 #{active.id}，请等待其结束后再触发",
                detail={"task_id": active.id, "status": active.status},
            )

        task = CrawlTask(
            task_type=payload.task_type,
            issuer=issuer,
            scheduled_job_id=scheduled_job_id,
            params_json=payload.filters.model_dump(exclude_none=True) if payload.filters else None,
            status=TaskStatus.PENDING,
        )
        session.add(task)
        await session.commit()
        await session.refresh(task)
        return task


async def get_task(session: AsyncSession, task_id: int) -> CrawlTask:
    task = await session.get(CrawlTask, task_id)
    if task is None:
        raise NotFoundError(f"任务 {task_id} 不存在", code="TASK_NOT_FOUND")
    return task


async def list_tasks(
    session: AsyncSession, page: int, page_size: int, scheduled_job_id: int | None = None
) -> dict[str, Any]:
    from sqlalchemy import func

    conditions = []
    if scheduled_job_id is not None:
        conditions.append(CrawlTask.scheduled_job_id == scheduled_job_id)

    total = (
        await session.scalar(
            select(func.count()).select_from(CrawlTask).where(*conditions) if conditions
            else select(func.count()).select_from(CrawlTask)
        )
        or 0
    )
    rows = (
        (
            await session.execute(
                select(CrawlTask)
                .where(*conditions)
                .order_by(CrawlTask.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return {
        "items": [serialize_task(task) for task in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def serialize_task(task: CrawlTask) -> dict[str, Any]:
    def fmt(value: datetime | None) -> str | None:
        return value.strftime("%Y-%m-%d %H:%M:%S") if value else None

    return {
        "id": task.id,
        "task_type": task.task_type,
        "issuer": task.issuer,
        "scheduled_job_id": task.scheduled_job_id,
        "params_json": task.params_json,
        "status": task.status,
        "started_at": fmt(task.started_at),
        "finished_at": fmt(task.finished_at),
        "total_count": task.total_count or 0,
        "success_count": task.success_count or 0,
        "fail_count": task.fail_count or 0,
        "error_msg": task.error_msg,
        "created_at": fmt(task.created_at),
    }


async def mark_interrupted_tasks() -> int:
    """服务重启时，把遗留的 PENDING/RUNNING 任务标记为失败，避免状态悬挂。"""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            update(CrawlTask)
            .where(CrawlTask.status.in_(TaskStatus.ACTIVE))
            .values(
                status=TaskStatus.FAILED,
                finished_at=datetime.now(),
                error_msg="服务重启，任务被中断（请重新触发）",
            )
        )
        await session.commit()
        count = result.rowcount or 0
    if count:
        logger.warning("已将 %s 个未完成任务标记为失败（服务重启）", count)
    return count