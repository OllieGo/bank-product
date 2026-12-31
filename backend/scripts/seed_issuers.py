"""发行机构种子：先确保表存在，再向 issuer 表写入需要轮询的机构。

背景：issuer 表为空时，定时调度器没有轮询对象（runner 只取 is_active 且非 NO_DATA 的机构），
所以空库首次启动需要写入默认机构清单。

用法：
    .\\.venv\\Scripts\\python.exe scripts\\seed_issuers.py                # 建表 + 写入默认机构清单
    .\\.venv\\Scripts\\python.exe scripts\\seed_issuers.py 招银理财有限责任公司   # 追加/指定机构
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine, text

from app.core.config import settings

# 默认轮询清单（须为平台披露主体全称，如"招商银行"需写成"招银理财有限责任公司"）
DEFAULT_ISSUERS = [
    "招银理财有限责任公司",
    "杭银理财有限责任公司",
    "浙银理财有限责任公司",
    "兴银理财有限责任公司",
]


async def _create_schema() -> None:
    from app.db.init import create_tables
    from app.db.session import engine as async_engine

    await create_tables()
    await async_engine.dispose()


def main() -> None:
    names = sys.argv[1:] or DEFAULT_ISSUERS
    asyncio.run(_create_schema())

    engine = create_engine(settings.sync_database_url, pool_pre_ping=True)
    added, existed = [], []

    with engine.begin() as conn:
        for name in names:
            name = name.strip()
            if not name:
                continue
            exists = conn.execute(
                text("SELECT id FROM issuer WHERE name = :name"), {"name": name}
            ).scalar()
            if exists:
                existed.append(name)
                continue
            conn.execute(
                text("INSERT INTO issuer (name, verify_status, is_active) VALUES (:name, 'UNVERIFIED', 1)"),
                {"name": name},
            )
            added.append(name)

    print(f"新增机构 {len(added)} 个：{', '.join(added) if added else '无'}")
    print(f"已存在 {len(existed)} 个：{', '.join(existed) if existed else '无'}")
    total = engine.connect().execute(text("SELECT COUNT(*) FROM issuer")).scalar()
    print(f"issuer 表现有 {total} 条")
    engine.dispose()


if __name__ == "__main__":
    main()
