import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import DefaultLayout from '@/layouts/DefaultLayout.vue'
import BlankLayout from '@/layouts/BlankLayout.vue'

// 扩展路由 meta 类型
declare module 'vue-router' {
  interface RouteMeta {
    title?: string
    icon?: string
    hidden?: boolean
    public?: boolean // 无需登录即可访问
    permissions?: string[]
    menuGroup?: string
  }
}

/**
 * 路由配置：业务路由统一作为 DefaultLayout 的 children，
 * 路由 meta（title / icon / permissions / hidden）作为菜单与权限的单一信息源。
 */
export const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    component: BlankLayout,
    meta: { hidden: true, public: true },
    children: [
      {
        path: '',
        name: 'Login',
        component: () => import('@/views/login/index.vue'),
        meta: { title: '登录', hidden: true, public: true }
      }
    ]
  },
  {
    path: '/',
    component: DefaultLayout,
    redirect: '/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'Dashboard',
        component: () => import('@/views/dashboard/index.vue'),
        meta: { title: '首页', icon: 'Odometer' }
      },
      {
        path: 'chat',
        name: 'Chat',
        component: () => import('@/views/chat/index.vue'),
        meta: { title: '会话中心', icon: 'ChatDotRound' }
      },
      {
        path: 'knowledge',
        name: 'Knowledge',
        component: () => import('@/views/knowledge/index.vue'),
        meta: { title: '知识库管理', icon: 'FolderOpened' }
      },
      {
        path: 'quote',
        name: 'Quote',
        component: () => import('@/views/quote/index.vue'),
        meta: { title: '报价中心', icon: 'Document' }
      },
      {
        path: 'ticket',
        name: 'Ticket',
        component: () => import('@/views/ticket/index.vue'),
        meta: { title: '工单中心', icon: 'Tickets' }
      },
      {
        path: 'rag-observability',
        name: 'RagObservability',
        component: () => import('@/views/rag-observability/index.vue'),
        meta: { title: 'RAG观测看板', icon: 'DataAnalysis' }
      },
      {
        path: 'system/rag',
        name: 'SystemRag',
        component: () => import('@/views/system/index.vue'),
        meta: { title: 'RAG模型配置', icon: 'SetUp', menuGroup: '系统管理', hidden: true }
      },
      {
        path: 'system',
        name: 'System',
        redirect: '/system/rag',
        meta: { title: '系统管理', hidden: true }
      },
      
      {
        path: 'system/user',
        name: 'SystemUser',
        component: () => import('@/views/system/user.vue'),
        meta: { title: '用户管理', icon: 'User', menuGroup: '系统管理', permissions: ['rbac:user'] }
      },
      {
        path: 'system/role',
        name: 'SystemRole',
        component: () => import('@/views/system/role.vue'),
        meta: { title: '角色管理', icon: 'UserFilled', menuGroup: '系统管理', permissions: ['rbac:role'] }
      },
      {
        path: 'system/menu',
        name: 'SystemMenu',
        component: () => import('@/views/system/menu.vue'),
        meta: { title: '菜单管理', icon: 'Menu', menuGroup: '系统管理', permissions: ['rbac:menu'] }
      },
      {
        path: 'system/dept',
        name: 'SystemDept',
        component: () => import('@/views/system/dept.vue'),
        meta: { title: '部门管理', icon: 'OfficeBuilding', menuGroup: '系统管理', permissions: ['rbac:dept'] }
      },
      {
        path: 'system/logs',
        name: 'SystemLogs',
        component: () => import('@/views/system/logs.vue'),
        meta: { title: '接口日志', icon: 'Tickets', menuGroup: '系统管理' }
      },
    ]
  },
  // 404 兜底
  {
    path: '/:pathMatch(.*)*',
    redirect: '/dashboard',
    meta: { hidden: true }
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 })
})

export default router
