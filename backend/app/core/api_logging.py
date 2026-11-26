"""Persist request metadata for the system API-log screen."""
from __future__ import annotations

import json
import time
from urllib.parse import parse_qsl, urlencode

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.core.security import decode_access_token
from app.models.db.api_log import ApiLog
from app.models.db.user import User

logger = get_logger(__name__)
_SENSITIVE_NAMES = ("authorization", "cookie", "password", "secret", "token", "api_key", "api-key", "apikey")


def _safe_name(name: str) -> bool:
    return not any(part in name.lower() for part in _SENSITIVE_NAMES)


def _redact_payload(value):
    if isinstance(value, dict):
        return {
            str(key): ("***" if not _safe_name(str(key)) else _redact_payload(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_payload(item) for item in value]
    if isinstance(value, str) and value.lower().startswith("bearer "):
        return "***"
    return value


def _operation_type(method: str) -> str:
    return {
        "GET": "查询",
        "POST": "新增/提交",
        "PUT": "更新",
        "PATCH": "更新",
        "DELETE": "删除",
    }.get(method.upper(), "请求")


class ApiLogMiddleware:
    """ASGI middleware that measures through the final streamed response chunk."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET").upper()
        path = scope.get("path", "")
        if (
            not path.startswith("/api/")
            or path.startswith("/api/system/logs")
            or method == "OPTIONS"
        ):
            await self.app(scope, receive, send)
            return

        started = time.perf_counter()
        status_code = 500
        finished = started
        request_body = bytearray()
        response_body = bytearray()
        response_content_type = ""
        error_message = ""

        async def capture_receive():
            message = await receive()
            if message.get("type") == "http.request" and len(request_body) < 65536:
                request_body.extend(message.get("body", b"")[: 65536 - len(request_body)])
            return message

        async def capture_send(message):
            nonlocal status_code, finished, response_content_type
            if message.get("type") == "http.response.start":
                status_code = int(message.get("status", 500))
                response_headers = dict(message.get("headers", []))
                response_content_type = response_headers.get(b"content-type", b"").decode("latin-1")
            await send(message)
            if (
                message.get("type") == "http.response.body"
                and "application/json" in response_content_type
                and len(response_body) < 65536
            ):
                response_body.extend(message.get("body", b"")[: 65536 - len(response_body)])
            if message.get("type") == "http.response.body" and not message.get("more_body", False):
                finished = time.perf_counter()

        try:
            await self.app(scope, capture_receive, capture_send)
        except Exception as exc:  # preserve the original request failure
            error_message = type(exc).__name__
            finished = time.perf_counter()
            raise
        finally:
            await self._persist(
                scope, method, path, status_code, (finished - started) * 1000,
                request_body, bytes(response_body), response_content_type,
                len(response_body) >= 65536, error_message,
            )

    async def _persist(
        self, scope, method, path, status_code, duration_ms, request_body,
        response_body, response_content_type, response_body_truncated, error_message,
    ):
        headers = {
            key.decode("latin-1"): value.decode("latin-1")
            for key, value in scope.get("headers", [])
            if _safe_name(key.decode("latin-1"))
        }
        raw_query = scope.get("query_string", b"").decode("latin-1")
        query = {
            key: value if _safe_name(key) else "***"
            for key, value in parse_qsl(raw_query, keep_blank_values=True)
        }
        path_params = scope.get("path_params") or {}
        route = scope.get("route")
        route_name = getattr(route, "name", "") or ""
        user_agent = headers.get("user-agent", "")
        client = scope.get("client")
        client_ip = client[0] if client else ""
        url = path + (f"?{urlencode(query)}" if query else "")

        request_data = None
        request_body_truncated = len(request_body) >= 65536
        content_type = headers.get("content-type", "")
        if request_body and "application/json" in content_type:
            try:
                request_data = _redact_payload(json.loads(request_body.decode("utf-8")))
            except (UnicodeDecodeError, json.JSONDecodeError):
                request_data = "请求正文不是有效 JSON，未保存。"
        response_data = None
        if response_body and "application/json" in response_content_type:
            try:
                response_data = _redact_payload(json.loads(response_body.decode("utf-8")))
            except (UnicodeDecodeError, json.JSONDecodeError):
                response_data = "响应正文不是有效 JSON，未保存。"

        username = "匿名用户"
        authorization = dict(scope.get("headers", [])).get(b"authorization", b"").decode("latin-1")
        if authorization.lower().startswith("bearer "):
            try:
                subject = decode_access_token(authorization.split(" ", 1)[1]).get("sub")
                if subject:
                    async with AsyncSessionLocal() as session:
                        user = await session.scalar(select(User).where(User.id == int(subject)))
                        if user:
                            username = user.username
            except Exception:
                pass

        # Login has no bearer token; retain its username, while payload redaction masks password.
        if username == "匿名用户" and path.endswith("/auth/login") and isinstance(request_data, dict):
            try:
                username = str(request_data.get("username") or username)[:64]
            except AttributeError:
                pass

        detail = {
            "route": route_name,
            "path_params": {str(key): str(value) for key, value in path_params.items()},
            "query": query,
            "request_headers": headers,
            "request_body": request_data,
            "request_body_truncated": request_body_truncated,
            "response_body": response_data,
            "response_body_truncated": response_body_truncated,
            "client_ip": client_ip,
            "user_agent": user_agent,
            "status_code": status_code,
            "body_note": "JSON 请求与响应正文会记录；密码、令牌、密钥等敏感字段已脱敏。",
        }
        try:
            async with AsyncSessionLocal() as session:
                session.add(ApiLog(
                    username=username,
                    method=method,
                    url=url[:2048],
                    duration_ms=round(max(0, duration_ms), 2),
                    result="成功" if 200 <= status_code < 400 else "失败",
                    operation_type=_operation_type(method),
                    status_code=status_code,
                    detail=detail,
                    error_message=error_message,
                ))
                await session.commit()
        except Exception as exc:  # Logging failures must never change API responses.
            logger.warning("API 日志写入失败 error_type={}", type(exc).__name__)
