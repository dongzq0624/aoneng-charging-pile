<script setup lang="ts">
import { computed } from 'vue'
import type { RagOverview, RagStageLatency } from '@/api/ragObservability'

const props = defineProps<{
  overview: RagOverview
  stageLatency: RagStageLatency
}>()

const fmtPct = (v: number, digits = 0) =>
  (v * 100).toFixed(digits) + '%'

/** --- 第一排：质量核心（检索→生成→质量防线） --- */

// ① Rerank 均分
const rerankAvg = computed(() => props.stageLatency.quality.rerank_top_score.avg)
const rerankSample = computed(() => props.stageLatency.quality.rerank_top_score.count)
const rerankHealthy = computed(() => rerankAvg.value >= 0.75)

// ② Groundedness 通过率（防幻觉）
const groundednessPct = computed(() =>
  Math.round(props.stageLatency.quality.groundedness.pass_rate * 100),
)
const groundednessHealthy = computed(() => groundednessPct.value >= 85)

// ③ 拒答率 + 低召回率（检索尾部盲区）
const rejectPct = computed(() =>
  Math.round(props.stageLatency.quality.reject_rate * 100),
)
const lowRecallPct = computed(() =>
  Math.round(props.stageLatency.quality.low_recall_rate * 100),
)
const rejectHealthy = computed(() => rejectPct.value <= 5)

/** --- 第二排：稳定性核心（成功率→耗时→尾部体验） --- */

// ④ API 成功率
const successPct = computed(() =>
  Math.round(props.overview.api.success_rate * 100),
)
const successHealthy = computed(() => successPct.value >= 95)

// ⑤ 慢查询占比
const slowPct = computed(() =>
  Math.round(props.stageLatency.e2e.slow_rate * 100),
)
const slowHealthy = computed(() => slowPct.value <= 10)

// ⑥ 端到端耗时 P95
const e2eP95 = computed(() => props.stageLatency.e2e.p95_ms)
const e2eHealthy = computed(() => e2eP95.value <= 5000)
</script>

<template>
  <div class="kpi-grid">
    <!-- ========== 第一排 ========== -->

    <!-- ① Rerank 均分 -->
    <div class="stat-card glass-card" :class="{ warn: !rerankHealthy }">
      <div class="stat-icon" style="background: linear-gradient(135deg, #2563eb, #60a5fa)">
        <el-icon :size="22"><DataAnalysis /></el-icon>
      </div>
      <div class="stat-body">
        <div class="stat-value">{{ rerankAvg.toFixed(2) }}</div>
        <div class="stat-label">Rerank Top-1 均分</div>
      </div>
      <div class="stat-trend" :class="rerankHealthy ? 'up' : 'down'">
        <el-icon><component :is="rerankHealthy ? 'CaretTop' : 'CaretBottom'" /></el-icon>
        样本 {{ rerankSample }} · ≥0.75 健康
      </div>
    </div>

    <!-- ② Groundedness 通过率 -->
    <div class="stat-card glass-card" :class="{ warn: !groundednessHealthy }">
      <div class="stat-icon" style="background: linear-gradient(135deg, #16a34a, #86efac)">
        <el-icon :size="22"><CircleCheck /></el-icon>
      </div>
      <div class="stat-body">
        <div class="stat-value">{{ groundednessPct }}<span class="unit">%</span></div>
        <div class="stat-label">Groundedness 通过率</div>
      </div>
      <div class="stat-trend" :class="groundednessHealthy ? 'up' : 'down'">
        <el-icon><component :is="groundednessHealthy ? 'CaretTop' : 'CaretBottom'" /></el-icon>
        {{ stageLatency.quality.groundedness.passed_count }} / {{ stageLatency.quality.groundedness.count }} · 防幻觉
      </div>
    </div>

    <!-- ③ 拒答率 + 低召回率 -->
    <div class="stat-card glass-card" :class="{ warn: !rejectHealthy }">
      <div class="stat-icon" style="background: linear-gradient(135deg, #f5222d, #ff7875)">
        <el-icon :size="22"><Warning /></el-icon>
      </div>
      <div class="stat-body">
        <div class="stat-value">{{ rejectPct }}<span class="unit">%</span></div>
        <div class="stat-label">拒答率（top1&lt;0.5）</div>
      </div>
      <div class="stat-trend" :class="rejectHealthy ? 'up' : 'down'">
        <el-icon><component :is="rejectHealthy ? 'CaretTop' : 'CaretBottom'" /></el-icon>
        低召回 {{ lowRecallPct }}%（{{ stageLatency.quality.low_recall_count }} 条，0.5~0.6）
      </div>
    </div>

    <!-- ========== 第二排 ========== -->

    <!-- ④ API 成功率 -->
    <div class="stat-card glass-card" :class="{ warn: !successHealthy }">
      <div class="stat-icon" style="background: linear-gradient(135deg, #0ea5e9, #38bdf8)">
        <el-icon :size="22"><Connection /></el-icon>
      </div>
      <div class="stat-body">
        <div class="stat-value">{{ successPct }}<span class="unit">%</span></div>
        <div class="stat-label">API 成功率</div>
      </div>
      <div class="stat-trend" :class="successHealthy ? 'up' : 'down'">
        <el-icon><component :is="successHealthy ? 'CaretTop' : 'CaretBottom'" /></el-icon>
        {{ overview.api.success }} / {{ overview.api.total }}
      </div>
    </div>

    <!-- ⑤ 慢查询占比 -->
    <div class="stat-card glass-card" :class="{ warn: !slowHealthy }">
      <div class="stat-icon" style="background: linear-gradient(135deg, #fa8c16, #ffa940)">
        <el-icon :size="22"><Timer /></el-icon>
      </div>
      <div class="stat-body">
        <div class="stat-value">{{ slowPct }}<span class="unit">%</span></div>
        <div class="stat-label">慢查询占比（>5s）</div>
      </div>
      <div class="stat-trend" :class="slowHealthy ? 'up' : 'down'">
        <el-icon><component :is="slowHealthy ? 'CaretTop' : 'CaretBottom'" /></el-icon>
        {{ stageLatency.e2e.slow_count }} / {{ stageLatency.e2e.count }} · 等待体验
      </div>
    </div>

    <!-- ⑥ 端到端耗时 P95 -->
    <div class="stat-card glass-card" :class="{ warn: !e2eHealthy }">
      <div class="stat-icon" style="background: linear-gradient(135deg, #7c3aed, #a78bfa)">
        <el-icon :size="22"><Monitor /></el-icon>
      </div>
      <div class="stat-body">
        <div class="stat-value">{{ e2eP95.toFixed(0) }}<span class="unit">ms</span></div>
        <div class="stat-label">端到端 P95 耗时</div>
      </div>
      <div class="stat-trend" :class="e2eHealthy ? 'up' : 'down'">
        <el-icon><component :is="e2eHealthy ? 'CaretTop' : 'CaretBottom'" /></el-icon>
        avg {{ stageLatency.e2e.avg_ms.toFixed(0) }}ms
      </div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@import '../styles/stat.scss';

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  @media (max-width: 1100px) { grid-template-columns: repeat(2, 1fr); }
  @media (max-width: 700px)  { grid-template-columns: 1fr; }
}
.stat-card.warn {
  border-color: #fa8c16;
  box-shadow: 0 0 0 1px rgba(250, 140, 22, 0.25), 0 4px 12px rgba(250, 140, 22, 0.1);
}
</style>
