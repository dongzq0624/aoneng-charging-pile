<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { ragObservabilityApi, type RagRecentCall } from '@/api/ragObservability'

const props = withDefaults(defineProps<{
  module: 'all' | 'rag' | 'agent'
  title: string
  badgeText?: string
  windowDays?: number
}>(), { badgeText: '', windowDays: 7 })

const ISSUE_LABELS: Record<string, string> = {
  rejected: '拒答', hallucination: '幻觉/不 grounded', low_recall: '检索弱相关', slow: '慢请求', failed: '失败',
}
const SEVERITY_OPTIONS = [
  { label: '全部', value: 'all' },
  { label: '拒答', value: 'rejected' },
  { label: '幻觉', value: 'hallucination' },
  { label: '检索弱', value: 'low_recall' },
  { label: '慢请求', value: 'slow' },
  { label: '失败', value: 'failed' },
]

const severity = ref('all')
const page = ref(1)
const total = ref(0)
const list = ref<RagRecentCall[]>([])
const loading = ref(false)

/** 严重程度星级显示（后端 severity_score: 3→★★★ 危重, 2→★★ 中等, 1→★ 轻微） */
function severityStars(score: number): string {
  if (score >= 6) return '★★★'
  if (score >= 4) return '★★'
  if (score >= 2) return '★'
  if (score >= 1) return '☆'
  return ''
}
function severityType(score: number): 'danger' | 'warning' | 'info' {
  if (score >= 6) return 'danger'
  if (score >= 4) return 'warning'
  return 'info'
}

function issueLabel(issues: string[]) {
  return (issues || []).map((i) => ISSUE_LABELS[i] || i).join(' / ') || '-'
}
function issueTagType(issues: string[]): 'danger' | 'warning' | 'info' {
  const s = new Set(issues || [])
  if (s.has('failed') || s.has('hallucination')) return 'danger'
  if (s.has('low_recall') || s.has('slow') || s.has('rejected')) return 'warning'
  return 'info'
}

async function loadRecentCalls() {
  loading.value = true
  try {
    const r = await ragObservabilityApi.recentCalls(page.value, 20, severity.value, props.module, props.windowDays)
    // 前端按 severity_score 降序重排（优先展示危重问题）
    list.value = [...r.items].sort(
      (a, b) => (b.severity_score ?? 0) - (a.severity_score ?? 0),
    )
    total.value = r.total
  } finally {
    loading.value = false
  }
}
function resetPagination() { page.value = 1 }
function onSeverityChange() { resetPagination(); loadRecentCalls() }

watch(() => [props.module, props.windowDays], () => { resetPagination(); loadRecentCalls() })
onMounted(loadRecentCalls)
</script>

<template>
  <div class="table-card glass-card">
    <div class="table-header-row">
      <span>
        {{ title }}
        <span v-if="badgeText" class="abnormal-badge">{{ badgeText }}</span>
      </span>
      <div>
        <el-radio-group v-model="severity" size="small" @change="onSeverityChange">
          <el-radio-button v-for="o in SEVERITY_OPTIONS" :key="o.value" :label="o.value">{{ o.label }}</el-radio-button>
        </el-radio-group>
      </div>
    </div>
    <el-table :data="list" v-loading="loading" size="small" stripe style="width: 100%">
      <el-table-column label="严重程度" width="100" align="center">
        <template #default="{ row }">
          <el-tag
            v-if="row.severity_score > 0"
            :type="severityType(row.severity_score)"
            size="small"
            effect="light"
          >
            {{ severityStars(row.severity_score) }} {{ row.severity_score }}
          </el-tag>
          <span v-else class="muted">-</span>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="时间" width="220" />
      <el-table-column label="用户问题" min-width="200">
        <template #default="{ row }">
          <span class="query-text" :title="row.query">{{ row.query || '-' }}</span>
        </template>
      </el-table-column>
      <el-table-column label="异常类型" width="150">
        <template #default="{ row }">
          <el-tag :type="issueTagType(row.issues)" size="small">{{ issueLabel(row.issues) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="flow" label="流程" width="110" />
      <el-table-column label="rerank top1" width="110" align="center">
        <template #default="{ row }">
          <span :class="{ bad: (row.top_score ?? 0) < 0.5, warn: (row.top_score ?? 0) >= 0.5 && (row.top_score ?? 0) < 0.7, ok: (row.top_score ?? 0) >= 0.7 }">
            {{ row.top_score != null ? row.top_score.toFixed(3) : '-' }}
          </span>
        </template>
      </el-table-column>
      <el-table-column label="groundedness" width="130" align="center">
        <template #default="{ row }">
          <span v-if="row.groundedness_score != null" :class="{ bad: row.groundedness_score < 0.5, warn: row.groundedness_score < 0.8, ok: row.groundedness_score >= 0.8 }">
            {{ row.groundedness_score.toFixed(2) }}
          </span>
          <span v-else class="muted">未校验</span>
        </template>
      </el-table-column>
      <el-table-column label="耗时" width="90" align="center">
        <template #default="{ row }">
          <span :class="{ warn: (row.e2e_ms ?? 0) > 8000, bad: (row.e2e_ms ?? 0) > 15000 }">
            {{ row.e2e_ms != null ? `${(row.e2e_ms / 1000).toFixed(1)}s` : '-' }}
          </span>
        </template>
      </el-table-column>
    </el-table>
    <div v-if="total === 0 && !loading" class="muted" style="text-align:center;padding:20px 0">当前筛选下无异常记录</div>
    <div class="table-pagination">
      <el-pagination
        v-if="total > 0"
        v-model:current-page="page"
        :page-size="20"
        :total="total"
        layout="prev, pager, next, total"
        @current-change="loadRecentCalls"
      />
    </div>
  </div>
</template>

<style lang="scss" scoped>
@import '../styles/table.scss';
</style>
