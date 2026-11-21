"""API 依赖注入：DB 会话、当前用户、权限校验。"""
from __future__ import annotations

from typing import Optional

from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AuthError, PermissionError
from app.core.security import decode_access_token, has_permission
from app.models.db.user import User


async def get_current_user(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
) -> User:
    """从 Authorization: Bearer <token> 解析并加载当前用户。"""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AuthError("缺少认证令牌")
    token = authorization.split(" ", 1)[1].strip()
    payload = decode_access_token(token)
    user_id = payload.get("sub")
    if not user_id:
        raise AuthError("令牌无效")
    # 按非主键/主键查询统一用 select + where + scalar_one_or_none（经验教训）
    user = await db.scalar(select(User).where(User.id == int(user_id), User.is_active.is_(True)))
    if not user:
        raise AuthError("用户不存在或已被禁用")
    return user


def require_roles(*roles: str):
    """角色校验依赖工厂：当前用户角色需在白名单内。"""

    async def _checker(user: User = Depends(get_current_user)) -> User:
        if roles and user.role not in roles:
            raise PermissionError("当前角色无权访问")
        return user

    return _checker


def require_permissions(*permissions: str):
    """权限点校验依赖工厂：'*' 表示全部放行。"""

    async def _checker(user: User = Depends(get_current_user)) -> User:
        if not has_permission(user.permissions or [], list(permissions)):
            raise PermissionError("缺少操作权限")
        return user

    return _checker


# 便捷别名：仅需登录
CurrentUser = Depends(get_current_user)
