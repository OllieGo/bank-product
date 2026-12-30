"""发行机构种子：向 issuer 表写入需要轮询的机构。

原因：迁移 0002 只从已有 product 行回填机构，空库跑完迁移后 issuer 表为空，
定时调度器没有轮询对象（runner 只取 is_active=true 且非 NO_DATA 的机构）。

用法：
    .\\.venv\\Scripts\\python.exe scripts\\seed_issuers.py                # 写入默认机构清单
    .\\.venv\\Scripts\\python.exe scripts\\seed_issuers.py 招银理财有限责任公司   # 追加/指定机构
"""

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


def main() -> None:
    names = sys.argv[1:] or DEFAULT_ISSUERS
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


if __name__ == "__main__":
    main()
