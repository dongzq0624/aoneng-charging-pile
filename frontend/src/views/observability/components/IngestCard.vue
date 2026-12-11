<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ragObservabilityApi, type RagKnowledgeJob } from '@/api/ragObservability'

const knowledgeDocs = ref<RagKnowledgeJob[]>([])
const knowledgeSummary = ref<Array<{ status: string; count: number }>>([])

const KNOWLEDGE_STATUS_META: Record<string, { label: string; type: 'success' | 'warning' | 'info' | 'danger' }> = {
  ready: { label: '就绪', type: 'success' },
  processing: { label: '处理中', type: 'warning' },
  pending: { label: '等待中', type: 'info' },
  failed: { label: '失败', type: 'danger' },
}
function knowledgeStatusMeta(status: string) {
  return KNOWLEDGE_STATUS_META[status] || { label: status || '未知', type: 'info' as const }
}
const knowledgeTotal = computed(() => knowledgeSummary.value.reduce((s, x) => s + (x.count || 0), 0))

const STATUS_ORDER = ['ready', 'processing', 'pending', 'failed']
function statusCount(status: string) {
  return knowledgeSummary.value.find((s) => s.status === status)?.count || 0
}

onMounted(async () => {
  const r = await ragObservabilityApi.knowledgeJobs(20).catch(() => null)
  if (r) {
    knowledgeDocs.value = r.docs || []
    knowledgeSummary.value = r.status_summary || []
  }
})
</script>

<template>
  <div class="ingest-card glass-card">
    <div class="ingest-head">
      <div class="ingest-title">
        <el-icon :size="16" style="color:#1e40af"><Files /></el-icon>
        知识库摄入任务监控
        <span class="ingest-sub">最近 20 个任务</span>
      </div>
      <div class="ingest-summary">
        <span v-for="s in STATUS_ORDER" :key="s" class="sum-chip" :class="s">
          {{ knowledgeStatusMeta(s).label }} {{ statusCount(s) }}
        </span>
        <span class="sum-total">共 {{ knowledgeTotal }} 个</span>
      </div>
    </div>
    <div class="ingest-list">
      <div v-for="doc in knowledgeDocs" :key="doc.id" class="ingest-row">
        <div class="ingest-name">
          <el-icon :size="13" style="color:#3b82f6"><Document /></el-icon>
          {{ doc.name || '-' }}
        </div>
        <el-tag :type="knowledgeStatusMeta(doc.status).type" size="small" effect="plain">
          {{ knowledgeStatusMeta(doc.status).label }}
        </el-tag>
        <span class="ingest-time">{{ doc.created_at }}</span>
      </div>
      <div v-if="knowledgeDocs.length === 0" class="ingest-empty">暂无摄入任务记录</div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
.ingest-card { padding: 16px 18px; border-radius: 14px; display: flex; flex-direction: column; gap: 12px; animation: cardIn 0.5s 0.3s both; }
.ingest-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.ingest-title { display: flex; align-items: center; gap: 8px; font-size: 14px; font-weight: 700; }
.ingest-sub { font-size: 11px; font-weight: 500; color: #8b95a7; }
.ingest-summary { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.sum-chip { font-size: 11.5px; font-weight: 600; padding: 2px 9px; border-radius: 8px;
  &.ready { color: #22c55e; background: rgba(34,197,94,0.1); }
  &.processing { color: #f59e0b; background: rgba(245,158,11,0.1); }
  &.pending { color: #94a3b8; background: rgba(148,163,184,0.1); }
  &.failed { color: #ef4444; background: rgba(239,68,68,0.1); }
}
.sum-total { font-size: 11.5px; color: #8b95a7; font-weight: 600; }
.ingest-list { max-height: 260px; overflow-y: auto; display: flex; flex-direction: column; gap: 6px; }
.ingest-row { display: grid; grid-template-columns: 1fr auto auto; align-items: center; gap: 10px; padding: 7px 10px; border-radius: 8px; font-size: 12px;
  html.dark & { background: rgba(255,255,255,0.03); } html:not(.dark) & { background: #f8fafc; } }
.ingest-name { display: flex; align-items: center; gap: 6px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  html.dark & { color: #c0c4cc; } html:not(.dark) & { color: #334155; } }
.ingest-time { font-size: 11px; color: #94a3b8; }
.ingest-err { font-size: 11px; color: #ff7875; grid-column: 1 / -1; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ingest-empty { text-align: center; font-size: 12px; padding: 18px 0; color: #94a3b8; }
</style>
