<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { AgentOverview } from '@/api/ragObservability'
import { useChart, useChartColors } from '../composables/useEcharts'

const props = defineProps<{ agentOverview: AgentOverview }>()

const hasData = computed(() => props.agentOverview.message_count > 0)
const businessExpanded = ref<string[]>([])  // 默认折叠

// ── Labels ────────────────────────────────────────────────
const INTENT_LABELS: Record<string, string> = {
  knowledge_qa: '知识问答',
  install: '容量评估',
  quote: '产品报价',
  install_then_quote: '容量+报价',
  capacity_plus_quote: '容量+报价',
  clarify: '澄清追问',
}
const SLOT_LABELS: Record<string, string> = {
  transformer_kva: '变压器容量',
  parking_spots: '车位数量',
  device_power_kw: '桩功率',
  Pother: '固定负荷',
  parallel_count: '设备台数',
  scenario: '应用场景',
  transformer_type: '变压器类型',
}
const QUOTE_FAIL_LABELS: Record<string, string> = {
  no_input: '缺少产品参数',
  no_sku: '无可报价型号',
  sku_not_found: '型号未登记',
  calc_error: '报价计算失败',
  variant_not_found: '方案未找到',
  variant_empty: '方案参数不全',
}
const SCENARIO_LABELS: Record<string, string> = {
  residential: '小区住宅',
  commercial: '商场/商业体',
  public_hw: '高速/公共',
  public: '公共快充站',
  park: '公园/景区',
  factory: '厂区/园区',
  fleet: '车队/公交',
  ridehailing: '网约车场站',
}
function intentLabel(k: string) { return INTENT_LABELS[k] || k }
function slotLabel(k: string) { return SLOT_LABELS[k] || k }
function scenarioLabel(k: string) { return SCENARIO_LABELS[k] || k }
function quoteFailLabel(k: string) { return QUOTE_FAIL_LABELS[k] || k }

// ── 意图路由饼图 ──────────────────────────────────────────
const intentPieRef = ref<HTMLElement | null>(null)
const colors = useChartColors()
const intentPieOption = () => ({
  backgroundColor: 'transparent',
  tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
  legend: { bottom: 0, textStyle: { color: colors.value.text, fontSize: 11 }, itemGap: 12 },
  series: [{
    type: 'pie',
    radius: ['42%', '68%'],
    center: ['50%', '42%'],
    avoidLabelOverlap: true,
    itemStyle: { borderColor: colors.value.pieBorder, borderWidth: 2 },
    label: { color: colors.value.text, fontSize: 11, formatter: '{b}\n{d}%' },
    data: props.agentOverview.routing.intent_distribution
      .filter(d => d.intent !== 'knowledge_qa')
      .map(d => ({ name: intentLabel(d.intent), value: d.count })),
  }],
})
const { render: renderIntentPie } = useChart(intentPieRef, intentPieOption)
watch(() => props.agentOverview, renderIntentPie, { deep: true })

// ── 槽位缺失 Top 条 ────────────────────────────────────────
const missingBarRef = ref<HTMLElement | null>(null)
const missingBarOption = () => {
  const top = props.agentOverview.slots.missing_slot_top
  return {
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis' },
    grid: { left: 100, right: 20, top: 10, bottom: 30 },
    xAxis: { type: 'value', axisLabel: { color: colors.value.text, fontSize: 10 }, splitLine: { lineStyle: { color: colors.value.grid } } },
    yAxis: {
      type: 'category',
      data: top.map(m => slotLabel(m.name)).reverse(),
      axisLabel: { color: colors.value.text, fontSize: 11 },
      axisTick: { show: false },
      axisLine: { lineStyle: { color: colors.value.grid } },
    },
    series: [{
      type: 'bar',
      data: top.map(m => m.count).reverse(),
      barWidth: 16,
      itemStyle: {
        borderRadius: [0, 4, 4, 0],
        color: { type: 'linear', x: 0, y: 0, x2: 1, y2: 0, colorStops: [
          { offset: 0, color: '#f59e0b' }, { offset: 1, color: '#f97316' },
        ]},
      },
    }],
  }
}
const { render: renderMissingBar } = useChart(missingBarRef, missingBarOption)
watch(() => props.agentOverview, renderMissingBar, { deep: true })

// ── 槽位热力图 ────────────────────────────────────────────
const heatmapRef = ref<HTMLElement | null>(null)
const heatmapOption = () => {
  const c = colors.value
  const tfBins = props.agentOverview.capacity.tf_bins.map(b => b.name)
  const spBins = props.agentOverview.capacity.sp_bins.map(b => b.name)
  const data = props.agentOverview.capacity.slot_heatmap.map(h => [
    tfBins.indexOf(h.tf), spBins.indexOf(h.sp), h.count,
  ])
  return {
    backgroundColor: 'transparent',
    tooltip: { position: 'top', formatter: (p: any) => `${tfBins[p.value[0]]} × ${spBins[p.value[1]]}<br/>消息数: ${p.value[2]}` },
    grid: { left: 70, right: 30, top: 10, bottom: 60 },
    xAxis: { type: 'category', data: tfBins, splitArea: { show: true }, axisLabel: { color: c.text, fontSize: 10, interval: 0, rotate: 25 } },
    yAxis: { type: 'category', data: spBins, splitArea: { show: true }, axisLabel: { color: c.text, fontSize: 10 } },
    visualMap: {
      min: 0,
      max: Math.max(1, ...data.map(d => d[2])),
      orient: 'horizontal',
      left: 'center',
      bottom: 0,
      textStyle: { color: c.text, fontSize: 10 },
      inRange: { color: ['#e0e7ff', '#a5b4fc', '#6366f1', '#4338ca'] },
    },
    series: [{
      type: 'heatmap',
      data,
      label: { show: true, fontSize: 10, color: '#fff' },
      emphasis: { itemStyle: { shadowBlur: 10, shadowColor: 'rgba(0,0,0,0.3)' } },
    }],
  }
}
const { render: renderHeatmap } = useChart(heatmapRef, heatmapOption)
watch(() => props.agentOverview, renderHeatmap, { deep: true })

// ── 场景分布柱图 ───────────────────────────────────────────
const nmaxBarRef = ref<HTMLElement | null>(null)
const nmaxBarOption = () => {
  const c = colors.value
  const sc = props.agentOverview.capacity.scenario_top
  const labels = sc.map(s => scenarioLabel(s.name))
  return {
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis' },
    grid: { left: 50, right: 20, top: 20, bottom: 30 },
    xAxis: { type: 'category', data: labels, axisLabel: { color: c.text, fontSize: 10, interval: 0, rotate: 15 } },
    yAxis: { type: 'value', name: '次数', nameTextStyle: { color: c.text, fontSize: 10 }, axisLabel: { color: c.text, fontSize: 10 }, splitLine: { lineStyle: { color: c.grid } } },
    series: [{
      type: 'bar',
      data: sc.map(s => s.count),
      barWidth: 20,
      itemStyle: { borderRadius: [4, 4, 0, 0], color: '#0ea5e9' },
    }],
  }
}
const { render: renderNmaxBar } = useChart(nmaxBarRef, nmaxBarOption)
watch(() => props.agentOverview, renderNmaxBar, { deep: true })

// ── 方案推荐环形图 ─────────────────────────────────────────
const recPieRef = ref<HTMLElement | null>(null)
const recPieOption = () => ({
  backgroundColor: 'transparent',
  tooltip: { trigger: 'item', formatter: '{b}: {c}次 ({d}%)' },
  legend: { bottom: 0, textStyle: { color: colors.value.text, fontSize: 11 } },
  series: [{
    type: 'pie',
    radius: ['50%', '70%'],
    center: ['50%', '40%'],
    itemStyle: { borderColor: colors.value.pieBorder, borderWidth: 2 },
    label: { color: colors.value.text, fontSize: 11 },
    data: props.agentOverview.capacity.recommended_distribution.map(d => ({ name: d.name, value: d.count })),
  }],
})
const { render: renderRecPie } = useChart(recPieRef, recPieOption)
watch(() => props.agentOverview, renderRecPie, { deep: true })

// ── 报价漏斗 ───────────────────────────────────────────────
const funnelRef = ref<HTMLElement | null>(null)
const funnelOption = () => {
  const q = props.agentOverview.quote
  const data = [
    { name: '路由到报价', value: q.attempted },
    { name: '匹配成功', value: Math.max(0, q.success + q.pending) },
    { name: '生成成功', value: q.success },
    { name: 'PDF 输出', value: Math.round(q.success * q.pdf_rate) },
  ].filter(d => d.value > 0 || q.attempted > 0)
  return {
    backgroundColor: 'transparent',
    tooltip: { trigger: 'item', formatter: '{b}: {c}' },
    series: [{
      type: 'funnel',
      left: '10%',
      width: '80%',
      top: 10,
      bottom: 10,
      minSize: '20%',
      maxSize: '100%',
      sort: 'descending',
      gap: 2,
      label: { color: colors.value.text, fontSize: 11 },
      itemStyle: { borderColor: colors.value.pieBorder, borderWidth: 1 },
      data,
    }],
  }
}
const { render: renderFunnel } = useChart(funnelRef, funnelOption)
watch(() => props.agentOverview, renderFunnel, { deep: true })
</script>

<template>
  <div class="agent-charts">
    <!-- 空状态 -->
    <div v-if="!hasData" class="empty-state glass-card">
      <div class="empty-icon">📊</div>
      <div class="empty-title">暂无 Agent 流程数据</div>
      <div class="empty-desc">
        触发容量评估、产品报价、澄清追问等 Agent 流程后，<br />
        这里会展示完整的运行观测数据
      </div>
    </div>

    <template v-else>
      <!-- ① 路由与槽位：合并一张卡，左右 55/45 -->
      <div class="chart-card glass-card">
        <div class="dual-panel">
          <div class="panel panel-intent">
            <div class="panel-title">🎯 意图路由分布</div>
            <div v-if="agentOverview.routing.intent_distribution.filter(d => d.intent !== 'knowledge_qa').length"
                 ref="intentPieRef" class="chart h-240" />
            <div v-else class="panel-empty">暂无数据</div>
          </div>
          <div class="panel-divider" />
          <div class="panel panel-missing">
            <div class="panel-title">⚠️ 高频缺失槽位</div>
            <div v-if="agentOverview.slots.missing_slot_top.length"
                 ref="missingBarRef" class="chart h-240" />
            <div v-else class="panel-empty">暂无缺失记录</div>
          </div>
        </div>
      </div>

      <!-- ② 容量核心：紧凑单行，无独立指标网格 -->
      <div class="capacity-compact glass-card">
        <div class="capacity-title">⚡ 容量核心指标</div>
        <div class="capacity-row">
          <div class="capacity-item">
            <span class="ci-num">{{ agentOverview.capacity.n_max_avg.toFixed(1) }}</span>
            <span class="ci-label">N_max 平均</span>
          </div>
          <div class="ci-sep" />
          <div class="capacity-item">
            <span class="ci-num">{{ agentOverview.capacity.n_max_p50.toFixed(1) }}</span>
            <span class="ci-label">P50 中位数</span>
          </div>
          <div class="ci-sep" />
          <div class="capacity-item">
            <span class="ci-num">{{ agentOverview.capacity.n_max_p90.toFixed(1) }}</span>
            <span class="ci-label">P90 上限</span>
          </div>
          <div class="ci-sep" />
          <div class="capacity-item">
            <span class="ci-num">{{ agentOverview.capacity.ok_count }}/{{ agentOverview.capacity.evaluated }}</span>
            <span class="ci-label">通过 / 评估</span>
          </div>
          <div class="ci-sep" />
          <div class="capacity-item">
            <span class="ci-num">{{ (agentOverview.capacity.variant_planner_rate * 100).toFixed(0) }}%</span>
            <span class="ci-label">多方案规划</span>
          </div>
          <div class="ci-sep" />
          <div class="capacity-item">
            <span class="ci-num">¥{{ agentOverview.quote.amount_avg_yuan.toLocaleString() }}</span>
            <span class="ci-label">报价均价</span>
          </div>
        </div>
      </div>

      <!-- ③ 报价漏斗：一张卡左右 -->
      <div class="chart-card glass-card">
        <div class="dual-panel">
          <div class="panel panel-funnel">
            <div class="panel-title">💰 报价转化漏斗</div>
            <div v-if="agentOverview.quote.attempted > 0" ref="funnelRef" class="chart h-240" />
            <div v-else class="panel-empty">暂无报价数据</div>
          </div>
          <div class="panel-divider" />
          <div class="panel panel-failure">
            <div class="panel-title">🔴 失败原因 Top</div>
            <div v-if="agentOverview.quote.failure_reasons.length" class="failure-list">
              <div v-for="f in agentOverview.quote.failure_reasons" :key="f.name" class="failure-item">
                <span class="failure-name">{{ quoteFailLabel(f.name) }}</span>
                <el-progress
                  :percentage="Math.round(f.count / Math.max(...agentOverview.quote.failure_reasons.map(x => x.count), 1) * 100)"
                  :stroke-width="6" :show-text="false" color="#ef4444"
                />
                <span class="failure-count">{{ f.count }}</span>
              </div>
            </div>
            <div v-else class="panel-empty">暂无失败记录 ✅</div>
          </div>
        </div>
      </div>

      <!-- ④ 业务洞察：可折叠 -->
      <el-collapse v-model="businessExpanded" class="biz-collapse">
        <el-collapse-item name="biz">
          <template #title>
            <span class="biz-toggle">📈 业务洞察（折叠）</span>
            <span class="biz-toggle-sub">典型客户画像 · 场景分布 · 方案推荐</span>
          </template>
          <div class="biz-row">
            <div class="chart-card glass-card biz-card">
              <div class="chart-title">🔥 变压器容量 × 车位数量 热力图</div>
              <div v-if="agentOverview.capacity.slot_heatmap.length" ref="heatmapRef" class="chart h-280" />
              <div v-else class="empty-tip">暂无</div>
            </div>
            <div class="biz-col">
              <div class="chart-card glass-card biz-card">
                <div class="chart-title">应用场景分布</div>
                <div v-if="agentOverview.capacity.scenario_top.length" ref="nmaxBarRef" class="chart h-180" />
                <div v-else class="empty-tip">暂无</div>
              </div>
              <div class="chart-card glass-card biz-card">
                <div class="chart-title">方案推荐倾向</div>
                <div v-if="agentOverview.capacity.recommended_distribution.length" ref="recPieRef" class="chart h-180" />
                <div v-else class="empty-tip">暂无</div>
              </div>
            </div>
          </div>
        </el-collapse-item>
      </el-collapse>
    </template>
  </div>
</template>

<style lang="scss" scoped>
@import '../styles/charts.scss';

.agent-charts {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

// ── 空状态 ────────────────────────────────────────────────
.empty-state {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  padding: 60px 20px; text-align: center;
  .empty-icon { font-size: 48px; margin-bottom: 16px; opacity: 0.7; }
  .empty-title { font-size: 16px; font-weight: 600; color: var(--text-primary); margin-bottom: 8px; }
  .empty-desc { font-size: 13px; color: var(--text-tertiary); line-height: 1.7; }
}

// ── 通用图表卡 ────────────────────────────────────────────
.chart-card {
  padding: 14px;

  .chart-title {
    font-size: 12px; font-weight: 600; color: var(--text-primary);
    padding: 0 2px 8px;
  }
  .chart { padding: 0 2px 6px; width: 100%; }
  .empty-tip {
    padding: 30px 16px; text-align: center;
    color: var(--text-tertiary); font-size: 12.5px;
  }
}

.h-180 { height: 180px; }
.h-240 { height: 240px; }
.h-280 { height: 280px; }

// ── 双面板卡（路由+槽位 / 漏斗+失败） ──────────────────────
.dual-panel {
  display: flex; gap: 0; position: relative;

  .panel {
    flex: 1; padding: 10px 14px; min-width: 0; display: flex; flex-direction: column;

    &.panel-intent { flex: 0 0 55%; }
    &.panel-missing { flex: 1; }
    &.panel-funnel { flex: 0 0 60%; }
    &.panel-failure { flex: 1; }

    .panel-title {
      font-size: 12px; font-weight: 600; color: var(--text-primary);
      padding: 0 2px 6px;
    }
    .panel-empty {
      flex: 1; display: flex; align-items: center; justify-content: center;
      color: var(--text-tertiary); font-size: 12px;
    }
  }

  .panel-divider {
    width: 1px; background: var(--border-subtle, rgba(148,163,184,0.2));
    margin: 10px 0; align-self: stretch;
  }

  @media (max-width: 900px) {
    flex-direction: column;
    .panel { flex: none !important; }
    .panel-divider { width: auto; height: 1px; margin: 0 14px; }
  }
}

// ── 容量核心紧凑卡 ────────────────────────────────────────
.capacity-compact {
  padding: 14px 20px;

  .capacity-title {
    font-size: 13px; font-weight: 600; color: var(--text-primary); margin-bottom: 10px;
  }
  .capacity-row {
    display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  }
  .capacity-item {
    display: flex; flex-direction: column; align-items: center; gap: 2px; min-width: 90px;
  }
  .ci-num { font-size: 18px; font-weight: 700; color: var(--primary, #6366f1); line-height: 1.2; }
  .ci-label { font-size: 10.5px; color: var(--text-tertiary); }
  .ci-sep { width: 1px; height: 30px; background: var(--border-subtle, rgba(148,163,184,0.2)); }

  @media (max-width: 700px) {
    .capacity-row { justify-content: center; }
    .ci-sep { display: none; }
  }
}

// ── 失败原因列表 ───────────────────────────────────────────
.failure-list {
  display: flex; flex-direction: column; gap: 8px; padding: 6px 2px 2px;

  .failure-item {
    display: grid; grid-template-columns: 90px 1fr 32px;
    align-items: center; gap: 8px;
    .failure-name { font-size: 11.5px; color: var(--text-secondary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .failure-count { font-size: 11px; font-weight: 600; color: #ef4444; text-align: right; }
  }
}

// ── 业务洞察折叠区 ────────────────────────────────────────
.biz-collapse {
  border: none; background: transparent;

  :deep(.el-collapse-item__header) {
    background: transparent; border: none; padding: 0;
    font-weight: 600;

    .biz-toggle { font-size: 13px; color: var(--text-primary); }
    .biz-toggle-sub { font-size: 11px; color: var(--text-tertiary); font-weight: 400; margin-left: 6px; }
  }
  :deep(.el-collapse-item__wrap) { border: none; }
  :deep(.el-collapse-item__content) { padding-bottom: 0; }
}
.biz-row {
  display: grid; grid-template-columns: 1.3fr 1fr; gap: 12px;
  margin-top: 10px;
  @media (max-width: 900px) { grid-template-columns: 1fr; }
}
.biz-col { display: flex; flex-direction: column; gap: 12px; }
.biz-card { margin: 0; }
</style>
