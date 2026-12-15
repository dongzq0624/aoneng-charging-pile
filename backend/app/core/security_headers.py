"""安全响应头中间件（N3）。

为所有响应补齐浏览器侧基线防护头：
  - X-Content-Type-Options: 禁止 MIME 嗅探
  - X-Frame-Options: 禁止被任意站点 iframe 嵌套（点击劫持）
  - Referrer-Policy: 仅向同源请求发送完整 Referrer
  - X-XSS-Protection: 关闭遗留 XSS Auditor（现代浏览器建议关闭，避免引入漏洞）
  - Permissions-Policy: 收窄浏览器能力暴露面
  - Strict-Transport-Security: 仅生产环境（HTTPS）下发 HSTS
  - Content-Security-Policy: 仅对 /api/ JSON 接口下发，避免影响 /docs Swagger 内联脚本

纯 ASGI 实现，对流式响应（SSE）同样生效。
"""
from __future__ import annotations

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_BASE_HEADERS = (
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
    (b"x-xss-protection", b"0"),
    (
        b"permissions-policy",
        b"geolocation=(), microphone=(), camera=(), payment=(), usb=(), interest-cohort=()",
    ),
)
# API 响应均为 JSON、不需要加载任何子资源；default-src 'none' 为最严格策略
_API_CSP = (
    b"content-security-policy",
    b"default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
)
_HSTS = (
    b"strict-transport-security",
    b"max-age=31536000; includeSubDomains",
)


class SecurityHeadersMiddleware:
    """ASGI 中间件：在 http.response.start 上注入安全响应头。"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http" or not settings.SECURITY_HEADERS_ENABLED:
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        extra = list(_BASE_HEADERS)
        if path.startswith("/api/"):
            extra.append(_API_CSP)
        if settings.APP_ENV.lower() == "prod":
            extra.append(_HSTS)

        async def send_with_headers(message):
            if message.get("type") == "http.response.start":
                headers = message.setdefault("headers", [])
                existing = {name.lower() for name, _ in headers}
                for name, value in extra:
                    if name not in existing:
                        headers.append((name, value))
            await send(message)

        await self.app(scope, receive, send_with_headers)
