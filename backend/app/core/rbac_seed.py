"""RBAC 幂等种子：sys_role / sys_menu / sys_department + 迁移旧 User.role。

启动时 main.py lifespan 调用。幂等策略：查 sys_role 有 admin 则跳过。
"""
from __future__ import annotations

from sqlalchemy import delete, select

from app.core.logging import get_logger
from app.models.db.rbac import (
    Department,
    Menu,
    Role,
    RoleMenu,
    UserRole,
)
from app.models.db.user import User

logger = get_logger(__name__)

_SEED_ROLES = [
    {"code": "admin", "name": "超级管理员", "description": "拥有所有权限", "sort": 1, "data_scope": "all"},
    {"code": "operator", "name": "运营坐席", "description": "日常运营和知识库维护", "sort": 2, "data_scope": "dept"},
    {"code": "engineer", "name": "运维工程师", "description": "充电桩现场运维、工单处理、故障响应", "sort": 3, "data_scope": "dept"},
    {"code": "agent", "name": "知识库管理人员", "description": "只读权限，对话使用", "sort": 4, "data_scope": "self"},
]

_SEED_MENUS = [
 # --- 一级 ---
    {"name": "首页", "path": "/dashboard", "component": "dashboard/index", "icon": "Odometer", "menu_type": "menu", "sort": 1},
    {"name": "会话中心", "path": "/chat", "component": "chat/index", "icon": "ChatDotRound", "menu_type": "menu", "sort": 2},
    {"name": "知识库管理", "path": "/knowledge", "component": "knowledge/index", "icon": "FolderOpened", "menu_type": "menu", "sort": 3},
    {"name": "报价中心", "path": "/quote", "component": "quote/index", "icon": "Document", "menu_type": "menu", "sort": 4},
    {"name": "工单中心", "path": "/ticket", "component": "ticket/index", "icon": "Tickets", "menu_type": "menu", "sort": 5},
    {"name": "运行观测", "path": "/observability", "component": None, "icon": "DataAnalysis", "menu_type": "dir", "sort": 6},
    {"name": "观测总览", "path": "/observability/overview", "component": "observability/Overview", "icon": "Odometer", "menu_type": "menu", "sort": 1, "parent_key": "运行观测"},
    {"name": "RAG检索质量", "path": "/observability/rag", "component": "observability/RagQuality", "icon": "DataAnalysis", "menu_type": "menu", "sort": 2, "parent_key": "运行观测"},
    {"name": "Agent编排", "path": "/observability/agent", "component": "observability/Agent", "icon": "Cpu", "menu_type": "menu", "sort": 3, "parent_key": "运行观测"},
 # --- 系统管理（dir） ---
    {"name": "系统管理", "path": "/system", "component": None, "icon": "Setting", "menu_type": "dir", "sort": 99},
 # --- 系统管理二级 ---
    {"name": "RAG模型配置", "path": "/system/rag", "component": "system/index", "icon": "SetUp", "menu_type": "menu", "sort": 1, "parent_key": "系统管理"},
    {"name": "接口日志", "path": "/system/logs", "component": "system/logs", "icon": "Tickets", "menu_type": "menu", "sort": 2, "parent_key": "系统管理"},
    {"name": "用户管理", "path": "/system/user", "component": "system/user", "icon": "User", "menu_type": "menu", "sort": 3, "parent_key": "系统管理"},
    {"name": "角色管理", "path": "/system/role", "component": "system/role", "icon": "UserFilled", "menu_type": "menu", "sort": 4, "parent_key": "系统管理"},
    {"name": "菜单管理", "path": "/system/menu", "component": "system/menu", "icon": "Menu", "menu_type": "menu", "sort": 5, "parent_key": "系统管理"},
    {"name": "部门管理", "path": "/system/dept", "component": "system/dept", "icon": "OfficeBuilding", "menu_type": "menu", "sort": 6, "parent_key": "系统管理"},
]

_SEED_DEPARTMENTS = [
    {"name": "奥能电源", "code": "ROOT", "sort": 1},
    {"name": "技术研发部", "code": "TECH", "parent_key": "奥能电源", "sort": 1},
    {"name": "产品运营部", "code": "PROD", "parent_key": "奥能电源", "sort": 2},
    {"name": "客户服务部", "code": "CS", "parent_key": "奥能电源", "sort": 3},
    {"name": "售后服务部", "code": "SERVICE", "parent_key": "奥能电源", "sort": 4},
    {"name": "云储聚合", "code": "YUNCHU", "sort": 2},
]

async def seed_rbac(db) -> None:
    """幂等种子化：sys_role / sys_menu / sys_department / 用户-角色迁移 / RoleMenu 补漏。"""
    existing = (await db.scalars(select(Role).where(Role.code == "admin"))).first()
    if not existing:
 # ---- 全量种子化 ----
 # ...（原有代码保留）
        await _full_seed(db)
    else:
        logger.info("RBAC 种子已存在，执行观测菜单迁移 + RoleMenu 补漏")
        await _migrate_observability_menus(db)
        await _repair_role_menus(db)
    await _migrate_user_roles(db)

async def _full_seed(db) -> None:
    """首次启动：全量创建 roles / menus / depts / role_menu。"""
 # ---- Roles ----
    for r in _SEED_ROLES:
        db.add(Role(**r))
    await db.flush()

 # ---- Departments ----
    parent_map: dict[str, Department] = {}
    for d in _SEED_DEPARTMENTS:
        parent_name = d.pop("parent_key", None)
        parent_dept = parent_map.get(parent_name) if parent_name else None
        row = Department(parent_id=parent_dept.id if parent_dept else None, **d)
        db.add(row)
        await db.flush()
        parent_map[d["name"]] = row

 # ---- Menus ----
    name_to_id: dict[str, int] = {}
    for m in _SEED_MENUS:
        parent_key = m.pop("parent_key", None)
        parent_id = name_to_id.get(parent_key) if parent_key else None
        row = Menu(parent_id=parent_id, **m)
        db.add(row)
        await db.flush()
        name_to_id[m["name"]] = row.id

    await _assign_role_menus(db, name_to_id)
    await db.commit()
    logger.info("RBAC 种子化完成 roles={} menus={} depts={}", len(_SEED_ROLES), len(_SEED_MENUS), len(_SEED_DEPARTMENTS))

async def _ensure_grant(db, role_id: int, menu_id: int) -> None:
    """幂等授予角色菜单（已存在则跳过，避免 uq_role_menu 唯一约束冲突）。"""
    exists = await db.scalar(
        select(RoleMenu).where(RoleMenu.role_id == role_id, RoleMenu.menu_id == menu_id)
    )
    if not exists:
        db.add(RoleMenu(role_id=role_id, menu_id=menu_id))


async def _assign_role_menus(db, name_to_id: dict[str, int]) -> None:
    """给内置角色分配菜单（幂等）。"""
    all_menu_ids = list(name_to_id.values())
    admin_only_names = {"用户管理", "角色管理", "菜单管理", "部门管理"}
    engineer_only_names = {"首页", "工单中心", "会话中心"}
    agent_only_names = {"首页", "会话中心", "工单中心"}

    admin_role = (await db.scalars(select(Role).where(Role.code == "admin"))).first()
    operator_role = (await db.scalars(select(Role).where(Role.code == "operator"))).first()
    engineer_role = (await db.scalars(select(Role).where(Role.code == "engineer"))).first()
    agent_role = (await db.scalars(select(Role).where(Role.code == "agent"))).first()

    # admin 全量
    for mid in all_menu_ids:
        await _ensure_grant(db, admin_role.id, mid)
    # operator — 排除系统管理下的 4 项
    operator_mids = [mid for name, mid in name_to_id.items() if name not in admin_only_names]
    for mid in operator_mids:
        await _ensure_grant(db, operator_role.id, mid)
    # engineer — 运维工程师：首页 + 工单中心 + 会话中心（只能处理工单，不能碰系统管理）
    if engineer_role:
        for name, mid in name_to_id.items():
            if name in engineer_only_names:
                await _ensure_grant(db, engineer_role.id, mid)
    # agent — 只读三菜单
    if agent_role:
        for name, mid in name_to_id.items():
            if name in agent_only_names:
                await _ensure_grant(db, agent_role.id, mid)

async def _repair_role_menus(db) -> None:
    """系统已运行但 RoleMenu 可能不全时补漏。"""
    name_to_id = {}
    for m in (await db.scalars(select(Menu))).all():
        name_to_id[m.name] = m.id
    await _assign_role_menus(db, name_to_id)
    await db.commit()
    logger.info("RoleMenu 补漏完成")


async def _migrate_observability_menus(db) -> None:
    """幂等迁移：把旧 /rag-observability 单页菜单升级为「运行观测」目录 + 2 个子菜单。

    - 旧库存在 /rag-observability 行 → 原地升级为目录（保留 id，原有 role_menu 授予自动
      平移到新父路径；非 admin 靠 canAccess 前缀匹配即可访问 2 个子页，无需改 role_menu）。
    - 新旧库均按 path 去重补齐 2 个子菜单行（RAG检索质量、Agent编排）。
    - 历史遗留的「观测总览 /observability/overview」及其 role_menu 关联在迁移前幂等删除。
    """
    # ── 先幂等清理历史遗留的「观测总览」菜单及其 role_menu 关联 ──
    overview_menu = await db.scalar(select(Menu).where(Menu.path == "/observability/overview"))
    if overview_menu is not None:
        from app.models.db.rbac import RoleMenu  # 避免循环 import
        await db.execute(delete(RoleMenu).where(RoleMenu.menu_id == overview_menu.id))
        await db.delete(overview_menu)
        await db.flush()
        logger.info("已清理遗留菜单 /observability/overview")

    children = [
        ("RAG检索质量", "/observability/rag", "observability/RagQuality", "DataAnalysis", 1),
        ("Agent编排", "/observability/agent", "observability/Agent", "Cpu", 2),
    ]
    old = await db.scalar(select(Menu).where(Menu.path == "/rag-observability"))
    parent = await db.scalar(select(Menu).where(Menu.path == "/observability"))
    if old is not None and parent is None:
        # 原地升级旧叶子为目录：保留 id → 已绑定的 role_menu 授予自然平移
        parent = old
        old.name = "运行观测"
        old.path = "/observability"
        old.component = None
        old.icon = "DataAnalysis"
        old.menu_type = "dir"
        old.sort = 6
        await db.flush()
    elif parent is None:
        parent = Menu(
            name="运行观测", path="/observability", component=None,
            icon="DataAnalysis", menu_type="dir", sort=6,
        )
        db.add(parent)
        await db.flush()

    for name, path, component, icon, sort in children:
        exists = await db.scalar(select(Menu).where(Menu.path == path))
        if exists is None:
            db.add(Menu(
                name=name, path=path, component=component, icon=icon,
                menu_type="menu", sort=sort, parent_id=parent.id,
            ))
    await db.commit()
    logger.info("观测菜单迁移完成：运行观测目录 + 2 子项")

async def _migrate_user_roles(db) -> None:
    """把旧 sys_user.role 单字段迁移到 sys_user_role 关联表。"""
    users = (await db.scalars(select(User))).all()
    for u in users:
 # 已在 sys_user_role 里 → 跳过
        existing = await db.scalar(select(UserRole).where(UserRole.user_id == u.id))
        if existing is not None:
            continue
        role = (await db.scalars(select(Role).where(Role.code == (u.role or "operator")))).first()
        if role:
            db.add(UserRole(user_id=u.id, role_id=role.id))
    await db.commit()
