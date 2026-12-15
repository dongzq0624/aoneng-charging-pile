"""认证接口：登录、当前用户信息、退出登录。

与前端契约对齐：
  POST /api/auth/login   → { token, user }
  GET  /api/auth/me      → UserInfo
  POST /api/auth/logout  → ok
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.exceptions import AuthError, BizError
from app.core.response import success
from app.core.security import create_access_token, hash_password, verify_password
from app.models.db.user import User
from app.models.schemas.auth import ChangePasswordRequest, LoginRequest, LoginData

router = APIRouter(prefix="/auth", tags=["认证"])

@router.post("/login")
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):
 # 按非主键字段查询：select + where + scalar_one_or_none（经验教训，勿用 get）
    user = await db.scalar(
        select(User).where(User.username == payload.username, User.is_active.is_(True))
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise AuthError("账号或密码错误")

    token = create_access_token(user.id, extra={"role": user.role, "username": user.username})
    data = LoginData(token=token, user=user.to_dict()).model_dump()
    return success(data=data)

@router.get("/me")
async def me(user: User = Depends(get_current_user)):
    return success(data=user.to_dict())

@router.post("/logout")
async def logout(user: User = Depends(get_current_user)):
 # JWT 无状态：前端清除本地 token 即可；如需服务端黑名单可在此写入 Redis
    return success(message="已退出登录")


@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """修改当前用户密码；校验旧密码，成功后清除首登强制改密标记。"""
    if not verify_password(payload.old_password, user.password_hash):
        raise AuthError("原密码错误")
    if payload.old_password == payload.new_password:
        raise BizError("新密码不能与原密码相同", code=4000, status_code=400)
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    await db.commit()
    return success(message="密码修改成功")
