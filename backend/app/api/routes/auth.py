"""应用内登录接口：账号密码来自 app_user 表。"""

import re

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import SESSION_DISPLAY_KEY, SESSION_USER_KEY, UnauthorizedError
from app.core.config import settings
from app.core.errors import AppError, ValidationError
from app.core.logging import get_logger
from app.db.session import get_session
from app.services import user_service

logger = get_logger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")


class RegisterDisabledError(AppError):
    code = "REGISTER_DISABLED"
    status_code = 403
    message = "站点未开放自助注册，请联系管理员创建账号"


class LoginPayload(BaseModel):
    username: str = Field(default="", max_length=64)
    password: str = Field(default="", max_length=256)


class RegisterPayload(BaseModel):
    username: str = Field(default="", max_length=64)
    password: str = Field(default="", max_length=256)
    display_name: str | None = Field(default=None, max_length=64)


def _session_info(request: Request) -> dict:
    username = request.session.get(SESSION_USER_KEY)
    display = request.session.get(SESSION_DISPLAY_KEY)
    return {
        "authenticated": bool(username) or not settings.auth_enabled,
        "username": username or ("anonymous" if not settings.auth_enabled else None),
        "display_name": display or username or ("anonymous" if not settings.auth_enabled else None),
        "auth_enabled": settings.auth_enabled,
    }


@router.post("/login", summary="登录")
async def login(
    payload: LoginPayload,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    if not settings.auth_enabled:
        return _session_info(request)

    user = await user_service.authenticate(session, payload.username, payload.password)
    if user is None:
        logger.warning("登录失败 username=%s", payload.username or "(空)")
        raise UnauthorizedError("用户名或密码错误")

    request.session[SESSION_USER_KEY] = user.username
    request.session[SESSION_DISPLAY_KEY] = user.display_name or user.username
    logger.info("登录成功 username=%s", user.username)
    return _session_info(request)


@router.post("/register", status_code=201, summary="注册账号")
async def register(
    payload: RegisterPayload,
    session: AsyncSession = Depends(get_session),
):
    if not settings.auth_enabled:
        raise ValidationError("当前未启用登录，无需注册")
    if not settings.auth_allow_register:
        raise RegisterDisabledError()

    username = (payload.username or "").strip()
    if not USERNAME_PATTERN.match(username):
        raise ValidationError("用户名需 3-32 位，仅限字母、数字、下划线、点、短横线")

    user = await user_service.create_user(
        session,
        username,
        payload.password,
        display_name=(payload.display_name or "").strip() or username,
    )
    logger.info("注册成功 username=%s", user.username)
    return {
        "username": user.username,
        "display_name": user.display_name,
        "message": "注册成功，请登录",
    }


@router.post("/logout", summary="登出")
async def logout(request: Request):
    request.session.clear()
    return {"authenticated": False, "username": None, "display_name": None, "auth_enabled": settings.auth_enabled}


@router.get("/me", summary="当前登录状态")
async def me(request: Request):
    return _session_info(request)
