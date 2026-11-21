"""统一响应结构 { code, data, message }。

前端约定：code === 0 或 200 视为成功（见 frontend/src/api/request.ts）。
"""
from __future__ import annotations

from typing import Any, Generic, Optional, TypeVar

from fastapi.responses import ORJSONResponse

T = TypeVar("T")

SUCCESS_CODE = 0
SUCCESS_HTTP = 200


def success(data: Any = None, message: str = "ok", code: int = SUCCESS_CODE) -> dict:
    """成功响应 dict，由 ORJSONResponse 统一序列化。"""
    return {"code": code, "data": data, "message": message}


def error(message: str = "error", code: int = -1, data: Any = None) -> dict:
    return {"code": code, "data": data, "message": message}


class ApiResponse(ORJSONResponse, Generic[T]):
    """带泛型标记的响应类（仅用于 OpenAPI 文档展示，实际返回 dict 即可）。"""

    pass
