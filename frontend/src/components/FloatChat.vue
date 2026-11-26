<template>
  <div class="float-chat">
    <!-- 悬浮按钮：/chat 路由时隐藏，由页面内 ChatView 取代 -->
    <button
      v-show="showFab()"
      class="fc-fab"
      :class="{ active: open && !fullscreen }"
      @click="toggle"
      aria-label="打开 AI 助手"
    >
      <el-icon :size="22"><ChatDotRound /></el-icon>
      <span v-if="unread > 0" class="fc-badge">{{ unread > 99 ? '99+' : unread }}</span>
    </button>

    <!-- 居中弹窗（常规尺寸） -->
    <transition name="fc-drawer">
      <div v-if="showDrawer()" class="fc-drawer-wrap" @click.self="close">
        <div class="fc-drawer">
          <div class="fc-header">
            <div class="fc-header-left">
              <div class="fc-ai-badge">
                <el-icon :size="16"><Cpu /></el-icon>
                <span class="fc-pulse-dot" />
              </div>
              <div class="fc-title-group">
                <div class="fc-title-gradient">AI 智能助手</div>
                <div class="fc-subtitle">意图识别 · 知识问答 · 报价方案</div>
              </div>
            </div>
            <div class="fc-header-actions">
              <el-tooltip content="嵌入右侧面板" placement="top">
                <el-button link size="small" @click="embedToSidebar">
                  <el-icon :size="16"><Monitor /></el-icon>
                </el-button>
              </el-tooltip>
              <el-tooltip content="全屏" placement="top">
                <el-button link size="small" @click="goFullscreen">
                  <el-icon :size="16"><FullScreen /></el-icon>
                </el-button>
              </el-tooltip>
              <el-tooltip content="关闭" placement="top">
                <el-button link size="small" @click="close">
                  <el-icon :size="16"><Close /></el-icon>
                </el-button>
              </el-tooltip>
            </div>
          </div>
          <div class="fc-body">
            <ChatView embedded @request-fullscreen="goFullscreen" @close="close" />
          </div>
        </div>
      </div>
    </transition>

    <!-- 全屏模式 -->
    <transition name="fc-full">
      <div v-if="showFullscreen()" class="fc-fullscreen">
        <div class="fc-full-header">
          <div class="fc-header-left">
            <div class="fc-ai-badge">
              <el-icon :size="16"><Cpu /></el-icon>
              <span class="fc-pulse-dot" />
            </div>
            <div class="fc-title-group">
              <div class="fc-title-gradient">AI 智能助手 · 全屏</div>
              <div class="fc-subtitle">意图识别 · 知识问答 · 报价方案</div>
            </div>
          </div>
          <div class="fc-header-actions">
            <el-tooltip content="退出全屏" placement="top">
              <el-button link size="small" @click="exitFullscreen">
                <el-icon :size="16"><ScaleToOriginal /></el-icon>
              </el-button>
            </el-tooltip>
            <el-tooltip content="关闭" placement="top">
              <el-button link size="small" @click="close">
                <el-icon :size="16"><Close /></el-icon>
              </el-button>
            </el-tooltip>
          </div>
        </div>
        <div class="fc-full-body">
          <ChatView @request-fullscreen="exitFullscreen" @close="close" />
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ChatDotRound, Close, Cpu, FullScreen, Monitor, ScaleToOriginal } from '@element-plus/icons-vue'
import ChatView from '@/views/chat/index.vue'

const route = useRoute()
const router = useRouter()

const open = ref(false)
const fullscreen = ref(false)
const unread = ref(0)

const showFab = () => route.path !== '/chat' && !fullscreen.value && !open.value
const showDrawer = () => open.value && !fullscreen.value
const showFullscreen = () => open.value && fullscreen.value

function toggle() {
  if (open.value) close()
  else open.value = true
}

function close() {
  open.value = false
  fullscreen.value = false
}

function goFullscreen() { fullscreen.value = true }
function exitFullscreen() { fullscreen.value = false }

/** 嵌入 → 走路由跳转 /chat，跟左侧菜单点一样 */
function embedToSidebar() {
  close()
  router.push('/chat')
}
</script>

<style lang="scss" scoped>
.float-chat {
  position: fixed;
  z-index: 2000;
}

// ============= 悬浮按钮 =============
.fc-fab {
  position: fixed;
  right: 28px;
  bottom: 88px;
  width: 52px;
  height: 52px;
  border-radius: 50%;
  border: none;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  background: linear-gradient(135deg, #1e40af, #2563eb);
  box-shadow: 0 4px 16px rgba(99, 102, 241, 0.4);
  transition: all 0.28s ease;

  &:hover { transform: scale(1.08); box-shadow: 0 6px 22px rgba(99, 102, 241, 0.55); }
  &:active { transform: scale(0.96); }

  &.active { transform: rotate(360deg) scale(1.05); }

  .fc-badge {
    position: absolute;
    top: -4px;
    right: -4px;
    min-width: 18px;
    height: 18px;
    padding: 0 5px;
    border-radius: 9px;
    font-size: 10px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    background: #ff4d4f;
    color: #fff;
    border: 2px solid inherit;
  }
}
html:not(.dark) .fc-fab { box-shadow: 0 4px 16px rgba(99, 102, 241, 0.35); }

// ============= 居中弹窗 =============
.fc-drawer-wrap {
  position: fixed;
  inset: 0;
  z-index: 2000;
  background: rgba(15, 23, 42, 0.5);
  backdrop-filter: blur(8px);
  display: flex;
  justify-content: center;
  align-items: center;
}

.fc-drawer {
  width: min(1100px, 94vw);
  height: min(82vh, 740px);
  background: #fff;
  display: flex;
  flex-direction: column;
  border-radius: 20px;
  box-shadow: 0 32px 80px rgba(0, 0, 0, 0.28), 0 0 0 1px rgba(255,255,255,0.5) inset;
  overflow: hidden;
  position: relative;

  // 顶部渐变光带装饰
  &::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 3px;
    background: linear-gradient(90deg, #1e40af, #2563eb, #7c3aed, #1e40af);
    background-size: 300% 100%;
    animation: fc-rainbow 8s linear infinite;
    z-index: 1;
  }
}

@keyframes fc-rainbow {
  0% { background-position: 0% 50%; }
  100% { background-position: 300% 50%; }
}

html.dark .fc-drawer {
  background: #0f172a;
  box-shadow: 0 32px 80px rgba(0, 0, 0, 0.6), 0 0 0 1px rgba(37, 99, 235, 0.2) inset;
}

// ============= 头部 =============
.fc-header, .fc-full-header {
  flex-shrink: 0;
  height: 60px;
  padding: 0 20px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  position: relative;
  z-index: 2;

  // 毛玻璃渐变背景
  background: linear-gradient(135deg, rgba(37, 99, 235, 0.08), rgba(99, 102, 241, 0.06));
  backdrop-filter: blur(12px);
  border-bottom: 1px solid rgba(0, 0, 0, 0.06);
}
html.dark .fc-header, html.dark .fc-full-header {
  background: linear-gradient(135deg, rgba(37, 99, 235, 0.12), rgba(99, 102, 241, 0.08));
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.fc-header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.fc-ai-badge {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: linear-gradient(135deg, #1e40af, #2563eb);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  position: relative;
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.35);

  .fc-pulse-dot {
    position: absolute;
    top: -2px;
    right: -2px;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: #22c55e;
    border: 2px solid #fff;
    animation: fc-pulse 2s ease-in-out infinite;
  }
}
html.dark .fc-ai-badge .fc-pulse-dot { border-color: #0f172a; }

@keyframes fc-pulse {
  0%, 100% { box-shadow: 0 0 0 0 rgba(34, 197, 94, 0.6); transform: scale(1); }
  50% { box-shadow: 0 0 0 6px rgba(34, 197, 94, 0); transform: scale(1.1); }
}

.fc-title-group { display: flex; flex-direction: column; line-height: 1.2; }
.fc-title-gradient {
  font-weight: 700;
  font-size: 15px;
  background: linear-gradient(135deg, #1e40af, #2563eb);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
  letter-spacing: 0.3px;
}
html.dark .fc-title-gradient {
  background: linear-gradient(135deg, #3b82f6, #60a5fa);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
}

.fc-subtitle {
  font-size: 11px;
  color: #94a3b8;
  margin-top: 2px;
  letter-spacing: 0.5px;
}
html.dark .fc-subtitle { color: #6b7a99; }

.fc-header-actions {
  display: flex;
  gap: 2px;
  :deep(.el-button) {
    color: #64748b;
    &:hover { color: #1e40af; background: rgba(37, 99, 235, 0.1); }
  }
}
html.dark .fc-header-actions :deep(.el-button) {
  color: #94a3b8;
  &:hover { color: #3b82f6; background: rgba(37, 99, 235, 0.12); }
}

.fc-body { flex: 1; min-height: 0; overflow: hidden; }

// ============= 全屏 =============
.fc-fullscreen {
  position: fixed;
  inset: 0;
  z-index: 2000;
  background: #fff;
  display: flex;
  flex-direction: column;

  .fc-full-body { flex: 1; min-height: 0; overflow: hidden; }
}
html.dark .fc-fullscreen { background: #0f172a; }

// ============= 过渡动画 =============
.fc-drawer-enter-active, .fc-drawer-leave-active { transition: opacity 0.3s ease; }
.fc-drawer-enter-active .fc-drawer, .fc-drawer-leave-active .fc-drawer {
  transition: transform 0.35s cubic-bezier(0.34, 1.56, 0.64, 1), opacity 0.3s ease;
}
.fc-drawer-enter-from, .fc-drawer-leave-to { opacity: 0; }
.fc-drawer-enter-from .fc-drawer, .fc-drawer-leave-to .fc-drawer {
  transform: scale(0.9) translateY(20px); opacity: 0;
}

.fc-full-enter-active, .fc-full-leave-active { transition: all 0.3s cubic-bezier(0.4,0,0.2,1); }
.fc-full-enter-from, .fc-full-leave-to { opacity: 0; transform: scale(0.98); }

// 移动端适配
@media (max-width: 640px) {
  .fc-drawer { width: 100vw; height: 100vh; border-radius: 0; }
  .fc-fab { right: 16px; bottom: 72px; width: 48px; height: 48px; }
}
</style>
