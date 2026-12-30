"""用户服务：登录校验、账号创建与维护、首次启动引导管理员。"""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import ConflictError, ValidationError
from app.core.logging import get_logger
from app.core.password import hash_password, verify_password
from app.models import AppUser

logger = get_logger(__name__)

MIN_PASSWORD_LENGTH = 6


def _normalize(username: str) -> str:
    return (username or "").strip().lower()


def _check_password(password: str) -> None:
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise ValidationError(f"密码长度不能少于 {MIN_PASSWORD_LENGTH} 位")


async def get_by_username(session: AsyncSession, username: str) -> AppUser | None:
    normalized = _normalize(username)
    if not normalized:
        return None
    return await session.scalar(select(AppUser).where(AppUser.username == normalized))


async def count_users(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(AppUser)) or 0


async def create_user(
    session: AsyncSession,
    username: str,
    password: str,
    *,
    display_name: str | None = None,
    is_active: bool = True,
) -> AppUser:
    normalized = _normalize(username)
    if not normalized:
        raise ValidationError("用户名不能为空")
    _check_password(password)
    if await get_by_username(session, normalized) is not None:
        raise ConflictError(f"用户 {normalized} 已存在")

    user = AppUser(
        username=normalized,
        password_hash=hash_password(password),
        display_name=display_name or normalized,
        is_active=is_active,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    logger.info("已创建用户 username=%s", normalized)
    return user


async def authenticate(session: AsyncSession, username: str, password: str) -> AppUser | None:
    """校验账号密码；账号不存在、已停用或密码错误都返回 None。"""
    user = await get_by_username(session, username)
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    user.last_login_at = datetime.now()
    await session.commit()
    return user


async def set_password(session: AsyncSession, username: str, password: str) -> AppUser | None:
    user = await get_by_username(session, username)
    if user is None:
        return None
    _check_password(password)
    user.password_hash = hash_password(password)
    await session.commit()
    await session.refresh(user)
    return user


async def set_active(session: AsyncSession, username: str, active: bool) -> AppUser | None:
    user = await get_by_username(session, username)
    if user is None:
        return None
    user.is_active = active
    await session.commit()
    await session.refresh(user)
    return user


async def ensure_bootstrap_admin(session: AsyncSession) -> None:
    """用户表为空时，用 AUTH_USERNAME / AUTH_PASSWORD 创建首个管理员。

    仅首次启动生效；后续账号维护用 scripts/manage_user.py。
    """
    if await count_users(session) > 0:
        return
    username = settings.auth_username or "admin"
    password = settings.auth_password or ""
    if len(password) < MIN_PASSWORD_LENGTH:
        logger.warning(
            "用户表为空且 AUTH_PASSWORD 长度不足 %s 位，跳过管理员初始化；"
            "请设置 AUTH_PASSWORD 后用 scripts/manage_user.py 创建账号",
            MIN_PASSWORD_LENGTH,
        )
        return
    await create_user(session, username, password, display_name=username)
    logger.warning("用户表为空，已用 AUTH_USERNAME/AUTH_PASSWORD 创建首个管理员：%s", username)
