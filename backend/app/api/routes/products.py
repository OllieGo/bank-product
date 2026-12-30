"""产品查询接口。"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.services import product_service

router = APIRouter(tags=["products"])


@router.get("/products", summary="产品列表（筛选 + 排序 + 分页）")
async def list_products(
    issuer: str | None = Query(None, description="发行机构，精确匹配"),
    risk_level: str | None = Query(None, description="风险等级，如 R2"),
    investment_type: str | None = Query(None, description="投资性质，如 固定收益类"),
    term_type: str | None = Query(None, description="期限类型"),
    status: str | None = Query(
        None, description="状态筛选，按当前时间与起止日期推算：待售|存续|已结束"
    ),
    keyword: str | None = Query(None, description="产品名称/登记编码/产品代码模糊搜索"),
    sort: str = Query(
        "benchmark_mid_desc",
        description="benchmark_mid_desc|benchmark_mid_asc|start_date_desc|start_date_asc|end_date_desc|end_date_asc|last_fetched_at_desc|last_fetched_at_asc",
    ),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
):
    return await product_service.list_products(
        session,
        issuer=issuer,
        risk_level=risk_level,
        investment_type=investment_type,
        term_type=term_type,
        status=status,
        keyword=keyword,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get("/products/{product_reg_code}", summary="产品详情（含多份额业绩比较基准与原始快照）")
async def get_product(
    product_reg_code: str,
    session: AsyncSession = Depends(get_session),
):
    return await product_service.get_product_detail(session, product_reg_code)