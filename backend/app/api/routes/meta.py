"""筛选项与合规提示接口。"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.services import filter_service

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("/filters", summary="筛选项去重列表 + 排序项 + 合规提示文案")
async def get_filters(session: AsyncSession = Depends(get_session)):
    return await filter_service.get_filters(session)