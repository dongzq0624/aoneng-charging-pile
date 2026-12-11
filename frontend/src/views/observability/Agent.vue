<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { ragObservabilityApi } from '@/api/ragObservability'
import { emptyAgentOverview, emptyStageLatency } from './defaults'
import ObservabilityHeader from './components/ObservabilityHeader.vue'
import SectionTitle from './components/SectionTitle.vue'
import AgentSection from './components/AgentSection.vue'
import LatencyCharts from './components/LatencyCharts.vue'
import AnomalyTable from './components/AnomalyTable.vue'

const days = ref(1)
const agentOverview = reactive(emptyAgentOverview())
const stageLatency = reactive(emptyStageLatency())

const subtitle = () =>
  `近 ${agentOverview.window_days} 天 · Agent 样本 ${agentOverview.message_count} 条 · 路由置信度 ${(agentOverview.routing.confidence_avg * 100).toFixed(0)}%`

async function loadData() {
  const [a, s] = await Promise.all([
    ragObservabilityApi.agentOverview(days.value),
    ragObservabilityApi.stageLatency(days.value, 'agent'),
  ])
  Object.assign(agentOverview, a)
  Object.assign(stageLatency, s)
}
watch(days, loadData)
loadData()
</script>

<template>
  <div class="observability-page">
    <ObservabilityHeader
      title="Agent 编排观测"
      :subtitle="subtitle()"
      v-model="days"
    />
    <SectionTitle title="Agent 编排观测" subtitle="澄清 · 路由 · 报价 · 意图 · 槽位" color="purple" />
    <AgentSection :agent-overview="agentOverview" />
    <SectionTitle title="Agent 全链路各阶段真实耗时" subtitle="planner → install / quote / clarify（含内部子节点 Avg / P95）" color="purple" />
    <LatencyCharts :stage-latency="stageLatency" :window-days="days" module="agent" />
    <AnomalyTable module="agent" title="Agent 异常样例" :window-days="days" />
  </div>
</template>

<style lang="scss" scoped>
@import './styles/page.scss';
</style>
