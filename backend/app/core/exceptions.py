"""统一异常定义与全局异常处理。"""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import ORJSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger
from app.core.response import error

logger = get_logger(__name__)


class BizError(Exception):
    """业务异常：携带 code 与 message，全局处理器转为统一响应。"""

    def __init__(self, message: str = "业务异常", code: int = 4000, status_code: int = 200):
        self.message = message
        self.code = code
        self.status_code = status_code
        super().__init__(message)


class AuthError(BizError):
    def __init__(self, message: str = "未登录或登录已过期"):
        super().__init__(message=message, code=401, status_code=401)


class PermissionError(BizError):
    def __init__(self, message: str = "无操作权限"):
        super().__init__(message=message, code=403, status_code=403)


class NotFoundError(BizError):
    def __init__(self, message: str = "资源不存在"):
        super().__init__(message=message, code=404, status_code=404)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(BizError)
    async def _biz(_: Request, exc: BizError):
        return ORJSONResponse(
            status_code=exc.status_code,
            content=error(message=exc.message, code=exc.code),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        return ORJSONResponse(
            status_code=exc.status_code,
            content=error(message=str(exc.detail), code=exc.status_code),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        msg = "; ".join(
            f"{'/'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
        )
        return ORJSONResponse(
            status_code=422,
            content=error(message=f"参数校验失败: {msg}", code=422),
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        logger.exception("未处理异常: {}", exc)
        return ORJSONResponse(
            status_code=500,
            content=error(message="服务器内部错误", code=500),
        )
