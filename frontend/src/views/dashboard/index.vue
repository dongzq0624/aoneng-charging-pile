<template>
  <div class="dashboard">
    <!-- 顶部欢迎条 -->
    <section class="welcome-row">
      <div class="welcome-left">
        <div class="welcome-greet">
          <span class="greet-emoji">👋</span>
          <span class="greet-text">{{ greetText }}，{{ userName }}！</span>
        </div>
        <div class="welcome-sub">
          今天是 {{ todayText }}，距下班还有 {{ countDown }}。AI 助手已就绪，今日累计处理
          <strong class="hl">{{ todaySessions }}</strong> 次会话。
        </div>
      </div>
      <div class="welcome-right">
        <el-button type="primary" round @click="$router.push('/chat')">
          <el-icon><ChatDotRound /></el-icon>
          开始新对话
        </el-button>
        <el-button round @click="$router.push('/quote/board')">
          <el-icon><Document /></el-icon>
          新建报价
        </el-button>
      </div>
    </section>

    <!-- 数据概览卡片 -->
    <section class="stat-row">
      <div
        v-for="(card, i) in statCards"
        :key="card.key"
        class="stat-card"
        :style="{ animationDelay: `${i * 0.08}s` }"
      >
        <div class="stat-icon" :class="card.theme">
          <el-icon :size="22"><component :is="card.icon" /></el-icon>
        </div>
        <div class="stat-body">
          <div class="stat-value">
            <span class="num">{{ card.display }}</span>
            <span class="unit">{{ card.unit }}</span>
          </div>
          <div class="stat-label">{{ card.label }}</div>
        </div>
        <div class="stat-trend" :class="card.up ? 'up' : 'down'">
          <el-icon><component :is="card.up ? 'CaretTop' : 'CaretBottom'" /></el-icon>
          {{ card.trend }}
        </div>
      </div>
    </section>

    <!-- 主区域：图表 + 快捷入口 -->
    <section class="main-grid">
      <!-- 左列：图表 -->
      <div class="col-main">
        <div class="card chart-card">
          <div class="card-header">
            <h3 class="card-title">会话趋势</h3>
            <span class="card-sub">近 7 日</span>
          </div>
          <div ref="trendRef" class="chart-box"></div>
        </div>

        <div class="chart-grid">
          <div class="card chart-card">
            <div class="card-header">
              <h3 class="card-title">用户意图分布</h3>
            </div>
            <div ref="intentRef" class="chart-box sm"></div>
          </div>
          <div class="card chart-card">
            <div class="card-header">
              <h3 class="card-title">RAG 检索命中率</h3>
            </div>
            <div ref="hitRef" class="chart-box sm"></div>
          </div>
          <div class="card chart-card">
            <div class="card-header">
              <h3 class="card-title">工单状态</h3>
            </div>
            <div ref="ticketRef" class="chart-box sm"></div>
          </div>
        </div>
      </div>

      <!-- 右侧：快捷入口 + 待办 -->
      <div class="col-side">
        <!-- 快捷入口 -->
        <div class="card quick-entry">
          <div class="card-header">
            <h3 class="card-title">快捷入口</h3>
            <span class="card-sub">高频功能</span>
          </div>
          <div class="quick-grid">
            <div
              v-for="m in quickModules"
              :key="m.path"
              class="quick-item"
              @click="$router.push(m.path)"
            >
              <div class="qi-icon" :class="m.theme">
                <el-icon :size="20"><component :is="m.icon" /></el-icon>
              </div>
              <div class="qi-body">
                <div class="qi-title">{{ m.title }}</div>
                <div class="qi-desc">{{ m.desc }}</div>
              </div>
              <el-icon class="qi-arrow"><ArrowRight /></el-icon>
            </div>
          </div>
        </div>

        <!-- 待办提醒 -->
        <div class="card todo-card">
          <div class="card-header">
            <h3 class="card-title">待办事项</h3>
            <el-tag v-if="todoCount > 0" type="warning" size="small" effect="light" round>
              {{ todoCount }} 待处理
            </el-tag>
          </div>
          <ul class="todo-list" v-if="todos.length">
            <li
              v-for="(t, i) in todos"
              :key="i"
              class="todo-item"
              @click="$router.push('/ticket')"
            >
              <span class="dot" :class="t.level"></span>
              <div class="todo-body">
                <div class="todo-title">{{ t.title }}</div>
                <div class="todo-meta">
                  <el-tag size="small" :type="tagTypeOf(t.level)" effect="plain">
                    {{ t.levelText }}
                  </el-tag>
                  <span class="todo-time">{{ t.time }}</span>
                </div>
              </div>
              <el-icon class="todo-arrow"><ArrowRight /></el-icon>
            </li>
          </ul>
          <div v-else class="todo-empty">
            <el-icon :size="36" color="#cbd5e1"><CircleCheck /></el-icon>
            <div>当前没有待办工单</div>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref, nextTick, watch } from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import {
  ChatDotRound, Document, ArrowRight, CircleCheck,
  Odometer, ChatLineSquare, FolderOpened, DataAnalysis, Tickets,
} from '@element-plus/icons-vue'
import { dashboardApi } from '@/api/dashboard'
import { useUserStore } from '@/stores/user'
import { useTheme } from '@/composables/useTheme'

const router = useRouter()
const userStore = useUserStore()
const userName = computed(() => userStore.userName || '同事')
const { theme } = useTheme()

// ── 欢迎区 ──
const greetText = computed(() => {
  const h = new Date().getHours()
  if (h < 6) return '凌晨好'
  if (h < 12) return '早上好'
  if (h < 14) return '中午好'
  if (h < 18) return '下午好'
  return '晚上好'
})
const todayText = computed(() => {
  const d = new Date()
  const week = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][d.getDay()]
  return `${d.getMonth() + 1}月${d.getDate()}日 ${week}`
})
const countDown = computed(() => {
  const now = new Date()
  const off = new Date(now)
  off.setHours(18, 0, 0, 0)
  if (now >= off) return '已下班'
  const m = Math.floor((off.getTime() - now.getTime()) / 60000)
  const h = Math.floor(m / 60)
  const mm = m % 60
  return `${h}小时${mm}分`
})

// ── 统计卡片 ──
interface StatCard {
  key: string
  label: string
  value: number
  unit: string
  icon: string
  trend: string
  up: boolean
  theme: string
  display: string
}
const statCards = ref<StatCard[]>([])
const bgMap: Record<string, string> = {
  session: 'theme-blue',
  resolve: 'theme-indigo',
  hit: 'theme-violet',
  agents: 'theme-amber',
}
const themeMap: Record<string, string> = {
  session: 'theme-blue',
  resolve: 'theme-indigo',
  hit: 'theme-violet',
  agents: 'theme-amber',
}

const trendData = ref<{ days: string[]; sessions: number[] }>({ days: [], sessions: [] })
const intentData = ref<{ name: string; value: number }[]>([])
const hitData = ref<{ months: string[]; values: number[] }>({ months: [], values: [] })
const ticketData = ref<{ name: string; value: number }[]>([])

// ── 快捷入口 ──
const quickModules = ref([
  { path: '/chat',          icon: 'ChatDotRound',   title: '智能助手',   desc: 'Agent 对话',       theme: 'theme-blue' },
  { path: '/quote/product', icon: 'Goods',          title: '产品目录',   desc: 'SKU 管理',         theme: 'theme-emerald' },
  { path: '/quote/board',   icon: 'EditPen',        title: '报价看板',   desc: '创建/编辑报价',    theme: 'theme-indigo' },
  { path: '/quote/order',   icon: 'List',           title: '报价订单',   desc: '历史订单查询',     theme: 'theme-sky' },
  { path: '/ticket',        icon: 'Tickets',        title: '工单中心',   desc: '客户工单处理',     theme: 'theme-amber' },
  { path: '/knowledge',     icon: 'FolderOpened',   title: '知识库',     desc: '语料文档管理',     theme: 'theme-rose' },
  { path: '/rag-observability', icon: 'DataAnalysis', title: '观测看板', desc: '链路追踪/统计',    theme: 'theme-violet' },
  { path: '/rag-eval',      icon: 'Histogram',      title: '评测中心',   desc: '离线评估集',       theme: 'theme-teal' },
])

// ── 待办工单 ──
interface Todo { title: string; level: string; levelText: string; time: string }
const todos = ref<Todo[]>([])
const todoCount = computed(() => todos.value.length)

const tagTypeOf = (level: string): 'primary' | 'warning' | 'danger' | 'info' => {
  if (level === 'high') return 'danger'
  if (level === 'medium') return 'warning'
  return 'info'
}

// ── 图表 refs ──
const trendRef = ref<HTMLElement>()
const intentRef = ref<HTMLElement>()
const hitRef = ref<HTMLElement>()
const ticketRef = ref<HTMLElement>()
const charts: echarts.ECharts[] = []

// axisStyle 根据主题切换
const axisStyle = computed(() => {
  const isDark = theme.value === 'dark'
  return {
    axisLine: { lineStyle: { color: isDark ? 'rgba(148,163,184,0.3)' : '#e2e8f0' } },
    axisLabel: { color: isDark ? '#94a3b8' : '#64748b', fontSize: 11 },
    splitLine: { lineStyle: { color: isDark ? 'rgba(148,163,184,0.1)' : '#f1f5f9' } },
  }
})
const pieBorder = computed(() => theme.value === 'dark' ? '#1e293b' : '#fff')
const legendColor = computed(() => theme.value === 'dark' ? '#94a3b8' : '#64748b')
const tooltipBg = computed(() => theme.value === 'dark' ? '#1e293b' : '#fff')
const tooltipTextColor = computed(() => theme.value === 'dark' ? '#fff' : '#1e293b')

// 主题切换时 resize 图表
watch(theme, () => {
  nextTick(() => initCharts())
})

function initTrend(el: HTMLElement) {
  const c = echarts.init(el)
  c.setOption({
    tooltip: { trigger: 'axis', backgroundColor: tooltipBg.value, borderWidth: 0, textStyle: { color: tooltipTextColor.value } },
    grid: { left: 40, right: 20, top: 20, bottom: 30 },
    xAxis: { type: 'category', data: trendData.value.days, ...axisStyle.value },
    yAxis: { type: 'value', ...axisStyle.value },
    series: [
      {
        name: '会话量',
        type: 'line', smooth: true, symbol: 'circle', symbolSize: 6,
        data: trendData.value.sessions,
        lineStyle: { width: 2.5, color: '#2563eb' },
        itemStyle: { color: '#2563eb' },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(37,99,235,0.25)' },
            { offset: 1, color: 'rgba(37,99,235,0)' }
          ])
        }
      }
    ]
  })
  charts.push(c)
}

function initIntent(el: HTMLElement) {
  const c = echarts.init(el)
  const palette = ['#2563eb', '#6366f1', '#0ea5e9', '#f59e0b', '#ec4899', '#14b8a6']
  c.setOption({
    tooltip: { trigger: 'item', backgroundColor: tooltipBg.value, borderWidth: 0, textStyle: { color: tooltipTextColor.value } },
    legend: { bottom: 0, textStyle: { color: legendColor.value, fontSize: 11 }, itemHeight: 8 },
    series: [
      {
        type: 'pie', radius: ['40%', '65%'], center: ['50%', '45%'],
        avoidLabelOverlap: false,
        itemStyle: { borderColor: pieBorder.value, borderWidth: 2 },
        label: { show: false },
        data: intentData.value.map((d, i) => ({
          ...d, itemStyle: { color: palette[i % palette.length] }
        }))
      }
    ]
  })
  charts.push(c)
}

function initHit(el: HTMLElement) {
  const c = echarts.init(el)
  c.setOption({
    tooltip: { trigger: 'axis', backgroundColor: tooltipBg.value, borderWidth: 0, textStyle: { color: tooltipTextColor.value } },
    grid: { left: 40, right: 16, top: 20, bottom: 30 },
    xAxis: { type: 'category', data: hitData.value.months, ...axisStyle.value },
    yAxis: { type: 'value', max: 100, ...axisStyle.value },
    series: [
      {
        type: 'bar', barWidth: 14,
        data: hitData.value.values,
        itemStyle: {
          borderRadius: [4, 4, 0, 0],
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: '#6366f1' },
            { offset: 1, color: 'rgba(99,102,241,0.2)' }
          ])
        }
      }
    ]
  })
  charts.push(c)
}

function initTicket(el: HTMLElement) {
  const c = echarts.init(el)
  const colorMap: Record<string, string> = { 待处理: '#f59e0b', 处理中: '#2563eb', 已完成: '#10b981', 已取消: '#94a3b8' }
  c.setOption({
    tooltip: { trigger: 'item', backgroundColor: tooltipBg.value, borderWidth: 0, textStyle: { color: tooltipTextColor.value } },
    legend: { bottom: 0, textStyle: { color: legendColor.value, fontSize: 11 }, itemHeight: 8 },
    series: [
      {
        type: 'pie', radius: '60%', center: ['50%', '45%'],
        itemStyle: { borderColor: pieBorder.value, borderWidth: 2 },
        label: { show: false },
        data: ticketData.value.map((d) => ({
          ...d, itemStyle: { color: colorMap[d.name] || '#94a3b8' }
        }))
      }
    ]
  })
  charts.push(c)
}

function initCharts() {
  charts.forEach((c) => c.dispose())
  charts.length = 0
  if (trendRef.value) initTrend(trendRef.value)
  if (intentRef.value) initIntent(intentRef.value)
  if (hitRef.value) initHit(hitRef.value)
  if (ticketRef.value) initTicket(ticketRef.value)
}

function countUp(card: StatCard) {
  const duration = 1200
  const start = performance.now()
  const tick = (now: number) => {
    const p = Math.min((now - start) / duration, 1)
    const eased = 1 - Math.pow(1 - p, 3)
    card.display = Math.round(card.value * eased).toLocaleString()
    if (p < 1) requestAnimationFrame(tick)
  }
  requestAnimationFrame(tick)
}

// 今日会话数：从后端 trend 最后一天的 sessions 值取
const todaySessions = ref('—')

async function loadStats() {
  try {
    const data = await dashboardApi.stats()
    statCards.value = (data.statCards || []).map((c: any) => ({
      ...c,
      theme: bgMap[c.key] || 'theme-blue',
      display: '0'
    }))
    trendData.value = data.trend || { days: [], sessions: [] }
    intentData.value = data.intent || []
    hitData.value = data.hit || { months: [], values: [] }
    ticketData.value = data.ticket || []

    // 今日会话：取趋势最后一天
    if (trendData.value.sessions.length) {
      todaySessions.value = trendData.value.sessions[trendData.value.sessions.length - 1].toString()
    }

    statCards.value.forEach(countUp)

    // 待办提醒：前端根据后端真实 ticket + intent 数据动态编排
    const pending = ticketData.value.find((t: any) => t.name === '待处理')?.value || 0
    const processing = ticketData.value.find((t: any) => t.name === '处理中')?.value || 0
    todos.value = []
    if (pending > 0) {
      todos.value.push({ title: `${pending} 个工单待分配`, level: 'high', levelText: '待处理', time: '立即处理' })
    }
    if (processing > 0) {
      todos.value.push({ title: `${processing} 个工单处理中`, level: 'medium', levelText: '处理中', time: '跟踪中' })
    }
    if (intentData.value.length) {
      const top = intentData.value[0]
      todos.value.push({
        title: `「${top.name}」高频意图 ${top.value} 次`,
        level: 'low', levelText: '分析', time: '近 7 日'
      })
    }

    await nextTick()
    initCharts()
  } catch {
    ElMessage.error('加载统计数据失败')
  }
}

function resize() { charts.forEach((c) => c.resize()) }

onMounted(() => { loadStats(); window.addEventListener('resize', resize) })
onBeforeUnmount(() => { window.removeEventListener('resize', resize); charts.forEach((c) => c.dispose()) })
</script>

<style lang="scss" scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

// ===== 欢迎条 =====
.welcome-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px 24px;
  background: linear-gradient(135deg, #eff6ff 0%, #f8fafc 60%, #f5f3ff 100%);
  border-radius: 12px;
  border: 1px solid #e2e8f0;

  .welcome-greet {
    display: flex; align-items: center; gap: 8px;
    .greet-emoji { font-size: 22px; }
    .greet-text { font-size: 18px; font-weight: 600; color: #1e293b; }
  }
  .welcome-sub {
    margin-top: 6px; font-size: 13px; color: #64748b;
    .hl { color: #2563eb; font-weight: 600; margin: 0 2px; }
  }
  .welcome-right { display: flex; gap: 10px; }
}

// ===== 统计卡片 =====
.stat-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
}
.stat-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 20px 22px;
  background: #fff;
  border: 1px solid #eef2f7;
  border-radius: 12px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
  animation: fadeInUp 0.5s ease both;
  transition: box-shadow 0.2s ease, transform 0.2s ease;

  &:hover {
    box-shadow: 0 4px 16px rgba(15, 23, 42, 0.08);
    transform: translateY(-1px);
  }

  .stat-icon {
    width: 48px; height: 48px;
    border-radius: 12px;
    display: flex; align-items: center; justify-content: center;
    color: #fff; flex-shrink: 0;
  }
  .theme-blue    { background: linear-gradient(135deg, #2563eb, #3b82f6); }
  .theme-indigo  { background: linear-gradient(135deg, #4f46e5, #6366f1); }
  .theme-violet  { background: linear-gradient(135deg, #7c3aed, #8b5cf6); }
  .theme-amber   { background: linear-gradient(135deg, #d97706, #f59e0b); }

  .stat-body { flex: 1; min-width: 0; }
  .stat-value {
    display: flex; align-items: baseline; gap: 4px;
    .num { font-size: 26px; font-weight: 700; font-family: 'DIN Alternate', sans-serif; color: #1e293b; }
    .unit { font-size: 12px; color: #94a3b8; }
  }
  .stat-label { font-size: 13px; color: #64748b; margin-top: 2px; }
  .stat-trend {
    font-size: 12px; display: flex; align-items: center; gap: 1px; flex-shrink: 0;
    &.up { color: #10b981; }
    &.down { color: #ef4444; }
  }
}

// ===== 主区域网格 =====
.main-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: 20px;
}
.col-main { display: flex; flex-direction: column; gap: 16px; }
.col-side { display: flex; flex-direction: column; gap: 16px; }

.card {
  background: #fff;
  border: 1px solid #eef2f7;
  border-radius: 12px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}
.card-header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding: 16px 20px 0;
}
.card-title {
  font-size: 15px;
  font-weight: 600;
  color: #1e293b;
  margin: 0;
  padding-left: 10px;
  border-left: 3px solid #2563eb;
}
.card-sub { font-size: 12px; color: #94a3b8; }

.chart-card { padding-bottom: 16px; }
.chart-box { height: 280px; padding: 12px 16px 4px; }
.chart-box.sm { height: 200px; }

.chart-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
}

// ===== 快捷入口 =====
.quick-entry {
  padding-bottom: 4px;
  .quick-grid {
    padding: 14px 16px 12px;
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 10px;
  }
  .quick-item {
    display: flex; align-items: center; gap: 10px;
    padding: 12px 10px;
    border-radius: 10px;
    cursor: pointer;
    transition: background 0.2s ease, box-shadow 0.2s ease;
    &:hover {
      background: #f8fafc;
      box-shadow: inset 0 0 0 1px #e2e8f0;
    }
    .qi-icon {
      width: 36px; height: 36px; border-radius: 9px;
      display: flex; align-items: center; justify-content: center;
      color: #fff; flex-shrink: 0;
    }
    .theme-emerald { background: linear-gradient(135deg, #059669, #10b981); }
    .theme-sky      { background: linear-gradient(135deg, #0284c7, #0ea5e9); }
    .theme-rose     { background: linear-gradient(135deg, #e11d48, #f43f5e); }
    .theme-teal     { background: linear-gradient(135deg, #0d9488, #14b8a6); }

    .qi-body { flex: 1; min-width: 0; }
    .qi-title { font-size: 13px; font-weight: 600; color: #1e293b; }
    .qi-desc { font-size: 11px; color: #94a3b8; margin-top: 1px; }
    .qi-arrow { color: #cbd5e1; flex-shrink: 0; }
  }
}

// ===== 待办 =====
.todo-card { padding-bottom: 4px; }
.todo-list { list-style: none; padding: 8px 12px 12px; margin: 0; }
.todo-item {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 10px; border-radius: 8px; cursor: pointer;
  transition: background 0.2s ease;
  &:hover { background: #f8fafc; }
  .dot {
    width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0;
    &.high { background: #ef4444; }
    &.medium { background: #f59e0b; }
    &.low { background: #2563eb; }
  }
  .todo-body { flex: 1; min-width: 0; }
  .todo-title { font-size: 13px; color: #1e293b; font-weight: 500; }
  .todo-meta { margin-top: 4px; display: flex; align-items: center; gap: 8px; }
  .todo-time { font-size: 11px; color: #94a3b8; }
  .todo-arrow { color: #cbd5e1; flex-shrink: 0; }
}
.todo-empty {
  padding: 24px 16px;
  text-align: center;
  color: #94a3b8;
  font-size: 13px;
  display: flex; flex-direction: column; gap: 8px; align-items: center;
}

@keyframes fadeInUp {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}

// ===== 响应式 =====
@media (max-width: 1280px) {
  .stat-row { grid-template-columns: repeat(2, 1fr); }
  .main-grid { grid-template-columns: 1fr; }
  .chart-grid { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 768px) {
  .stat-row { grid-template-columns: repeat(2, 1fr); }
  .chart-grid { grid-template-columns: 1fr; }
  .welcome-row { flex-direction: column; align-items: flex-start; gap: 12px; }
}

// ===== 深色模式覆盖（非 scoped，独立 style 块生效）=====
</style>

<!-- 非 scoped 深色覆盖：html.dark 由 useTheme() 加上，这里直接命中全局 -->
<style lang="scss">
html.dark .dashboard {
  .welcome-row {
    background: linear-gradient(135deg, #0f172a 0%, #1e293b 60%, #1e1b4b 100%);
    border-color: rgba(148, 163, 184, 0.15);
    .welcome-greet .greet-text { color: #e2e8f0; }
    .welcome-sub { color: #94a3b8; }
    .welcome-sub .hl { color: #60a5fa; }
  }

  .stat-card {
    background: #1e293b !important;
    border-color: rgba(148, 163, 184, 0.12) !important;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.3) !important;
    &:hover { box-shadow: 0 4px 16px rgba(0, 0, 0, 0.4) !important; }
    .stat-icon {
      background: linear-gradient(135deg, #4f46e5, #6366f1) !important;
      box-shadow: 0 2px 12px rgba(99, 102, 241, 0.4);
    }
    .stat-value .num { color: #f1f5f9; }
    .stat-value .unit { color: #64748b; }
    .stat-label { color: #94a3b8; }
    .stat-trend.up { color: #34d399; }
    .stat-trend.down { color: #f87171; }
  }

  .card {
    background: #1e293b !important;
    border-color: rgba(148, 163, 184, 0.12) !important;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.3) !important;
  }
  .card-header .card-title {
    color: #e2e8f0 !important;
    border-left-color: #60a5fa !important;
  }
  .card-header .card-sub { color: #64748b !important; }

  .quick-entry .quick-item {
    .qi-icon { box-shadow: 0 2px 10px rgba(0, 0, 0, 0.3); }
    .qi-title { color: #e2e8f0 !important; }
    .qi-desc { color: #94a3b8 !important; }
    .qi-arrow { color: #475569 !important; }
    &:hover {
      background: #334155 !important;
      box-shadow: inset 0 0 0 1px rgba(148, 163, 184, 0.25) !important;
    }
  }

  .todo-item {
    .todo-title { color: #e2e8f0 !important; }
    .todo-time { color: #94a3b8 !important; }
    .todo-arrow { color: #475569 !important; }
    &:hover { background: #334155 !important; }
  }
  .todo-empty { color: #64748b !important; }
}
</style>
