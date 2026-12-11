<script setup lang="ts">
import { computed } from 'vue'
import type { RagOverview, RagStageLatency } from '@/api/ragObservability'

const props = defineProps<{
  overview: RagOverview
  stageLatency: RagStageLatency
}>()

const groundednessPct = computed(() =>
  Math.round(props.stageLatency.quality.groundedness.pass_rate * 100),
)
const citationPct = computed(() =>
  Math.round(props.stageLatency.quality.citation_rate * 100),
)

/** 有效引用率（强口径：硬数字被精确覆盖） */
const effectivePct = computed(() => {
  const er = props.stageLatency?.quality?.citation_effective
  if (!er) return null
  // 优先用 weighted_rate（按硬数字条数加权，更准）
  const rate = er.weighted_rate ?? er.avg_rate
  if (rate === null || rate === undefined) return null
  return Math.round(rate * 100)
})
const effectiveDataAvailable = computed(() =>
  (props.stageLatency?.quality?.citation_effective?.validated_count ?? 0) > 0,
)
/** 弱口径 vs 强口径差距（差距大 → 假阳性严重） */
const citationGap = computed(() => {
  if (effectivePct.value === null) return null
  return citationPct.value - effectivePct.value
})

/** Groundedness 失败原因中文映射 + 排序 */
const FAILURE_LABELS: Record<string, { label: string; color: string; hint: string }> = {
  context_insufficient: { label: '检索上下文不足', color: '#fa8c16', hint: 'Rerank 后上下文太少 → 优化检索/Chunking' },
  generation_hallucination: { label: '生成编造', color: '#f5222d', hint: '上下文足够但 LLM 仍编造 → 优化 Prompt' },
  no_context: { label: '完全无上下文', color: '#f5222d', hint: 'retrieve/rerank 全部为空 → 检索节点问题' },
  unknown: { label: '未知', color: '#8c8c8c', hint: '降级方案或异常流程' },
}

const failureRows = computed(() => {
  const breakdown = props.stageLatency.quality.groundedness.failure_breakdown || {}
  const total = Object.values(breakdown).reduce((a, b) => a + b, 0)
  if (total === 0) return []
  return Object.entries(breakdown)
    .map(([key, cnt]) => ({
      key,
      count: cnt,
      pct: Math.round((cnt / total) * 100),
      meta: FAILURE_LABELS[key] || FAILURE_LABELS.unknown,
    }))
    .sort((a, b) => b.count - a.count)
})

function rerankBucketPct(bucket: string): number {
  const total = Object.values(props.stageLatency.quality.rerank_top_score.buckets).reduce((a, b) => a + b, 0)
  if (!total) return 0
  return Math.round(((props.stageLatency.quality.rerank_top_score.buckets as any)[bucket] || 0) / total * 100)
}
function bucketColorClass(bucket: string): string {
  if (bucket === '<0.5') return 'bad'
  if (bucket === '0.5-0.7') return 'warn'
  return 'ok'
}
</script>

<template>
  <div class="quality-row">
    <div class="quality-card glass-card">
      <div class="q-title">
        <el-icon :size="16" style="color:#2563eb"><DataAnalysis /></el-icon>
        Rerank Top-1 Score 分布
      </div>
      <div class="q-buckets">
        <div
          v-for="(cnt, bucket) in stageLatency.quality.rerank_top_score.buckets"
          :key="bucket"
          class="q-bucket"
        >
          <div class="q-bucket-bar-wrap">
            <div
              class="q-bucket-bar"
              :class="bucketColorClass(bucket)"
              :style="{ width: rerankBucketPct(bucket) + '%' }"
            />
          </div>
          <div class="q-bucket-label">
            <span class="bucket-name">{{ bucket }}</span>
            <span class="bucket-val">{{ cnt }} · {{ rerankBucketPct(bucket) }}%</span>
          </div>
        </div>
      </div>
      <div class="q-sub">
        样本 {{ stageLatency.quality.rerank_top_score.count }} · avg
        {{ stageLatency.quality.rerank_top_score.avg.toFixed(4) }}
      </div>
    </div>

    <div class="quality-card gauge-card glass-card">
      <div class="q-title">
        <el-icon :size="16" style="color:#1e40af"><CircleCheck /></el-icon>
        Groundedness 自证
      </div>
      <div class="q-metric">
        <div class="q-ring">
          <el-progress
            type="dashboard"
            :percentage="groundednessPct"
            :width="90"
            :stroke-width="8"
            :color="groundednessPct >= 85 ? '#1e40af' : groundednessPct >= 60 ? '#fa8c16' : '#f5222d'"
          />
        </div>
        <div class="q-ring-label">
          <div class="big" :class="{ warn: groundednessPct < 85 }">
            通过 {{ groundednessPct }}%
          </div>
          <div class="small">
            {{ stageLatency.quality.groundedness.passed_count }} /
            {{ stageLatency.quality.groundedness.count }}
          </div>
          <div class="small">
            avg score {{ stageLatency.quality.groundedness.avg_score.toFixed(2) }}
          </div>
        </div>
      </div>
      <!-- 失败原因分布（归因区） -->
      <div v-if="failureRows.length" class="q-failure">
        <div class="q-failure-title">⚠ 未通过原因归因</div>
        <div
          v-for="f in failureRows"
          :key="f.key"
          class="q-failure-row"
          :title="f.meta.hint"
        >
          <span class="q-failure-bar" :style="{ width: f.pct + '%', background: f.meta.color }" />
          <span class="q-failure-label" :style="{ color: f.meta.color }">{{ f.meta.label }}</span>
          <span class="q-failure-count">{{ f.count }} · {{ f.pct }}%</span>
        </div>
      </div>
    </div>

    <div class="quality-card gauge-card glass-card">
      <div class="q-title">
        <el-icon :size="16" style="color:#6366f1"><Document /></el-icon>
        引用覆盖率
      </div>
      <div class="q-metric">
        <div class="q-ring">
          <el-progress
            type="dashboard"
            :percentage="citationPct"
            :width="90"
            :stroke-width="8"
            :color="citationPct >= 80 ? '#6366f1' : '#fa8c16'"
          />
        </div>
        <div class="q-ring-label">
          <div class="big">{{ citationPct }}%</div>
          <div class="small">{{ overview.messages.with_citations }} / {{ overview.messages.total }}</div>
          <div class="small dim">弱口径（citations 字段非空）</div>
        </div>
      </div>
      <!-- 有效引用率对比区 -->
      <div v-if="effectiveDataAvailable" class="q-effective">
        <div class="q-effective-title">🔬 有效引用率（硬数字精确匹配）</div>
        <div class="q-effective-bar-wrap">
          <div
            class="q-effective-bar"
            :style="{ width: effectivePct + '%' }"
            :class="effectivePct >= 70 ? 'ok' : effectivePct >= 40 ? 'warn' : 'bad'"
          />
          <span class="q-effective-val">{{ effectivePct }}%</span>
        </div>
        <div class="q-effective-detail">
          硬数字 {{ stageLatency?.quality?.citation_effective?.hard_numbers_matched ?? 0 }} /
          {{ stageLatency?.quality?.citation_effective?.hard_numbers_total ?? 0 }}
          <template v-if="citationGap !== null && citationGap > 20">
            <span class="gap-warn">⚠ 弱-强差距 {{ citationGap }}pp</span>
          </template>
          <template v-else>
            <span class="gap-ok">· 差距小 ✓</span>
          </template>
        </div>
        <div class="q-effective-skipped">
          跳过校验 {{ stageLatency?.quality?.citation_effective?.skipped_no_hard_numbers ?? 0 }} 条（开放式问答无硬数字）
        </div>
      </div>
      <div v-else class="q-effective q-effective-empty">
        暂无有效引用校验数据（等新 RAG 请求落库后显示）
      </div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
.quality-row {
  display: grid; grid-template-columns: 2fr 1fr 1fr; gap: 16px;
  @media (max-width: 1100px) { grid-template-columns: 1fr; }
}
.quality-card { padding: 18px; border-radius: 14px; animation: cardIn 0.5s 0.25s both; }
.quality-card.gauge-card {
  display: flex; flex-direction: column;
  .q-metric {
    flex: 1; display: flex; align-items: center; justify-content: center;
    min-height: 140px; gap: 18px;
  }
}
.q-title {
  display: flex; align-items: center; gap: 8px;
  font-size: 14px; font-weight: 700; margin-bottom: 14px;
  &::before {
    content: ''; width: 3px; height: 14px; border-radius: 2px;
    background: linear-gradient(180deg, #3b82f6, #2563eb);
    box-shadow: 0 0 6px rgba(0, 229, 160, 0.6);
  }
}
html.dark .q-title { color: #e4e7ed; }
html:not(.dark) .q-title { color: #1f2937; }

.q-buckets { display: flex; flex-direction: column; gap: 10px; }
.q-bucket-bar-wrap {
  height: 10px; border-radius: 5px; overflow: hidden;
  html.dark & { background: rgba(255,255,255,0.05); }
  html:not(.dark) & { background: #eef2f7; }
}
.q-bucket-bar {
  height: 100%; border-radius: 5px;
  transition: width 0.9s cubic-bezier(.2,.8,.2,1);
  position: relative; overflow: hidden;
  &::after {
    content: ''; position: absolute; inset: 0;
    background: linear-gradient(90deg, transparent, rgba(255,255,255,0.4), transparent);
    transform: translateX(-100%);
    animation: shimmer 2.2s infinite;
  }
}
.q-bucket-bar.ok { background: linear-gradient(90deg, #1e40af, #0ea5e9); box-shadow: 0 0 10px rgba(0,196,140,0.5); }
.q-bucket-bar.warn { background: linear-gradient(90deg, #fa8c16, #ffa940); box-shadow: 0 0 10px rgba(250,140,22,0.5); }
.q-bucket-bar.bad { background: linear-gradient(90deg, #f5222d, #ff7875); box-shadow: 0 0 10px rgba(245,34,45,0.5); }
.q-bucket-label {
  display: flex; justify-content: space-between; font-size: 12px; margin-top: 3px;
  .bucket-name { font-weight: 600; }
}
html.dark .q-bucket-label { color: #8b95a7; }
html:not(.dark) .q-bucket-label { color: #64748b; }

.q-sub { font-size: 11px; margin-top: 12px; }
html.dark .q-sub { color: #6b7280; }
html:not(.dark) .q-sub { color: #94a3b8; }

.q-metric { display: flex; align-items: center; gap: 16px; }
.q-ring { flex-shrink: 0; filter: drop-shadow(0 0 6px rgba(0,196,140,0.3)); }
.q-ring-label { display: flex; flex-direction: column; gap: 3px; }
.q-ring-label .big {
  font-size: 26px; font-weight: 800; line-height: 1;
  font-family: 'DIN Alternate', 'Segoe UI', sans-serif;
  &.warn { color: #fa8c16; text-shadow: 0 0 10px rgba(250,140,22,0.4); }
}
.q-ring-label .small { font-size: 12px; }
html.dark {
  .q-ring-label .big { color: #3b82f6; text-shadow: 0 0 12px rgba(0,229,160,0.35); }
  .q-ring-label .small { color: #8b95a7; }
}
html:not(.dark) {
  .q-ring-label .big { color: #00a870; }
  .q-ring-label .small { color: #64748b; }
}

/* --- Groundedness 失败原因归因区 --- */
.q-failure {
  margin-top: 14px; padding: 10px 12px;
  border-radius: 8px;
  html.dark { background: rgba(250,140,22,0.1); border: 1px solid rgba(250,140,22,0.2); }
  html:not(.dark) { background: #fffbe6; border: 1px solid #ffe58f; }
}
.q-failure-title {
  font-size: 12px; font-weight: 600; margin-bottom: 8px;
  html.dark { color: #ffa940; }
  html:not(.dark) { color: #d46b08; }
}
.q-failure-row {
  display: grid; grid-template-columns: 20px 1fr auto; align-items: center;
  gap: 8px; margin-bottom: 5px; font-size: 11px;
  &:last-child { margin-bottom: 0; }
}
.q-failure-bar { height: 6px; border-radius: 3px; }
.q-failure-label { font-weight: 600; }
.q-failure-count {
  html.dark { color: #8b95a7; }
  html:not(.dark) { color: #64748b; }
}

/* --- 有效引用率对比区 --- */
.q-effective {
  margin-top: 12px; padding: 10px 12px;
  border-radius: 8px;
  html.dark { background: rgba(99,102,241,0.1); border: 1px solid rgba(99,102,241,0.2); }
  html:not(.dark) { background: #f0f0ff; border: 1px solid #d9d9ff; }
}
.q-effective-title {
  font-size: 12px; font-weight: 600; margin-bottom: 8px;
  html.dark { color: #a5b4fc; }
  html:not(.dark) { color: #4338ca; }
}
.q-effective-bar-wrap {
  display: flex; align-items: center; gap: 8px; height: 18px;
  html.dark { background: rgba(255,255,255,0.05); }
  html:not(.dark) { background: #ffffff; border-radius: 9px; border: 1px solid #e5e7eb; }
}
.q-effective-bar {
  height: 100%; border-radius: 9px; transition: width 0.6s ease;
  &.ok { background: linear-gradient(90deg, #1e40af, #0ea5e9); }
  &.warn { background: linear-gradient(90deg, #fa8c16, #ffa940); }
  &.bad { background: linear-gradient(90deg, #f5222d, #ff7875); }
}
.q-effective-val {
  font-size: 12px; font-weight: 700; flex-shrink: 0;
  html.dark { color: #cbd5e1; }
  html:not(.dark) { color: #334155; }
}
.q-effective-detail {
  font-size: 11px; margin-top: 6px;
  html.dark { color: #94a3b8; }
  html:not(.dark) { color: #64748b; }
}
.gap-warn { color: #f5222d; font-weight: 700; margin-left: 4px; }
.gap-ok { color: #10b981; margin-left: 4px; }
.q-effective-skipped {
  font-size: 10px; margin-top: 4px;
  html.dark { color: #64748b; }
  html:not(.dark) { color: #94a3b8; }
}
.q-effective-empty {
  font-size: 11px; text-align: center; padding: 8px;
  html.dark { color: #64748b; font-style: italic; }
  html:not(.dark) { color: #94a3b8; font-style: italic; }
}
.small.dim {
  html.dark { color: #64748b; }
  html:not(.dark) { color: #94a3b8; }
}
</style>
