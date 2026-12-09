// RBAC 权限管理 API
import request from '@/api/request'

export interface RoleInfo { id: number; code: string; name: string; description?: string; data_scope: string; sort: number; is_active: boolean; created_at?: string | null }

// 角色管理
export interface RoleCreate { code: string; name: string; description?: string | null; data_scope?: 'all' | 'dept' | 'self'; sort?: number; is_active?: boolean }
export const listRoles = () => request.get<RoleInfo[]>('/rbac/roles')
export const createRole = (body: RoleCreate) => request.post<{ id: number; code: string; name: string }>('/rbac/roles', body)
export const updateRole = (rid: number, body: Partial<RoleCreate>) => request.put(`/rbac/roles/${rid}`, body)
export const deleteRole = (rid: number) => request.delete(`/rbac/roles/${rid}`)
export const listRoleKbPerms = (rid: number) => request.get<{ category_id: number; perm: { view: boolean; edit: boolean; delete: boolean; upload: boolean } }[]>(`/rbac/roles/${rid}/kb_perms`)
export const setRoleKbPerm = (rid: number, body: { category_id: number; perm: { view: boolean; edit: boolean; delete: boolean; upload: boolean } }) =>
  request.post(`/rbac/roles/${rid}/kb_perms`, body)
export const listRoleMenus = (rid: number) => request.get<{ assigned_menu_ids: number[]; menu_tree: MenuInfo[] }>(`/rbac/roles/${rid}/menus`)
export const setRoleMenus = (rid: number, menu_ids: number[]) => request.put(`/rbac/roles/${rid}/menus`, { menu_ids })
export interface MenuInfo { id: number; parent_id: number | null; name: string; path: string; component?: string; icon?: string; menu_type: string; sort: number; children?: MenuInfo[] }
export interface DeptInfo { id: number; parent_id: number | null; name: string; code?: string | null; leader?: string | null; phone?: string | null; email?: string | null; sort: number; is_active?: boolean; created_at?: string | null; children?: DeptInfo[] }
export interface UserInfo {
  id: number; username: string; name: string; role: string;
  roles: { id: number; code: string; name: string }[];
  depts?: { id: number; name: string; code: string }[];
  is_active: boolean;
}

export interface UserCreate {
  username: string; name?: string; password: string;
  role?: 'admin' | 'operator' | 'engineer' | 'agent'; dept_ids?: number[]; is_active?: boolean;
}
export interface UserUpdate {
  name?: string; role?: 'admin' | 'operator' | 'engineer' | 'agent'; password?: string;
  dept_ids?: number[]; is_active?: boolean;
}
export interface KbPerm { category_id: number; name: string; parent_id: number | null; perms: { view: boolean; edit: boolean; delete: boolean; upload: boolean } }

// 当前用户自身
export const getMyRoles = () => request.get('/rbac/me/roles')
export const getMyMenus = () => request.get('/rbac/me/menus')
export const getMyKbPerms = () => request.get<KbPerm[]>('/rbac/me/kb_perms')

// 用户管理
export const listUsers = () => request.get<UserInfo[]>('/rbac/users')
export const createUser = (body: UserCreate) => request.post<{ id: number }>('/rbac/users', body)
export const updateUser = (uid: number, body: UserUpdate) => request.put(`/rbac/users/${uid}`, body)
export const deleteUser = (uid: number) => request.delete(`/rbac/users/${uid}`)
export const updateUserRoles = (uid: number, role_ids: number[]) => request.post(`/rbac/users/${uid}/roles`, { role_ids })

// 知识库目录（管理视角拿全量，admin 专用，带 parent_id）
export const listAllCategories = () => request.get<{ id: number; name: string; parent_id: number | null; description?: string }[]>('/rbac/kb_categories')

// 部门管理
export interface DeptCreate { parent_id?: number | null; name: string; code?: string | null; sort?: number; leader?: string | null; phone?: string | null; email?: string | null; is_active?: boolean }
export const listDepartments = () => request.get<DeptInfo[]>('/rbac/departments')
export const createDepartment = (body: DeptCreate) => request.post<DeptInfo>('/rbac/departments', body)
export const updateDepartment = (did: number, body: Partial<DeptCreate>) => request.put(`/rbac/departments/${did}`, body)
export const deleteDepartment = (did: number) => request.delete(`/rbac/departments/${did}`)

// 菜单管理
export interface MenuCreate { parent_id?: number | null; name: string; path?: string; component?: string | null; icon?: string | null; perms?: string | null; menu_type?: 'dir' | 'menu' | 'btn'; sort?: number; is_active?: boolean }
export const listMenus = () => request.get<MenuInfo[]>('/rbac/menus')
export const createMenu = (body: MenuCreate) => request.post<MenuInfo>('/rbac/menus', body)
export const updateMenu = (mid: number, body: Partial<MenuCreate>) => request.put(`/rbac/menus/${mid}`, body)
export const deleteMenu = (mid: number) => request.delete(`/rbac/menus/${mid}`)

// 手动触发种子
export const triggerRbacSeed = () => request.post('/rbac/seed')
