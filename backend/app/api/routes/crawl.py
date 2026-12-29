"""爬虫任务接口。"""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.schemas.crawl import CrawlTaskCreate
from app.services import crawl_service

router = APIRouter(prefix="/crawl", tags=["crawl"])


@router.post("/tasks", status_code=202, summary="触发抓取任务（串行队列执行）")
async def create_crawl_task(
    payload: CrawlTaskCreate,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    task = await crawl_service.create_task(session, payload)
    worker = getattr(request.app.state, "crawl_worker", None)
    if worker is not None:
        await worker.submit(task.id)
    return {"task_id": task.id, "status": task.status}


@router.get("/tasks", summary="任务列表")
async def list_crawl_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
):
    return await crawl_service.list_tasks(session, page, page_size)


@router.get("/tasks/{task_id}", summary="任务状态与统计")
async def get_crawl_task(task_id: int, session: AsyncSession = Depends(get_session)):
    task = await crawl_service.get_task(session, task_id)
    return crawl_service.serialize_task(task)