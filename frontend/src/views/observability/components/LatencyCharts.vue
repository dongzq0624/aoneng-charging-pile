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
  { node: 'knowledge_agent', cn: 'RAG 总耗时' },
]

/** Agent 专属：只保留 4 个顶层大阶段（子节点合并到折叠区明细） */
const AGENT_METRICS: { node: string; cn: string }[] = [
  { node: 'planner_agent', cn: '意图识别 Planner' },
  { node: 'install_agent', cn: '容量评估 Install' },
  { node: 'quote_agent', cn: '产品报价 Quote' },
  { node: 'clarify_agent', cn: '澄清追问 Clarify' },
]

/** Agent 子阶段（折叠区明细）——被从主图表砍掉的 7 行 */
const AGENT_SUB_STAGES: { node: string; cn: string; group: string }[] = [
  { node: 'install_agent.validate', cn: '槽位校验', group: 'Install' },
  { node: 'install_agent.engine', cn: '容量引擎', group: 'Install' },
  { node: 'install_agent.report', cn: '报告构建', group: 'Install' },
  { node: 'quote_agent.match_from_slots', cn: '匹配(槽位)', group: 'Quote' },
  { node: 'quote_agent.match', cn: '匹配(容量)', group: 'Quote' },
  { node: 'quote_agent.calc', cn: '报价计算', group: 'Quote' },
  { node: 'clarify_agent.text_gen', cn: '追问生成', group: 'Clarify' },
]
const subStageRows = computed(() => {
  const map = new Map(props.stageLatency.stages.map((s) => [s.node, s]))
  return AGENT_SUB_STAGES.map((s) => {
    const st = map.get(s.node)
    return { ...s, avg: st?.avg_ms ?? 0, p95: st?.p95_ms ?? 0, count: st?.count ?? 0 }
  }).filter((r) => r.count > 0)
})
const subExpanded = ref<string[]>([])  // 默认折叠

const STAGE_METRICS = computed(() => (props.module === 'rag' ? RAG_METRICS : AGENT_METRICS))
const STAGE_TITLE = computed(() => (props.module === 'rag' ? 'RAG 全链路各阶段真实耗时' : 'Agent 全链路各阶段真实耗时'))

/** 耗时占比分母：主链路非顶层 Agent 节点的 avg_ms 之和（保证加起来 ≈ 100%） */
const STAGE_MAP = computed(() => new Map(props.stageLatency.stages.map((s) => [s.node, s])))
const STAGE_SUM = computed(() => {
  const stageMap = STAGE_MAP.value
  // RAG：排除顶层 knowledge_agent；Agent：4 个全都是顶层，全部计入
  const core = props.module === 'rag'
    ? STAGE_METRICS.value.filter((m) => !m.node.endsWith('_agent'))
    : STAGE_METRICS.value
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

    <!-- Agent 模式：子阶段耗时明细（折叠） -->
    <el-collapse v-if="module === 'agent' && subStageRows.length" v-model="subExpanded" class="sub-collapse">
      <el-collapse-item name="sub">
        <template #title>
          <span class="sub-toggle">🔬 子阶段耗时明细（{{ subStageRows.length }} 条）</span>
        </template>
        <div class="sub-table">
          <div class="sub-thead">
            <span>所属阶段</span><span>子节点</span><span class="num">Avg (ms)</span><span class="num">P95 (ms)</span><span class="num">样本</span>
          </div>
          <div v-for="r in subStageRows" :key="r.node" class="sub-row">
            <span class="sub-group">{{ r.group }}</span>
            <span class="sub-name">{{ r.cn }} <small>({{ r.node }})</small></span>
            <span class="num">{{ r.avg.toFixed(0) }}</span>
            <span class="num">{{ r.p95.toFixed(0) }}</span>
            <span class="num">{{ r.count }}</span>
          </div>
        </div>
      </el-collapse-item>
    </el-collapse>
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

// ── Agent 子阶段折叠区 ────────────────────────────────────
.sub-collapse {
  border: none; background: transparent; margin-top: 6px;
  :deep(.el-collapse-item__header) {
    background: transparent; border: none; padding: 8px 0; font-weight: 600;
  }
  :deep(.el-collapse-item__wrap) { border: none; }
  :deep(.el-collapse-item__content) { padding-bottom: 4px; }
}
.sub-toggle { font-size: 12px; color: var(--text-secondary); }

.sub-table {
  font-size: 12px;
  border-radius: 6px;
  overflow: hidden;
  html.dark { background: rgba(255,255,255,0.04); }
  html:not(.dark) { background: #f8fafc; border: 1px solid #e2e8f0; }
}
.sub-thead, .sub-row {
  display: grid;
  grid-template-columns: 90px 1fr 80px 80px 70px;
  padding: 7px 12px;
  gap: 8px;

  &.sub-thead {
    font-weight: 600;
    html.dark { background: rgba(255,255,255,0.06); color: var(--text-primary); }
    html:not(.dark) { background: #f1f5f9; color: #475569; }
  }
  &.sub-row {
    border-top: 1px solid;
    html.dark { border-color: rgba(255,255,255,0.06); }
    html:not(.dark) { border-color: #e2e8f0; }
    &:hover { html.dark { background: rgba(255,255,255,0.04); } html:not(.dark) { background: #f1f5f9; } }
  }

  .sub-group {
    font-size: 11px; font-weight: 600;
    color: var(--primary, #6366f1);
  }
  .sub-name {
    color: var(--text-secondary);
    small { font-size: 10px; color: var(--text-tertiary); margin-left: 4px; }
  }
  .num { text-align: right; font-variant-numeric: tabular-nums; }
}
</style>
