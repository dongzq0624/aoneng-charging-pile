import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import {
  login as apiLogin,
  logout as apiLogout,
  fetchUserInfo,
  type LoginParams,
  type UserInfo
} from '@/api/auth'
import { getToken, setToken, clearAuthStorage, isTokenValid } from '@/utils/auth'
import router from '@/router'

/**
 * 用户 Store：token / 用户信息 / 权限
 * 持久化到 localStorage，实现登录态持久化存储与刷新自动恢复
 */
export const useUserStore = defineStore(
  'user',
  () => {
    const token = ref<string>(getToken())
    const userInfo = ref<UserInfo | null>(null)
    const permissions = ref<string[]>([])

    const isLoggedIn = computed(() => !!token.value)
    const userName = computed(() => userInfo.value?.name || userInfo.value?.username || '未登录')

    /** 登录：走 API 层，成功后写入 store 与持久化 */
    async function login(params: LoginParams) {
      const res = await apiLogin(params)
      token.value = res.token
      userInfo.value = res.user
      permissions.value = res.user.permissions || []
      setToken(res.token)
      return res
    }

    /** 彻底清空登录态：store + localStorage 两套存储同步清理，避免不同步导致死循环 401 */
    function clearAuth() {
      token.value = ''
      userInfo.value = null
      permissions.value = []
      clearAuthStorage()
    }

    /** 刷新后基于 token 恢复用户信息与权限（真实场景走后端 /auth/me） */
    async function restoreUserInfo() {
      if (!token.value) return
      try {
        const info = await fetchUserInfo()
        userInfo.value = info
        permissions.value = info.permissions || []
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
      token,
      userInfo,
      permissions,
      isLoggedIn,
      userName,
      login,
      restoreUserInfo,
      restoreToken,
      logout
    }
  },
  {
    persist: {
      key: 'aoneng_user',
      storage: localStorage,
      paths: ['userInfo', 'permissions']
    }
  }
)
