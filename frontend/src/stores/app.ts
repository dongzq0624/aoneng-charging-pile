import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { RouteLocationNormalized } from 'vue-router'

export interface TabItem {
  path: string
  title: string
  closable: boolean
}

/** 全局布局 Store：侧边栏折叠、多标签 Tab 管理 */
export const useAppStore = defineStore(
  'app',
  () => {
    const sidebarCollapsed = ref(false)
    const tabs = ref<TabItem[]>([])
    const activeTab = ref('')

    function toggleSidebar() {
      sidebarCollapsed.value = !sidebarCollapsed.value
    }

    function addTab(route: RouteLocationNormalized) {
      if (route.meta?.hidden) return
      const path = route.path
      if (!tabs.value.some((t) => t.path === path)) {
        const title = (route.meta?.title as string) || '未命名'
        tabs.value.push({ path, title, closable: path !== '/dashboard' })
      }
      activeTab.value = path
    }

    function removeTab(path: string) {
      const idx = tabs.value.findIndex((t) => t.path === path)
      if (idx === -1) return
      tabs.value.splice(idx, 1)
      if (activeTab.value === path) {
        const next = tabs.value[idx] || tabs.value[idx - 1] || tabs.value[0]
        activeTab.value = next?.path || '/dashboard'
      }
    }

    function closeOthers(path: string) {
      tabs.value = tabs.value.filter((t) => !t.closable || t.path === path)
      activeTab.value = path
    }

    return { sidebarCollapsed, tabs, activeTab, toggleSidebar, addTab, removeTab, closeOthers }
  },
  {
    persist: {
      key: 'aoneng_app',
      storage: localStorage,
      paths: ['sidebarCollapsed']
    }
  }
)
