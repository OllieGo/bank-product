"""抓取节奏观测报告（只读，不访问目标站点）。

用本库已有的任务记录与快照反推“当前节奏下多少次请求会被拦”，
不做任何主动压测：只统计我们自己已经发生的请求。

用法：
    .\\.venv\\Scripts\\python.exe scripts\\crawl_pace_report.py
"""

import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine, text

from app.core.config import settings


def main() -> None:
    engine = create_engine(settings.sync_database_url, pool_pre_ping=True)
    with engine.connect() as conn:
        tasks = conn.execute(
            text(
                """
                SELECT id, task_type, status, started_at, finished_at,
                       total_count, success_count, fail_count, error_msg
                FROM crawl_task
                ORDER BY id
                """
            )
        ).mappings().all()

        snap_counts = dict(
            conn.execute(
                text(
                    """
                    SELECT task_id, COUNT(*) AS c
                    FROM crawl_snapshot
                    WHERE task_id IS NOT NULL
                    GROUP BY task_id
                    """
                )
            ).all()
        )

    if not tasks:
        print("暂无任务记录")
        return

    print("=" * 96)
    print("任务明细（requests 由快照数估算：1 次列表 + 每个详情页 1 次）")
    print("=" * 96)
    print(f"{'ID':>3}  {'类型':<12}{'状态':<9}{'开始时间':<20}{'耗时s':>6}{'请求':>5}{'成功':>5}{'失败':>5}  错误摘要")
    prev_start = None
    for row in tasks:
        started = row["started_at"]
        duration = ""
        if started and row["finished_at"]:
            duration = int((row["finished_at"] - started).total_seconds())
        gap = ""
        if prev_start and started:
            gap = int((started - prev_start).total_seconds() // 60)
        requests = snap_counts.get(row["id"])
        requests = requests if requests is not None else (row["total_count"] or 0) + 1
        err = (row["error_msg"] or "").replace("\n", " ")[:34]
        print(
            f"{row['id']:>3}  {row['task_type']:<12}{row['status']:<9}"
            f"{str(started or '-'):<20}{str(duration):>6}{requests:>5}"
            f"{row['success_count'] or 0:>5}{row['fail_count'] or 0:>5}  {err}"
        )
        if gap != "" and gap < 60:
            print(f"      ↳ 距上一个任务 {gap} 分钟")
        prev_start = started or prev_start

    # 按小时聚合：看哪个时段更容易成功
    print()
    print("=" * 96)
    print("按小时聚合（成功/失败次数）")
    print("=" * 96)
    hourly: dict[int, list[int]] = {}
    for row in tasks:
        if not row["started_at"]:
            continue
        hour = row["started_at"].hour
        bucket = hourly.setdefault(hour, [0, 0])
        if row["status"] == "SUCCESS":
            bucket[0] += 1
        elif row["status"] == "FAILED":
            bucket[1] += 1
    for hour in sorted(hourly):
        ok, fail = hourly[hour]
        bar = "█" * ok + "▒" * fail
        print(f"  {hour:02d} 时  成功 {ok} / 失败 {fail}  {bar}")

    # 拦截存证：真实发生拦截的时间点
    blocked_dir = os.path.join(settings.snapshot_dir, "blocked")
    print()
    print("=" * 96)
    print("拦截存证（data/snapshots/blocked）")
    print("=" * 96)
    if not os.path.isdir(blocked_dir):
        print("  暂无拦截截图")
    else:
        files = sorted(os.listdir(blocked_dir))
        if not files:
            print("  暂无拦截截图")
        for name in files:
            path = os.path.join(blocked_dir, name)
            stamp = datetime.fromtimestamp(os.path.getmtime(path))
            print(f"  {stamp:%Y-%m-%d %H:%M:%S}  {name}")

    print()
    print("提示：把“成功任务之间的最小间隔”与“出现拦截时的请求密度”对照，即可估出当前安全节奏；")
    print("      本项目不做主动压测，节奏只根据这些自然产生的记录逐步放宽或收紧。")


if __name__ == "__main__":
    main()