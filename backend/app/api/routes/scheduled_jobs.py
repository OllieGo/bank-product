"""定时任务接口：列表、增删改、立即执行、执行记录。"""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.scheduler import jobs as scheduler_jobs
from app.schemas.scheduled_job import ScheduledJobCreate, ScheduledJobUpdate
from app.services import scheduled_job_service

router = APIRouter(prefix="/scheduled-jobs", tags=["scheduled-jobs"])


def _serialize(job, last_run_status: str | None = None) -> dict:
    return scheduled_job_service.serialize_job(
        job,
        next_run_at=scheduler_jobs.next_run_at(job.id),
        scheduler_enabled=scheduler_jobs.scheduler_enabled(),
        last_run_status=last_run_status,
    )


@router.get("", summary="定时任务列表")
async def list_scheduled_jobs(session: AsyncSession = Depends(get_session)):
    jobs = await scheduled_job_service.list_jobs(session)
    statuses = await scheduled_job_service.last_run_statuses(
        session, [job.last_task_id for job in jobs if job.last_task_id]
    )
    return {
        "items": [_serialize(job, statuses.get(job.last_task_id)) for job in jobs],
        "scheduler_enabled": scheduler_jobs.scheduler_enabled(),
    }


@router.post("", status_code=201, summary="新增定时任务")
async def create_scheduled_job(
    payload: ScheduledJobCreate, session: AsyncSession = Depends(get_session)
):
    job = await scheduled_job_service.create_job(session, payload)
    await scheduler_jobs.reload_jobs()
    return _serialize(job)


@router.get("/{job_id}", summary="定时任务详情")
async def get_scheduled_job(job_id: int, session: AsyncSession = Depends(get_session)):
    job = await scheduled_job_service.get_job(session, job_id)
    return _serialize(job)


@router.patch("/{job_id}", summary="修改定时任务（含启停、频率）")
async def update_scheduled_job(
    job_id: int,
    payload: ScheduledJobUpdate,
    session: AsyncSession = Depends(get_session),
):
    job = await scheduled_job_service.update_job(session, job_id, payload)
    await scheduler_jobs.reload_jobs()
    return _serialize(job)


@router.delete("/{job_id}", status_code=204, summary="删除定时任务")
async def delete_scheduled_job(job_id: int, session: AsyncSession = Depends(get_session)):
    await scheduled_job_service.delete_job(session, job_id)
    await scheduler_jobs.reload_jobs()


@router.post("/{job_id}/run", status_code=202, summary="立即执行一次")
async def run_scheduled_job(
    job_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    job = await scheduled_job_service.get_job(session, job_id)
    worker = getattr(request.app.state, "crawl_worker", None)
    task_id = await scheduled_job_service.run_now(session, job, worker)
    return {"task_id": task_id, "scheduled_job_id": job.id}


@router.get("/{job_id}/runs", summary="该定时任务的执行记录")
async def list_scheduled_job_runs(
    job_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
):
    return await scheduled_job_service.list_runs(session, job_id, page, page_size)
