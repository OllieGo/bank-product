"""令牌桶限速 + 指数退避，满足“1–2 请求/秒、失败退避”的合规约束。"""

import asyncio
import random
import time


class RateLimiter:
    """串行保证任意两次请求间隔不小于 1/rate 秒。"""

    def __init__(self, rate_per_sec: float):
        self._interval = 1.0 / max(rate_per_sec, 0.1)
        self._next_at = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            if now < self._next_at:
                await asyncio.sleep(self._next_at - now)
                now = time.monotonic()
            self._next_at = now + self._interval


def backoff_seconds(attempt: int) -> float:
    """2^attempt 秒，附加少量抖动，最多 30 秒。"""
    return min(2 ** attempt, 30) + random.uniform(0, 0.5)