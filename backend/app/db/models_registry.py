"""集中导入全部模型，确保 Base.metadata 完整（建表与关系解析都依赖）。"""

from app.models import (  # noqa: F401
    AppUser,
    CrawlSnapshot,
    CrawlTask,
    Issuer,
    Product,
    ProductShare,
    ScheduledJob,
)
