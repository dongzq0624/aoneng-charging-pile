import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import {
  login as apiLogin,
  logout as apiLogout,
  fetchUserInfo,
  type LoginParams,
  type UserInfo
} from '@/api/auth'
import { getMyMenus } from '@/api/rbac'
import { getToken, setToken, clearAuthStorage, isTokenValid } from '@/utils/auth'
import router from '@/router'

/**
 * 用户 Store：token / 用户信息 / 权限 / 可见菜单路径
 * 持久化到 localStorage，实现登录态持久化存储与刷新自动恢复
 */
export const useUserStore = defineStore(
  'user',
  () => {
    const token = ref<string>(getToken())
    const userInfo = ref<UserInfo | null>(null)
    const permissions = ref<string[]>([])
    /** 当前用户可见菜单 path 集合（来自后端 /rbac/me/menus） */
    const menuPaths = ref<Set<string>>(new Set())

    const isLoggedIn = computed(() => !!token.value)
    const userName = computed(() => userInfo.value?.name || userInfo.value?.username || '未登录')
    /** admin 角色直接视为全部可见（短路所有权限检查） */
    const isAdmin = computed(() => userInfo.value?.role === 'admin')

    /** 从菜单树提取所有叶子/目录节点的 path，存 Set */
    function extractPaths(tree: any[]): Set<string> {
      const paths = new Set<string>()
      const walk = (nodes: any[]) => {
        for (const n of nodes) {
          if (n.path) paths.add(n.path)
          if (n.children?.length) walk(n.children)
        }
      }
      walk(tree || [])
      return paths
    }

    /** 拉取后端真实菜单（按 role_menu 关联过滤） */
    async function loadMenus() {
      try {
        const tree = await getMyMenus()
        menuPaths.value = extractPaths(tree as any[])
      } catch {
        // 失败不阻塞：保持空集（admin 走短路）
        menuPaths.value = new Set()
      }
    }

    /** 判断指定路由/菜单 path 当前用户是否可见 */
    function canAccess(path: string): boolean {
      if (isAdmin.value) return true
      // path 本身在集合中
      if (menuPaths.value.has(path)) return true
      // 允许进入子路由：如 /system/user 匹配到 /system
      for (const p of menuPaths.value) {
        if (p && path.startsWith(p + '/')) return true
      }
      return false
    }

    /** 登录：走 API 层，成功后写入 store 与持久化，并拉取真实菜单 */
    async function login(params: LoginParams) {
      const res = await apiLogin(params)
      token.value = res.token
      userInfo.value = res.user
      permissions.value = res.user.permissions || []
      setToken(res.token)
      // 登录后立刻拉取后端真实菜单树（不管 mock 与否）
      await loadMenus()
      return res
    }

    /** 彻底清空登录态：store + localStorage 两套存储同步清理，避免不同步导致死循环 401 */
    function clearAuth() {
      token.value = ''
      userInfo.value = null
      permissions.value = []
      menuPaths.value = new Set()
      clearAuthStorage()
    }

    /** 刷新后基于 token 恢复用户信息与权限（真实场景走后端 /auth/me） */
    async function restoreUserInfo() {
      if (!token.value) return
      try {
        const info = await fetchUserInfo()
        userInfo.value = info
        permissions.value = info.permissions || []
        // 恢复时也拉一次真实菜单
        await loadMenus()
      } catch {
        // 恢复失败则彻底清空登录态（避免残留导致死循环 401）
        clearAuth()
      }
    }

    /** 校验并恢复本地 token（应用启动时调用） */
    function restoreToken() {
      if (isTokenValid()) {
        token.value = getToken()
      } else {
        clearAuth()
      }
    }

    /** 退出登录：清理本地状态并跳转登录页 */
    async function logout() {
      try {
        await apiLogout()
      } catch {
        // 忽略后端退出失败，本地仍清理
      }
      clearAuth()
      router.push('/login')
    }

    return {
      token, userInfo, permissions, menuPaths, isAdmin,
      isLoggedIn, userName,
      login, restoreUserInfo, restoreToken, logout, loadMenus, canAccess,
    }
  },
  {
    persist: {
      key: 'aoneng_user',
      storage: localStorage,
      paths: ['userInfo', 'permissions']
      // menuPaths 不持久化，每次启动实时拉取
    }
  }
)
