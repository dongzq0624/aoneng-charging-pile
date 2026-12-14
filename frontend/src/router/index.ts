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
        meta: { title: '首页', icon: 'Odometer', sort: 1 }
      },
      {
        path: 'chat',
        name: 'Chat',
        component: () => import('@/views/chat/index.vue'),
        meta: { title: '智能助手', icon: 'ChatDotRound', sort: 2 }
      },
      {
        path: 'knowledge',
        name: 'Knowledge',
        component: () => import('@/views/knowledge/index.vue'),
        meta: { title: '知识库管理', icon: 'FolderOpened', sort: 3 }
      },
      {
        path: 'quote',
        name: 'Quote',
        component: () => import('@/layouts/BlankLayout.vue'),
        redirect: '/quote/product',
        meta: { title: '报价中心', icon: 'Document', sort: 4 },
        children: [
          {
            path: 'product',
            name: 'QuoteProduct',
            component: () => import('@/views/quote/product.vue'),
            meta: { title: '产品目录', icon: 'Goods' }
          },
          {
            path: 'board',
            name: 'QuoteBoard',
            component: () => import('@/views/quote/index.vue'),
            meta: { title: '报价看板', icon: 'EditPen' }
          },
          {
            path: 'order',
            name: 'QuoteOrder',
            component: () => import('@/views/quote/order.vue'),
            meta: { title: '报价订单', icon: 'List' }
          }
        ]
      },
      {
        path: 'ticket',
        name: 'Ticket',
        component: () => import('@/views/ticket/index.vue'),
        meta: { title: '工单中心', icon: 'Tickets', sort: 5 }
      },
      {
        path: 'observability',
        name: 'Observability',
        component: () => import('@/layouts/BlankLayout.vue'),
        redirect: '/observability/rag',
        meta: { title: '运行观测', icon: 'DataAnalysis', sort: 90 },
        children: [
          { path: 'rag', name: 'ObservabilityRag', component: () => import('@/views/observability/RagQuality.vue'), meta: { title: 'RAG观测看板', icon: 'DataAnalysis' } },
          { path: 'agent', name: 'ObservabilityAgent', component: () => import('@/views/observability/Agent.vue'), meta: { title: 'Agent观测看板', icon: 'Cpu' } },
        ]
      },
      {
        path: 'rag-observability',
        redirect: '/observability/rag',
        meta: { hidden: true }
      },
      {
        path: 'eval',
        name: 'Eval',
        component: () => import('@/layouts/BlankLayout.vue'),
        redirect: '/eval/rag',
        meta: { title: '评测中心', icon: 'Histogram', sort: 91 },
        children: [
          {
            path: 'rag',
            name: 'EvalRag',
            component: () => import('@/views/rag-eval/index.vue'),
            meta: { title: 'RAG评测', icon: 'DataAnalysis' }
          },
          {
            path: 'agent',
            name: 'EvalAgent',
            component: () => import('@/views/rag-eval/AgentEval.vue'),
            meta: { title: 'Agent评测', icon: 'Cpu' }
          }
        ]
      },
      {
        path: 'rag-eval',
        redirect: '/eval/rag',
        meta: { hidden: true }
      },
      {
        path: 'system/rag',
        name: 'SystemRag',
        component: () => import('@/views/system/index.vue'),
        meta: { title: 'RAG模型配置', icon: 'SetUp', menuGroup: '系统管理', sort: 92, hidden: true }
      },
      {
        path: 'system',
        name: 'System',
        redirect: '/system/rag',
        meta: { title: '系统管理', sort: 100, hidden: true }
      },
      
      {
        path: 'system/user',
        name: 'SystemUser',
        component: () => import('@/views/system/user.vue'),
        meta: { title: '用户管理', icon: 'User', menuGroup: '系统管理', sort: 101, permissions: ['rbac:user'] }
      },
      {
        path: 'system/role',
        name: 'SystemRole',
        component: () => import('@/views/system/role.vue'),
        meta: { title: '角色管理', icon: 'UserFilled', menuGroup: '系统管理', sort: 102, permissions: ['rbac:role'] }
      },
      {
        path: 'system/menu',
        name: 'SystemMenu',
        component: () => import('@/views/system/menu.vue'),
        meta: { title: '菜单管理', icon: 'Menu', menuGroup: '系统管理', sort: 103, permissions: ['rbac:menu'] }
      },
      {
        path: 'system/dept',
        name: 'SystemDept',
        component: () => import('@/views/system/dept.vue'),
        meta: { title: '部门管理', icon: 'OfficeBuilding', menuGroup: '系统管理', sort: 104, permissions: ['rbac:dept'] }
      },
      {
        path: 'system/logs',
        name: 'SystemLogs',
        component: () => import('@/views/system/logs.vue'),
        meta: { title: '接口日志', icon: 'Tickets', menuGroup: '系统管理', sort: 105 }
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
