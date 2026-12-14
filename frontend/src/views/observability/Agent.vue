<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { ragObservabilityApi } from '@/api/ragObservability'
import { emptyAgentOverview, emptyStageLatency } from './defaults'
import ObservabilityHeader from './components/ObservabilityHeader.vue'
import SectionTitle from './components/SectionTitle.vue'
import AgentKpiRow from './components/AgentKpiRow.vue'
import AgentCharts from './components/AgentCharts.vue'
import LatencyCharts from './components/LatencyCharts.vue'
import AnomalyTable from './components/AnomalyTable.vue'

const days = ref(1)
const agentOverview = reactive(emptyAgentOverview())
const stageLatency = reactive(emptyStageLatency())

const subtitle = () => {
  const tpl = `近 ${agentOverview.window_days} 天 · Agent 样本 ${agentOverview.message_count} 条`
  const parts: string[] = []
  if (agentOverview.routing.confidence_avg > 0) parts.push(`路由置信度 ${(agentOverview.routing.confidence_avg * 100).toFixed(0)}%`)
  if (agentOverview.capacity.ok_rate > 0) parts.push(`容量通过率 ${(agentOverview.capacity.ok_rate * 100).toFixed(0)}%`)
  if (agentOverview.quote.success_rate > 0) parts.push(`报价成功率 ${(agentOverview.quote.success_rate * 100).toFixed(0)}%`)
  return parts.length ? `${tpl} · ${parts.join(' · ')}` : tpl
}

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
      title="Agent 观测看板"
      :subtitle="subtitle()"
      v-model="days"
    />

    <!-- KPI 行 -->
    <SectionTitle title="核心指标" subtitle="Agent 流程关键健康度 · 5 张卡一行" color="purple" />
    <AgentKpiRow :agent-overview="agentOverview" :stage-latency="stageLatency" />

    <!-- 图表区 -->
    <SectionTitle title="流程观测" subtitle="意图路由 · 槽位健康 · 容量评估 · 报价漏斗" color="purple" />
    <AgentCharts :agent-overview="agentOverview" />

    <!-- 耗时区 -->
    <SectionTitle title="全链路真实耗时" subtitle="planner → install / quote / clarify 各阶段 Avg / P95" color="purple" />
    <LatencyCharts :stage-latency="stageLatency" :window-days="days" module="agent" />

    <!-- 异常区 -->
    <AnomalyTable module="agent" title="Agent 异常样例" :window-days="days" />
  </div>
</template>

<style lang="scss" scoped>
@import './styles/page.scss';
</style>
