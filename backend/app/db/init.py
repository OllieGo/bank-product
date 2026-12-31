"""建表：按模型元数据幂等创建（不使用迁移版本表）。

语义是"缺表就建、已有表不动"，因此不会记录任何版本号；
后续需要加列/改列时，直接对库执行 ALTER 或重建库即可。
"""

from app.db import models_registry  # noqa: F401  确保全部模型注册到 Base.metadata
from app.db.base import Base
from app.db.session import engine
from app.core.logging import get_logger

logger = get_logger(__name__)


async def create_tables() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("数据库表检查完成（缺失的表已创建）")
