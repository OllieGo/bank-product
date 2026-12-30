"""应用配置：全部来自环境变量 / .env，禁止在代码中硬编码数据库密码。"""

from functools import lru_cache
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict

# 合规要求：爬虫请求速率限制在 0.5 ~ 2.0 req/s
MIN_RATE = 0.5
MAX_RATE = 2.0


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # 数据库
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_user: str = "root"
    db_password: str = ""
    db_name: str = "bank_wealth"

    # 爬虫
    crawl_rate_per_sec: float = 1.0
    crawl_max_retry: int = 3
    crawl_timeout_ms: int = 30000
    crawl_headless: bool = True
    # 浏览器通道：留空使用 Playwright 自带 Chromium；也可填 chrome / msedge 复用本机已装浏览器
    crawl_browser_channel: str = ""
    crawl_max_pages: int = 30
    # 页面渲染后的额外等待（毫秒）：站点详情页是前端异步渲染，留出渲染时间更稳
    crawl_page_delay_ms: int = 1500
    # 多机构轮询：机构之间的冷却秒数、同一机构的最小轮询间隔（小时）
    crawl_issuer_cooldown_sec: int = 45
    crawl_issuer_interval_hours: int = 24
    crawl_incremental_hours: int = 24
    snapshot_dir: str = "data/snapshots"
    save_html: bool = False

    # 日志
    log_level: str = "INFO"
    log_file: str = "logs/backend.log"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # 应用内登录（内网私用）：开启后除登录接口与健康检查外全部需要登录
    auth_enabled: bool = True
    # 是否开放自助注册（内网站点默认开放；关掉后只能由 scripts/manage_user.py 创建账号）
    auth_allow_register: bool = True
    # 仅用于 app_user 表为空时初始化首个管理员，后续账号维护用 scripts/manage_user.py
    auth_username: str = "admin"
    auth_password: str = "admin"
    # 会话签名密钥：留空则每次启动随机生成（重启后需重新登录），内网部署建议在 .env 固定
    auth_session_secret: str = ""
    auth_session_max_age_hours: int = 12
    # 会话 Cookie 是否只走 HTTPS；内网 http 访问需保持 False
    auth_cookie_secure: bool = False

    # 定时任务（默认关闭）：每间隔小时数入队一个 SWEEP，每轮只轮询 N 家机构、每家最多 M 个产品（降频）
    enable_scheduler: bool = False
    scheduler_interval_hours: int = 12
    scheduler_issuers_per_tick: int = 1
    scheduler_max_products: int = 8
    # 允许的抓取小时（逗号分隔，本地时间）；配置后改为在这些整点触发，留空则按间隔小时数触发
    scheduler_hours: str = ""

    @property
    def rate_per_sec(self) -> float:
        """把配置速率夹到合规区间内，避免误配置成高频抓取。"""
        return min(max(float(self.crawl_rate_per_sec), MIN_RATE), MAX_RATE)

    @property
    def database_url(self) -> str:
        return (
            f"mysql+aiomysql://{self.db_user}:{quote_plus(self.db_password)}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"
        )

    @property
    def sync_database_url(self) -> str:
        """Alembic 等同步场景使用。"""
        return (
            f"mysql+pymysql://{self.db_user}:{quote_plus(self.db_password)}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"
        )

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def scheduler_hour_list(self) -> list[int]:
        """解析允许抓取的整点列表，非法值忽略。"""
        hours: list[int] = []
        for item in self.scheduler_hours.split(","):
            item = item.strip()
            if not item.isdigit():
                continue
            hour = int(item)
            if 0 <= hour <= 23 and hour not in hours:
                hours.append(hour)
        return sorted(hours)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()