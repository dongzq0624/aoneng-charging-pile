<template>
  <div class="dashboard">
    <!-- ===== Hero 欢迎条 ===== -->
    <section class="hero-bar" data-show="true">
      <div class="hero-bg"></div>
      <div class="hero-content">
        <div class="hero-left">
          <div class="hero-greet">
            <span class="hero-emoji">👋</span>
            <span class="hero-text">{{ greetText }}，{{ userName }}</span>
            <span class="hero-badge">AI 助手已就绪</span>
          </div>
          <div class="hero-sub">
            {{ todayText }} · 距下班 {{ countDown }} · 今日累计处理
            <strong class="hero-hi">{{ todaySessions }}</strong> 次会话
          </div>
        </div>
        <div class="hero-right">
          <button class="hero-btn primary" @click="$router.push('/chat')">
            <el-icon><ChatDotRound /></el-icon>开始新对话
          </button>
          <button class="hero-btn" @click="$router.push('/quote/board')">
            <el-icon><EditPen /></el-icon>新建报价
          </button>
          <button class="hero-btn ghost" @click="$router.push('/eval/agent')">
            <el-icon><Histogram /></el-icon>Agent 评测
          </button>
        </div>
      </div>
    </section>

    <!-- ===== 统计卡片行（5 张）===== -->
    <section class="stat-row" data-show="true">
      <div
        v-for="(card, i) in statCards"
        :key="card.key"
        class="stat-card"
        :class="card.theme"
        :style="{ animationDelay: `${i * 0.06}s` }"
      >
        <div class="stat-glow"></div>
        <div class="stat-inner">
          <div class="stat-top">
            <div class="stat-icon">
              <el-icon :size="20"><component :is="card.icon" /></el-icon>
            </div>
            <div v-if="card.trend" class="stat-trend" :class="card.up ? 'up' : 'down'">
              <el-icon><component :is="card.up ? 'CaretTop' : 'CaretBottom'" /></el-icon>
              {{ card.trend }}
            </div>
          </div>
          <div class="stat-value">
            <span class="num">{{ card.display }}</span>
            <span class="unit">{{ card.unit }}</span>
          </div>
          <div class="stat-label">{{ card.label }}</div>
        </div>
      </div>
    </section>

    <!-- ===== 快捷入口 ===== -->
    <section class="quick-strip" data-show="true">
      <div v-for="m in quickModules" :key="m.path" class="quick-item" @click="$router.push(m.path)">
        <div class="qi-icon" :class="m.theme">
          <el-icon :size="18"><component :is="m.icon" /></el-icon>
        </div>
        <div class="qi-body">
          <div class="qi-title">{{ m.title }}</div>
          <div class="qi-desc">{{ m.desc }}</div>
        </div>
      </div>
    </section>

    <!-- ===== 主图表区 ===== -->
    <section class="grid-3">
      <div class="card span-2" data-chart="trend">
          <div class="card-header">
            <div class="card-title-wrap">
              <span class="card-title-bar"></span>
              <h3 class="card-title">会话趋势</h3>
            </div>
            <span class="card-sub">近 7 日用户消息量</span>
          </div>
          <div ref="trendRef" class="chart-box chart-lg"></div>
      </div>

      <!-- 待办 -->
      <div class="card todo-card">
        <div class="card-header">
          <div class="card-title-wrap">
            <span class="card-title-bar amber"></span>
            <h3 class="card-title">待办事项</h3>
          </div>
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
          <el-icon :size="32" class="empty-icon"><CircleCheck /></el-icon>
          <div>当前没有待办工单</div>
        </div>
      </div>
          <div class="card" data-chart="intent">
            <div class="card-header">
              <div class="card-title-wrap">
                <span class="card-title-bar violet"></span>
                <h3 class="card-title">用户意图分布</h3>
              </div>
            </div>
            <div ref="intentRef" class="chart-box chart-sm"></div>
          </div>
          <div class="card" data-chart="hit">
            <div class="card-header">
              <div class="card-title-wrap">
                <span class="card-title-bar indigo"></span>
                <h3 class="card-title">Agent 识别准确率</h3>
              </div>
              <span class="card-sub">近 6 月月度</span>
            </div>
            <div ref="hitRef" class="chart-box chart-sm"></div>
          </div>
          <div class="card" data-chart="ticket">
            <div class="card-header">
              <div class="card-title-wrap">
                <span class="card-title-bar amber"></span>
                <h3 class="card-title">工单状态</h3>
              </div>
            </div>
            <div ref="ticketRef" class="chart-box chart-sm"></div>
          </div>
    </section>

    <!-- ===== RAG 知识问答 ===== -->
    <section class="rag-row">
      <div class="card rag-card">
        <div class="card-header">
          <div class="card-title-wrap">
            <span class="card-title-bar blue"></span>
            <h3 class="card-title">RAG 检索质量</h3>
          </div>
          <span class="card-sub">最近一次 RAG 评测</span>
        </div>
        <div v-if="rag.retrieval.length" class="metric-list">
          <div v-for="m in rag.retrieval" :key="m.key" class="metric-row">
            <span class="metric-label">{{ m.label }}</span>
            <div class="metric-bar"><i :style="{ width: barWidth(m.value) }"></i></div>
            <span class="metric-value">{{ fmtPctValue(m.value) }}</span>
          </div>
        </div>
        <div v-else class="todo-empty">还没有 RAG 评测记录</div>
      </div>

      <div class="card rag-card">
        <div class="card-header">
          <div class="card-title-wrap">
            <span class="card-title-bar teal"></span>
            <h3 class="card-title">RAG 回答质量</h3>
          </div>
          <span v-if="rag.evalInfo" class="card-sub">评测 #{{ rag.evalInfo.id }} · {{ rag.evalInfo.total_queries }} 题</span>
        </div>
        <div v-if="rag.generation.length" class="metric-list">
          <div v-for="m in rag.generation" :key="m.key" class="metric-row">
            <span class="metric-label">{{ m.label }}</span>
            <div class="metric-bar"><i :style="{ width: barWidth(m.value) }"></i></div>
            <span class="metric-value">{{ fmtPctValue(m.value) }}</span>
          </div>
        </div>
        <div v-else class="todo-empty">还没有 RAG 评测记录</div>
        <div v-if="rag.evalInfo" class="rag-foot">
          <span>
            检索 Bad Case {{ rag.evalInfo.bad_case_count }} 个 · 生成 Bad Case {{ rag.evalInfo.gen_bad_case_count }} 个
          </span>
          <span v-if="rag.evalInfo.evaluated_at">{{ rag.evalInfo.evaluated_at }}</span>
        </div>
      </div>

      <div class="card rag-card">
        <div class="card-header">
          <div class="card-title-wrap">
            <span class="card-title-bar amber"></span>
            <h3 class="card-title">知识库与引用</h3>
          </div>
          <span class="card-sub">RAG 知识来源</span>
        </div>
        <div class="kb-nums">
          <div class="kb-num">
            <div class="n">{{ rag.kb.ready_docs }}<small>/{{ rag.kb.docs }}</small></div>
            <div class="t">就绪文档</div>
          </div>
          <div class="kb-num">
            <div class="n">{{ rag.kb.chunks }}</div>
            <div class="t">知识切片</div>
          </div>
          <div class="kb-num">
            <div class="n">{{ rag.kb.categories }}</div>
            <div class="t">知识目录</div>
          </div>
        </div>
        <div class="metric-row">
          <span class="metric-label">回答引用率</span>
          <div class="metric-bar"><i :style="{ width: barWidth(rag.citation.rate) }"></i></div>
          <span class="metric-value">{{ rag.citation.rate.toFixed(1) }}%</span>
        </div>
        <div class="rag-foot">
          <span>{{ rag.citation.cited }} / {{ rag.citation.total }} 条回答带来源引用</span>
        </div>
        <div v-if="rag.kb.file_types.length" class="kb-types">
          <span v-for="t in rag.kb.file_types" :key="t.name" class="kb-type">{{ t.name }} · {{ t.value }}</span>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref, nextTick, watch, shallowRef } from 'vue'
import { useRouter } from 'vue-router'
import {
  ChatDotRound, EditPen, ArrowRight, CircleCheck,
  Odometer, ChatLineSquare, Cpu, Histogram,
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
  const h = Math.floor(m / 60); const mm = m % 60
  return `${h}小时${mm}分`
})

// ── 统计卡片 ──
interface StatCard {
  key: string
  label: string
  value: number
  unit: string
  icon: string
  trend: string | null
  up: boolean
  theme: string
  display: string
}
const statCards = ref<StatCard[]>([])
const themeMap: Record<string, string> = {
  session:     't-blue',
  intent_rate: 't-violet',
  resolve:     't-indigo',
  agent_pass:  't-teal',
  agents:      't-amber',
}

const trendData  = ref<{ days: string[]; sessions: number[] }>({ days: [], sessions: [] })
const intentData = ref<{ name: string; value: number }[]>([])
const hitData    = ref<{ months: string[]; values: number[] }>({ months: [], values: [] })
const ticketData = ref<{ name: string; value: number }[]>([])

// ── RAG 知识问答 ──
interface RagMetric { key: string; label: string; value: number | null }
interface RagEvalInfo {
  id: number
  total_queries: number
  bad_case_count: number
  gen_bad_case_count: number
  evaluated_at: string | null
}
interface RagData {
  retrieval: RagMetric[]
  generation: RagMetric[]
  evalInfo: RagEvalInfo | null
  kb: { docs: number; ready_docs: number; chunks: number; categories: number; file_types: { name: string; value: number }[] }
  citation: { total: number; cited: number; rate: number }
}
const rag = ref<RagData>({
  retrieval: [], generation: [], evalInfo: null,
  kb: { docs: 0, ready_docs: 0, chunks: 0, categories: 0, file_types: [] },
  citation: { total: 0, cited: 0, rate: 0 },
})
const barWidth = (v: number | null) => (v == null ? '0%' : `${Math.min(100, Math.max(0, v))}%`)
const fmtPctValue = (v: number | null) => (v == null ? '—' : `${v.toFixed(1)}%`)

// ── 今日会话（取 trend 最后一天）──
const todaySessions = ref('—')

// ── 快捷入口 ──
const quickModules = [
  { path: '/chat',              icon: 'ChatDotRound',  title: '智能助手',  desc: 'Agent 对话',         theme: 'qi-blue' },
  { path: '/quote/product',     icon: 'Goods',         title: '产品目录',  desc: 'SKU 管理',           theme: 'qi-emerald' },
  { path: '/quote/board',       icon: 'EditPen',       title: '报价看板',  desc: '创建/编辑报价',      theme: 'qi-indigo' },
  { path: '/quote/order',       icon: 'List',          title: '报价订单',  desc: '历史订单查询',       theme: 'qi-sky' },
  { path: '/ticket',            icon: 'Tickets',       title: '工单中心',  desc: '客户工单处理',       theme: 'qi-amber' },
  { path: '/knowledge',         icon: 'FolderOpened',  title: '知识库',    desc: '语料文档管理',       theme: 'qi-rose' },
  { path: '/observability/rag', icon: 'DataAnalysis',  title: '运行观测',  desc: '链路追踪/统计',      theme: 'qi-violet' },
  { path: '/eval/agent',        icon: 'Histogram',     title: '评测中心',  desc: 'Agent / RAG 评测',   theme: 'qi-teal' },
]

// ── 待办 ──
interface Todo { title: string; level: string; levelText: string; time: string }
const todos = ref<Todo[]>([])
const todoCount = computed(() => todos.value.length)
const tagTypeOf = (level: string): 'primary' | 'warning' | 'danger' | 'info' => {
  if (level === 'high') return 'danger'
  if (level === 'medium') return 'warning'
  return 'info'
}

// ── 图表 refs（懒加载）──
const trendRef = ref<HTMLElement>()
const intentRef = ref<HTMLElement>()
const hitRef   = ref<HTMLElement>()
const ticketRef = ref<HTMLElement>()
const charts: any[] = []
let echartsMod: any = null  // 动态 import

// axisStyle 按主题
const axisStyle = computed(() => {
  const isDark = theme.value === 'dark'
  return {
    axisLine:   { lineStyle: { color: isDark ? 'rgba(148,163,184,0.25)' : '#e2e8f0' } },
    axisLabel:  { color: isDark ? '#94a3b8' : '#64748b', fontSize: 11 },
    splitLine:  { lineStyle: { color: isDark ? 'rgba(148,163,184,0.08)' : '#f1f5f9' } },
  }
})
const pieBorder    = computed(() => theme.value === 'dark' ? '#1e293b' : '#fff')
const legendColor  = computed(() => theme.value === 'dark' ? '#94a3b8' : '#64748b')
const tooltipBg    = computed(() => theme.value === 'dark' ? '#1e293b' : '#ffffff')
const tooltipText  = computed(() => theme.value === 'dark' ? '#e2e8f0' : '#1e293b')

// 主题切换 resize
watch(theme, () => { if (echartsMod) initCharts() })

// ── 计数动画 ──
function countUp(card: StatCard) {
  const duration = 1000
  const start = performance.now()
  const tick = (now: number) => {
    const p = Math.min((now - start) / duration, 1)
    const eased = 1 - Math.pow(1 - p, 3)
    let display: string
    if (card.unit === '%') {
      display = (card.value * eased).toFixed(1)
    } else {
      display = Math.round(card.value * eased).toLocaleString()
    }
    card.display = display
    if (p < 1) requestAnimationFrame(tick)
  }
  requestAnimationFrame(tick)
}

// ── 图表构建 ──
async function ensureEcharts() {
  if (!echartsMod) echartsMod = await import('echarts')
  return echartsMod
}

function initTrend(c: any, echarts: any) {
  c.setOption({
    tooltip: { trigger: 'axis', backgroundColor: tooltipBg.value, borderWidth: 0,
              textStyle: { color: tooltipText.value, fontSize: 12 } },
    grid: { left: 44, right: 20, top: 24, bottom: 36 },
    xAxis: { type: 'category', data: trendData.value.days, ...axisStyle.value, boundaryGap: false },
    yAxis: { type: 'value', ...axisStyle.value },
    series: [{
      name: '消息量', type: 'line', smooth: true, symbol: 'circle', symbolSize: 6,
      data: trendData.value.sessions,
      lineStyle: { width: 3, color: '#4f46e5' },
      itemStyle: { color: '#4f46e5' },
      areaStyle: {
        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: 'rgba(79,70,229,0.28)' },
          { offset: 1, color: 'rgba(79,70,229,0.02)' },
        ])
      }
    }]
  })
}

function initIntent(c: any) {
  const palette = ['#4f46e5', '#0ea5e9', '#14b8a6', '#f59e0b', '#ec4899']
  c.setOption({
    tooltip: { trigger: 'item', backgroundColor: tooltipBg.value, borderWidth: 0,
              textStyle: { color: tooltipText.value } },
    legend: { bottom: 0, type: 'scroll', itemWidth: 10, itemHeight: 10, itemGap: 10, textStyle: { color: legendColor.value, fontSize: 11 } },
    series: [{
      type: 'pie', radius: ['42%', '66%'], center: ['50%', '44%'],
      avoidLabelOverlap: false,
      itemStyle: { borderColor: pieBorder.value, borderWidth: 2, borderRadius: 4 },
      label: { show: false },
      data: intentData.value.length ? intentData.value.map((d, i) => ({
        ...d, itemStyle: { color: palette[i % palette.length] }
      })) : [{ name: '暂无数据', value: 1, itemStyle: { color: '#e2e8f0' } }]
    }]
  })
}

function initHit(c: any) {
  const hasData = hitData.value.values.some(v => v > 0)
  c.setOption({
    tooltip: { trigger: 'axis', backgroundColor: tooltipBg.value, borderWidth: 0,
              textStyle: { color: tooltipText.value } },
    grid: { left: 40, right: 16, top: 24, bottom: 40 },
    xAxis: {
      type: 'category', data: hitData.value.months,
      axisLine: axisStyle.value.axisLine,
      // 月份标签全部显示并倾斜，避免窄卡片里挤在一起
      axisLabel: { color: axisStyle.value.axisLabel.color, fontSize: 10, interval: 0, rotate: 30 },
    },
    yAxis: { type: 'value', max: 100, ...axisStyle.value, axisLabel: { formatter: '{value}%' } },
    series: [{
      type: 'bar', barWidth: 16,
      data: hasData ? hitData.value.values : hitData.value.values.map(() => null),
      itemStyle: {
        borderRadius: [5, 5, 0, 0],
        color: new (echartsMod as any).graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: '#7c3aed' },
          { offset: 1, color: 'rgba(124,58,237,0.15)' },
        ])
      },
      label: {
        show: true, position: 'top', formatter: '{c}%', fontSize: 10,
        color: legendColor.value,
      }
    }]
  })
}

function initTicket(c: any) {
  const colorMap: Record<string, string> = {
    '待处理': '#f59e0b', '处理中': '#2563eb',
    '已完成': '#10b981', '已取消': '#94a3b8',
  }
  const data = ticketData.value.length ? ticketData.value : [{ name: '暂无工单', value: 1 }]
  c.setOption({
    tooltip: { trigger: 'item', backgroundColor: tooltipBg.value, borderWidth: 0,
              textStyle: { color: tooltipText.value } },
    legend: { bottom: 0, type: 'scroll', itemWidth: 10, itemHeight: 10, itemGap: 10, textStyle: { color: legendColor.value, fontSize: 11 } },
    series: [{
      type: 'pie', radius: '62%', center: ['50%', '44%'],
      itemStyle: { borderColor: pieBorder.value, borderWidth: 2, borderRadius: 4 },
      label: { show: false },
      data: data.map((d) => ({
        ...d, itemStyle: { color: colorMap[d.name] || '#94a3b8' }
      }))
    }]
  })
}

function initCharts() {
  if (!echartsMod) return
  charts.forEach(c => c.dispose())
  charts.length = 0
  if (trendRef.value) { const c = echartsMod.init(trendRef.value); initTrend(c, echartsMod); charts.push(c) }
  if (intentRef.value) { const c = echartsMod.init(intentRef.value); initIntent(c); charts.push(c) }
  if (hitRef.value)     { const c = echartsMod.init(hitRef.value);     initHit(c);     charts.push(c) }
  if (ticketRef.value)  { const c = echartsMod.init(ticketRef.value);  initTicket(c);  charts.push(c) }
}

// ── 滚动进入视口动画（IntersectionObserver，show once）──
let io: IntersectionObserver | null = null
function setupScrollAnimate() {
  io = new IntersectionObserver((entries) => {
    entries.forEach(e => {
      if (e.isIntersecting) {
        e.target.classList.add('is-visible')
        io?.unobserve(e.target)
      }
    })
  }, { threshold: 0.15 })
  document.querySelectorAll<HTMLElement>('[data-show], .card, .stat-card, .quick-item').forEach(el => {
    el.classList.add('show-wait')
    io!.observe(el)
  })
}

// ── 主加载 ──
async function loadStats() {
  try {
    const data = await dashboardApi.stats()

    // statCards — 对齐新 key + theme
    statCards.value = (data.statCards || []).map((c: any) => ({
      ...c,
      theme: themeMap[c.key] || 't-blue',
      display: c.unit === '%' ? c.value.toFixed(1) : Math.round(c.value).toString(),
      // trend 后端可能返回 null — 不显示
      trend: c.trend ?? null,
    }))
    statCards.value.forEach(countUp)

    trendData.value  = data.trend  || { days: [], sessions: [] }
    intentData.value = data.intent || []
    hitData.value    = data.hit    || { months: [], values: [] }
    ticketData.value = data.ticket || []
    if (data.rag) rag.value = data.rag

    // 今日会话：与"今日会话量"卡片取同一个值，保证两处一致
    const sessionCard = statCards.value.find((c) => c.key === 'session')
    todaySessions.value = sessionCard ? String(Math.round(sessionCard.value)) : '—'

    // 待办：从 ticket + intent 拼装
    const pending    = ticketData.value.find((t: any) => t.name === '待处理')?.value || 0
    const processing = ticketData.value.find((t: any) => t.name === '处理中')?.value || 0
    const newTodos: Todo[] = []
    if (pending > 0)    newTodos.push({ title: `${pending} 个工单待分配`,   level: 'high',   levelText: '待处理', time: '立即处理' })
    if (processing > 0) newTodos.push({ title: `${processing} 个工单处理中`, level: 'medium', levelText: '处理中', time: '跟踪中' })
    const top = intentData.value[0]
    if (top) newTodos.push({
      title: `「${top.name}」高频 ${top.value} 次`,
      level: 'low', levelText: '分析', time: '近 7 日'
    })
    todos.value = newTodos

    // 图表懒加载：import echarts + 渲染
    await ensureEcharts()
    await nextTick()
    initCharts()
    setupScrollAnimate()
  } catch (e) {
    console.error('[dashboard] loadStats 失败:', e)
  }
}

function resize() { charts.forEach(c => c.resize()) }

onMounted(() => { loadStats(); window.addEventListener('resize', resize) })
onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  charts.forEach(c => c.dispose())
  if (io) io.disconnect()
})
</script>

<style lang="scss" scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

// ===== Hero 欢迎条 =====
.hero-bar {
  position: relative;
  border-radius: 14px;
  padding: 22px 28px;
  overflow: hidden;
  border: 1px solid transparent;
  transition: transform 0.3s ease;

  &:hover { transform: translateY(-1px); }

  .hero-bg {
    position: absolute; inset: 0; z-index: 0;
    background: linear-gradient(135deg, #4f46e5 0%, #2563eb 40%, #0ea5e9 100%);
  }
  html.dark .hero-bg {
    background: linear-gradient(135deg, #312e81 0%, #1e40af 40%, #0369a1 100%);
  }

  .hero-content {
    position: relative; z-index: 1;
    display: flex; align-items: center; justify-content: space-between; gap: 20px;
  }

  .hero-left { color: #fff; }
  .hero-greet {
    display: flex; align-items: center; gap: 10px;
    .hero-emoji { font-size: 24px; }
    .hero-text  { font-size: 20px; font-weight: 700; letter-spacing: 0.3px; }
    .hero-badge {
      padding: 2px 10px; border-radius: 20px; font-size: 11px; font-weight: 500;
      background: rgba(255,255,255,0.22); backdrop-filter: blur(6px);
      border: 1px solid rgba(255,255,255,0.3);
    }
  }
  .hero-sub {
    margin-top: 6px; font-size: 13px; color: rgba(255,255,255,0.82);
    .hero-hi { color: #fff; font-weight: 700; margin: 0 3px; }
  }

  .hero-right { display: flex; gap: 10px; }
  .hero-btn {
    display: inline-flex; align-items: center; gap: 6px;
    padding: 9px 18px; border-radius: 22px; font-size: 13px; font-weight: 500;
    cursor: pointer; border: 1px solid rgba(255,255,255,0.35);
    background: rgba(255,255,255,0.1); color: #fff;
    backdrop-filter: blur(8px); transition: all 0.22s ease;
    font-family: inherit;

    &:hover { background: rgba(255,255,255,0.22); transform: translateY(-1px); }
    &:active { transform: translateY(0); }

    &.primary {
      background: #fff; color: #1e3a8a; border-color: transparent;
      box-shadow: 0 4px 14px rgba(0,0,0,0.12);
      &:hover { background: #f1f5f9; }
    }
    &.ghost {
      background: transparent; border-color: rgba(255,255,255,0.4);
    }
  }
}

// ===== 统计卡片行 =====
.stat-row {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 14px;
}
.stat-card {
  position: relative;
  padding: 18px 20px;
  border-radius: 12px;
  border: 1px solid;
  overflow: hidden;
  cursor: default;
  transition: transform 0.25s ease, box-shadow 0.25s ease;

  &:hover { transform: translateY(-2px); box-shadow: 0 8px 24px rgba(0,0,0,0.08); }

  .stat-glow {
    position: absolute; top: -30px; right: -30px;
    width: 100px; height: 100px; border-radius: 50%;
    opacity: 0.09; pointer-events: none;
  }
  .stat-inner { position: relative; z-index: 1; }
  .stat-top { display: flex; justify-content: space-between; align-items: flex-start; }
  .stat-icon {
    width: 38px; height: 38px; border-radius: 10px;
    display: flex; align-items: center; justify-content: center;
    color: #fff;
  }
  .stat-value {
    display: flex; align-items: baseline; gap: 4px; margin-top: 14px;
    .num { font-size: 28px; font-weight: 700; font-family: 'DIN Alternate', sans-serif; }
    .unit { font-size: 12px; opacity: 0.75; }
  }
  .stat-label { font-size: 12px; margin-top: 4px; opacity: 0.8; }
  .stat-trend {
    font-size: 11px; display: inline-flex; align-items: center; gap: 1px;
    padding: 2px 6px; border-radius: 10px;
    &.up { color: #10b981; background: rgba(16,185,129,0.12); }
    &.down { color: #ef4444; background: rgba(239,68,68,0.12); }
  }

  // ── 浅色主题 ──
  html:not(.dark) & {
    background: #fff; border-color: #eef2f7;
    .stat-icon { color: #fff; }
    .stat-value .num { color: #1e293b; }
    .stat-value .unit, .stat-label { color: #64748b; }
    .stat-trend.up { color: #059669; }
    .stat-trend.down { color: #dc2626; }

    &.t-blue     .stat-icon { background: linear-gradient(135deg, #2563eb, #3b82f6); }
    &.t-violet   .stat-icon { background: linear-gradient(135deg, #7c3aed, #8b5cf6); }
    &.t-indigo   .stat-icon { background: linear-gradient(135deg, #4f46e5, #6366f1); }
    &.t-teal     .stat-icon { background: linear-gradient(135deg, #0d9488, #14b8a6); }
    &.t-amber    .stat-icon { background: linear-gradient(135deg, #d97706, #f59e0b); }

    &.t-blue     .stat-glow { background: #2563eb; }
    &.t-violet   .stat-glow { background: #7c3aed; }
    &.t-indigo   .stat-glow { background: #4f46e5; }
    &.t-teal     .stat-glow { background: #0d9488; }
    &.t-amber    .stat-glow { background: #d97706; }
  }

  // ── 深色主题 ──
  html.dark & {
    background: #1e293b; border-color: rgba(148,163,184,0.12);
    .stat-value .num { color: #f1f5f9; }
    .stat-value .unit, .stat-label { color: #94a3b8; }

    &.t-blue     .stat-icon { background: linear-gradient(135deg, #1d4ed8, #2563eb); }
    &.t-violet   .stat-icon { background: linear-gradient(135deg, #6d28d9, #7c3aed); }
    &.t-indigo   .stat-icon { background: linear-gradient(135deg, #4338ca, #4f46e5); }
    &.t-teal     .stat-icon { background: linear-gradient(135deg, #0f766e, #0d9488); }
    &.t-amber    .stat-icon { background: linear-gradient(135deg, #b45309, #d97706); }

    &:hover { box-shadow: 0 8px 24px rgba(0,0,0,0.35); }
  }
}

// ===== 主区域网格 =====
// 3 列等宽：会话趋势占 2 列 + 待办 1 列，下面一行三张小图
.grid-3 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;

  .span-2 { grid-column: span 2; }
  // 待办卡与趋势卡等高，内容在卡内均匀分布
  .todo-card { display: flex; flex-direction: column; }
  .todo-card .todo-empty { flex: 1; justify-content: center; }
}

// ── 通用卡片 ──
.card {
  position: relative;
  border-radius: 12px;
  padding: 16px;
  border: 1px solid;
  transition: transform 0.22s ease, box-shadow 0.22s ease;

  &:hover { transform: translateY(-1px); box-shadow: 0 4px 16px rgba(0,0,0,0.06); }

  html:not(.dark) & {
    background: #fff; border-color: #eef2f7;
    box-shadow: 0 1px 2px rgba(15,23,42,0.03);
  }
  html.dark & {
    background: #1e293b; border-color: rgba(148,163,184,0.1);
    box-shadow: 0 1px 2px rgba(0,0,0,0.2);
  }

  .card-header {
    display: flex; align-items: center; justify-content: space-between;
    margin-bottom: 4px;
  }
  .card-title-wrap { display: flex; align-items: center; gap: 8px; }
  .card-title-bar {
    width: 3px; height: 14px; border-radius: 2px;
    background: linear-gradient(180deg, #4f46e5, #2563eb);
    &.violet { background: linear-gradient(180deg, #7c3aed, #8b5cf6); }
    &.indigo { background: linear-gradient(180deg, #4f46e5, #6366f1); }
    &.amber  { background: linear-gradient(180deg, #d97706, #f59e0b); }
    &.blue   { background: linear-gradient(180deg, #2563eb, #3b82f6); }
  }
  .card-title {
    font-size: 14px; font-weight: 600; margin: 0;
    color: #1e293b;
  }
  html.dark .card-title { color: #e2e8f0; }
  .card-sub { font-size: 11px; color: #94a3b8; }

  .chart-box { width: 100%; }
  .chart-lg { height: 260px; }
  .chart-sm { height: 180px; }
}

// ===== 快捷入口 =====
// 横向平铺的入口块：图标在上、名称和说明在下
.quick-strip {
  display: grid;
  grid-template-columns: repeat(8, minmax(0, 1fr));
  gap: 12px;
}
.quick-item {
  display: flex; flex-direction: column; align-items: center; gap: 8px;
  padding: 14px 8px; border-radius: 12px; cursor: pointer; text-align: center;
  background: #fff; border: 1px solid #eef2f7;
  box-shadow: 0 1px 2px rgba(15,23,42,0.03);
  transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;

  &:hover {
    transform: translateY(-2px);
    border-color: rgba(79, 70, 229, 0.25);
    box-shadow: 0 6px 16px rgba(79, 70, 229, 0.12);
  }
  &:active { transform: translateY(0); }

  .qi-icon {
    width: 36px; height: 36px; border-radius: 10px;
    display: flex; align-items: center; justify-content: center;
    color: #fff; flex-shrink: 0;
  }
  .qi-blue    { background: linear-gradient(135deg, #2563eb, #3b82f6); }
  .qi-emerald { background: linear-gradient(135deg, #059669, #10b981); }
  .qi-indigo  { background: linear-gradient(135deg, #4f46e5, #6366f1); }
  .qi-sky     { background: linear-gradient(135deg, #0284c7, #0ea5e9); }
  .qi-amber   { background: linear-gradient(135deg, #d97706, #f59e0b); }
  .qi-rose    { background: linear-gradient(135deg, #e11d48, #f43f5e); }
  .qi-violet  { background: linear-gradient(135deg, #7c3aed, #8b5cf6); }
  .qi-teal    { background: linear-gradient(135deg, #0d9488, #14b8a6); }

  .qi-body { width: 100%; min-width: 0; }
  .qi-title { font-size: 13px; font-weight: 600; color: #1e293b; }
  .qi-desc {
    font-size: 11px; color: #94a3b8; margin-top: 2px;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }

  html.dark & {
    background: #1e293b; border-color: rgba(148,163,184,0.1);
    &:hover { border-color: rgba(99,102,241,0.3); box-shadow: 0 6px 16px rgba(0,0,0,0.35); }
    .qi-title { color: #e2e8f0; }
  }
}

// ===== RAG 知识问答 =====
.rag-row { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }

.metric-list { display: flex; flex-direction: column; gap: 12px; padding: 16px 0 8px; }
.metric-row {
  display: grid; grid-template-columns: 92px 1fr 60px; align-items: center; gap: 12px;
  margin-top: 14px;
}
.metric-label { font-size: 13px; color: #64748b; }
.metric-value {
  font-size: 13px; font-weight: 600; color: #1e293b; text-align: right;
  font-variant-numeric: tabular-nums;
}
.metric-bar {
  height: 8px; border-radius: 4px; background: #eef2f7; overflow: hidden;
  i {
    display: block; height: 100%; border-radius: 4px;
    background: linear-gradient(90deg, #2563eb, #6366f1);
  }
}
.rag-card:nth-child(2) .metric-bar i { background: linear-gradient(90deg, #0d9488, #14b8a6); }
.rag-card:nth-child(3) .metric-bar i { background: linear-gradient(90deg, #d97706, #f59e0b); }
.rag-card .card-title-bar.teal { background: linear-gradient(180deg, #0d9488, #14b8a6); }

.rag-foot {
  margin-top: 14px; padding-top: 10px; border-top: 1px dashed #e2e8f0;
  font-size: 12px; color: #94a3b8; display: flex; justify-content: space-between; gap: 12px;
}

.kb-nums { display: flex; gap: 10px; padding: 16px 0 2px; }
.kb-num {
  flex: 1; border-radius: 10px; padding: 10px 12px; background: rgba(79, 70, 229, 0.05);
  .n {
    font-size: 22px; font-weight: 700; color: #1e293b; line-height: 1.2;
    small { font-size: 12px; font-weight: 500; color: #94a3b8; }
  }
  .t { font-size: 12px; color: #64748b; margin-top: 2px; }
}
.kb-types { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 12px; }
.kb-type {
  font-size: 12px; padding: 2px 10px; border-radius: 12px;
  background: rgba(13, 148, 136, 0.1); color: #0f766e;
}

html.dark .metric-label, html.dark .kb-num .t { color: #94a3b8; }
html.dark .metric-value, html.dark .kb-num .n { color: #f1f5f9; }
html.dark .metric-bar { background: rgba(148, 163, 184, 0.15); }
html.dark .kb-num { background: rgba(79, 70, 229, 0.18); }
html.dark .rag-foot { border-top-color: rgba(148, 163, 184, 0.2); }

@media (max-width: 900px) { .rag-row { grid-template-columns: 1fr; } }

// ===== 待办 =====
.todo-card { padding-bottom: 8px; }
.todo-list { list-style: none; padding: 4px 0 0; margin: 0; flex: 1; display: flex; flex-direction: column; justify-content: space-evenly; }
.todo-item {
  display: flex; align-items: center; gap: 10px;
  padding: 11px 12px; border-radius: 8px; cursor: pointer;
  transition: background 0.18s ease;
  &:hover { background: rgba(79,70,229,0.05); }
  html.dark &:hover { background: rgba(99,102,241,0.12); }

  .dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
  .dot.high   { background: #ef4444; box-shadow: 0 0 8px rgba(239,68,68,0.4); }
  .dot.medium { background: #f59e0b; }
  .dot.low    { background: #2563eb; }

  .todo-body { flex: 1; min-width: 0; }
  .todo-title { font-size: 13px; color: #1e293b; font-weight: 500; }
  .todo-meta  { margin-top: 4px; display: flex; align-items: center; gap: 8px; }
  .todo-time  { font-size: 11px; color: #94a3b8; }
  .todo-arrow { color: #cbd5e1; flex-shrink: 0; }

  html.dark & .todo-title { color: #e2e8f0; }
}
.todo-empty {
  padding: 28px 16px; text-align: center; color: #94a3b8;
  font-size: 13px; display: flex; flex-direction: column; gap: 8px; align-items: center;
  .empty-icon { opacity: 0.7; }
}

// ===== 滚动进入视口动画 =====
.show-wait { opacity: 0; transform: translateY(12px); transition: opacity 0.5s ease, transform 0.5s cubic-bezier(0.16,1,0.3,1); }
.is-visible { opacity: 1; transform: none; }

// stat-card 额外入场延迟
.stat-card.show-wait { transition-delay: inherit; }

// ===== 响应式 =====
@media (max-width: 1280px) {
  .stat-row    { grid-template-columns: repeat(3, 1fr); }
  // 2 列：趋势占满一行，下面待办 + 两张小图各占一格
  .grid-3      { grid-template-columns: repeat(2, minmax(0, 1fr)); .span-2 { grid-column: span 2; } }
  .quick-strip { grid-template-columns: repeat(4, minmax(0, 1fr)); }
}
@media (max-width: 900px) {
  .stat-row    { grid-template-columns: repeat(2, 1fr); }
  .grid-3      { grid-template-columns: 1fr; .span-2 { grid-column: auto; } }
  .hero-bar .hero-content { flex-direction: column; align-items: flex-start; gap: 14px; }
  .hero-right  { flex-wrap: wrap; }
}
@media (max-width: 600px) {
  .stat-row    { grid-template-columns: repeat(2, 1fr); gap: 10px; }
  .stat-card   { padding: 14px; }
  .stat-value  .num { font-size: 22px; }
  .quick-strip { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
  .quick-item  { padding: 10px 4px; }
}
</style>
