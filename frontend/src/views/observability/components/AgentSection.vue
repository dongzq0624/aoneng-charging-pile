<script setup lang="ts">
import { ref, watch } from 'vue'
import type { AgentOverview } from '@/api/ragObservability'
import { useChart, useChartColors } from '../composables/useEcharts'

const props = defineProps<{ agentOverview: AgentOverview }>()

const INTENT_LABELS: Record<string, string> = {
  knowledge_qa: '知识问答', install: '容量评估', quote: '产品报价',
  install_then_quote: '安装+报价', clarify: '澄清',
}
const SLOT_LABELS: Record<string, string> = {
  transformer_kva: '变压器容量', parking_spots: '车位数量', device_power_kw: '桩功率',
  Pother: '固定负荷', parallel_count: '设备台数', scenario: '应用场景', transformer_type: '变压器类型',
}
const QUOTE_FAIL_LABELS: Record<string, string> = {
  no_input: '缺少产品参数', no_sku: '无可报价型号', sku_not_found: '型号未登记',
  calc_error: '报价计算失败', variant_not_found: '方案未找到', variant_empty: '方案参数不全',
}
function intentLabel(k: string) { return INTENT_LABELS[k] || k }
function slotLabel(k: string) { return SLOT_LABELS[k] || k }
function quoteFailLabel(k: string) { return QUOTE_FAIL_LABELS[k] || k }
function slotPct(count: number) {
  const top = props.agentOverview.slots.missing_slot_top
  const max = top.length ? Math.max(...top.map((m) => m.count)) : 0
  return max > 0 ? Math.round((count / max) * 100) : 0
}

const agentKpis = [
  { label: '澄清触发率', get: () => (props.agentOverview.slots.clarify_trigger_rate * 100).toFixed(1), unit: '%', icon: 'ChatLineRound', bg: 'linear-gradient(135deg,#2563eb,#3b82f6)' },
  { label: '路由置信度', get: () => (props.agentOverview.routing.confidence_avg * 100).toFixed(0), unit: '%', icon: 'Aim', bg: 'linear-gradient(135deg,#6366f1,#818cf8)' },
  { label: '报价均价', get: () => props.agentOverview.quote.amount_avg_yuan.toLocaleString('zh-CN', { maximumFractionDigits: 0 }), unit: '¥', icon: 'Money', bg: 'linear-gradient(135deg,#fa8c16,#ffa940)' },
]

const colors = useChartColors()
const intentPieRef = ref<HTMLElement | null>(null)
const pieOption = (): any => {
  const c = colors.value
  return {
    backgroundColor: 'transparent',
    tooltip: { trigger: 'item' },
    legend: { bottom: 0, textStyle: { color: c.text, fontSize: 11 } },
    series: [{
      type: 'pie', radius: ['42%', '68%'], center: ['50%', '44%'],
      avoidLabelOverlap: true,
      itemStyle: { borderColor: c.pieBorder, borderWidth: 2 },
      label: { color: c.text, fontSize: 11 },
      data: props.agentOverview.routing.intent_distribution.map((d) => ({ name: intentLabel(d.intent), value: d.count })),
    }],
  }
}
const { render: renderPie } = useChart(intentPieRef, pieOption)
watch(() => props.agentOverview, renderPie, { deep: true })
</script>

<template>
  <div class="agent-section">
    <div class="agent-kpi-row">
      <div v-for="k in agentKpis" :key="k.label" class="agent-kpi glass-card">
        <div class="kpi-icon" :style="{ background: k.bg }">
          <el-icon :size="18"><component :is="k.icon" /></el-icon>
        </div>
        <div class="kpi-body">
          <div class="kpi-value">{{ k.get() }}<span class="kpi-unit">{{ k.unit }}</span></div>
          <div class="kpi-label">{{ k.label }}</div>
        </div>
      </div>
    </div>

    <div class="agent-chart-row">
      <div class="chart-card glass-card span-2">
        <div class="chart-title">用户意图分布</div>
        <div ref="intentPieRef" class="chart" />
      </div>
      <div class="agent-side">
        <div class="chart-card glass-card">
          <div class="chart-title">高频缺失槽位</div>
          <div class="side-list">
            <div v-if="!agentOverview.slots.missing_slot_top.length" class="empty-tip">暂无缺失</div>
            <div v-for="m in agentOverview.slots.missing_slot_top" :key="m.name" class="side-item">
              <span class="side-name">{{ slotLabel(m.name) }}</span>
              <el-progress :percentage="slotPct(m.count)" :show-text="false" :stroke-width="6" color="#6366f1" />
              <span class="side-count">{{ m.count }}</span>
            </div>
          </div>
          <div class="side-sub">安装缺槽位率 {{ (agentOverview.slots.install_missing_rate * 100).toFixed(0) }}%</div>
        </div>
        <div class="chart-card glass-card">
          <div class="chart-title">报价失败原因</div>
          <div class="side-list">
            <div v-if="!agentOverview.quote.failure_reasons.length" class="empty-tip">报价零失败</div>
            <div v-for="f in agentOverview.quote.failure_reasons" :key="f.name" class="side-item">
              <span class="side-name">{{ quoteFailLabel(f.name) }}</span>
              <span class="side-count bad">{{ f.count }}</span>
            </div>
          </div>
          <div class="side-sub">待选型 {{ agentOverview.quote.pending }} · PDF 生成率 {{ (agentOverview.quote.pdf_rate * 100).toFixed(0) }}%</div>
        </div>
      </div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@import '../styles/charts.scss';
@import '../styles/agent.scss';
</style>
