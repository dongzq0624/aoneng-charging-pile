"""认证相关 schema（与前端 UserInfo / LoginResult 对齐）。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class UserInfo(BaseModel):
    id: int
    username: str
    name: str
    avatar: str = ""
    role: str
    permissions: list[str] = []
    must_change_password: bool = False

    model_config = {"from_attributes": True}


class LoginData(BaseModel):
    token: str
    user: UserInfo


class TokenRefresh(BaseModel):
    token: str


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=64)
