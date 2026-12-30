"""登录账号维护（直接操作 app_user 表，不依赖服务是否在运行）。

用法：
    python scripts/manage_user.py list
    python scripts/manage_user.py add <用户名> <密码> [展示名]
    python scripts/manage_user.py reset-password <用户名> <新密码>
    python scripts/manage_user.py disable <用户名>
    python scripts/manage_user.py enable <用户名>
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select

from app.core.errors import AppError
from app.db.session import AsyncSessionLocal, engine
from app.models import AppUser
from app.services import user_service


async def _list() -> None:
    async with AsyncSessionLocal() as session:
        users = (await session.execute(select(AppUser).order_by(AppUser.id))).scalars().all()
    if not users:
        print("暂无账号（服务启动时会用 AUTH_USERNAME/AUTH_PASSWORD 初始化首个管理员）")
        return
    for user in users:
        status = "启用" if user.is_active else "停用"
        last = user.last_login_at.strftime("%Y-%m-%d %H:%M:%S") if user.last_login_at else "-"
        print(f"{user.id:>3}  {user.username:<20} {user.display_name or '-':<16} {status}  最近登录 {last}")


async def _run(action: str, args: list[str]) -> None:
    async with AsyncSessionLocal() as session:
        if action == "add":
            user = await user_service.create_user(
                session, args[0], args[1], display_name=args[2] if len(args) > 2 else None
            )
            print(f"已创建用户 {user.username}（id={user.id}）")
        elif action == "reset-password":
            user = await user_service.set_password(session, args[0], args[1])
            print("密码已重置" if user else f"用户 {args[0]} 不存在")
        elif action in {"disable", "enable"}:
            user = await user_service.set_active(session, args[0], action == "enable")
            print(f"已{'启用' if action == 'enable' else '停用'} {args[0]}" if user else f"用户 {args[0]} 不存在")
        else:
            raise SystemExit(__doc__)


async def _main(action: str, args: list[str]) -> None:
    try:
        if action == "list":
            await _list()
        else:
            await _run(action, args)
    finally:
        await engine.dispose()


def main() -> None:
    argv = sys.argv[1:]
    if not argv:
        print(__doc__)
        return
    action, args = argv[0], argv[1:]
    required = {"add": 2, "reset-password": 2, "disable": 1, "enable": 1}
    if action != "list" and action not in required:
        raise SystemExit(__doc__)
    if action in required and len(args) < required[action]:
        raise SystemExit(__doc__)
    try:
        asyncio.run(_main(action, args))
    except AppError as exc:
        raise SystemExit(exc.message) from exc


if __name__ == "__main__":
    main()
