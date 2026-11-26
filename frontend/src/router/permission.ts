import router from './index'
import { useUserStore } from '@/stores/user'
import { useAppStore } from '@/stores/app'

/** 无需登录即可访问的白名单 */
const WHITE_LIST = ['/login']
const APP_TITLE = '充电桩 RAG+Agent 智能客服平台'

/**
 * 全局路由守卫：
 * 1. 登录态判断（无 token 访问受保护页 → 重定向登录）
 * 2. 已登录访问登录页 → 跳首页
 * 3. 刷新后基于 token 恢复用户信息与权限
 * 4. 权限校验（meta.permissions）
 * 5. 多标签 Tab 注入 + 页面标题设置
 */
router.beforeEach(async (to, _from, next) => {
  const userStore = useUserStore()
  const appStore = useAppStore()

  // 页面标题
  const title = (to.meta?.title as string) || ''
  document.title = title ? `${title} - ${APP_TITLE}` : APP_TITLE

  // 公开路由 / 白名单
  if (to.meta?.public || WHITE_LIST.includes(to.path)) {
    if (userStore.token && to.path === '/login') {
      return next({ path: '/dashboard' })
    }
    return next()
  }

  // 受保护路由：未登录 → 重定向登录（携带 redirect）
  if (!userStore.token) {
    return next({ path: '/login', query: { redirect: to.fullPath } })
  }

  // 已登录但 userInfo 为空（刷新恢复场景）→ 拉取用户信息与权限
  if (!userStore.userInfo) {
    await userStore.restoreUserInfo()
    if (!userStore.token) {
      return next({ path: '/login', query: { redirect: to.fullPath } })
    }
  }

  // ---- 权限校验 ----
  // 1) 核心兜底路径（所有人都能访问）：必须放在最前面，避免 FALLBACK 自己重定向自己
  const CORE_ALWAYS_PASS = ['/dashboard', '/chat']
  if (CORE_ALWAYS_PASS.includes(to.path)) {
    appStore.addTab(to)
    return next()
  }

  // 2) admin 短路放行
  if (!userStore.isAdmin) {
    // 3) menuPaths 有数据 → 严格按后端返回校验
    if (userStore.menuPaths.size > 0) {
      if (!userStore.canAccess(to.path)) {
        return next({ path: '/dashboard' })  // 兜底：回 dashboard（dashboard 已在 CORE_ALWAYS_PASS 不会再循环）
      }
    } else if (userStore.menuPaths.size === 0) {
      // 4) menuPaths 为空（拉取失败 / 后端未起）→ 回退 meta.permissions
      const needPerms = to.meta?.permissions
      if (needPerms && needPerms.length > 0) {
        const has = userStore.permissions.includes('*') || needPerms.some((p) => userStore.permissions.includes(p))
        if (!has) return next({ path: '/dashboard' })
      } else {
        // 无 menuPaths 也无 meta.permissions → 保守拒绝（除 dashboard/chat 已在上面放行）
        return next({ path: '/dashboard' })
      }
    }
  }

  // 注入多标签 Tab（meta 作为单一信息源）
  appStore.addTab(to)
  next()
})
