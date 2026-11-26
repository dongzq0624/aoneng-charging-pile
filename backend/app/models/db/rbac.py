"""完整 RBAC 模型：Department / Role / Menu / RoleMenu / UserRole + 知识库权限。

扩展自原 User.role 单字段简化 RBAC，新增多部门 + 多角色 + 菜单树 + 知识库目录级权限。
向后兼容：旧数据 User.role='admin' 等迁移到 sys_role + sys_user_role。
"""
from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.db.base import Base, TimestampMixin


class Department(Base, TimestampMixin):
    """部门树（组织架构）。"""
    __tablename__ = "sys_department"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parent_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sys_department.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=True)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    leader: Mapped[str] = mapped_column(String(64), nullable=True)
    phone: Mapped[str] = mapped_column(String(32), nullable=True)
    email: Mapped[str] = mapped_column(String(128), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Role(Base, TimestampMixin):
    """角色表。"""
    __tablename__ = "sys_role"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)  # admin/operator/agent/custom
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_scope: Mapped[str] = mapped_column(String(16), default="all")  # all/dept/self
    sort: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Menu(Base, TimestampMixin):
    """菜单树（同时作为前端路由和按钮权限的数据源）。"""
    __tablename__ = "sys_menu"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parent_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sys_menu.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    path: Mapped[str] = mapped_column(String(255), nullable=False)  # 前端路由 path
    component: Mapped[str] = mapped_column(String(128), nullable=True)  # 前端组件路径
    icon: Mapped[str] = mapped_column(String(64), nullable=True)
    perms: Mapped[str] = mapped_column(String(128), nullable=True)  # 权限标识 sys:user:add
    menu_type: Mapped[str] = mapped_column(String(8), default="menu")  # dir/menu/btn
    sort: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class RoleMenu(Base):
    """角色-菜单 关联。"""
    __tablename__ = "sys_role_menu"
    __table_args__ = (UniqueConstraint("role_id", "menu_id", name="uq_role_menu"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_id: Mapped[int] = mapped_column(Integer, ForeignKey("sys_role.id", ondelete="CASCADE"))
    menu_id: Mapped[int] = mapped_column(Integer, ForeignKey("sys_menu.id", ondelete="CASCADE"))


class UserRole(Base):
    """用户-角色 关联（支持多角色）。"""
    __tablename__ = "sys_user_role"
    __table_args__ = (UniqueConstraint("user_id", "role_id", name="uq_user_role"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("sys_user.id", ondelete="CASCADE"))
    role_id: Mapped[int] = mapped_column(Integer, ForeignKey("sys_role.id", ondelete="CASCADE"))


class UserDepartment(Base):
    """用户-部门 关联（支持多部门，但通常 1 个）。"""
    __tablename__ = "sys_user_dept"
    __table_args__ = (UniqueConstraint("user_id", "dept_id", name="uq_user_dept"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("sys_user.id", ondelete="CASCADE"))
    dept_id: Mapped[int] = mapped_column(Integer, ForeignKey("sys_department.id", ondelete="CASCADE"))


class RoleCategoryPermission(Base):
    """角色-知识库目录 权限（实现目录级权限隔离）。

    perm 是位运算字段的 JSON: {"view": True, "edit": True, "delete": False, "upload": False}
    目录权限默认继承父目录；角色没有显式配置时走 Role 默认权限（见 security.DEFAULT_KB_PERMS）。
    """
    __tablename__ = "sys_role_kb_category_perm"
    __table_args__ = (UniqueConstraint("role_id", "category_id", name="uq_role_kb_perm"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_id: Mapped[int] = mapped_column(Integer, ForeignKey("sys_role.id", ondelete="CASCADE"))
    category_id: Mapped[int] = mapped_column(Integer, ForeignKey("kb_category.id", ondelete="CASCADE"))
    perm: Mapped[dict] = mapped_column(JSON, nullable=False, default=lambda: {
        "view": True, "edit": False, "delete": False, "upload": False,
    })


# --- 给 User 模型加 dept_id 外键（向后兼容，可空）---
# User 模型在 user.py 中已有 role 字段，这里不修改原表结构避免迁移复杂度
# User→Department 关系通过 sys_user_dept 中间表管理
