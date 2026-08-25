"""
统一异常处理：将内部异常转换为结构化 JSON 错误响应，不暴露堆栈。

异常分类：
  - ParamError       参数错误（400）
  - LLMApiError      LLM 调用失败（502）
  - SearchApiError   搜索工具限流/失败（502）
  - NotFoundError    资源不存在（404）
  - InternalError    其他内部错误（500）
"""
from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    """应用基类异常，所有自定义异常继承自此类。"""
    def __init__(self, code: str, message: str, detail: str | None = None, status_code: int = 400):
        self.code = code
        self.message = message
        self.detail = detail
        self.status_code = status_code
        super().__init__(message)


class ParamError(AppError):
    """参数校验错误。"""
    def __init__(self, message: str, detail: str | None = None):
        super().__init__("PARAM_ERROR", message, detail, status_code=400)


class LLMApiError(AppError):
    """LLM 接口调用失败。"""
    def __init__(self, message: str = "LLM 服务调用失败，请稍后重试", detail: str | None = None):
        super().__init__("LLM_ERROR", message, detail, status_code=502)


class SearchApiError(AppError):
    """搜索工具限流或调用失败。"""
    def __init__(self, message: str = "搜索服务暂不可用，请稍后重试", detail: str | None = None):
        super().__init__("SEARCH_RATE_LIMITED", message, detail, status_code=502)


class NotFoundError(AppError):
    """资源不存在（如 thread_id 无对应会话）。"""
    def __init__(self, message: str = "请求的资源不存在", detail: str | None = None):
        super().__init__("NOT_FOUND", message, detail, status_code=404)


class InternalError(AppError):
    """内部未知错误。"""
    def __init__(self, message: str = "服务内部错误，请稍后重试", detail: str | None = None):
        super().__init__("INTERNAL_ERROR", message, detail, status_code=500)


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    """
    统一异常处理器：将 AppError 转为结构化 JSON 响应。
    不暴露内部堆栈，只返回错误码、友好信息和可选补充说明。
    """
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.code,
            "message": exc.message,
            "detail": exc.detail,
        },
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    兜底异常处理器：捕获所有未处理异常，返回通用错误信息。
    绝对不将原始堆栈暴露给前端。
    """
    return JSONResponse(
        status_code=500,
        content={
            "code": "INTERNAL_ERROR",
            "message": "服务内部错误，请稍后重试",
            "detail": None,
        },
    )
