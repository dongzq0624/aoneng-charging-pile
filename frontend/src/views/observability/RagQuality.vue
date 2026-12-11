<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { ragObservabilityApi } from '@/api/ragObservability'
import { emptyOverview, emptyStageLatency } from './defaults'
import ObservabilityHeader from './components/ObservabilityHeader.vue'
import SectionTitle from './components/SectionTitle.vue'
import RagKpiRow from './components/RagKpiRow.vue'
import RagQualityCards from './components/RagQualityCards.vue'
import LatencyCharts from './components/LatencyCharts.vue'
import AnomalyTable from './components/AnomalyTable.vue'

const days = ref(1)
const overview = reactive(emptyOverview())
const stageLatency = reactive(emptyStageLatency())

async function loadData() {
  const [o, s] = await Promise.all([
    ragObservabilityApi.overview(days.value, 'rag'),
    ragObservabilityApi.stageLatency(days.value, 'rag'),
  ])
  Object.assign(overview, o)
  Object.assign(stageLatency, s)
}
watch(days, loadData)
loadData()

const subtitle = () =>
  `近 ${overview.window_days} 天 · RAG 样本 ${overview.messages.total} 条 · 成功率 ${Math.round(overview.api.success_rate * 100)}%`
</script>

<template>
  <div class="observability-page">
    <ObservabilityHeader
      title="RAG 检索质量观测"
      :subtitle="subtitle()"
      v-model="days"
    />
    <SectionTitle title="RAG 核心指标" subtitle="Rerank 均分 · Groundedness 通过率 · 拒答/低召回 · 成功率 · 慢查询占比 · E2E P95" color="blue" />
    <RagKpiRow :overview="overview" :stage-latency="stageLatency" />
    <SectionTitle title="RAG 全链路各阶段真实耗时" subtitle="retrieve → rerank → generate → groundedness（Avg / P95 · 占 E2E 比例）" color="blue" />
    <LatencyCharts :stage-latency="stageLatency" :window-days="days" module="rag" />
    <SectionTitle title="检索与生成质量" subtitle="Rerank 分布 · Groundedness 归因 · 引用覆盖" color="blue" />
    <RagQualityCards :overview="overview" :stage-latency="stageLatency" />
    <AnomalyTable module="rag" title="RAG 异常样例" :window-days="days" />
  </div>
</template>

<style lang="scss" scoped>
@import './styles/page.scss';
</style>
