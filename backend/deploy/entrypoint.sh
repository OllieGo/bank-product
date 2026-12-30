#!/usr/bin/env bash
# 容器启动：等库 → 迁移 → 空库种子 → 起服务
set -euo pipefail

cd /app

echo "[entrypoint] 等待 MySQL 就绪..."
python - <<'PY'
import os
import time

import pymysql

for attempt in range(60):
    try:
        pymysql.connect(
            host=os.getenv("DB_HOST", "127.0.0.1"),
            port=int(os.getenv("DB_PORT", "3306")),
            user=os.getenv("DB_USER", "root"),
            password=os.getenv("DB_PASSWORD", ""),
            database=os.getenv("DB_NAME", "bank_wealth"),
            connect_timeout=3,
        ).close()
        print("[entrypoint] 数据库已就绪")
        break
    except Exception as exc:  # noqa: BLE001 - 启动阶段只做重试
        if attempt == 59:
            raise SystemExit(f"[entrypoint] 数据库连接失败：{exc}")
        time.sleep(2)
PY

echo "[entrypoint] 执行数据库迁移..."
alembic upgrade head

if [ "${SEED_ISSUERS:-true}" = "true" ]; then
  echo "[entrypoint] 写入发行机构种子..."
  python scripts/seed_issuers.py
fi

echo "[entrypoint] 启动后端服务..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
