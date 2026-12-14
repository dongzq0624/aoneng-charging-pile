<template>
  <div class="rag-eval">
    <!-- 页头 -->
    <div class="page-header glass-card">
      <div class="ph-left">
        <div class="ph-icon"><el-icon :size="22"><Histogram /></el-icon></div>
        <div class="ph-text">
          <div class="ph-title"><span class="gradient-text">RAG</span> 评测</div>
          <div class="ph-sub">检索侧 Recall / MRR / NDCG · 生成侧 RAGAS 三指标 · 用于持续跟踪检索与生成两侧效果</div>
        </div>
      </div>
      <div class="ph-right">
        <el-select
          v-model="concurrencyInput"
          style="width: 120px"
          size="default"
          title="并发数：越高越快，但 LLM 网关可能限流"
        >
          <el-option label="并发 4（稳妥）" :value="4" />
          <el-option label="并发 8（推荐）" :value="8" />
          <el-option label="并发 12（较快）" :value="12" />
          <el-option label="并发 16（激进）" :value="16" />
          <el-option label="并发 24（极限）" :value="24" />
        </el-select>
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

    <!-- ===== 最近一次评测指标卡 ===== -->
    <div class="metrics-block" v-if="latest">
      <!-- 检索侧 -->
      <div class="metrics-group">
        <div class="group-title">
          <span class="group-tag retrieval">检索侧</span>
          <span class="group-sub">文档找没找到</span>
        </div>
        <div class="metrics-row">
          <div class="metric-card glass-card" v-for="c in retMetricCards" :key="c.key">
            <div class="metric-label">{{ c.label }}</div>
            <div class="metric-val" :class="c.cssClass">{{ c.format(latest[c.key] as number) }}</div>
            <div class="metric-diff" v-if="prevDiff && typeof prevDiff[c.key] === 'number'">
              <span :class="prevDiff[c.key] >= 0 ? 'up' : 'down'">
                {{ prevDiff[c.key] >= 0 ? '↑' : '↓' }} {{ Math.abs(prevDiff[c.key]).toFixed(3) }}
              </span>
              <span class="diff-hint">vs 上一次</span>
            </div>
          </div>
        </div>
      </div>

      <!-- 生成侧（RAGAS 三指标） -->
      <div class="metrics-group">
        <div class="group-title">
          <span class="group-tag generation">生成侧 · RAGAS 三指标</span>
          <span class="group-sub">答案答没答对</span>
        </div>
        <div class="metrics-row gen">
          <div class="metric-card glass-card" v-for="c in genMetricCards" :key="c.key">
            <div class="metric-label">{{ c.label }}
              <el-tooltip :content="c.tooltip" placement="top">
                <el-icon class="help-icon"><QuestionFilled /></el-icon>
              </el-tooltip>
            </div>
            <div class="metric-val gen-val" :class="c.cssClass">{{ c.format(latest[c.key] as number) }}</div>
            <div class="metric-diff" v-if="prevDiff && typeof prevDiff[c.key] === 'number'">
              <span :class="prevDiff[c.key] >= 0 ? 'up' : 'down'">
                {{ prevDiff[c.key] >= 0 ? '↑' : '↓' }} {{ Math.abs(prevDiff[c.key]).toFixed(3) }}
              </span>
              <span class="diff-hint">vs 上一次</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="two-col">
      <!-- ===== 左：历史列表 ===== -->
      <div class="col-left glass-card">
        <div class="col-header">
          <span class="ch-title">评测历史</span>
          <span class="ch-sub">共 {{ history.length }} 条</span>
        </div>
        <el-table
          :data="history"
          stripe
          size="small"
          @row-click="onSelect"
          highlight-current-row
          height="540"
        >
          <el-table-column prop="id" label="#" width="55" />
          <!-- 检索侧 -->
          <el-table-column label="检索侧" width="330" header-align="center">
            <template #default>
              <el-table-column prop="recall_at_1" label="R@1" width="75">
                <template #default="{ row }">{{ fmtPct(row.recall_at_1) }}</template>
              </el-table-column>
              <el-table-column prop="recall_at_5" label="R@5" width="75">
                <template #default="{ row }">{{ fmtPct(row.recall_at_5) }}</template>
              </el-table-column>
              <el-table-column prop="mrr" label="MRR" width="70">
                <template #default="{ row }">{{ (row.mrr ?? 0).toFixed(3) }}</template>
              </el-table-column>
              <el-table-column prop="bad_case_count" label="Bad" width="60" align="center">
                <template #default="{ row }">
                  <span :class="{ 'bad': row.bad_case_count > 0 }">{{ row.bad_case_count ?? 0 }}</span>
                </template>
              </el-table-column>
            </template>
          </el-table-column>
          <!-- 生成侧（RAGAS 三指标） -->
          <el-table-column label="生成侧" width="310" header-align="center">
            <template #default>
              <el-table-column prop="faithfulness" label="忠实度" width="75">
                <template #default="{ row }">{{ fmtScore(row.faithfulness) }}</template>
              </el-table-column>
              <el-table-column prop="answer_relevance" label="相关性" width="75">
                <template #default="{ row }">{{ fmtScore(row.answer_relevance) }}</template>
              </el-table-column>
              <el-table-column prop="answer_correctness" label="正确性" width="75">
                <template #default="{ row }">{{ fmtScore(row.answer_correctness) }}</template>
              </el-table-column>
              <el-table-column prop="gen_bad_case_count" label="Bad" width="60" align="center">
                <template #default="{ row }">
                  <span :class="{ 'bad': row.gen_bad_case_count > 0 }">{{ row.gen_bad_case_count ?? 0 }}</span>
                </template>
              </el-table-column>
            </template>
          </el-table-column>
          <el-table-column prop="remark" label="备注" min-width="120" show-overflow-tooltip />
          <el-table-column prop="created_at" label="时间" width="160" />
        </el-table>
      </div>

      <!-- ===== 右：详情 ===== -->
      <div class="col-right glass-card" v-if="detail">
        <div class="col-header">
          <span class="ch-title">
            评测 #{{ detail.id }}
            <span class="ch-sub">{{ detail.created_at }} · {{ detail.total_queries }} 条</span>
          </span>
          <el-tag size="small" v-if="detail.remark" type="info">{{ detail.remark }}</el-tag>
        </div>

        <!-- 配置指纹 -->
        <div class="config-line">
          <el-icon :size="14"><Setting /></el-icon>
          <span>配置指纹：{{ (detail.config_fingerprint || '').split('|')[0] }}</span>
          <el-tooltip :content="detail.config_fingerprint" placement="bottom">
            <el-icon class="config-expand"><QuestionFilled /></el-icon>
          </el-tooltip>
        </div>

        <!-- ===== 检索侧分场景指标 ===== -->
        <div class="cat-block" v-if="detail.by_category && Object.keys(detail.by_category).length">
          <div class="cat-title"><span class="group-tag retrieval">检索侧</span> 分场景指标</div>
          <el-table :data="retCatRows" size="small" border>
            <el-table-column prop="category" label="场景" width="100" />
            <el-table-column prop="count" label="条数" width="60" />
            <el-table-column prop="r1" label="R@1" width="75">
              <template #default="{ row }">{{ fmtPct(row.r1) }}</template>
            </el-table-column>
            <el-table-column prop="r3" label="R@3" width="75">
              <template #default="{ row }">{{ fmtPct(row.r3) }}</template>
            </el-table-column>
            <el-table-column prop="r5" label="R@5" width="75">
              <template #default="{ row }">{{ fmtPct(row.r5) }}</template>
            </el-table-column>
            <el-table-column prop="mrr" label="MRR" width="70">
              <template #default="{ row }">{{ row.mrr?.toFixed(3) ?? '-' }}</template>
            </el-table-column>
          </el-table>
        </div>

        <!-- ===== 生成侧分场景指标 ===== -->
        <div class="cat-block" v-if="detail.gen_by_category && Object.keys(detail.gen_by_category).length">
          <div class="cat-title"><span class="group-tag generation">生成侧</span> 分场景指标（RAGAS 三指标）</div>
          <el-table :data="genCatRows" size="small" border>
            <el-table-column prop="category" label="场景" width="100" />
            <el-table-column prop="count" label="条数" width="60" />
            <el-table-column prop="faithfulness" label="忠实度" width="90">
              <template #default="{ row }">
                <span :class="scoreClass(row.faithfulness)">{{ fmtScore(row.faithfulness) }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="answer_relevance" label="相关性" width="90">
              <template #default="{ row }">
                <span :class="scoreClass(row.answer_relevance)">{{ fmtScore(row.answer_relevance) }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="answer_correctness" label="正确性" width="90">
              <template #default="{ row }">
                <span :class="scoreClass(row.answer_correctness)">{{ fmtScore(row.answer_correctness) }}</span>
              </template>
            </el-table-column>
          </el-table>
        </div>

        <!-- ===== 检索侧 Bad cases ===== -->
        <div class="bad-block" v-if="detail.bad_cases && detail.bad_cases.length">
          <div class="cat-title bad">⚠ 检索侧 Bad Cases（{{ detail.bad_cases.length }} 条）</div>
          <el-table :data="detail.bad_cases" size="small" border max-height="180">
            <el-table-column label="Query" prop="query" min-width="180" show-overflow-tooltip />
            <el-table-column label="Top1 文档" prop="top1_doc" min-width="140" show-overflow-tooltip />
            <el-table-column label="期望文档" prop="expected_docs" min-width="140">
              <template #default="{ row }">{{ (row.expected_docs || []).join(', ') }}</template>
            </el-table-column>
          </el-table>
        </div>

        <!-- ===== 生成侧 Bad cases ===== -->
        <div class="bad-block" v-if="detail.gen_bad_cases && detail.gen_bad_cases.length">
          <div class="cat-title bad">⚠ 生成侧 Bad Cases（{{ detail.gen_bad_cases.length }} 条 · 忠实度或正确性 &lt; 0.6）</div>
          <el-table :data="detail.gen_bad_cases" size="small" border max-height="180">
            <el-table-column label="Query" prop="query" min-width="200" show-overflow-tooltip />
            <el-table-column label="场景" prop="category" width="80" />
            <el-table-column label="忠实度" width="80">
              <template #default="{ row }">{{ fmtScore(row.faithfulness) }}</template>
            </el-table-column>
            <el-table-column label="正确性" width="80">
              <template #default="{ row }">{{ fmtScore(row.answer_correctness) }}</template>
            </el-table-column>
          </el-table>
        </div>

        <div v-if="!detail.bad_cases?.length && !detail.gen_bad_cases?.length" class="no-bad">
          <el-icon :size="16"><CircleCheck /></el-icon>
          无 Bad Cases
        </div>
      </div>

      <div class="col-right glass-card empty-tip" v-else>
        选择左侧一条评测记录查看详情。点击右上角「立即跑评测」生成新基线（含检索 + 生成两侧指标）。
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
const concurrencyInput = ref(8)
const running = ref(false)
const history = ref<EvalHistoryItem[]>([])
const detail = ref<any>(null)
const prevDiff = ref<Record<string, number> | null>(null)

const latest = computed(() => history.value[0] ?? null)
const totalQueries = ref(50)

// ===== 检索侧指标卡配置 =====
const retMetricCards = [
  { key: 'recall_at_1', label: 'Recall@1', format: fmtPct, cssClass: 'big' },
  { key: 'recall_at_3', label: 'Recall@3', format: fmtPct, cssClass: '' },
  { key: 'recall_at_5', label: 'Recall@5', format: fmtPct, cssClass: '' },
  { key: 'mrr', label: 'MRR', format: (v: number) => v?.toFixed(3) ?? '-', cssClass: '' },
  { key: 'keyword_hit_rate', label: '关键词命中率', format: fmtPct, cssClass: '' },
  { key: 'bad_case_count', label: 'Bad Cases', format: (v: number) => v ?? 0, cssClass: 'num-bad' },
]

// ===== 生成侧（RAGAS 三指标）配置 =====
const genMetricCards = [
  {
    key: 'faithfulness', label: '忠实度 Faithfulness', format: fmtScore, cssClass: '',
    tooltip: '回答中的事实陈述有多少能在检索上下文中找到依据（防幻觉）。完全忠于上下文=1.0，大量编造=0.0',
  },
  {
    key: 'answer_relevance', label: '相关性 Relevance', format: fmtScore, cssClass: '',
    tooltip: '回答是否直接、切题地回答了用户问题。完全切题=1.0，答非所问=0.0',
  },
  {
    key: 'answer_correctness', label: '正确性 Correctness', format: fmtScore, cssClass: '',
    tooltip: '回答与参考答案的语义一致性。与参考答案高度一致=1.0，完全错误=0.0',
  },
  {
    key: 'gen_bad_case_count', label: 'Bad Cases', format: (v: number) => v ?? 0, cssClass: 'num-bad',
    tooltip: '忠实度 < 0.6 或 正确性 < 0.6 的问题数（幻觉严重或答非所问）',
  },
]

const retCatRows = computed(() => {
  const bc = detail.value?.by_category ?? {}
  return Object.entries(bc).map(([cat, v]: [string, any]) => ({
    category: cat,
    count: v.count,
    r1: v['Recall@1'],
    r3: v['Recall@3'],
    r5: v['Recall@5'],
    mrr: v.MRR,
  }))
})

const genCatRows = computed(() => {
  const bc = detail.value?.gen_by_category ?? {}
  return Object.entries(bc).map(([cat, v]: [string, any]) => ({
    category: cat,
    count: v.count,
    faithfulness: v.faithfulness,
    answer_relevance: v.answer_relevance,
    answer_correctness: v.answer_correctness,
  }))
})

function fmtPct(v: number | undefined | null) {
  if (v === undefined || v === null || v === 0) return '-'
  return (v * 100).toFixed(1) + '%'
}

function fmtScore(v: number | undefined | null) {
  if (v === undefined || v === null || v === 0) return '-'
  return v.toFixed(2)
}

function scoreClass(v: number) {
  if (v >= 0.8) return 'score-good'
  if (v >= 0.6) return 'score-mid'
  return 'score-bad'
}

async function loadHistory() {
  try {
    const resp = await listRagEvalHistory(20)
    // 过滤掉 Agent graph/SSE 记录，RAG 评测页只看 RAG 评测
    const allItems = (resp.items ?? []).filter((row: any) => row.evaluation_type !== 'agent_graph_sse')
    history.value = allItems
  } catch (e) {
    console.warn('[rag-eval] load history failed:', e)
    return
  }
  // 对比 & 详情加载失败不影响主列表展示
  if (history.value.length >= 2) {
    try {
      const cmp = await compareRagEval(history.value[1].id, history.value[0].id)
      prevDiff.value = cmp.diff ?? null
    } catch (e) { console.warn('[rag-eval] compare failed:', e) }
  } else {
    prevDiff.value = null
  }
  if (history.value.length > 0) {
    try { detail.value = await getRagEvalDetail(history.value[0].id) }
    catch (e) { console.warn('[rag-eval] load detail failed:', e) }
  }
}

async function doRun() {
  running.value = true
  let evalSucceeded = false
  try {
    const res = await runRagEval({ remark: remarkInput.value || undefined, concurrency: concurrencyInput.value })
    evalSucceeded = true
    const gm = res.generation_metrics ?? {}
    ElMessage.success(
      `评测完成！忠实度=${fmtScore(gm.faithfulness)} · 相关性=${fmtScore(gm.answer_relevance)} · 正确性=${fmtScore(gm.answer_correctness)} · 生成侧Bad=${res.gen_bad_case_count}`,
      { duration: 6000 }
    )
    remarkInput.value = ''
  } catch (e: any) {
    ElMessage.error('评测失败：' + (e?.message ?? String(e)))
  } finally {
    running.value = false
  }
  // 无论评测成功与否，都刷新列表（失败也会写入一条记录）
  if (evalSucceeded) {
    try {
      await loadHistory()
    } catch (e: any) {
      // 刷新列表失败不应该显示"评测失败"
      console.warn('[rag-eval] refresh after eval failed:', e)
    }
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

  // ===== 双侧指标卡区域 =====
  .metrics-block {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .metrics-group {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .group-title {
    display: flex; align-items: center; gap: 10px;
    font-size: 13px; font-weight: 600; color: #e2e8f0;
  }
  .group-tag {
    padding: 2px 10px; border-radius: 4px; font-size: 11px; font-weight: 600;
    &.retrieval { background: rgba(64,158,255,.15); color: #79bbff; }
    &.generation { background: rgba(103,194,58,.15); color: #95d475; }
  }
  .group-sub { color: #6b7c96; font-weight: 400; font-size: 12px; }

  .metrics-row {
    display: grid;
    grid-template-columns: repeat(6, 1fr);
    gap: 12px;
    &.gen {
      grid-template-columns: repeat(4, 1fr);
    }

    .metric-card {
      padding: 14px 16px;
      display: flex; flex-direction: column; gap: 4px;
    }
    .metric-label {
      font-size: 12px; color: #8a9ab5;
      display: flex; align-items: center; gap: 4px;
    }
    .help-icon { color: #6b7c96; cursor: help; font-size: 12px; }
    .metric-val { font-size: 24px; font-weight: 700; color: #409eff; letter-spacing: -0.5px; }
    .metric-val.gen-val { color: #67c23a; }
    .metric-val.num-bad { color: #e06c75; }
    .metric-val.big { color: #67c23a; }
    .metric-diff { font-size: 11px; display: flex; gap: 6px; }
    .metric-diff .up { color: #67c23a; }
    .metric-diff .down { color: #e06c75; }
    .metric-diff .diff-hint { color: #6b7c96; }
  }

  .two-col {
    flex: 1;
    display: grid;
    grid-template-columns: 1.15fr 1.35fr;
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
  .cat-title {
    font-size: 13px; font-weight: 600; color: #e2e8f0; margin-bottom: 8px;
    display: flex; align-items: center; gap: 8px;
  }
  .cat-title.bad { color: #e06c75; }
  .bad-block { margin-bottom: 12px; }
  .no-bad {
    display: flex; align-items: center; gap: 8px;
    color: #67c23a; font-size: 13px; padding: 12px;
    background: rgba(103,194,58,0.06); border-radius: 6px;
  }

  .score-good { color: #67c23a; font-weight: 600; }
  .score-mid { color: #e6a23c; font-weight: 500; }
  .score-bad { color: #e06c75; font-weight: 500; }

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

  .group-title { color: #1e293b; }

  .metric-label { color: #64748b; }
  .metric-val { color: #2563eb; }
  .metric-val.gen-val { color: #16a34a; }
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

  .score-good { color: #16a34a; }
  .score-mid { color: #d97706; }
  .score-bad { color: #dc2626; }

  .empty-tip { color: #94a3b8; }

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
