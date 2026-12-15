"""用户 / 角色 ORM 模型（与前端 UserInfo 对齐）。"""
from __future__ import annotations

from sqlalchemy import Boolean, Integer, String, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.db.base import Base, TimestampMixin

class User(Base, TimestampMixin):
    __tablename__ = "sys_user"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    avatar: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
 # RBAC 三级角色: admin / operator / agent
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="operator")
    permissions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # 首登强制改密标记：使用默认/种子密码创建的账号置 True，改密成功后清零（R1）
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "username": self.username,
            "name": self.name,
            "avatar": self.avatar,
            "role": self.role,
            "permissions": self.permissions or [],
            "must_change_password": self.must_change_password,
        }
