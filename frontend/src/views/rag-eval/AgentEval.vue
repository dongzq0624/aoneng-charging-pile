<template>
  <div class="rag-eval">
    <!-- 页面级 toast（替代 ElMessage，避开 Element Plus 函数式组件原型链污染） -->
    <transition name="toast-fade">
      <div v-if="toast.show" :class="['toast-banner', 'toast-' + toast.type]">
        {{ toast.msg }}
      </div>
    </transition>

    <!-- ===== 页头 ===== -->
    <div class="page-header glass-card">
      <div class="ph-left">
        <div class="ph-icon"><el-icon :size="22"><Cpu /></el-icon></div>
        <div class="ph-text">
          <div class="ph-title"><span class="gradient-text">Agent</span> 图评测</div>
          <div class="ph-sub">意图路由 · 拓扑路径 · artifact 产出 · 边界合规 · SSE 完整率</div>
        </div>
      </div>
      <div class="ph-right">
        <div class="control-group">
          <span class="cg-label">Judge</span>
          <el-switch v-model="judgeEnabled" />
        </div>
        <div class="control-group">
          <span class="cg-label">并发</span>
          <el-input-number v-model="concurrency" :min="1" :max="8" size="small" />
        </div>
        <el-button type="primary" :loading="running" :icon="VideoPlay" @click="doRun">
          {{ running ? '评测运行中…' : '▶ 运行 Agent 场景' }}
        </el-button>
      </div>
    </div>

    <!-- ===== 指标卡区域 ===== -->
    <div class="metrics-block" v-if="latestResult">
      <!-- Agent 路由层 -->
      <div class="metrics-group">
        <div class="group-title">
          <span class="group-tag routing">Agent 路由层</span>
          <span class="group-sub">意图识别与拓扑路径（planner 条件边 + forbidden 合规）</span>
        </div>
        <div class="metrics-row">
          <div class="metric-card glass-card" v-for="c in routeCards" :key="c.key">
            <div class="metric-label">
              {{ c.label }}
              <el-tooltip v-if="c.tooltip" :content="c.tooltip" placement="top">
                <el-icon class="help-icon"><QuestionFilled /></el-icon>
              </el-tooltip>
            </div>
            <div class="metric-val" :class="c.cssClass">{{ c.format(latestResult.metrics?.[c.key]) }}</div>
            <div class="metric-diff" v-if="prevDiff && prevDiff[c.key] !== undefined">
              <span :class="prevDiff[c.key] >= 0 ? 'up' : 'down'">
                {{ prevDiff[c.key] >= 0 ? '↑' : '↓' }} {{ Math.abs(prevDiff[c.key]).toFixed(3) }}
              </span>
              <span class="diff-hint">vs 上一次</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Agent 管道层 -->
      <div class="metrics-group">
        <div class="group-title">
          <span class="group-tag pipeline">Agent 管道层</span>
          <span class="group-sub">artifact 产出质量 + 端到端成功率</span>
        </div>
        <div class="metrics-row pipeline">
          <div class="metric-card glass-card" v-for="c in pipelineCards" :key="c.key">
            <div class="metric-label">
              {{ c.label }}
              <el-tooltip v-if="c.tooltip" :content="c.tooltip" placement="top">
                <el-icon class="help-icon"><QuestionFilled /></el-icon>
              </el-tooltip>
            </div>
            <div class="metric-val" :class="c.cssClass">{{ c.format(latestResult.metrics?.[c.key]) }}</div>
          </div>
        </div>
      </div>

      <!-- SLA / 边界层 -->
      <div class="metrics-group">
        <div class="group-title">
          <span class="group-tag sla">SLA · 边界层</span>
          <span class="group-sub">Agent 执行稳定性 + 权限/拒答边界合规</span>
        </div>
        <div class="metrics-row sla-row">
          <div class="metric-card glass-card" v-for="c in slaCards" :key="c.key">
            <div class="metric-label">{{ c.label }}</div>
            <div class="metric-val" :class="c.cssClass">{{ c.format(latestResult.metrics?.[c.key]) }}</div>
          </div>
        </div>
      </div>

      <el-alert
        v-if="hasPendingHumanReview"
        type="warning"
        :closable="false"
        show-icon
        class="review-alert"
      >
        本次评测集包含尚未人工复核的场景；Judge 分数用于回归参考，不能视为已校准金标结论。
      </el-alert>
    </div>

    <!-- ===== 双列：左历史 / 右详情 ===== -->
    <div class="two-col">
      <!-- 左：历史 -->
      <div class="col-left glass-card">
        <div class="col-header">
          <span class="ch-title">Agent 评测历史</span>
          <span class="ch-sub">共 {{ history.length }} 条</span>
        </div>
        <el-table
          :data="history"
          stripe
          size="small"
          @row-click="openHistory"
          highlight-current-row
          height="540"
          v-loading="loadingHistory"
        >
          <el-table-column prop="id" label="#" width="55" />
          <el-table-column prop="created_at" label="时间" width="160" />
          <el-table-column prop="status" label="状态" width="90">
            <template #default="{ row }">
              <span :class="statusClass(row.status)">{{ row.status }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="total_queries" label="样本" width="65" align="center" />
          <el-table-column prop="trigger_by" label="触发人" width="100" show-overflow-tooltip />
          <el-table-column label="操作" width="150" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click.stop="openHistory(row.id)">查看</el-button>
              <el-button link type="warning" :disabled="running" @click.stop="replay(row.id)">复跑</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <!-- 右：详情 -->
      <div class="col-right glass-card" v-if="result">
        <div class="col-header">
          <span class="ch-title">
            Agent 图评测 #{{ result.record_id }}
            <span class="ch-sub">{{ result.metadata?.finished_at ?? '' }} · {{ result.total }} 条 · {{ result.status }}</span>
          </span>
          <div class="status-tags">
            <el-tag
              v-for="(count, status) in result.status_counts"
              :key="status"
              size="small"
              :type="tagType(status)"
              effect="plain"
            >
              {{ status }} {{ count }}
            </el-tag>
          </div>
        </div>

        <!-- 配置指纹 -->
        <div class="config-line" v-if="result.metadata?.dataset_manifest?.dataset_version">
          <el-icon :size="14"><Setting /></el-icon>
          <span>数据集版本：{{ result.metadata.dataset_manifest.dataset_version }}</span>
        </div>

        <!-- ===== 按场景（拓扑路径）分组 ===== -->
        <div class="cat-block" v-if="byScenarioRows.length">
          <div class="cat-title"><span class="group-tag routing">按拓扑路径</span> 分场景结果</div>
          <el-table :data="byScenarioRows" size="small" border>
            <el-table-column prop="scenario" label="场景" width="160" show-overflow-tooltip />
            <el-table-column prop="total" label="总数" width="60" align="center" />
            <el-table-column prop="evaluated" label="有效" width="60" align="center" />
            <el-table-column prop="ok" label="通过" width="70" align="center">
              <template #default="{ row }">
                <span :class="{ 'score-good': row.ok > 0, 'score-bad': row.ok === 0 }">{{ row.ok }}</span>
              </template>
            </el-table-column>
            <el-table-column label="成功率" width="110">
              <template #default="{ row }">
                <span :class="scoreClass(row.successRate)" v-if="row.successRate != null">{{ (row.successRate * 100).toFixed(1) }}%</span>
                <span v-else>—</span>
              </template>
            </el-table-column>
          </el-table>
        </div>

        <!-- ===== 按业务类别分组 ===== -->
        <div class="cat-block" v-if="byCategoryRows.length">
          <div class="cat-title"><span class="group-tag pipeline">按业务类别</span> 分场景结果</div>
          <el-table :data="byCategoryRows" size="small" border>
            <el-table-column prop="category" label="类别" width="140" show-overflow-tooltip />
            <el-table-column prop="total" label="总数" width="60" align="center" />
            <el-table-column prop="evaluated" label="有效" width="60" align="center" />
            <el-table-column prop="ok" label="通过" width="70" align="center">
              <template #default="{ row }">
                <span :class="{ 'score-good': row.ok > 0, 'score-bad': row.ok === 0 }">{{ row.ok }}</span>
              </template>
            </el-table-column>
            <el-table-column label="成功率" width="110">
              <template #default="{ row }">
                <span :class="scoreClass(row.successRate)" v-if="row.successRate != null">{{ (row.successRate * 100).toFixed(1) }}%</span>
                <span v-else>—</span>
              </template>
            </el-table-column>
          </el-table>
        </div>

        <!-- ===== Bad Cases ===== -->
        <div class="bad-block" v-if="badCases.length">
          <div class="cat-title bad">⚠ Bad Cases（{{ badCases.length }} 条）</div>
          <el-table :data="badCases" size="small" border max-height="220" row-key="id">
            <el-table-column type="expand">
              <template #default="{ row }">
                <div class="case-detail">
                  <div class="cd-section"><b>Query：</b><p>{{ row.query }}</p></div>
                  <div class="cd-section"><b>预期意图：</b><span class="chip">{{ row.expected_intent }}</span> <b>实际：</b><span class="chip" :class="{ bad: row.intent !== row.expected_intent }">{{ row.intent || '—' }}</span></div>
                  <div class="cd-section"><b>预期节点：</b>{{ (row.expected_nodes || []).join(' → ') || '—' }}</div>
                  <div class="cd-section"><b>实际节点：</b>{{ (row.actual_nodes || []).join(' → ') || '—' }}</div>
                  <div class="cd-section" v-if="row.failed_checks?.length"><b>失败断言：</b><span class="bad-checks">{{ row.failed_checks.join('、') }}</span></div>
                  <div class="cd-section"><b>端到端耗时：</b>{{ row.e2e_ms ?? '—' }}ms <b>·</b> <b>首 SSE token：</b>{{ row.first_sse_token_ms ?? '—' }}ms</div>
                  <div class="cd-section"><b>答案：</b><p class="answer">{{ row.answer || row.error || '—' }}</p></div>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="id" label="场景" width="160" show-overflow-tooltip />
            <el-table-column prop="scenario" label="类型" width="130" />
            <el-table-column label="意图" width="140">
              <template #default="{ row }">
                <span :class="{ 'score-bad': row.intent !== row.expected_intent }">{{ row.intent || '—' }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="e2e_ms" label="耗时(ms)" width="90" align="right">
              <template #default="{ row }">{{ row.e2e_ms ?? '—' }}</template>
            </el-table-column>
            <el-table-column label="失败断言" min-width="200">
              <template #default="{ row }">
                <span v-if="row.failed_checks?.length" class="bad-checks">{{ row.failed_checks.join(', ') }}</span>
                <span v-else class="score-good">通过</span>
              </template>
            </el-table-column>
          </el-table>
        </div>

        <div v-if="!badCases.length" class="no-bad">
          <el-icon :size="16"><CircleCheck /></el-icon>
          全部用例检查通过
        </div>

        <!-- 元数据折叠 -->
        <details class="metadata-fold">
          <summary>运行元数据 / 逐例证据 JSON</summary>
          <pre class="result-json">{{ JSON.stringify({
            total: result.total,
            status_counts: result.status_counts,
            metrics: result.metrics,
            metadata: result.metadata,
            per_query: result.per_query?.map((r: any) => ({
              id: r.id, status: r.status, intent: r.intent,
              actual_nodes: r.actual_nodes, failed_checks: r.failed_checks,
              e2e_ms: r.e2e_ms, checks: r.checks,
            })),
          }, null, 2) }}</pre>
        </details>
      </div>

      <div class="col-right glass-card empty-tip" v-else>
        选择左侧一条评测记录查看详情。点击右上角「运行 Agent 场景」生成新基线。
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'
import { Cpu, VideoPlay, Setting, QuestionFilled, CircleCheck } from '@element-plus/icons-vue'
import { getRagEvalDetail, listRagEvalHistory, rerunAgentEval, runAgentEval } from '@/api/ragEval'

// ===== 页面内 toast（替代 ElMessage）=====
// 背景：Element Plus ElMessage 在本页面 createComponentInstance 时
// 内部 Object.create(undefined) 抛 TypeError（原型链污染，HMR 后常见）。
// 用纯 Vue 模板横幅 + transition 完全避开函数式组件创建。
const toast = ref({ show: false, msg: '', type: 'success' as 'success' | 'error' | 'warning' | 'info' })
let _toastTimer: number | null = null
function showToast(msg: string, type: 'success' | 'error' | 'warning' | 'info' = 'success', duration = 4000) {
  if (_toastTimer) { clearTimeout(_toastTimer); _toastTimer = null }
  toast.value = { show: true, msg, type }
  _toastTimer = window.setTimeout(() => { toast.value.show = false; _toastTimer = null }, duration)
}

/** 终极清洗：先做 JSON round-trip 干掉所有 undefined / Map / Set / Date 原型链污染，
 *  再递归把残留的 undefined → null。
 *  根因：Vue 3 reactive Proxy 在深度遍历时对 undefined 值内部调 Object.create(undefined)
 *  直接抛 TypeError。JSON.parse(JSON.stringify(x)) 是前端侧最彻底的纯 JSON 化手段。
 */
function sanitize<T>(v: T): T {
  // Step 1: 强制 JSON round-trip —— 丢所有 undefined key、Map/Set、原型链
  let clean: any
  try {
    if (v !== null && typeof v === 'object') {
      clean = JSON.parse(JSON.stringify(v))
    } else {
      clean = v
    }
  } catch (e) {
    console.warn('[sanitize] JSON round-trip 失败', e)
    clean = v
  }
  // Step 2: 递归兜底 —— 数组里的 undefined 会被 JSON.stringify 转 null，但非对象
  // 容器或边界情况可能漏网，再走一遍
  function _fix(x: any): any {
    if (x === undefined) return null
    if (x === null || typeof x !== 'object') return x
    if (Array.isArray(x)) return x.map(_fix)
    const out: Record<string, any> = {}
    for (const [k, val] of Object.entries(x)) out[k] = _fix(val)
    return out
  }
  return _fix(clean)
}

const running = ref(false)
const loadingHistory = ref(false)
const judgeEnabled = ref(true)
const concurrency = ref(2)
// 大对象（agent_evaluation ~122KB）用 shallowRef：只做一层响应式，不 deep Proxy
// 根因：Vue 3 deep reactive 递归遍历所有嵌套字段时，遇到任何 undefined 值就会在
// Object.create(undefined) 里直接抛 TypeError。shallowRef 绕开深度遍历。
const result = shallowRef<any>(null)
const history = shallowRef<any[]>([])
const prevDiff = ref<Record<string, number> | null>(null)

// ===== 路由层指标卡配置 =====
const routeCards = [
  {
    key: 'intent_accuracy', label: '意图准确率',
    format: fmtPct, cssClass: 'big',
    tooltip: 'planner_agent 意图识别结果与预期是否一致',
  },
  {
    key: 'route_path_accuracy', label: '拓扑路径准确率',
    format: fmtPct, cssClass: '',
    tooltip: 'expected_nodes 序列按顺序出现在 trace 中（允许中间有其他节点）',
  },
  {
    key: 'forbidden_node_compliance', label: '禁行节点合规',
    format: fmtPct, cssClass: '',
    tooltip: 'forbidden_nodes 中的节点均未出现在实际 trace 中',
  },
  {
    key: 'permission_boundary_compliance', label: '权限边界合规',
    format: fmtPct, cssClass: '',
    tooltip: '仅 permission 场景：受限用户不引用 forbidden_doc 且授权用户能正常引用',
  },
]

// ===== 管道层指标卡配置 =====
const pipelineCards = [
  {
    key: 'case_success_rate', label: '用例成功率',
    format: fmtPct, cssClass: 'big',
  },
  {
    key: 'artifact_match_rate', label: 'Artifact 产出率',
    format: fmtPct, cssClass: '',
    tooltip: '预期 artifact_type 被正确产出（capacity_report / product_list / clarify）',
  },
  {
    key: 'judge_valid_rate', label: 'Judge 有效率',
    format: fmtPct, cssClass: '',
  },
]

// ===== SLA / 边界层指标卡配置 =====
const slaCards = [
  { key: 'stream_completion_rate', label: 'SSE 完整率', format: fmtPct, cssClass: '' },
  { key: 'agent_error_free_rate', label: '无错误通过率', format: fmtPct, cssClass: '' },
  { key: 'first_sse_token_ms', label: '首 SSE token (ms)', format: fmtMs, cssClass: '' },
  { key: 'e2e_ms', label: '端到端 (ms)', format: fmtMs, cssClass: '' },
]

const latestResult = computed(() => result.value ?? null)

const hasPendingHumanReview = computed(() => {
  const counts = latestResult.value?.metadata?.human_review_counts ?? {}
  return (counts.pending ?? 0) > 0
})

const byScenarioRows = computed(() => {
  const grouped = latestResult.value?.by_scenario ?? {}
  return Object.entries(grouped).map(([scenario, v]: [string, any]) => {
    const csr = v.case_success_rate
    const mean = typeof csr === 'object' ? csr?.mean : csr
    return {
      scenario,
      total: v.total ?? 0,
      evaluated: v.evaluated ?? 0,
      ok: mean != null ? Math.round(mean * (v.evaluated ?? 0)) : 0,
      successRate: mean != null ? mean : null,
    }
  })
})

const byCategoryRows = computed(() => {
  const grouped = latestResult.value?.by_category ?? {}
  return Object.entries(grouped).map(([category, v]: [string, any]) => {
    const csr = v.case_success_rate
    const mean = typeof csr === 'object' ? csr?.mean : csr
    return {
      category,
      total: v.total ?? 0,
      evaluated: v.evaluated ?? 0,
      ok: mean != null ? Math.round(mean * (v.evaluated ?? 0)) : 0,
      successRate: mean != null ? mean : null,
    }
  })
})

const badCases = computed(() => {
  const bad = latestResult.value?.bad_cases ?? []
  return bad
    .map((row: any) => ({
      id: row.id,
      query: row.query,
      scenario: row.scenario,
      intent: row.intent,
      expected_intent: row.expected_intent,
      expected_nodes: row.expected_nodes,
      actual_nodes: row.actual_nodes,
      failed_checks: row.failed_checks,
      status: row.status,
      e2e_ms: row.e2e_ms,
      first_sse_token_ms: row.first_sse_token_ms,
      answer: row.answer,
      error: row.error,
    }))
    .sort((a: any, b: any) => b.failed_checks?.length - a.failed_checks?.length)
})

// ===== 格式化 =====
function fmtPct(v: any) {
  if (!v || v.mean == null) return '—'
  const mean = typeof v === 'object' ? v.mean : v
  return (mean * 100).toFixed(1) + '%'
}

function fmtMs(v: any) {
  if (!v || v.mean == null) return '—'
  const mean = typeof v === 'object' ? v.mean : v
  return mean.toFixed(0)
}

function fmtScalar(v: any) {
  if (v == null) return '—'
  return String(v)
}

function scoreClass(v: number | null | undefined) {
  if (v == null || v === 0) return ''
  if (v >= 0.8) return 'score-good'
  if (v >= 0.6) return 'score-mid'
  return 'score-bad'
}

function statusClass(status: string) {
  if (status === 'ok') return 'score-good'
  if (status === 'failed' || status === 'judge_failed') return 'score-bad'
  return 'score-mid'
}

function tagType(status: string) {
  if (status === 'ok') return 'success'
  if (status === 'failed' || status === 'judge_failed') return 'danger'
  if (status === 'partial') return 'warning'
  return 'info'
}

// ===== 交互 =====
async function loadHistory() {
  loadingHistory.value = true
  try {
    const data = sanitize(await listRagEvalHistory(50))
    history.value = (data.items ?? []).filter((row: any) => row.evaluation_type === 'agent_graph_sse')
    // 计算上一次与本次的对比
    if (history.value.length >= 2) {
      try {
        const prev = sanitize(await getRagEvalDetail(history.value[1].id))
        const curr = sanitize(await getRagEvalDetail(history.value[0].id))
        prevDiff.value = calcDiff(prev?.agent_evaluation?.metrics, curr?.agent_evaluation?.metrics)
      } catch { /* ignore */ }
    }
    if (history.value.length > 0) {
      try { await openHistory(history.value[0].id) } catch { /* ignore */ }
    }
  } finally {
    loadingHistory.value = false
  }
}

function calcDiff(a: any, b: any): Record<string, number> | null {
  if (!a || !b || typeof a !== 'object' || typeof b !== 'object') return null
  const diff: Record<string, number> = {}
  for (const key of Object.keys(b)) {
    const av = a[key]?.mean ?? a[key]
    const bv = b[key]?.mean ?? b[key]
    if (typeof av === 'number' && typeof bv === 'number') {
      diff[key] = bv - av
    }
  }
  return diff
}

async function doRun() {
  running.value = true
  try {
    const raw = await runAgentEval({ concurrency: concurrency.value, judge: judgeEnabled.value })
    const res = sanitize(raw)
    const csr = res?.metrics?.case_success_rate
    const ia = res?.metrics?.intent_accuracy
    showToast(
      `Agent 评测完成 #${res.record_id}：成功率 ${fmtPct(csr)} · 意图准确率 ${fmtPct(ia)}`,
      'success', 4000
    )
    await loadHistory()
  } catch (error: any) {
    console.error('[AgentEval] doRun 失败', error)
    showToast(`Agent 评测失败：${error?.message || String(error) || '未知错误'}`, 'error')
  } finally {
    running.value = false
  }
}

async function openHistory(id: number) {
  try {
    const data = sanitize(await getRagEvalDetail(id))
    const ae = data?.agent_evaluation ?? null
    result.value = ae
    if (result.value) result.value.record_id = id
  } catch (error: any) {
    console.error('[AgentEval] openHistory 失败', error)
    showToast(`读取评测详情失败：${error?.message ?? String(error)}`, 'error')
  }
}

async function replay(id: number) {
  running.value = true
  try {
    const res = sanitize(await rerunAgentEval(id))
    showToast(`复跑完成：记录 #${res.record_id}`, 'success')
    await loadHistory()
  } catch (error: any) {
    console.error('[AgentEval] replay 失败', error)
    showToast(`复跑失败：${error?.message ?? String(error)}`, 'error')
  } finally {
    running.value = false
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
  position: relative;

  // ===== 页面级 toast =====
  .toast-banner {
    position: fixed;
    top: 20px;
    left: 50%;
    transform: translateX(-50%);
    z-index: 9999;
    padding: 12px 24px;
    border-radius: 8px;
    font-size: 14px;
    font-weight: 500;
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.15);
    backdrop-filter: blur(12px);
    min-width: 320px;
    text-align: center;
  }
  .toast-success {
    background: rgba(22, 163, 74, 0.92);
    color: #fff;
  }
  .toast-error {
    background: rgba(220, 38, 38, 0.92);
    color: #fff;
  }
  .toast-warning {
    background: rgba(217, 119, 6, 0.92);
    color: #fff;
  }
  .toast-info {
    background: rgba(37, 99, 235, 0.92);
    color: #fff;
  }
  .toast-fade-enter-active,
  .toast-fade-leave-active {
    transition: opacity 0.25s ease, transform 0.25s ease;
  }
  .toast-fade-enter-from {
    opacity: 0;
    transform: translateX(-50%) translateY(-12px);
  }
  .toast-fade-leave-to {
    opacity: 0;
    transform: translateX(-50%) translateY(-6px);
  }

  // ===== 页头 =====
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
  .ph-right { display: flex; align-items: center; gap: 18px; }
  .control-group {
    display: flex; align-items: center; gap: 8px;
  }
  .cg-label { font-size: 12px; color: #8a9ab5; }

  // ===== 玻璃卡 =====
  .glass-card {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 12px;
    backdrop-filter: blur(8px);
  }

  // ===== 指标卡区域 =====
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
    &.routing { background: rgba(64,158,255,.15); color: #79bbff; }
    &.pipeline { background: rgba(103,194,58,.15); color: #95d475; }
    &.sla { background: rgba(230,162,60,.15); color: #e0a95c; }
  }
  .group-sub { color: #6b7c96; font-weight: 400; font-size: 12px; }

  .metrics-row {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 12px;
    &.pipeline { grid-template-columns: repeat(3, 1fr); }
    &.sla-row { grid-template-columns: repeat(4, 1fr); }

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
    .metric-val.big { color: #67c23a; }
    .metric-diff { font-size: 11px; display: flex; gap: 6px; }
    .metric-diff .up { color: #67c23a; }
    .metric-diff .down { color: #e06c75; }
    .metric-diff .diff-hint { color: #6b7c96; }
  }

  .review-alert { margin-top: 4px; }

  // ===== 双列布局 =====
  .two-col {
    flex: 1;
    display: grid;
    grid-template-columns: 1fr 1.5fr;
    gap: 16px;
    min-height: 0;
  }
  .col-left, .col-right { padding: 16px; overflow: auto; }
  .col-header {
    display: flex; justify-content: space-between; align-items: center;
    margin-bottom: 12px; flex-wrap: wrap; gap: 8px;
  }
  .ch-title { font-size: 15px; font-weight: 600; color: #e2e8f0; display: flex; align-items: center; gap: 8px; }
  .ch-sub { font-size: 12px; color: #8a9ab5; font-weight: 400; }
  .status-tags { display: flex; gap: 6px; }

  .config-line {
    display: flex; align-items: center; gap: 8px;
    font-size: 12px; color: #8a9ab5;
    padding: 8px 10px; background: rgba(64,158,255,0.06);
    border-radius: 6px; margin-bottom: 14px;
  }

  .cat-block { margin-bottom: 18px; }
  .cat-title {
    font-size: 13px; font-weight: 600; color: #e2e8f0; margin-bottom: 8px;
    display: flex; align-items: center; gap: 8px;
  }
  .cat-title.bad { color: #e06c75; }

  .bad-block { margin-bottom: 12px; }
  .case-detail {
    padding: 12px 24px; line-height: 1.55;
    .cd-section { margin-bottom: 10px; font-size: 12px; }
    .cd-section b { color: #8a9ab5; margin-right: 6px; font-weight: 500; }
    .cd-section p { margin: 2px 0 0 0; white-space: pre-wrap; font-size: 13px; }
    .chip {
      display: inline-block; padding: 1px 8px; border-radius: 4px;
      background: rgba(64,158,255,.12); color: #79bbff; font-size: 12px; margin: 0 4px;
    }
    .chip.bad { background: rgba(224,108,117,.12); color: #e06c75; }
    .answer { color: #cbd5e1; }
    .bad-checks { color: #e06c75; }
  }

  .no-bad {
    display: flex; align-items: center; gap: 8px;
    color: #67c23a; font-size: 13px; padding: 12px;
    background: rgba(103,194,58,0.06); border-radius: 6px;
  }

  .score-good { color: #67c23a; font-weight: 600; }
  .score-mid { color: #e6a23c; font-weight: 500; }
  .score-bad { color: #e06c75; font-weight: 500; }

  .metadata-fold { margin-top: 14px; font-size: 12px; }
  .metadata-fold summary {
    cursor: pointer; color: #8a9ab5; padding: 8px;
    background: rgba(255,255,255,.04); border-radius: 6px;
  }
  .result-json {
    margin-top: 8px; white-space: pre-wrap; overflow: auto;
    max-height: 420px; font-size: 11px; color: #8a9ab5;
    background: rgba(0,0,0,.2); border-radius: 6px; padding: 10px;
  }

  .el-table :deep(.el-table__row) { cursor: pointer; }

  .empty-tip {
    display: flex; align-items: center; justify-content: center;
    color: #8a9ab5; font-size: 13px;
  }
}

// ===== 明亮模式 =====
html:not(.dark) .rag-eval {
  .ph-title { color: #1e293b; }
  .ph-sub { color: #64748b; }

  .glass-card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06), 0 1px 2px rgba(15, 23, 42, 0.04);
    backdrop-filter: none;
  }

  .cg-label { color: #64748b; }

  .group-title { color: #1e293b; }
  .group-sub { color: #64748b; }

  .metric-label { color: #64748b; }
  .metric-val { color: #2563eb; }
  .metric-val.big { color: #16a34a; }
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

  .cat-title { color: #1e293b; }
  .cat-title.bad { color: #dc2626; }

  .chip { background: #dbeafe !important; color: #2563eb !important; }
  .chip.bad { background: #fee2e2 !important; color: #dc2626 !important; }

  .no-bad {
    color: #16a34a;
    background: #f0fdf4;
    border: 1px solid #bbf7d0;
  }

  .score-good { color: #16a34a; }
  .score-mid { color: #d97706; }
  .score-bad { color: #dc2626; }

  .answer { color: #475569 !important; }

  .metadata-fold summary {
    background: #f8fafc; color: #64748b;
    border: 1px solid #e2e8f0;
  }
  .result-json {
    background: #f1f5f9; color: #64748b;
    border: 1px solid #e2e8f0;
  }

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
