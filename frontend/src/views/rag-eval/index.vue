<template>
  <div class="rag-eval">
    <!-- 页头 -->
    <div class="page-header glass-card">
      <div class="ph-left">
        <div class="ph-icon"><el-icon :size="22"><Histogram /></el-icon></div>
        <div class="ph-text">
          <div class="ph-title"><span class="gradient-text">RAG</span> 评测中心</div>
          <div class="ph-sub">评测集 {{ totalQueries }} 条 · 覆盖故障问答 / 产品选型 / 安装规范 / 政策计费 · 用于持续跟踪检索效果</div>
        </div>
      </div>
      <div class="ph-right">
        <el-input
          v-model="remarkInput"
          placeholder="备注（可选）如：PARENT 300→1200 对比"
          style="width: 260px"
          size="default"
          clearable
        />
        <el-button type="primary" :loading="running" @click="doRun" :icon="VideoPlay">
          {{ running ? '评测中...' : '▶ 立即跑评测' }}
        </el-button>
      </div>
    </div>

    <!-- 最近一次评测指标卡 -->
    <div class="metrics-row" v-if="latest">
      <div class="metric-card glass-card" v-for="c in metricCards" :key="c.key">
        <div class="metric-label">{{ c.label }}</div>
        <div class="metric-val" :class="c.cssClass">{{ c.format(latest[c.key]) }}</div>
        <div class="metric-diff" v-if="prevDiff && prevDiff[c.key] !== undefined">
          <span :class="prevDiff[c.key] >= 0 ? 'up' : 'down'">
            {{ prevDiff[c.key] >= 0 ? '↑' : '↓' }} {{ Math.abs(prevDiff[c.key]).toFixed(3) }}
          </span>
          <span class="diff-hint">vs 上一次</span>
        </div>
      </div>
    </div>

    <div class="two-col">
      <!-- 左：历史列表 -->
      <div class="col-left glass-card">
        <div class="col-header">
          <span class="ch-title">评测历史</span>
          <span class="ch-sub">共 {{ history.length }} 条</span>
        </div>
        <el-table
          :data="history"
          stripe
          size="default"
          @row-click="onSelect"
          highlight-current-row
          height="520"
        >
          <el-table-column prop="id" label="#" width="60" />
          <el-table-column prop="recall_at_1" label="R@1" width="80">
            <template #default="{ row }">{{ fmtPct(row.recall_at_1) }}</template>
          </el-table-column>
          <el-table-column prop="recall_at_5" label="R@5" width="80">
            <template #default="{ row }">{{ fmtPct(row.recall_at_5) }}</template>
          </el-table-column>
          <el-table-column prop="mrr" label="MRR" width="80">
            <template #default="{ row }">{{ row.mrr.toFixed(3) }}</template>
          </el-table-column>
          <el-table-column prop="bad_case_count" label="Bad" width="70" align="center">
            <template #default="{ row }">
              <span :class="{ 'bad': row.bad_case_count > 0 }">{{ row.bad_case_count }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="remark" label="备注" min-width="150" show-overflow-tooltip />
          <el-table-column prop="created_at" label="时间" width="170" />
        </el-table>
      </div>

      <!-- 右：详情 -->
      <div class="col-right glass-card" v-if="detail">
        <div class="col-header">
          <span class="ch-title">
            评测 #{{ detail.id }}
            <span class="ch-sub">{{ detail.created_at }} · {{ detail.total_queries ?? (detail.metrics as any)?.total_queries ?? '' }} 条</span>
          </span>
          <el-tag size="small" v-if="detail.remark" type="info">{{ detail.remark }}</el-tag>
        </div>

        <!-- 配置指纹 -->
        <div class="config-line">
          <el-icon :size="14"><Setting /></el-icon>
          <span>配置指纹：{{ detail.config_fingerprint?.split('|')[0] }}</span>
          <el-tooltip :content="detail.config_fingerprint" placement="bottom">
            <el-icon class="config-expand"><QuestionFilled /></el-icon>
          </el-tooltip>
        </div>

        <!-- 分类指标 -->
        <div class="cat-block" v-if="detail.by_category">
          <div class="cat-title">分场景指标</div>
          <el-table :data="catRows" size="small" border>
            <el-table-column prop="category" label="场景" width="110" />
            <el-table-column prop="count" label="条数" width="70" />
            <el-table-column prop="r1" label="R@1" width="80">
              <template #default="{ row }">{{ fmtPct(row.r1) }}</template>
            </el-table-column>
            <el-table-column prop="r3" label="R@3" width="80">
              <template #default="{ row }">{{ fmtPct(row.r3) }}</template>
            </el-table-column>
            <el-table-column prop="r5" label="R@5" width="80">
              <template #default="{ row }">{{ fmtPct(row.r5) }}</template>
            </el-table-column>
            <el-table-column prop="mrr" label="MRR" width="80">
              <template #default="{ row }">{{ row.mrr.toFixed(3) }}</template>
            </el-table-column>
            <el-table-column prop="keyword_hit_rate" label="关键词命中" width="90">
              <template #default="{ row }">{{ fmtPct(row.keyword_hit_rate) }}</template>
            </el-table-column>
          </el-table>
        </div>

        <!-- Bad cases -->
        <div class="bad-block" v-if="detail.bad_cases && detail.bad_cases.length">
          <div class="cat-title bad">⚠ Bad Cases（{{ detail.bad_cases.length }} 条）</div>
          <el-table :data="detail.bad_cases" size="small" border max-height="220">
            <el-table-column label="Query" prop="query" min-width="200" show-overflow-tooltip />
            <el-table-column label="Top1 文档" prop="top1_doc" min-width="150" show-overflow-tooltip />
            <el-table-column label="期望文档" prop="expected_docs" min-width="150">
              <template #default="{ row }">{{ (row.expected_docs || []).join(', ') }}</template>
            </el-table-column>
          </el-table>
        </div>
        <div v-else class="no-bad">
          <el-icon :size="16"><CircleCheck /></el-icon>
          无 Bad Cases — 全部 query 至少有一个相关文档被检索到！
        </div>
      </div>

      <div class="col-right glass-card empty-tip" v-else>
        选择左侧一条评测记录查看详情。点击右上角「立即跑评测」生成新基线。
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Histogram, VideoPlay, Setting, QuestionFilled, CircleCheck } from '@element-plus/icons-vue'
import { compareRagEval, getRagEvalDetail, listRagEvalHistory, runRagEval } from '@/api/ragEval'
import type { EvalHistoryItem } from '@/api/ragEval'

const remarkInput = ref('')
const running = ref(false)
const history = ref<EvalHistoryItem[]>([])
const detail = ref<any>(null)
const prevDiff = ref<Record<string, number> | null>(null)

const latest = computed(() => history.value[0] ?? null)
const totalQueries = ref(50) // 评测集规模固定

const metricCards = [
  { key: 'recall_at_1', label: 'Recall@1', format: fmtPct, cssClass: 'big' },
  { key: 'recall_at_3', label: 'Recall@3', format: fmtPct, cssClass: '' },
  { key: 'recall_at_5', label: 'Recall@5', format: fmtPct, cssClass: '' },
  { key: 'mrr', label: 'MRR', format: (v: number) => v?.toFixed(3) ?? '-', cssClass: '' },
  { key: 'keyword_hit_rate', label: '关键词命中率', format: fmtPct, cssClass: '' },
  { key: 'bad_case_count', label: 'Bad Cases', format: (v: number) => v ?? 0, cssClass: 'num-bad' },
]

const catRows = computed(() => {
  const bc = detail.value?.by_category ?? {}
  return Object.entries(bc).map(([cat, v]: [string, any]) => ({
    category: cat,
    count: v.count,
    r1: v['Recall@1'],
    r3: v['Recall@3'],
    r5: v['Recall@5'],
    mrr: v.MRR,
    keyword_hit_rate: v['关键词命中率'],
  }))
})

function fmtPct(v: number | undefined | null) {
  if (v === undefined || v === null) return '-'
  return (v * 100).toFixed(1) + '%'
}

async function loadHistory() {
  const resp = await listRagEvalHistory(20)
  history.value = resp.items ?? []
  if (history.value.length >= 2) {
    // 自动拉一次最新 vs 次新的 diff
    try {
      const cmp = await compareRagEval(history.value[1].id, history.value[0].id)
      prevDiff.value = cmp.diff ?? null
    } catch { /* ignore */ }
  }
  if (history.value.length > 0) {
    try { detail.value = await getRagEvalDetail(history.value[0].id) } catch { /* ignore */ }
  }
}

async function doRun() {
  running.value = true
  try {
    const res = await runRagEval(remarkInput.value || undefined)
    ElMessage.success(`评测完成 — Recall@1=${fmtPct(res.recall_at_1 ?? (res as any).metrics?.['Recall@1'])} · Bad Cases=${res.bad_case_count}`)
    remarkInput.value = ''
    await loadHistory()
  } catch (e: any) {
    ElMessage.error('评测失败：' + (e?.message ?? String(e)))
  } finally {
    running.value = false
  }
}

async function onSelect(row: EvalHistoryItem) {
  try {
    detail.value = await getRagEvalDetail(row.id)
  } catch (e: any) {
    ElMessage.error('加载详情失败')
  }
}

onMounted(loadHistory)
</script>

<style lang="scss" scoped>
.rag-eval {
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  height: calc(100vh - 100px);
  overflow: auto;

  .page-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 18px 22px;
  }

  .ph-left { display: flex; align-items: center; gap: 14px; }
  .ph-icon {
    width: 44px; height: 44px; border-radius: 12px;
    background: linear-gradient(135deg, rgba(64,158,255,.2), rgba(103,194,58,.15));
    display: flex; align-items: center; justify-content: center;
    color: #409eff;
  }
  .ph-title { font-size: 20px; font-weight: 600; color: #fff; }
  .gradient-text {
    background: linear-gradient(90deg, #409eff, #67c23a);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  }
  .ph-sub { font-size: 12px; color: #8a9ab5; margin-top: 4px; }
  .ph-right { display: flex; align-items: center; gap: 12px; }

  .glass-card {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 12px;
    backdrop-filter: blur(8px);
  }

  .metrics-row {
    display: grid;
    grid-template-columns: repeat(6, 1fr);
    gap: 12px;

    .metric-card {
      padding: 16px 18px;
      display: flex; flex-direction: column; gap: 6px;
    }
    .metric-label { font-size: 12px; color: #8a9ab5; }
    .metric-val { font-size: 26px; font-weight: 700; color: #409eff; letter-spacing: -1px; }
    .metric-val.num-bad { color: #e06c75; }
    .metric-val.big { color: #67c23a; }
    .metric-diff { font-size: 12px; display: flex; gap: 6px; }
    .metric-diff .up { color: #67c23a; }
    .metric-diff .down { color: #e06c75; }
    .metric-diff .diff-hint { color: #6b7c96; }
  }

  .two-col {
    flex: 1;
    display: grid;
    grid-template-columns: 1.1fr 1.4fr;
    gap: 16px;
    min-height: 0;
  }
  .col-left, .col-right { padding: 16px; overflow: auto; }
  .col-header {
    display: flex; justify-content: space-between; align-items: center;
    margin-bottom: 12px;
  }
  .ch-title { font-size: 15px; font-weight: 600; color: #e2e8f0; display: flex; align-items: center; gap: 8px; }
  .ch-sub { font-size: 12px; color: #8a9ab5; font-weight: 400; }

  .config-line {
    display: flex; align-items: center; gap: 8px;
    font-size: 12px; color: #8a9ab5;
    padding: 8px 10px; background: rgba(64,158,255,0.06);
    border-radius: 6px; margin-bottom: 14px;
    .config-expand { color: #6b7c96; cursor: help; }
  }

  .cat-block { margin-bottom: 18px; }
  .cat-title { font-size: 13px; font-weight: 600; color: #e2e8f0; margin-bottom: 8px; }
  .cat-title.bad { color: #e06c75; }
  .bad-block { margin-bottom: 12px; }
  .no-bad {
    display: flex; align-items: center; gap: 8px;
    color: #67c23a; font-size: 13px; padding: 12px;
    background: rgba(103,194,58,0.06); border-radius: 6px;
  }

  .el-table :deep(.el-table__row) { cursor: pointer; }
  .el-table :deep(.bad) { color: #e06c75; font-weight: 600; }

  .empty-tip {
    display: flex; align-items: center; justify-content: center;
    color: #8a9ab5; font-size: 13px;
  }
}

// ===== 明亮模式（html:not(.dark)）=====
html:not(.dark) .rag-eval {
  .ph-title { color: #1e293b; }
  .ph-sub { color: #64748b; }

  .glass-card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06), 0 1px 2px rgba(15, 23, 42, 0.04);
    backdrop-filter: none;
  }

  .metric-label { color: #64748b; }
  .metric-val { color: #2563eb; }
  .metric-val.big { color: #16a34a; }
  .metric-val.num-bad { color: #dc2626; }
  .metric-diff .up { color: #16a34a; }
  .metric-diff .down { color: #dc2626; }
  .metric-diff .diff-hint { color: #94a3b8; }

  .ch-title { color: #1e293b; }
  .ch-sub { color: #64748b; }

  .config-line {
    color: #64748b;
    background: #eff6ff;
    border: 1px solid #dbeafe;
  }
  .config-line .config-expand { color: #64748b; }

  .cat-title { color: #1e293b; }
  .cat-title.bad { color: #dc2626; }

  .no-bad {
    color: #16a34a;
    background: #f0fdf4;
    border: 1px solid #bbf7d0;
  }

  .empty-tip { color: #94a3b8; }

  // Element Plus 组件在 light mode 下的微调
  :deep(.el-table) {
    --el-table-bg-color: #ffffff;
    --el-table-tr-bg-color: #ffffff;
    --el-table-header-bg-color: #f8fafc;
    --el-table-border-color: #e2e8f0;
    --el-table-text-color: #334155;
    --el-table-header-text-color: #475569;
  }
  :deep(.el-table__body tr:hover > td) {
    background-color: #f1f5f9 !important;
  }
  :deep(.el-table__body tr.current-row > td) {
    background-color: #eff6ff !important;
  }
  :deep(.el-table .bad) { color: #dc2626; }

  :deep(.el-button--primary) {
    background-color: #2563eb;
    border-color: #2563eb;
  }
  :deep(.el-input__wrapper) {
    box-shadow: 0 0 0 1px #e2e8f0 inset;
    background-color: #ffffff;
  }
  :deep(.el-input__wrapper.is-focus) {
    box-shadow: 0 0 0 1px #2563eb inset;
  }
  :deep(.el-tag) { background-color: #f1f5f9; color: #475569; border-color: #e2e8f0; }
}
</style>
