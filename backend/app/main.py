"""FastAPI 应用装配：路由、异常、CORS、前端静态托管。"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app import __version__
from app.api.routes import auth, crawl, health, meta, products, scheduled_jobs
from app.core.auth import PROTECTED_DOC_PATHS, current_user, require_auth, session_secret
from app.core.config import settings
from app.core.errors import AppError
from app.core.logging import get_logger, setup_logging
from app.db.init import create_tables
from app.db.session import AsyncSessionLocal, engine
from app.scheduler import jobs as scheduler_jobs
from app.services import scheduled_job_service, user_service
from app.services.crawl_service import CrawlWorker, mark_interrupted_tasks

setup_logging()
logger = get_logger(__name__)

API_PREFIX = "/api"
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_tables()
    await mark_interrupted_tasks()
    async with AsyncSessionLocal() as session:
        await user_service.ensure_bootstrap_admin(session)
        await scheduled_job_service.ensure_presets(session)
    worker = CrawlWorker()
    await worker.start()
    app.state.crawl_worker = worker
    await scheduler_jobs.start_scheduler(worker)
    logger.info("服务启动完成 version=%s", __version__)
    try:
        yield
    finally:
        scheduler_jobs.shutdown_scheduler()
        await worker.stop()
        await engine.dispose()
        logger.info("服务已关闭")


app = FastAPI(
    title="银行理财 R2 固收产品本地查询",
    description=(
        "本地个人研究用途：采集中国理财网信息披露平台公开披露页面，"
        "业绩比较基准不是预期收益率，不构成收益承诺。"
    ),
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 顺序说明：后添加的中间件更靠外层。SessionMiddleware 必须晚于下面的文档守卫，
# 否则守卫读取 request.session 时 Cookie 尚未解析。
@app.middleware("http")
async def guard_docs(request: Request, call_next):
    """接口文档同样要求登录，避免未登录访问 /docs、/openapi.json。"""
    if settings.auth_enabled and request.url.path in PROTECTED_DOC_PATHS:
        if not current_user(request):
            return JSONResponse(
                status_code=401,
                content={"code": "UNAUTHORIZED", "message": "未登录或登录已过期", "detail": None},
            )
    return await call_next(request)


app.add_middleware(
    SessionMiddleware,
    secret_key=session_secret(),
    session_cookie="bank_product_session",
    max_age=settings.auth_session_max_age_hours * 3600,
    same_site="lax",
    https_only=settings.auth_cookie_secure,
)


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.code, "message": exc.message, "detail": exc.detail},
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"code": "VALIDATION_ERROR", "message": "参数校验失败", "detail": exc.errors()},
    )


auth_guard = [Depends(require_auth)]

app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(products.router, prefix=API_PREFIX, dependencies=auth_guard)
app.include_router(crawl.router, prefix=API_PREFIX, dependencies=auth_guard)
app.include_router(scheduled_jobs.router, prefix=API_PREFIX, dependencies=auth_guard)
app.include_router(meta.router, prefix=API_PREFIX, dependencies=auth_guard)
app.include_router(health.router, prefix=API_PREFIX)


if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str) -> FileResponse:
        """前端 history 路由回退到 index.html。"""
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        index_file = FRONTEND_DIST / "index.html"
        if not index_file.is_file():
            raise HTTPException(status_code=404, detail="前端未构建")
        return FileResponse(index_file)

else:

    @app.get("/", include_in_schema=False)
    async def root() -> dict:
        return {
            "name": "银行理财 R2 固收产品本地查询",
            "version": __version__,
            "docs": "/docs",
            "hint": "前端未构建：cd frontend && npm install && npm run dev（开发）或 npm run build（由后端托管）",
        }