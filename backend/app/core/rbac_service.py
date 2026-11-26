"""RBAC 权限服务：统一封装角色/菜单/知识库目录 权限判断。

设计原则：
1. admin 角色自动拥有所有权限（短路判断，不查 DB）
2. 目录权限沿父链继承（角色对某目录没显式配置 → 继承父目录 → 直到根目录 → 走默认）
3. 向后兼容旧 User.role 单字段：启动时 sys_role 表必然存在 admin/operator/agent 三条种子
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.core.logging import get_logger
from app.core.security import ROLE_ADMIN, ROLE_AGENT, ROLE_OPERATOR
from app.models.db.rbac import (
    Role,
    RoleCategoryPermission,
    UserRole,
)
from app.models.db.knowledge import KnowledgeCategory

logger = get_logger(__name__)

# 知识库目录级默认权限（角色没显式配置时使用）
DEFAULT_KB_PERMS: dict[str, dict[str, bool]] = {
    ROLE_ADMIN: {"view": True, "edit": True, "delete": True, "upload": True},
    ROLE_OPERATOR: {"view": True, "edit": True, "delete": False, "upload": True},
    ROLE_AGENT: {"view": True, "edit": False, "delete": False, "upload": False},
}
DEFAULT_KB_PERMS["custom"] = {"view": True, "edit": False, "delete": False, "upload": False}


async def get_user_roles(user_id: int, db: Any) -> list[Role]:
    """查用户的所有角色（优先 sys_user_role，回退 User.role 单字段兼容旧数据）。"""
    roles = (await db.scalars(
        select(Role)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id, Role.is_active.is_(True))
    )).all()
    if roles:
        return list(roles)

    # 回退：查 User.role 单字段对应的 sys_role
    from app.models.db.user import User

    user = await db.get(User, user_id)
    if user and user.role:
        fallback = (await db.scalars(
            select(Role).where(Role.code == user.role, Role.is_active.is_(True))
        )).first()
        if fallback:
            # 自动写入 sys_user_role 避免下次回退
            db.add(UserRole(user_id=user.id, role_id=fallback.id))
            await db.commit()
            return [fallback]
    return []


async def _collect_category_ancestors(category_id: int | None, db: Any) -> list[int]:
    """沿父链往上收集所有祖先 category_id（用于权限继承）。"""
    chain: list[int] = []
    cur = category_id
    while cur is not None:
        row = await db.get(KnowledgeCategory, cur)
        if row is None:
            break
        chain.append(row.id)
        cur = row.parent_id
    return chain


async def get_category_permissions(
    user_id: int,
    category_id: int | None,
    db: Any,
) -> dict[str, bool]:
    """获取用户对某个知识库目录的权限（view/edit/delete/upload）。

    逻辑：
    1. admin 角色 → 全 True
    2. 查用户所有角色的显式配置 + 沿父目录继承
    3. 都没配置 → 走 DEFAULT_KB_PERMS[role.code]
    """
    roles = await get_user_roles(user_id, db)
    if not roles:
        return DEFAULT_KB_PERMS["custom"].copy()

    # admin 短路
    if any(r.code == ROLE_ADMIN for r in roles):
        return {"view": True, "edit": True, "delete": True, "upload": True}

    # 沿父目录链收集所有需检查的 category_id（自身在前，祖先在后）
    category_chain = await _collect_category_ancestors(category_id, db) if category_id else []

    # 合并所有角色的权限（OR 语义：任一角色允许即可）
    merged: dict[str, bool] = {"view": False, "edit": False, "delete": False, "upload": False}

    for role in roles:
        role_perm = None

        # 1. 沿目录链从近到远找显式配置
        for cid in category_chain:
            perm = await db.scalar(
                select(RoleCategoryPermission).where(
                    RoleCategoryPermission.role_id == role.id,
                    RoleCategoryPermission.category_id == cid,
                )
            )
            if perm is not None:
                role_perm = perm.perm
                break

        # 2. 没显式配置 → 走该角色的默认
        if role_perm is None:
            role_perm = DEFAULT_KB_PERMS.get(role.code, DEFAULT_KB_PERMS["custom"])

        for k in merged:
            merged[k] = merged[k] or bool(role_perm.get(k, False))

    return merged


async def can_user_access_category(
    user_id: int,
    category_id: int | None,
    db: Any,
    action: str = "view",
) -> bool:
    """便捷方法：判断用户是否可对某目录执行某操作（view/edit/delete/upload）。"""
    perms = await get_category_permissions(user_id, category_id, db)
    return perms.get(action, False)


async def filter_visible_categories(
    user_id: int,
    db: Any,
) -> set[int]:
    """返回用户可见的所有 category_id 集合（前端目录树过滤 + 后端 list 过滤）。"""
    roles = await get_user_roles(user_id, db)
    if any(r.code == ROLE_ADMIN for r in roles):
        # admin 能看全部
        all_ids = (await db.scalars(select(KnowledgeCategory.id))).all()
        return set(all_ids)

    visible: set[int] = set()
    all_cats = (await db.scalars(select(KnowledgeCategory))).all()

    for cat in all_cats:
        perms = await get_category_permissions(user_id, cat.id, db)
        if perms.get("view", False):
            visible.add(cat.id)
            # 子目录自动继承可见（如果用户能看父目录，父目录树下所有子目录也应可见）
            # —— 这里不自动扩，因为子目录权限可能被显式收紧；前端树展开时逐个查

    return visible
