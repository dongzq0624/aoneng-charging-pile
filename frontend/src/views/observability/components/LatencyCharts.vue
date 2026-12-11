<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import * as echarts from 'echarts'
import type { RagStageLatency } from '@/api/ragObservability'
import { useChart, useChartColors } from '../composables/useEcharts'

const linear = (x1: number, y1: number, x2: number, y2: number, stops: { offset: number; color: string }[]) =>
  new echarts.graphic.LinearGradient(x1, y1, x2, y2, stops)

const props = defineProps<{
  stageLatency: RagStageLatency
  windowDays: number
  module: 'rag' | 'agent'
}>()

/** RAG 专属：固定 5 个指标顺序（上中文下英文） */
const RAG_METRICS: { node: string; cn: string }[] = [
  { node: 'retrieve', cn: '知识检索' },
  { node: 'rerank', cn: '重排序' },
  { node: 'generate', cn: '答案生成' },
  { node: 'groundedness', cn: '忠实度自证' },
  { node: 'knowledge_agent', cn: 'RAG 总耗时' },
]

/** Agent 专属：固定 11 个指标顺序（上中文下英文） */
const AGENT_METRICS: { node: string; cn: string }[] = [
  { node: 'planner_agent', cn: '意图识别' },
  { node: 'install_agent.validate', cn: '安装缺槽位校验' },
  { node: 'install_agent.engine', cn: '容量评估引擎' },
  { node: 'install_agent.report', cn: '安装报告构建' },
  { node: 'install_agent', cn: '安装 Agent 总耗时' },
  { node: 'quote_agent.match_from_slots', cn: '报价产品匹配(槽位)' },
  { node: 'quote_agent.match', cn: '报价产品匹配(容量)' },
  { node: 'quote_agent.calc', cn: '报价引擎计算' },
  { node: 'quote_agent', cn: '报价 Agent 总耗时' },
  { node: 'clarify_agent.text_gen', cn: '澄清追问生成' },
  { node: 'clarify_agent', cn: '澄清 Agent 总耗时' },
]

const STAGE_METRICS = computed(() => (props.module === 'rag' ? RAG_METRICS : AGENT_METRICS))
const STAGE_TITLE = computed(() => (props.module === 'rag' ? 'RAG 全链路各阶段真实耗时' : 'Agent 全链路各阶段真实耗时'))

/** 耗时占比分母：主链路非顶层 Agent 节点的 avg_ms 之和（保证加起来 ≈ 100%） */
const STAGE_MAP = computed(() => new Map(props.stageLatency.stages.map((s) => [s.node, s])))
const STAGE_SUM = computed(() => {
  const stageMap = STAGE_MAP.value
  const core = STAGE_METRICS.value.filter((m) => !m.node.endsWith('_agent'))
  return core.reduce((acc, m) => acc + (stageMap.get(m.node)?.avg_ms ?? 0), 0)
})
const stageRatios = computed(() => {
  const stageMap = STAGE_MAP.value
  const sum = STAGE_SUM.value
  if (sum <= 0) return []
  return STAGE_METRICS.value
    .map((m) => {
      const s = stageMap.get(m.node)
      if (!s || !s.count) return { ...m, pct: 0, avg: 0 }
      return { ...m, pct: Math.round((s.avg_ms / sum) * 100), avg: s.avg_ms }
    })
    .sort((a, b) => b.pct - a.pct)
})
/** 瓶颈阶段（占比最高的非"总耗时"节点） */
const bottleneck = computed(() => stageRatios.value.find((m) => !m.node.endsWith('_agent')))

/** 图表容器高度：每行 44px（双行标签 + 分组柱）+ 底部 legend 34px + header 预留 */
const chartHeight = computed(() => Math.max(320, STAGE_METRICS.value.length * 44 + 34 + 12))

const colors = useChartColors()
const stageRef = ref<HTMLElement | null>(null)

const fmtMs = (v: number) => (v > 0 ? `${Number(v).toFixed(0)}ms` : '')

const stageOption = (): any => {
  const c = colors.value
  const metrics = STAGE_METRICS.value
  const stageMap = STAGE_MAP.value
  const sum = STAGE_SUM.value || 1
  const avgVals = metrics.map((m) => stageMap.get(m.node)?.avg_ms ?? 0)
  const p95Vals = metrics.map((m) => stageMap.get(m.node)?.p95_ms ?? 0)
  return {
    backgroundColor: 'transparent',
    tooltip: {
      trigger: 'axis', axisPointer: { type: 'shadow' },
      formatter: (params: any) => {
        if (!Array.isArray(params) || !params.length) return ''
        const yIndex = params[0].dataIndex
        const metric = metrics[yIndex]
        const stage = stageMap.get(metric.node)
        if (!stage || !stage.count) return `${metric.cn}<br/>无数据`
        const avgPct = Math.round((stage.avg_ms / sum) * 100)
        const p95Pct = Math.round((stage.p95_ms / sum) * 100)
        return `
          <div style="font-weight:600;margin-bottom:4px">${metric.cn} <span style="color:#888;font-size:11px">(${metric.node})</span></div>
          <div>Avg <b>${stage.avg_ms.toFixed(0)}ms</b> · 占主链路 <b>${avgPct}%</b></div>
          <div>P95 <b>${stage.p95_ms.toFixed(0)}ms</b> · 占主链路 <b>${p95Pct}%</b></div>
          <div style="color:#888;font-size:11px">样本 ${stage.count} 条</div>
        `
      },
    },
    legend: { bottom: 0, textStyle: { color: c.text, fontSize: 11 }, itemGap: 12, data: ['Avg', 'P95'] },
    grid: { left:120, right: 50, top: 12, bottom: 50 },
    xAxis: {
      type: 'value', name: 'ms', nameTextStyle: { color: c.text, fontSize: 10 },
      axisLabel: { color: c.text, fontSize: 10 },
      splitLine: { lineStyle: { color: c.axisLine, type: 'dashed' } },
    },
    yAxis: {
      type: 'category',
      data: metrics.map((m) => m.cn),
      inverse: true,
      axisLine: { lineStyle: { color: c.axisLine } },
      axisTick: { show: false },
      axisLabel: {
        // 上中文（主）、下英文（次）双行标签
        formatter: (val: string) => {
          const m = metrics.find((x) => x.cn === val)
          return m ? `{cn|${m.cn}}\n{en|${m.node}}` : val
        },
        rich: {
          cn: { color: c.textBold, fontSize: 13, fontWeight: 700, lineHeight: 20 },
          en: { color: c.text, fontSize: 10, lineHeight: 16 },
        },
        margin: 10,
      },
    },
    series: [
      {
        name: 'Avg', type: 'bar', data: avgVals, barWidth: 10, barGap: '45%',
        itemStyle: {
          borderRadius: [0, 5, 5, 0],
          color: linear(0, 0, 1, 0, [{ offset: 0, color: '#1e40af' }, { offset: 1, color: '#3b82f6' }]),
        },
        label: {
          show: true, position: 'right',
          formatter: (p: any) => fmtMs(Number(p.value)),
          color: c.textBold, fontSize: 10, fontWeight: 600,
        },
      },
      {
        name: 'P95', type: 'bar', data: p95Vals, barWidth: 10,
        itemStyle: {
          borderRadius: [0, 5, 5, 0],
          color: linear(0, 0, 1, 0, [{ offset: 0, color: '#fa8c16' }, { offset: 1, color: '#ff4d4f' }]),
        },
        label: {
          show: true, position: 'right',
          formatter: (p: any) => fmtMs(Number(p.value)),
          color: c.textBold, fontSize: 10, fontWeight: 600,
        },
      },
    ],
  }
}

const { render: renderStage } = useChart(stageRef, stageOption)
watch(() => props.stageLatency, () => renderStage(), { deep: true })
watch(() => props.module, () => renderStage())
watch(chartHeight, () => renderStage())
</script>

<template>
  <div class="chart-card glass-card">
    <div class="chart-header">
      <div class="chart-title">{{ STAGE_TITLE }}（近 {{ windowDays }} 天）</div>
      <span class="stage-badge">Avg 与 P95（ms）</span>
    </div>
    <!-- 瓶颈提示条（仅 RAG 模块展示） -->
    <div v-if="module === 'rag' && bottleneck && bottleneck.pct > 0 && stageRatios.length" class="bottleneck-bar">
      <span class="bottleneck-label">🔍 耗时占比</span>
      <div class="bottleneck-chips">
        <span
          v-for="s in stageRatios"
          :key="s.node"
          class="bottleneck-chip"
          :class="{ 'is-bottleneck': s.node === bottleneck.node }"
          :title="`${s.cn} avg ${s.avg.toFixed(0)}ms · 占 E2E ${s.pct}%`"
        >
          {{ s.cn }} <b>{{ s.pct }}%</b>
        </span>
      </div>
    </div>
    <div ref="stageRef" class="chart" :style="{ height: chartHeight + 'px' }" />
  </div>
</template>

<style lang="scss" scoped>
@import '../styles/charts.scss';

.bottleneck-bar {
  display: flex; align-items: center; gap: 10px;
  padding: 8px 12px; margin: 8px 0 4px;
  border-radius: 8px;
  flex-wrap: wrap;
  html.dark { background: rgba(59,130,246,0.08); }
  html:not(.dark) { background: #f0f7ff; }
}
.bottleneck-label {
  font-size: 12px; font-weight: 600; flex-shrink: 0;
  html.dark { color: #93c5fd; }
  html:not(.dark) { color: #1d4ed8; }
}
.bottleneck-chips { display: flex; gap: 6px; flex-wrap: wrap; }
.bottleneck-chip {
  font-size: 11px; padding: 3px 9px; border-radius: 12px;
  html.dark { background: rgba(255,255,255,0.08); color: #cbd5e1; }
  html:not(.dark) { background: #ffffff; color: #475569; border: 1px solid #e2e8f0; }
  b { margin-left: 2px; font-weight: 700; }
  &.is-bottleneck {
    html.dark { background: rgba(250,140,22,0.25); color: #ffd591; }
    html:not(.dark) { background: #fff7e6; color: #d46b08; border-color: #ffd591; }
    b { color: inherit; }
  }
}
</style>
