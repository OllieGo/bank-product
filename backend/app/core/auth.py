"""会话与鉴权：会话签名密钥、当前用户读取与全局鉴权依赖。

账号密码比对走 app_user 表（见 app.services.user_service），会话只保存登录标识，
放在签名 Cookie 中，不落库。
"""

import secrets

from fastapi import Request

from app.core.config import settings
from app.core.errors import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)

SESSION_USER_KEY = "auth_user"
SESSION_DISPLAY_KEY = "auth_display"
# 接口文档路径同样要求登录
PROTECTED_DOC_PATHS = frozenset({"/docs", "/redoc", "/openapi.json"})

_RANDOM_SECRET: list[str] = []


class UnauthorizedError(AppError):
    code = "UNAUTHORIZED"
    status_code = 401
    message = "未登录或登录已过期"


def session_secret() -> str:
    """优先使用配置的固定密钥；未配置时随机生成（进程内一致，重启失效）。"""
    if settings.auth_session_secret:
        return settings.auth_session_secret
    if not _RANDOM_SECRET:
        _RANDOM_SECRET.append(secrets.token_urlsafe(32))
        logger.warning("AUTH_SESSION_SECRET 未配置，已生成临时密钥：服务重启后需重新登录")
    return _RANDOM_SECRET[0]


def current_user(request: Request) -> str | None:
    if not settings.auth_enabled:
        return "anonymous"
    return request.session.get(SESSION_USER_KEY) if "session" in request.scope else None


async def require_auth(request: Request) -> str:
    """路由级依赖：未登录直接抛 401，由全局异常处理器转成统一 JSON。"""
    user = current_user(request)
    if not user:
        raise UnauthorizedError()
    return user
