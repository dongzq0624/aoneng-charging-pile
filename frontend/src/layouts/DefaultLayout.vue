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
        <el-menu-item v-for="item in menuList" :key="item.path" :index="item.path">
          <el-icon><component :is="item.meta?.icon" /></el-icon>
          <template #title>{{ item.meta?.title }}</template>
        </el-menu-item>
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
            <el-breadcrumb-item>{{ route.meta?.title }}</el-breadcrumb-item>
          </el-breadcrumb>
        </div>
        <div class="header-right">
          <el-tooltip content="刷新" placement="bottom">
            <el-icon class="header-icon" :size="18" @click="reload"><Refresh /></el-icon>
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
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { routes } from '@/router'
import { useAppStore } from '@/stores/app'
import { useUserStore } from '@/stores/user'
import { ElMessage, ElMessageBox } from 'element-plus'

const route = useRoute()
const router = useRouter()
const appStore = useAppStore()
const userStore = useUserStore()

/** 从路由配置生成菜单（单一信息源，过滤 hidden） */
const menuList = computed(() => {
  const layout = routes.find((r) => r.path === '/')
  return (layout?.children || [])
    .filter((c) => !c.meta?.hidden)
    .map((c) => ({ ...c, path: '/' + c.path }))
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

// ===== 侧边栏 =====
.sidebar {
  width: 230px;
  height: 100%;
  display: flex;
  flex-direction: column;
  background: linear-gradient(180deg, rgba(12, 20, 38, 0.95) 0%, rgba(8, 13, 26, 0.95) 100%);
  border-right: 1px solid $border-color;
  backdrop-filter: blur(10px);
  transition: width 0.28s ease;
  position: relative;
  z-index: 10;

  &.collapsed {
    width: 64px;
  }

  &::after {
    content: '';
    position: absolute;
    top: 0;
    right: 0;
    bottom: 0;
    width: 1px;
    background: linear-gradient(180deg, transparent, rgba(0, 196, 140, 0.4), transparent);
  }
}

.logo {
  height: 60px;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 18px;
  border-bottom: 1px solid $border-color;

  .logo-icon {
    width: 36px;
    height: 36px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: linear-gradient(135deg, $primary, $accent);
    color: #fff;
    box-shadow: 0 0 16px rgba(0, 196, 140, 0.5);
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
      color: $text-secondary;
      letter-spacing: 2px;
    }
  }
}

.side-menu {
  flex: 1;
  padding: 12px 10px;
  overflow-y: auto;
  overflow-x: hidden;

  :deep(.el-menu-item) {
    height: 46px;
    line-height: 46px;
    margin-bottom: 6px;
    border-radius: 10px;
    color: $text-regular;
    transition: all 0.25s ease;

    &:hover {
      background: rgba(0, 196, 140, 0.08) !important;
      color: $primary-light;
    }

    &.is-active {
      background: linear-gradient(90deg, rgba(0, 196, 140, 0.22), rgba(0, 196, 140, 0.02)) !important;
      color: $primary-light !important;
      box-shadow: inset 3px 0 0 $primary, 0 0 14px rgba(0, 196, 140, 0.25);
    }
  }
}

// ===== 主区域 =====
.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  height: 100%;
}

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

.header-left {
  display: flex;
  align-items: center;
  gap: 16px;

  .collapse-btn {
    cursor: pointer;
    color: $text-regular;
    transition: all 0.2s;
    &:hover {
      color: $primary-light;
      transform: scale(1.15);
    }
  }
  .crumb {
    :deep(.el-breadcrumb__inner) {
      color: $text-secondary;
    }
    :deep(.el-breadcrumb__item:last-child .el-breadcrumb__inner) {
      color: $primary-light;
    }
  }
}

.header-right {
  display: flex;
  align-items: center;
  gap: 18px;

  .header-icon {
    cursor: pointer;
    color: $text-regular;
    transition: all 0.3s;
    &:hover {
      color: $primary-light;
      transform: rotate(180deg);
    }
  }

  .user-info {
    display: flex;
    align-items: center;
    gap: 8px;
    cursor: pointer;
    padding: 4px 10px;
    border-radius: 20px;
    transition: background 0.2s;

    &:hover {
      background: rgba(0, 196, 140, 0.1);
    }

    .avatar {
      background: linear-gradient(135deg, $primary, $accent);
      color: #fff;
      font-weight: 600;
    }
    .user-name {
      color: $text-primary;
      font-size: 13px;
    }
  }
}

// ===== 多标签 =====
.tabs-bar {
  margin: 10px 16px 0;
  flex-shrink: 0;

  :deep(.el-scrollbar__wrap) {
    overflow: hidden;
  }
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
  color: $text-secondary;
  background: rgba(18, 27, 46, 0.6);
  border: 1px solid $border-color;
  border-radius: 8px;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.25s;

  &:hover {
    color: $primary-light;
    border-color: rgba(0, 196, 140, 0.4);
  }

  &.active {
    color: #fff;
    background: linear-gradient(135deg, rgba(0, 196, 140, 0.25), rgba(22, 119, 255, 0.18));
    border-color: $primary;
    box-shadow: 0 0 14px rgba(0, 196, 140, 0.3);
  }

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

// ===== 内容区 =====
.content {
  flex: 1;
  padding: 16px;
  overflow: auto;
  min-height: 0;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
