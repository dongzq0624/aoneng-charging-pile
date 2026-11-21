"""安全：密码哈希、JWT 签发/校验、RBAC 角色定义。

说明：JWT 用 PyJWT（Python 3.13 兼容性优于 python-jose）；
密码用 bcrypt（passlib 的底层实现，更稳定）。API 语义保持一致。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import bcrypt
import jwt
from jwt import PyJWTError as JWTError

from app.core.config import settings
from app.core.exceptions import AuthError

# ---- RBAC 三级角色（与前端 role: admin / operator / agent 对齐）----
ROLE_ADMIN = "admin"
ROLE_OPERATOR = "operator"  # 运营坐席
ROLE_AGENT = "agent"        # AI 智能体/只读

ROLE_HIERARCHY = {ROLE_ADMIN: 3, ROLE_OPERATOR: 2, ROLE_AGENT: 1}

ALL_PERMISSIONS = ["*"]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(subject: str | int, extra: Optional[dict] = None) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload: dict[str, Any] = {"sub": str(subject), "exp": expire}
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError as e:
        raise AuthError("令牌无效或已过期") from e


def role_ge(user_role: str, required_role: str) -> bool:
    """角色层级判断：admin > operator > agent。"""
    return ROLE_HIERARCHY.get(user_role, 0) >= ROLE_HIERARCHY.get(required_role, 0)


def has_permission(user_permissions: list[str], required: list[str]) -> bool:
    """权限校验：'*' 表示全部权限。"""
    if not required or "*" in user_permissions:
        return True
    return any(p in user_permissions for p in required)
