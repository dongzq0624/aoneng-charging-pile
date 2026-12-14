<script setup lang="ts">
import type { AgentOverview, RagStageLatency } from '@/api/ragObservability'

const props = defineProps<{
  agentOverview: AgentOverview
  stageLatency: RagStageLatency
}>()

type Kpi = {
  label: string
  value: () => string | number
  unit: string | (() => string)
  icon: string
  bg: string
  hint?: string | (() => string)
  warn?: () => boolean
}

const kpis: Kpi[] = [
  {
    label: '总调用量',
    value: () => props.agentOverview.message_count,
    unit: '条',
    icon: 'DataAnalysis',
    bg: 'linear-gradient(135deg,#667eea,#764ba2)',
    hint: 'Agent 流程（非纯 RAG 知识问答）',
  },
  {
    label: '路由置信度',
    value: () => (props.agentOverview.routing.confidence_avg * 100).toFixed(0),
    unit: '%',
    icon: 'Aim',
    bg: 'linear-gradient(135deg,#6366f1,#818cf8)',
    hint: () => {
      const r = props.agentOverview.routing
      const parts: string[] = []
      if (r.clarify_rate) parts.push(`澄清触发 ${(r.clarify_rate * 100).toFixed(0)}%`)
      const missing = props.agentOverview.slots.install_missing_rate
      if (missing > 0) parts.push(`槽位缺失 ${(missing * 100).toFixed(0)}%`)
      return parts.join(' · ') || '意图识别把握度'
    },
    warn: () => props.agentOverview.routing.confidence_avg < 0.7,
  },
  {
    label: '容量通过率',
    value: () => (props.agentOverview.capacity.ok_rate * 100).toFixed(0),
    unit: '%',
    icon: 'CircleCheck',
    bg: 'linear-gradient(135deg,#0ea5e9,#38bdf8)',
    hint: () => {
      const cap = props.agentOverview.capacity
      return `通过 ${cap.ok_count}/${cap.evaluated}`
    },
    warn: () => props.agentOverview.capacity.ok_rate < 0.8,
  },
  {
    label: '报价成功率',
    value: () => (props.agentOverview.quote.success_rate * 100).toFixed(0),
    unit: '%',
    icon: 'Money',
    bg: 'linear-gradient(135deg,#f59e0b,#fbbf24)',
    hint: '成功 / (成功 + 终态失败)',
    warn: () => props.agentOverview.quote.attempted > 0 && props.agentOverview.quote.success_rate < 0.6,
  },
  {
    label: '端到端耗时',
    value: () => {
      const avg = props.stageLatency.e2e?.avg_ms ?? 0
      return avg >= 1000 ? (avg / 1000).toFixed(1) : avg.toFixed(0)
    },
    unit: () => {
      const avg = props.stageLatency.e2e?.avg_ms ?? 0
      return avg >= 1000 ? 's' : 'ms'
    },
    icon: 'Timer',
    bg: 'linear-gradient(135deg,#10b981,#34d399)',
    hint: () => {
      const e = props.stageLatency.e2e
      if (!e?.count) return '无数据'
      const p95 = e.p95_ms >= 1000 ? (e.p95_ms / 1000).toFixed(1) + 's' : e.p95_ms.toFixed(0) + 'ms'
      const slow = e.slow_rate ? `慢查询 ${(e.slow_rate * 100).toFixed(0)}%` : ''
      return `P95 ${p95}${slow ? ' · ' + slow : ''}`
    },
    warn: () => (props.stageLatency.e2e?.slow_rate ?? 0) > 0.1,
  },
]

const resolvedHint = (k: Kpi) => (typeof k.hint === 'function' ? k.hint() : k.hint)
const resolvedUnit = (k: Kpi) => (typeof k.unit === 'function' ? k.unit() : k.unit)
</script>

<template>
  <div class="agent-kpi-row">
    <div
      v-for="k in kpis"
      :key="k.label"
      class="agent-kpi glass-card"
      :class="{ warn: k.warn?.() }"
    >
      <div class="kpi-icon" :style="{ background: k.bg }">
        <el-icon :size="20"><component :is="k.icon" /></el-icon>
      </div>
      <div class="kpi-body">
        <div class="kpi-value">{{ k.value() }}<span class="kpi-unit">{{ resolvedUnit(k) }}</span></div>
        <div class="kpi-label">{{ k.label }}</div>
        <div v-if="resolvedHint(k)" class="kpi-hint">{{ resolvedHint(k) }}</div>
      </div>
      <div v-if="k.warn?.()" class="kpi-warn-badge">⚠️</div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@import '../styles/charts.scss';

.agent-kpi-row {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 14px;

  @media (max-width: 1400px) {
    grid-template-columns: repeat(3, 1fr);
  }
  @media (max-width: 900px) {
    grid-template-columns: repeat(2, 1fr);
  }
  @media (max-width: 600px) {
    grid-template-columns: 1fr;
  }
}

.agent-kpi {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  padding: 16px 18px;
  position: relative;

  &.warn {
    border: 2px solid #f97316;
    box-shadow: 0 0 0 3px rgba(249, 115, 22, 0.15);
  }

  .kpi-icon {
    width: 44px;
    height: 44px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
    color: #fff;
    flex-shrink: 0;
  }

  .kpi-body {
    flex: 1;
    min-width: 0;
  }

  .kpi-value {
    font-size: 26px;
    font-weight: 700;
    color: var(--text-primary);
    line-height: 1.1;
  }

  .kpi-unit {
    font-size: 13px;
    font-weight: 500;
    color: var(--text-tertiary);
    margin-left: 4px;
  }

  .kpi-label {
    font-size: 13px;
    color: var(--text-secondary);
    margin-top: 4px;
    font-weight: 500;
  }

  .kpi-hint {
    font-size: 11px;
    color: var(--text-tertiary);
    margin-top: 2px;
  }

  .kpi-warn-badge {
    position: absolute;
    top: 8px;
    right: 10px;
    font-size: 16px;
  }
}
</style>
