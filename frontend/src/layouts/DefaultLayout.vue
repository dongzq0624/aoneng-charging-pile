<template>
  <div class="layout">
    <!-- 侧边栏 -->
    <aside class="sidebar" :class="{ collapsed: appStore.sidebarCollapsed }">
      <div class="logo">
        <div class="logo-icon">
          <el-icon :size="22"><Lightning /></el-icon>
        </div>
        <transition name="fade">
          <div v-show="!appStore.sidebarCollapsed" class="logo-text">
            <span class="gradient-text">智充客服</span>
            <span class="logo-sub">RAG + Agent</span>
          </div>
        </transition>
      </div>
      <el-menu
        :default-active="activeMenu"
        :collapse="appStore.sidebarCollapsed"
        :collapse-transition="false"
        router
        unique-opened
        class="side-menu"
      >
        <template v-for="item in menuList" :key="item.path">
          <el-sub-menu v-if="item.children?.length" :index="item.path">
            <template #title>
              <el-icon><component :is="item.meta?.icon" /></el-icon>
              <span>{{ item.meta?.title }}</span>
            </template>
            <el-menu-item v-for="child in item.children" :key="child.path" :index="child.path">
              <el-icon><component :is="child.meta?.icon" /></el-icon>
              <template #title>{{ child.meta?.title }}</template>
            </el-menu-item>
          </el-sub-menu>
          <el-menu-item v-else :index="item.path">
            <el-icon><component :is="item.meta?.icon" /></el-icon>
            <template #title>{{ item.meta?.title }}</template>
          </el-menu-item>
        </template>
      </el-menu>
    </aside>

    <!-- 右侧主区域 -->
    <div class="main">
      <!-- 顶部导航栏 -->
      <header class="header glass-card">
        <div class="header-left">
          <el-icon class="collapse-btn" :size="20" @click="appStore.toggleSidebar()">
            <Fold v-if="!appStore.sidebarCollapsed" />
            <Expand v-else />
          </el-icon>
          <el-breadcrumb separator="/" class="crumb">
            <el-breadcrumb-item :to="{ path: '/dashboard' }">首页</el-breadcrumb-item>
            <el-breadcrumb-item v-if="route.path.startsWith('/system/')">系统管理</el-breadcrumb-item>
            <el-breadcrumb-item>{{ route.meta?.title }}</el-breadcrumb-item>
          </el-breadcrumb>
        </div>
        <div class="header-right">
          <!-- RAG 配置入口：仅 admin + operator 可见（system/rag 菜单有权限） -->
          <el-tooltip content="RAG 模型配置" placement="bottom" v-if="showRagConfigEntry">
            <el-icon class="header-icon" :size="18" @click="ragConfigDialogRef?.open()">
              <SetUp />
            </el-icon>
          </el-tooltip>
          <el-tooltip content="刷新" placement="bottom">
            <el-icon class="header-icon" :size="18" @click="reload"><Refresh /></el-icon>
          </el-tooltip>
          <el-tooltip :content="theme === 'dark' ? '切换到浅色模式' : '切换到深色模式'" placement="bottom">
            <el-icon class="header-icon" :size="18" @click="toggleTheme">
              <Moon v-if="theme === 'light'" />
              <Sunny v-else />
            </el-icon>
          </el-tooltip>
          <el-dropdown trigger="click" @command="onUserCommand">
            <div class="user-info">
              <el-avatar :size="32" class="avatar">
                {{ userStore.userName.charAt(0) }}
              </el-avatar>
              <span class="user-name">{{ userStore.userName }}</span>
              <el-icon><ArrowDown /></el-icon>
            </div>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="profile">个人中心</el-dropdown-item>
                <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>

      <!-- 多标签 Tab -->
      <div class="tabs-bar">
        <el-scrollbar>
          <div class="tabs-inner">
            <div
              v-for="tab in appStore.tabs"
              :key="tab.path"
              class="tab-item"
              :class="{ active: appStore.activeTab === tab.path }"
              @click="switchTab(tab.path)"
            >
              <span>{{ tab.title }}</span>
              <el-icon
                v-if="tab.closable"
                class="tab-close"
                @click.stop="closeTab(tab.path)"
              >
                <Close />
              </el-icon>
            </div>
          </div>
        </el-scrollbar>
      </div>

      <!-- 内容区 -->
      <main class="content">
        <router-view v-slot="{ Component }">
          <transition name="page" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </main>
    </div>

    <!-- 全局 RAG 模型配置弹层（header 设置图标触发） -->
    <RagConfigDialog ref="ragConfigDialogRef" />
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { routes } from '@/router'
import { useAppStore } from '@/stores/app'
import { useUserStore } from '@/stores/user'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useTheme } from '@/composables/useTheme'
import RagConfigDialog from '@/components/RagConfigDialog.vue'

const route = useRoute()
const router = useRouter()
const appStore = useAppStore()
const userStore = useUserStore()
const { theme, toggle: toggleTheme } = useTheme()
const ragConfigDialogRef = ref<InstanceType<typeof RagConfigDialog>>()

/** 有权限看 /system/rag 的角色才能看到设置图标（admin 短路 + 菜单路径匹配） */
const showRagConfigEntry = computed(() => {
  if (userStore.isAdmin) return true
  // menuPaths 有 /system/rag → 可见
  return userStore.canAccess('/system/rag')
})

/** 所有人都能访问的核心路径 */
const CORE_ALWAYS_PASS = ['/dashboard', '/chat']

/** 从路由配置生成菜单（单一信息源，过滤 hidden + 权限不可见项） */
const menuList = computed(() => {
  const layout = routes.find((r) => r.path === '/')
  const items = (layout?.children || [])
    .filter((c) => !c.meta?.hidden)
    .map((c) => ({ ...c, path: '/' + c.path }))
    // 权限过滤：
    //   admin → 全看
    //   CORE_ALWAYS_PASS → 所有人可见（dashboard/chat）
    //   menuPaths 有数据 → 严格按路径过滤
    //   menuPaths 空集 → 只放核心路径
    .filter((c) => {
      if (userStore.isAdmin) return true
      if (CORE_ALWAYS_PASS.includes(c.path)) return true
      if (userStore.menuPaths.size > 0) return userStore.canAccess(c.path)
      return false
    })
  const systemChildren = items.filter((item) => item.meta?.menuGroup === '系统管理')
  const standalone = items.filter((item) => !item.meta?.menuGroup)
  if (systemChildren.length) {
    standalone.push({
      path: '/system',
      meta: { title: '系统管理', icon: 'Setting' },
      children: systemChildren
    } as (typeof standalone)[number])
  }
  return standalone
})

const activeMenu = computed(() => route.path)

function switchTab(path: string) {
  if (path !== route.path) router.push(path)
}

function closeTab(path: string) {
  appStore.removeTab(path)
  if (appStore.activeTab !== route.path) {
    router.push(appStore.activeTab)
  }
}

function reload() {
  window.location.reload()
}

async function onUserCommand(cmd: string) {
  if (cmd === 'logout') {
    try {
      await ElMessageBox.confirm('确定要退出登录吗？', '提示', {
        type: 'warning',
        confirmButtonText: '退出',
        cancelButtonText: '取消'
      })
      await userStore.logout()
      ElMessage.success('已退出登录')
    } catch {
      /* 取消 */
    }
  } else if (cmd === 'profile') {
    ElMessage.info('个人中心建设中')
  }
}
</script>

<style lang="scss" scoped>
.layout {
  display: flex;
  width: 100%;
  height: 100%;
}

// ============= 侧边栏 =============
.sidebar {
  width: 230px;
  height: 100%;
  display: flex;
  flex-direction: column;
  transition: width 0.28s ease;
  position: relative;
  z-index: 10;

  &.collapsed { width: 64px; }
}

// --- 深色侧边栏 ---
html.dark .sidebar {
  background: linear-gradient(180deg, rgba(12, 20, 38, 0.95) 0%, rgba(8, 13, 26, 0.95) 100%);
  border-right: 1px solid rgba(0, 196, 140, 0.18);
  backdrop-filter: blur(10px);

  &::after {
    content: '';
    position: absolute;
    top: 0; right: 0; bottom: 0;
    width: 1px;
    background: linear-gradient(180deg, transparent, rgba(0, 196, 140, 0.4), transparent);
  }
}

// --- 浅色侧边栏 ---
html:not(.dark) .sidebar {
  background: #ffffff;
  border-right: 1px solid #e5e7eb;

  &::after { display: none; }
}

// ============= Logo =============
.logo {
  height: 60px;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 18px;

  .logo-icon {
    width: 36px;
    height: 36px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: linear-gradient(135deg, #00c48c, #1677ff);
    color: #fff;
    animation: pulseGlow 3s ease-in-out infinite;
    flex-shrink: 0;
  }

  .logo-text {
    display: flex;
    flex-direction: column;
    line-height: 1.2;

    .gradient-text {
      font-size: 17px;
      font-weight: 700;
      letter-spacing: 1px;
    }
    .logo-sub {
      font-size: 10px;
      color: #6b7a99;
      letter-spacing: 2px;
    }
  }
}

html.dark .logo {
  border-bottom: 1px solid rgba(0, 196, 140, 0.15);
  .logo-icon { box-shadow: 0 0 16px rgba(0, 196, 140, 0.5); }
}
html:not(.dark) .logo {
  border-bottom: 1px solid #e5e7eb;
  .logo-icon { box-shadow: 0 2px 8px rgba(0, 196, 140, 0.25); }
  .logo-sub { color: #94a3b8; }
}

// ============= 侧边菜单 =============
.side-menu {
  flex: 1;
  padding: 12px 10px;
  overflow-y: auto;
  overflow-x: hidden;

  :deep(.el-sub-menu__title),
  :deep(.el-menu-item) {
    height: 42px;
    line-height: 42px;
    margin-bottom: 4px;
    border-radius: 8px;
    transition: all 0.22s ease;
  }
}

// --- 深色菜单 ---
html.dark .side-menu {
  :deep(.el-sub-menu__title),
  :deep(.el-menu-item) {
    color: #a9b8d4;

    &:hover, &:focus-visible {
      background: rgba(0, 196, 140, 0.08) !important;
      color: #36d399;
    }

    &.is-active {
      background: linear-gradient(90deg, rgba(0, 196, 140, 0.22), rgba(0, 196, 140, 0.02)) !important;
      color: #36d399 !important;
      box-shadow: inset 3px 0 0 #00c48c, 0 0 14px rgba(0, 196, 140, 0.25);
    }
  }
}

// --- 浅色菜单 ---
html:not(.dark) .side-menu {
  :deep(.el-sub-menu__title),
  :deep(.el-menu-item) {
    color: #475569;

    &:hover, &:focus-visible {
      background: rgba(0, 196, 140, 0.08) !important;
      color: #00a374;
    }

    &.is-active {
      background: rgba(0, 196, 140, 0.12) !important;
      color: #00a374 !important;
      font-weight: 600;
    }
  }
}

// ============= 主区域 =============
.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  height: 100%;
}

// ============= Header =============
.header {
  height: 56px;
  margin: 12px 16px 0;
  padding: 0 18px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-shrink: 0;
}

html.dark .header {
  background: rgba(18, 27, 46, 0.72);
  border: 1px solid rgba(0, 196, 140, 0.15);
  backdrop-filter: blur(14px);
}
html:not(.dark) .header {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
}

.header-left {
  display: flex;
  align-items: center;
  gap: 16px;

  .collapse-btn {
    cursor: pointer;
    transition: all 0.2s;
    &:hover { transform: scale(1.15); }
  }
  .crumb :deep(.el-breadcrumb__inner) { transition: color 0.2s; }
}
html.dark .header-left {
  .collapse-btn { color: #a9b8d4; &:hover { color: #36d399; } }
  .crumb :deep(.el-breadcrumb__inner) { color: #6b7a99; }
  .crumb :deep(.el-breadcrumb__item:last-child .el-breadcrumb__inner) { color: #36d399; }
}
html:not(.dark) .header-left {
  .collapse-btn { color: #64748b; &:hover { color: #00a374; } }
  .crumb :deep(.el-breadcrumb__inner) { color: #64748b; }
  .crumb :deep(.el-breadcrumb__item:last-child .el-breadcrumb__inner) { color: #00a374; font-weight: 500; }
}

.header-right {
  display: flex;
  align-items: center;
  gap: 18px;

  .header-icon {
    cursor: pointer;
    transition: all 0.3s;
    &:hover { transform: rotate(180deg); }
  }

  .user-info {
    display: flex;
    align-items: center;
    gap: 8px;
    cursor: pointer;
    padding: 4px 10px;
    border-radius: 20px;
    transition: background 0.2s;

    .avatar {
      background: linear-gradient(135deg, #00c48c, #1677ff);
      color: #fff;
      font-weight: 600;
    }
    .user-name { font-size: 13px; }
  }
}
html.dark .header-right {
  .header-icon { color: #a9b8d4; &:hover { color: #36d399; } }
  .user-info {
    &:hover { background: rgba(0, 196, 140, 0.1); }
    .user-name { color: #e6f1ff; }
  }
}
html:not(.dark) .header-right {
  .header-icon { color: #64748b; &:hover { color: #00a374; } }
  .user-info {
    &:hover { background: rgba(0, 196, 140, 0.08); }
    .user-name { color: #1f2937; font-weight: 500; }
  }
}

// ============= 多标签 Tab =============
.tabs-bar {
  margin: 10px 16px 0;
  flex-shrink: 0;
  :deep(.el-scrollbar__wrap) { overflow: hidden; }
}

.tabs-inner {
  display: flex;
  gap: 8px;
  padding-bottom: 6px;
}

.tab-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 14px;
  font-size: 13px;
  border-radius: 8px;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.22s;

  .tab-close {
    font-size: 12px;
    border-radius: 50%;
    padding: 2px;
    &:hover {
      background: rgba(255, 80, 80, 0.3);
      color: #ff6b6b;
    }
  }
}

// --- 深色 Tab ---
html.dark .tab-item {
  color: #6b7a99;
  background: rgba(18, 27, 46, 0.6);
  border: 1px solid rgba(0, 196, 140, 0.15);

  &:hover {
    color: #36d399;
    border-color: rgba(0, 196, 140, 0.4);
  }

  &.active {
    color: #fff;
    background: linear-gradient(135deg, rgba(0, 196, 140, 0.25), rgba(22, 119, 255, 0.18));
    border-color: #00c48c;
    box-shadow: 0 0 14px rgba(0, 196, 140, 0.3);
  }
}

// --- 浅色 Tab ---
html:not(.dark) .tab-item {
  color: #64748b;
  background: #ffffff;
  border: 1px solid #e5e7eb;

  &:hover {
    color: #00a374;
    border-color: rgba(0, 196, 140, 0.4);
    background: rgba(0, 196, 140, 0.04);
  }

  &.active {
    color: #00a374;
    background: rgba(0, 196, 140, 0.1);
    border-color: #00c48c;
    font-weight: 500;
    box-shadow: 0 1px 4px rgba(0, 196, 140, 0.15);
  }
}

// ============= 内容区 =============
.content {
  flex: 1;
  padding: 16px;
  overflow: auto;
  min-height: 0;
}

.fade-enter-active, .fade-leave-active { transition: opacity 0.2s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
