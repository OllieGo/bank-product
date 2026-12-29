"""统一异常与错误码。"""

from typing import Any


class AppError(Exception):
    """业务异常：由全局异常处理器转换为统一 JSON 错误响应。"""

    code = "APP_ERROR"
    status_code = 400
    message = "请求处理失败"

    def __init__(self, message: str | None = None, detail: Any = None, code: str | None = None):
        self.message = message or self.message
        self.detail = detail
        if code:
            self.code = code
        super().__init__(self.message)


class NotFoundError(AppError):
    code = "NOT_FOUND"
    status_code = 404
    message = "资源不存在"


class ConflictError(AppError):
    code = "CONFLICT"
    status_code = 409
    message = "资源状态冲突"


class ValidationError(AppError):
    code = "VALIDATION_ERROR"
    status_code = 422
    message = "参数校验失败"


class CrawlBlockedError(AppError):
    """爬虫命中访问限制：只上报，不做任何绕过。"""

    code = "CRAWL_BLOCKED"
    status_code = 503
    message = "目标站点返回访问限制，已按合规策略停止"