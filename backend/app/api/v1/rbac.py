"""RBAC 管理 API：用户/角色/菜单/部门 + 知识库目录权限配置。

权限拦截: require_roles("admin") —— 所有 RBAC 写操作仅 admin 可做。
读操作（GET /rbac/me/menus /rbac/me/kb_perms）登录即可，返回当前用户可见内容。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import require_roles
from app.core.database import AsyncSessionLocal, get_db
from app.core.rbac_seed import seed_rbac
from app.core.rbac_service import (
    get_category_permissions,
    get_user_roles,
)
from app.models.db.rbac import (
    Department,
    Menu,
    Role,
    RoleCategoryPermission,
    RoleMenu,
    UserDepartment,
    UserRole,
)
from app.models.db.user import User

router = APIRouter(prefix="/rbac", tags=["RBAC 权限管理"])

# ---------- 当前用户自身信息（登录态查询用）----------

@router.get("/me/roles")
async def me_roles(user: User = Depends(require_roles("agent", "operator", "admin")), db=Depends(get_db)):
    roles = await get_user_roles(user.id, db)
    return {"code": 0, "data": [{"id": r.id, "code": r.code, "name": r.name} for r in roles]}

@router.get("/me/menus")
async def me_menus(user: User = Depends(require_roles("agent", "operator", "admin")), db=Depends(get_db)):
    """当前用户可见菜单树（根据角色过滤）。"""
    roles = await get_user_roles(user.id, db)
    role_ids = [r.id for r in roles]
    if not role_ids:
        return {"code": 0, "data": []}
 # admin 看全部
    if any(r.code == "admin" for r in roles):
        menus = (await db.scalars(select(Menu).where(Menu.is_active.is_(True)).order_by(Menu.sort))).all()
    else:
        menu_ids = (await db.scalars(
            select(Menu.id).join(RoleMenu).where(RoleMenu.role_id.in_(role_ids), Menu.is_active.is_(True))
        )).all()
        menus = (await db.scalars(
            select(Menu).where(Menu.id.in_(menu_ids)).order_by(Menu.sort)
        )).all()
    return {"code": 0, "data": _build_menu_tree(menus)}

@router.get("/me/kb_perms")
async def me_kb_perms(user: User = Depends(require_roles("agent", "operator", "admin")), db=Depends(get_db)):
    """当前用户可见的知识库目录 + 对每个目录的权限。"""
    from app.models.db.knowledge import KnowledgeCategory

    cats = (await db.scalars(select(KnowledgeCategory).order_by(KnowledgeCategory.sort))).all()
    result = []
    for cat in cats:
        perms = await get_category_permissions(user.id, cat.id, db)
        if perms.get("view"):
            result.append({"category_id": cat.id, "name": cat.name, "parent_id": cat.parent_id, "perms": perms})
    return {"code": 0, "data": result}

# ---------- 用户管理 ----------

class UserRolesUpdate(BaseModel):
    role_ids: list[int] = Field(..., min_length=1, description="角色 ID 列表")

class UserCreate(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    name: str = Field(default="", max_length=64)
    password: str = Field(..., min_length=6, max_length=64)
    role: str = Field(default="operator", pattern="^(admin|operator|engineer|agent)$")
    dept_ids: list[int] = Field(default_factory=list)
    is_active: bool = True

class UserUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=64)
    role: str | None = Field(default=None, pattern="^(admin|operator|engineer|agent)$")
    password: str | None = Field(default=None, min_length=6, max_length=64)
    dept_ids: list[int] | None = None
    is_active: bool | None = None

@router.get("/users")
async def list_users(
    dept_id: int | None = Query(None, description="部门 ID 过滤"),
    role: str | None = Query(None, description="角色 code 过滤"),
    user: User = Depends(require_roles("admin")),
    db=Depends(get_db),
):
    from app.models.db.rbac import UserDepartment, Department

    stmt = select(User).order_by(User.id)
    if dept_id:
        stmt = stmt.join(UserDepartment, UserDepartment.user_id == User.id).where(
            UserDepartment.dept_id == dept_id
        )
    if role:
        stmt = stmt.where(User.role == role)

    rows = (await db.scalars(stmt)).all()

 # 批量查用户所属部门（避免 N+1）
    uids = [u.id for u in rows]
    dept_map: dict[int, list[dict]] = {uid: [] for uid in uids}
    if uids:
        ud_rows = (await db.execute(
            select(UserDepartment, Department).join(
                Department, Department.id == UserDepartment.dept_id
            ).where(UserDepartment.user_id.in_(uids))
        )).all()
        for ud, d in ud_rows:
            dept_map.setdefault(ud.user_id, []).append({
                "id": d.id, "name": d.name, "code": d.code,
            })

    result = []
    for u in rows:
        roles = await get_user_roles(u.id, db)
        result.append({
            "id": u.id, "username": u.username, "name": u.name,
            "role": u.role, "roles": [{"id": r.id, "code": r.code, "name": r.name} for r in roles],
            "depts": dept_map.get(u.id, []),
            "is_active": u.is_active,
        })
    return {"code": 0, "data": result}

@router.post("/users/{uid}/roles")
async def update_user_roles(uid: int, body: UserRolesUpdate, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
 # 清除旧
    await db.execute(UserRole.__table__.delete().where(UserRole.user_id == uid))  # type: ignore[attr-defined]
    for rid in body.role_ids:
        db.add(UserRole(user_id=uid, role_id=rid))
    await db.commit()
    return {"code": 0, "message": "已更新"}

@router.post("/users")
async def create_user(body: UserCreate, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    from app.core.security import hash_password

    existing = await db.scalar(select(User).where(User.username == body.username))
    if existing:
        raise HTTPException(400, "用户名已存在")
    u = User(
        username=body.username,
        name=body.name or body.username,
        password_hash=hash_password(body.password),
        role=body.role,
        is_active=body.is_active,
    )
    db.add(u)
    await db.flush()
    for did in body.dept_ids:
        db.add(UserDepartment(user_id=u.id, dept_id=did))
    await db.commit()
    return {"code": 0, "data": {"id": u.id}, "message": "已创建"}

@router.put("/users/{uid}")
async def update_user(uid: int, body: UserUpdate, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    from app.core.security import hash_password

    u = await db.get(User, uid)
    if not u:
        raise HTTPException(404, "用户不存在")
    if body.name is not None:
        u.name = body.name
    if body.role is not None:
        u.role = body.role
    if body.password is not None:
        u.password_hash = hash_password(body.password)
    if body.is_active is not None:
        u.is_active = body.is_active
    if body.dept_ids is not None:
        await db.execute(UserDepartment.__table__.delete().where(UserDepartment.user_id == uid))  # type: ignore[attr-defined]
        for did in body.dept_ids:
            db.add(UserDepartment(user_id=uid, dept_id=did))
    await db.commit()
    return {"code": 0, "message": "已更新"}

@router.delete("/users/{uid}")
async def delete_user(uid: int, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    if uid == user.id:
        raise HTTPException(400, "不能删除自己")
    u = await db.get(User, uid)
    if not u:
        raise HTTPException(404, "用户不存在")
    await db.execute(UserDepartment.__table__.delete().where(UserDepartment.user_id == uid))  # type: ignore[attr-defined]
    await db.execute(UserRole.__table__.delete().where(UserRole.user_id == uid))  # type: ignore[attr-defined]
    await db.delete(u)
    await db.commit()
    return {"code": 0, "message": "已删除"}

# ---------- 角色管理 ----------

@router.get("/kb_categories")
async def list_kb_categories_admin(user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    """角色管理面板用 —— 返回全量知识库目录（不做权限过滤，带 parent_id）。"""
    from app.models.db.knowledge import KnowledgeCategory

    cats = (await db.scalars(select(KnowledgeCategory).order_by(KnowledgeCategory.sort, KnowledgeCategory.id))).all()
    return {"code": 0, "data": [
        {"id": c.id, "name": c.name, "parent_id": c.parent_id, "description": c.description}
        for c in cats
    ]}

@router.get("/roles")
async def list_roles(user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    rows = (await db.scalars(select(Role).order_by(Role.sort))).all()
    return {"code": 0, "data": [{
        "id": r.id, "code": r.code, "name": r.name, "description": r.description,
        "data_scope": r.data_scope, "sort": r.sort, "is_active": r.is_active,
        "created_at": r.created_at.isoformat(sep=" ") if r.created_at else None,
    } for r in rows]}

class RoleCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=32)
    name: str = Field(..., min_length=1, max_length=64)
    description: str | None = None
    data_scope: str = Field(default="all", pattern="^(all|dept|self)$")
    sort: int = 0
    is_active: bool = True

class RoleUpdate(BaseModel):
    code: str | None = None
    name: str | None = None
    description: str | None = None
    data_scope: str | None = Field(default=None, pattern="^(all|dept|self)$")
    sort: int | None = None
    is_active: bool | None = None

@router.post("/roles")
async def create_role(body: RoleCreate, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    if await db.scalar(select(Role).where(Role.code == body.code)):
        raise HTTPException(400, f"角色 code '{body.code}' 已存在")
    r = Role(**body.model_dump())
    db.add(r); await db.commit(); await db.refresh(r)
    return {"code": 0, "data": {"id": r.id, "code": r.code, "name": r.name}}

@router.put("/roles/{rid}")
async def update_role(rid: int, body: RoleUpdate, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    r = await db.get(Role, rid)
    if not r: raise HTTPException(404, "角色不存在")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(r, k, v)
    await db.commit()
    return {"code": 0, "message": "已更新"}

@router.delete("/roles/{rid}")
async def delete_role(rid: int, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    r = await db.get(Role, rid)
    if not r: raise HTTPException(404, "角色不存在")
    if r.code in ("admin", "operator", "agent"):
        raise HTTPException(400, "内置角色不可删除")
 # 清理所有关联
    from app.models.db.rbac import RoleMenu, UserRole, RoleCategoryPermission
    await db.execute(RoleMenu.__table__.delete().where(RoleMenu.role_id == rid))  # type: ignore[attr-defined]
    await db.execute(UserRole.__table__.delete().where(UserRole.role_id == rid))  # type: ignore[attr-defined]
    await db.execute(RoleCategoryPermission.__table__.delete().where(RoleCategoryPermission.role_id == rid))  # type: ignore[attr-defined]
    await db.delete(r); await db.commit()
    return {"code": 0, "message": "已删除"}

@router.get("/roles/{rid}/menus")
async def list_role_menus(rid: int, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    """返回角色已分配的 menu_id 列表 + 全量菜单树（用于 el-tree 渲染）。"""
    assigned = (await db.scalars(select(RoleMenu.menu_id).where(RoleMenu.role_id == rid))).all()
    all_menus = (await db.scalars(select(Menu).order_by(Menu.sort))).all()
    return {"code": 0, "data": {
        "assigned_menu_ids": list(assigned),
        "menu_tree": _build_menu_tree(all_menus),
    }}

class RoleMenusUpdate(BaseModel):
    menu_ids: list[int] = Field(default_factory=list)

@router.put("/roles/{rid}/menus")
async def set_role_menus(rid: int, body: RoleMenusUpdate, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    await db.execute(RoleMenu.__table__.delete().where(RoleMenu.role_id == rid))  # type: ignore[attr-defined]
    for mid in body.menu_ids:
        db.add(RoleMenu(role_id=rid, menu_id=mid))
    await db.commit()
    return {"code": 0, "message": f"已分配 {len(body.menu_ids)} 个菜单"}

class RoleKbPermUpdate(BaseModel):
    category_id: int
    perm: dict[str, bool] = Field(..., description='{"view":true,"edit":false,"delete":false,"upload":false}')

@router.get("/roles/{rid}/kb_perms")
async def list_role_kb_perms(rid: int, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    rows = (await db.scalars(select(RoleCategoryPermission).where(RoleCategoryPermission.role_id == rid))).all()
    return {"code": 0, "data": [{"category_id": r.category_id, "perm": r.perm} for r in rows]}

@router.post("/roles/{rid}/kb_perms")
async def set_role_kb_perm(rid: int, body: RoleKbPermUpdate, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    from sqlalchemy.dialects.mysql import insert as mysql_insert

    stmt = mysql_insert(RoleCategoryPermission).values(
        role_id=rid, category_id=body.category_id, perm=body.perm,
    )
    stmt = stmt.on_duplicate_key_update(perm=body.perm)
    await db.execute(stmt)
    await db.commit()
    return {"code": 0, "message": "已更新"}

# ---------- 部门管理 ----------

class DeptCreate(BaseModel):
    parent_id: int | None = None
    name: str = Field(..., min_length=1, max_length=64)
    code: str | None = Field(default=None, max_length=32)
    sort: int = 0
    leader: str | None = None
    phone: str | None = None
    email: str | None = None
    is_active: bool = True

class DeptUpdate(BaseModel):
    parent_id: int | None = None
    name: str | None = None
    code: str | None = None
    sort: int | None = None
    leader: str | None = None
    phone: str | None = None
    email: str | None = None
    is_active: bool | None = None

@router.get("/departments")
async def list_departments(user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    rows = (await db.scalars(select(Department).order_by(Department.sort))).all()
    return {"code": 0, "data": _build_dept_tree(rows)}

@router.post("/departments")
async def create_department(body: DeptCreate, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    d = Department(**body.model_dump())
    db.add(d)
    await db.commit()
    await db.refresh(d)
    return {"code": 0, "data": {
        "id": d.id, "parent_id": d.parent_id, "name": d.name, "code": d.code,
        "sort": d.sort, "leader": d.leader, "phone": d.phone, "email": d.email, "is_active": d.is_active,
    }}

@router.put("/departments/{did}")
async def update_department(did: int, body: DeptUpdate, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    d = await db.get(Department, did)
    if not d:
        raise HTTPException(404, "部门不存在")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(d, k, v)
    await db.commit()
    return {"code": 0, "message": "已更新"}

@router.delete("/departments/{did}")
async def delete_department(did: int, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    d = await db.get(Department, did)
    if not d:
        raise HTTPException(404, "部门不存在")
    all_rows = (await db.scalars(select(Department).order_by(Department.sort))).all()
    descendants = _collect_dept_descendants(did, all_rows)
    ids_to_del = [did] + descendants
 # 清理用户-部门关联
    from app.models.db.rbac import UserDepartment
    await db.execute(UserDepartment.__table__.delete().where(UserDepartment.dept_id.in_(ids_to_del)))  # type: ignore[attr-defined]
    await db.execute(Department.__table__.delete().where(Department.id.in_(ids_to_del)))  # type: ignore[attr-defined]
    await db.commit()
    return {"code": 0, "message": f"已删除（含 {len(descendants)} 个子部门）"}

def _collect_dept_descendants(parent_id: int, all_rows: list[Department]) -> list[int]:
    children = [d.id for d in all_rows if d.parent_id == parent_id]
    result: list[int] = []
    for cid in children:
        result.append(cid)
        result.extend(_collect_dept_descendants(cid, all_rows))
    return result

# ---------- 菜单管理 ----------

class MenuCreate(BaseModel):
    parent_id: int | None = None
    name: str = Field(..., min_length=1, max_length=64)
    path: str = Field(default="", max_length=255)
    component: str | None = Field(default=None, max_length=128)
    icon: str | None = Field(default=None, max_length=64)
    perms: str | None = Field(default=None, max_length=128)
    menu_type: str = Field(default="menu", pattern="^(dir|menu|btn)$")
    sort: int = Field(default=0)
    is_active: bool = True

class MenuUpdate(BaseModel):
    parent_id: int | None = None
    name: str | None = None
    path: str | None = None
    component: str | None = None
    icon: str | None = None
    perms: str | None = None
    menu_type: str | None = Field(default=None, pattern="^(dir|menu|btn)$")
    sort: int | None = None
    is_active: bool | None = None

@router.get("/menus")
async def list_menus(user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    rows = (await db.scalars(select(Menu).order_by(Menu.sort))).all()
    return {"code": 0, "data": _build_menu_tree(rows)}

@router.post("/menus")
async def create_menu(body: MenuCreate, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    m = Menu(**body.model_dump())
    db.add(m)
    await db.commit()
    await db.refresh(m)
    return {"code": 0, "data": {
        "id": m.id, "parent_id": m.parent_id, "name": m.name, "path": m.path,
        "component": m.component, "icon": m.icon, "perms": m.perms,
        "menu_type": m.menu_type, "sort": m.sort, "is_active": m.is_active,
    }}

@router.put("/menus/{mid}")
async def update_menu(mid: int, body: MenuUpdate, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    m = await db.get(Menu, mid)
    if not m:
        raise HTTPException(404, "菜单不存在")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(m, k, v)
    await db.commit()
    return {"code": 0, "message": "已更新"}

@router.delete("/menus/{mid}")
async def delete_menu(mid: int, user: User = Depends(require_roles("admin")), db=Depends(get_db)):
    m = await db.get(Menu, mid)
    if not m:
        raise HTTPException(404, "菜单不存在")
 # 子菜单级联清理角色关联
    all_rows = (await db.scalars(select(Menu).order_by(Menu.sort))).all()
    descendants = _collect_descendants(mid, all_rows)
    ids_to_del = [mid] + descendants
    await db.execute(RoleMenu.__table__.delete().where(RoleMenu.menu_id.in_(ids_to_del)))  # type: ignore[attr-defined]
    await db.execute(Menu.__table__.delete().where(Menu.id.in_(ids_to_del)))  # type: ignore[attr-defined]
    await db.commit()
    return {"code": 0, "message": f"已删除（含 {len(descendants)} 个子项）"}

def _collect_descendants(parent_id: int, all_rows: list[Menu]) -> list[int]:
    children = [m.id for m in all_rows if m.parent_id == parent_id]
    result: list[int] = []
    for cid in children:
        result.append(cid)
        result.extend(_collect_descendants(cid, all_rows))
    return result

# ---------- 辅助 ----------

def _build_menu_tree(menus: list[Menu]) -> list[dict]:
    nodes: list[dict] = [
        {"id": m.id, "parent_id": m.parent_id, "name": m.name, "path": m.path,
         "component": m.component, "icon": m.icon, "menu_type": m.menu_type,
         "sort": m.sort, "children": []}
        for m in menus
    ]
    by_id = {n["id"]: n for n in nodes}
    roots: list[dict] = []
    for n in nodes:
        if n["parent_id"] and n["parent_id"] in by_id:
            by_id[n["parent_id"]]["children"].append(n)
        else:
            roots.append(n)
    return roots

def _build_dept_tree(depts: list[Department]) -> list[dict]:
    nodes: list[dict] = [
        {
            "id": d.id, "parent_id": d.parent_id, "name": d.name, "code": d.code,
            "sort": d.sort, "leader": d.leader, "phone": d.phone, "email": d.email,
            "is_active": d.is_active, "created_at": d.created_at.isoformat(sep=" ") if d.created_at else None,
            "children": [],
        }
        for d in depts
    ]
    by_id = {n["id"]: n for n in nodes}
    roots: list[dict] = []
    for n in nodes:
        if n["parent_id"] and n["parent_id"] in by_id:
            by_id[n["parent_id"]]["children"].append(n)
        else:
            roots.append(n)
    return roots

# ---------- 种子（首次部署手动触发）----------

@router.post("/seed")
async def trigger_seed(user: User = Depends(require_roles("admin"))):
    async with AsyncSessionLocal() as db:
        await seed_rbac(db)
    return {"code": 0, "message": "RBAC 种子化完成"}
