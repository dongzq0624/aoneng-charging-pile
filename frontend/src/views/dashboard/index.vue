<template>
  <div class="dashboard">
    <!-- 顶部统计卡片 -->
    <div class="stat-row">
      <div
        v-for="(card, i) in statCards"
        :key="card.key"
        class="stat-card glass-card"
        :style="{ animationDelay: `${i * 0.1}s` }"
      >
        <div class="stat-icon" :style="{ background: card.bg }">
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
    </div>

    <!-- 图表区 -->
    <div class="chart-row">
      <div class="chart-card glass-card span-2">
        <div class="chart-title">会话趋势（近 7 日）</div>
        <div ref="trendRef" class="chart"></div>
      </div>
      <div class="chart-card glass-card">
        <div class="chart-title">用户意图分布</div>
        <div ref="intentRef" class="chart"></div>
      </div>
    </div>

    <div class="chart-row">
      <div class="chart-card glass-card">
        <div class="chart-title">RAG 检索命中率</div>
        <div ref="hitRef" class="chart"></div>
      </div>
      <div class="chart-card glass-card">
        <div class="chart-title">工单状态统计</div>
        <div ref="ticketRef" class="chart"></div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, nextTick } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { dashboardApi } from '@/api/dashboard'

interface StatCard {
  key: string
  label: string
  value: number
  unit: string
  icon: string
  trend: string
  up: boolean
  bg: string
  display: string
}

const trendRef = ref<HTMLElement>()
const intentRef = ref<HTMLElement>()
const hitRef = ref<HTMLElement>()
const ticketRef = ref<HTMLElement>()

const charts: echarts.ECharts[] = []

// 数据源（来自后端 /api/dashboard/stats）
const statCards = ref<StatCard[]>([])
const trendData = ref<{ days: string[]; sessions: number[]; transfers: number[] }>({
  days: [], sessions: [], transfers: []
})
const intentData = ref<{ name: string; value: number }[]>([])
const hitData = ref<{ months: string[]; values: number[] }>({ months: [], values: [] })
const ticketData = ref<{ name: string; value: number }[]>([])

// 后端不下发卡片背景色，前端按 key 补齐以保留原 UI
const bgMap: Record<string, string> = {
  session: 'linear-gradient(135deg,#1e40af,#1e3a8a)',
  resolve: 'linear-gradient(135deg,#2563eb,#3b82f6)',
  hit: 'linear-gradient(135deg,#6366f1,#9254de)',
  agents: 'linear-gradient(135deg,#fa8c16,#ffa940)'
}
const defaultBg = 'linear-gradient(135deg,#0ea5e9,#36cfc9)'
const palette = ['#1e40af', '#2563eb', '#6366f1', '#fa8c16', '#eb2f96', '#0ea5e9']
const ticketColorMap: Record<string, string> = {
  待处理: '#faad14', 处理中: '#2563eb', 已完成: '#1e40af', 已取消: '#8c8c8c'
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

const axisStyle = {
  axisLine: { lineStyle: { color: 'rgba(0,196,140,0.2)' } },
  axisLabel: { color: '#6b7a99' },
  splitLine: { lineStyle: { color: 'rgba(255,255,255,0.05)' } }
}

function initTrend(el: HTMLElement) {
  const c = echarts.init(el)
  c.setOption({
    tooltip: { trigger: 'axis' },
    grid: { left: 40, right: 20, top: 30, bottom: 30 },
    xAxis: { type: 'category', data: trendData.value.days, ...axisStyle },
    yAxis: { type: 'value', ...axisStyle },
    series: [
      {
        name: '会话量',
        type: 'line',
        smooth: true,
        symbol: 'circle',
        symbolSize: 8,
        data: trendData.value.sessions,
        lineStyle: { width: 3, color: '#1e40af' },
        itemStyle: { color: '#1e40af' },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(0,196,140,0.45)' },
            { offset: 1, color: 'rgba(0,196,140,0)' }
          ])
        }
      },
      {
        name: '转人工',
        type: 'line',
        smooth: true,
        symbol: 'circle',
        data: trendData.value.transfers,
        lineStyle: { width: 2, color: '#2563eb' },
        itemStyle: { color: '#2563eb' }
      }
    ]
  })
  charts.push(c)
}

function initIntent(el: HTMLElement) {
  const c = echarts.init(el)
  c.setOption({
    tooltip: { trigger: 'item' },
    legend: { bottom: 0, textStyle: { color: '#a9b8d4' } },
    series: [
      {
        type: 'pie',
        radius: ['42%', '68%'],
        center: ['50%', '45%'],
        avoidLabelOverlap: false,
        itemStyle: { borderColor: '#0b1220', borderWidth: 2 },
        label: { color: '#a9b8d4' },
        data: intentData.value.map((d, i) => ({
          ...d,
          itemStyle: { color: palette[i % palette.length] }
        }))
      }
    ]
  })
  charts.push(c)
}

function initHit(el: HTMLElement) {
  const c = echarts.init(el)
  c.setOption({
    tooltip: { trigger: 'axis' },
    grid: { left: 40, right: 20, top: 30, bottom: 30 },
    xAxis: { type: 'category', data: hitData.value.months, ...axisStyle },
    yAxis: { type: 'value', max: 100, ...axisStyle },
    series: [
      {
        type: 'bar',
        barWidth: 18,
        data: hitData.value.values,
        itemStyle: {
          borderRadius: [6, 6, 0, 0],
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: '#1e40af' },
            { offset: 1, color: 'rgba(0,196,140,0.2)' }
          ])
        }
      }
    ]
  })
  charts.push(c)
}

function initTicket(el: HTMLElement) {
  const c = echarts.init(el)
  c.setOption({
    tooltip: { trigger: 'item' },
    legend: { bottom: 0, textStyle: { color: '#a9b8d4' } },
    series: [
      {
        type: 'pie',
        radius: '65%',
        center: ['50%', '45%'],
        itemStyle: { borderColor: '#0b1220', borderWidth: 2 },
        label: { color: '#a9b8d4' },
        data: ticketData.value.map((d) => ({
          ...d,
          itemStyle: { color: ticketColorMap[d.name] || '#8c8c8c' }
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

async function loadStats() {
  try {
    const data = await dashboardApi.stats()
    statCards.value = (data.statCards || []).map((c: any) => ({
      ...c,
      bg: bgMap[c.key] || defaultBg,
      display: '0'
    }))
    trendData.value = data.trend || { days: [], sessions: [], transfers: [] }
    intentData.value = data.intent || []
    hitData.value = data.hit || { months: [], values: [] }
    ticketData.value = data.ticket || []
    statCards.value.forEach(countUp)
    await nextTick()
    initCharts()
  } catch {
    ElMessage.error('加载首页统计失败')
  }
}

function resize() {
  charts.forEach((c) => c.resize())
}

onMounted(() => {
  loadStats()
  window.addEventListener('resize', resize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  charts.forEach((c) => c.dispose())
})
</script>

<style lang="scss" scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.stat-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
}

.stat-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 20px;
  animation: fadeInUp 0.5s ease both;

  .stat-icon {
    width: 52px;
    height: 52px;
    border-radius: 14px;
    display: flex;
    align-items: center;
    justify-content: center;
    color: #fff;
    flex-shrink: 0;
  }
  .stat-body {
    flex: 1;
    min-width: 0;
  }
  .stat-value {
    display: flex;
    align-items: baseline;
    gap: 4px;
    .num {
      font-size: 28px;
      font-weight: 700;
      font-family: 'DIN Alternate', sans-serif;
    }
    .unit {
      font-size: 12px;
      margin-left: 4px;
    }
  }
  .stat-label {
    font-size: 13px;
    margin-top: 2px;
  }
  .stat-trend {
    font-size: 12px;
    display: flex;
    align-items: center;
    gap: 2px;
    &.up { color: #1e40af; }
    &.down { color: #ff6b6b; }
  }
}
// 深色 stat-card
html.dark .stat-card {
  .stat-icon { box-shadow: 0 4px 14px rgba(0, 0, 0, 0.3); }
  .stat-value .num { color: #fff; }
  .stat-value .unit { color: #6b7a99; }
  .stat-label { color: #909399; }
}
// 浅色 stat-card
html:not(.dark) .stat-card {
  .stat-icon { box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1); }
  .stat-value .num { color: #1f2937; }
  .stat-value .unit { color: #64748b; }
  .stat-label { color: #64748b; }
}

.chart-row {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
}
.chart-card {
  padding: 18px;
  height: 320px;
  display: flex;
  flex-direction: column;
  animation: fadeInUp 0.5s ease both;
}
.chart-card.span-2 {
  grid-column: span 2;
}
.chart-title {
  font-size: 15px;
  font-weight: 600;
  margin-bottom: 10px;
  padding-left: 10px;
  border-left: 3px solid #1e40af;
}
html.dark .chart-title { color: #e6f1ff; }
html:not(.dark) .chart-title { color: #1f2937; }
.chart {
  flex: 1;
  min-height: 0;
}

@media (max-width: 1200px) {
  .stat-row {
    grid-template-columns: repeat(2, 1fr);
  }
  .chart-row {
    grid-template-columns: 1fr;
  }
  .chart-card.span-2 {
    grid-column: span 1;
  }
}
</style>
