<template>
  <div class="rag-observability">
    <!-- 科技感页头 -->
    <div class="page-header glass-card">
      <div class="ph-left">
        <div class="ph-icon">
          <el-icon :size="22"><Cpu /></el-icon>
        </div>
        <div class="ph-text">
          <div class="ph-title">
            <span class="gradient-text">RAG</span> 智能观测中心
          </div>
          <div class="ph-sub">
            <span class="live-dot"></span>
            实时监控 · 近 {{ overview.window_days }} 天 · 样本 {{ stageLatency.message_count }} 条
          </div>
        </div>
      </div>
      <div class="ph-right">
        <div class="ph-metric">
          <div class="ph-metric-label">端到端 P95</div>
          <div class="ph-metric-val">{{ stageLatency.e2e.p95_ms.toFixed(0) }}<span>ms</span></div>
        </div>
        <div class="ph-divider"></div>
        <div class="ph-metric">
          <div class="ph-metric-label">成功率</div>
          <div class="ph-metric-val ok">{{ (successRate * 100).toFixed(1) }}<span>%</span></div>
        </div>
        <div class="ph-divider"></div>
        <div class="ph-clock">{{ clockText }}</div>
      </div>
    </div>

    <!-- 顶部统计卡片 -->
    <div class="stat-row">
      <div class="stat-card glass-card">
        <div class="stat-icon" style="background: linear-gradient(135deg, #1e40af, #3b82f6)">
          <el-icon :size="22"><Connection /></el-icon>
        </div>
        <div class="stat-body">
          <div class="stat-value">{{ overview.api.total }}<span class="unit">次</span></div>
          <div class="stat-label">Chat API 调用（{{ overview.window_days }}天）</div>
        </div>
        <div class="stat-trend" :class="successRate >= 0.95 ? 'up' : 'down'">
          <el-icon><component :is="successRate >= 0.95 ? 'CaretTop' : 'CaretBottom'" /></el-icon>
          {{ (successRate * 100).toFixed(1) }}% 成功率
        </div>
      </div>

      <div class="stat-card glass-card">
        <div class="stat-icon" style="background: linear-gradient(135deg, #f5222d, #ff7875)">
          <el-icon :size="22"><Warning /></el-icon>
        </div>
        <div class="stat-body">
          <div class="stat-value">{{ rejectRatePct }}<span class="unit">%</span></div>
          <div class="stat-label">拒答率（top1&lt;0.5）</div>
        </div>
        <div class="stat-trend" :class="rejectRatePct <= 10 ? 'up' : 'down'">
          <el-icon><component :is="rejectRatePct <= 10 ? 'CaretTop' : 'CaretBottom'" /></el-icon>
          {{ rejectCount }} 条被拒答
        </div>
      </div>

      <div class="stat-card glass-card">
        <div class="stat-icon" style="background: linear-gradient(135deg, #fa8c16, #ffa940)">
          <el-icon :size="22"><Files /></el-icon>
        </div>
        <div class="stat-body">
          <div class="stat-value">{{ overview.knowledge.docs_ready }}<span class="unit">/{{ overview.knowledge.docs_total }}</span></div>
          <div class="stat-label">就绪文档数</div>
        </div>
        <div class="stat-trend">
          <el-icon><Tickets /></el-icon>
          {{ overview.knowledge.chunks }} 子块
        </div>
      </div>

      <div class="stat-card glass-card">
        <div class="stat-icon" style="background: linear-gradient(135deg, #6366f1, #9254de)">
          <el-icon :size="22"><DocumentChecked /></el-icon>
        </div>
        <div class="stat-body">
          <div class="stat-value">{{ (overview.messages.citation_rate * 100).toFixed(0) }}<span class="unit">%</span></div>
          <div class="stat-label">回答引用覆盖率</div>
        </div>
        <div class="stat-trend">
          <el-icon><Tickets /></el-icon>
          {{ overview.messages.total }} 条回答
        </div>
      </div>

      <div class="stat-card glass-card">
        <div class="stat-icon" style="background: linear-gradient(135deg, #f5222d, #ff4d4f)">
          <el-icon :size="22"><Monitor /></el-icon>
        </div>
        <div class="stat-body">
          <div class="stat-value">{{ stageLatency.e2e.p95_ms.toFixed(0) }}<span class="unit">ms</span></div>
          <div class="stat-label">端到端 P95 耗时</div>
        </div>
        <div class="stat-trend">
          <el-icon><Tickets /></el-icon>
          avg {{ stageLatency.e2e.avg_ms.toFixed(0) }}ms
        </div>
      </div>
    </div>

    <!-- 质量指标卡片（P0 新增） -->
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
              :color="groundednessPct >= 80 ? '#1e40af' : groundednessPct >= 60 ? '#fa8c16' : '#f5222d'"
            />
          </div>
          <div class="q-ring-label">
            <div class="big" :class="{ warn: groundednessPct < 80 }">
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
          </div>
        </div>
      </div>
    </div>

    <!-- 图表：耗时趋势 + 阶段耗时分布（P0 改成真实耗时条形图） -->
    <div class="chart-row">
      <div class="chart-card glass-card span-2">
        <div class="chart-header">
          <div class="chart-title">Chat API 调用趋势（近 {{ overview.window_days }} 天）</div>
          <div class="chart-legend">
            <span><i class="dot primary"></i>调用次数</span>
            <span><i class="dot accent"></i>平均耗时 ms</span>
          </div>
        </div>
        <div ref="trendRef" class="chart"></div>
      </div>
      <div class="chart-card glass-card">
        <div class="chart-title">RAG 各阶段真实耗时（ms）</div>
        <div ref="stageRef" class="chart"></div>
      </div>
    </div>

    <!-- 配置状态面板 -->
    <div class="config-card glass-card">
      <div class="chart-title">全链路观测配置状态</div>
      <div class="config-grid">
        <div class="config-item" :class="{ ok: config.langfuse_enabled }">
          <span class="label">Langfuse 全链路追踪</span>
          <span class="value">
            <el-tag :type="config.langfuse_enabled ? 'success' : 'info'" size="small">
              {{ config.langfuse_enabled ? '已启用' : '未启用' }}
            </el-tag>
          </span>
        </div>
        <div class="config-item">
          <span class="label">Rerank 后端</span>
          <span class="value">{{ config.reranker_provider }}</span>
        </div>
        <div class="config-item">
          <span class="label">Embedding 后端</span>
          <span class="value">{{ config.embedding_provider }}</span>
        </div>
        <div class="config-item" :class="{ ok: config.llm_fallback_enabled }">
          <span class="label">LLM 主备降级</span>
          <span class="value">
            <el-tag :type="config.llm_fallback_enabled ? 'success' : 'danger'" size="small">
              {{ config.llm_fallback_enabled ? '已开启' : '未开启' }}
            </el-tag>
          </span>
        </div>
        <div class="config-item" :class="{ ok: config.elasticsearch_configured }">
          <span class="label">Elasticsearch BM25</span>
          <span class="value">
            <el-tag :type="config.elasticsearch_configured ? 'success' : 'warning'" size="small">
              {{ config.elasticsearch_configured ? '已配置' : '降级 MySQL' }}
            </el-tag>
          </span>
        </div>
        <div class="config-item">
          <span class="label">Milvus 降级</span>
          <span class="value">{{ config.milvus_allow_lite ? '允许 Lite' : '仅远程' }}</span>
        </div>
      </div>
      <div class="config-hint">
        <el-icon :size="14"><InfoFilled /></el-icon>
        Langfuse 启用后可在 {{ config.langfuse_host }} 查看端到端调用链、Token 消耗、阶段耗时分布。
      </div>
    </div>

    <!-- RAG 异常调用排查（仅显示有问题的对话，正常对话去 Langfuse 看） -->
    <div class="table-card glass-card">
      <div class="table-header-row">
        <div class="chart-title">
          RAG 异常调用排查
          <span class="abnormal-badge" v-if="callsTotal > 0">近 30 天 {{ callsTotal }} 条异常</span>
        </div>
        <el-radio-group v-model="severity" size="small" @change="onSeverityChange">
          <el-radio-button label="all">全部</el-radio-button>
          <el-radio-button label="rejected">拒答</el-radio-button>
          <el-radio-button label="hallucination">疑似幻觉</el-radio-button>
          <el-radio-button label="low_recall">低召回</el-radio-button>
          <el-radio-button label="slow">超时</el-radio-button>
          <el-radio-button label="failed">失败</el-radio-button>
        </el-radio-group>
      </div>
      <el-table :data="recentCalls" stripe size="small" empty-text="🎉 暂无异常调用，RAG 运行健康">
        <el-table-column label="用户问题" min-width="220">
          <template #default="{ row }">
            <span class="query-text" :title="row.query">{{ row.query || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="异常类型" width="180">
          <template #default="{ row }">
            <el-tag
              v-for="issue in row.issues"
              :key="issue"
              :type="issueTagType(issue)"
              size="small"
              style="margin-right: 4px; margin-bottom: 2px"
            >
              {{ issueLabel(issue) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="Rerank Top1" width="120" align="center">
          <template #default="{ row }">
            <span v-if="row.top_score !== null" :class="row.top_score < 0.5 ? 'bad' : row.top_score < 0.7 ? 'warn' : 'ok'">
              {{ row.top_score.toFixed(3) }}
            </span>
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
        <el-table-column label="Groundedness" width="120" align="center">
          <template #default="{ row }">
            <span v-if="row.groundedness_score !== null" :class="row.groundedness_score < 0.5 ? 'bad' : 'ok'">
              {{ row.groundedness_score.toFixed(3) }}
            </span>
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
        <el-table-column label="端到端耗时" width="110" align="center">
          <template #default="{ row }">
            <span :class="row.e2e_ms > 8000 ? 'bad' : ''">{{ row.e2e_ms.toFixed(0) }} ms</span>
          </template>
        </el-table-column>
        <el-table-column label="时间" width="260">
          <template #default="{ row }">{{ row.created_at || '-' }}</template>
        </el-table-column>
        <el-table-column label="Langfuse" width="140" fixed="right">
          <template #default="{ row }">
            <template v-if="config.langfuse_enabled && row.langfuse_trace_id">
              <el-button
                :href="config.langfuse_host"
                target="_blank"
                type="primary"
                size="small"
                link
                title="打开 Langfuse（登录后可搜索 trace_id）"
              >
                🔗 详情
              </el-button>
              <span
                class="trace-id"
                :title="'点击复制 trace_id: ' + row.langfuse_trace_id"
                @click="copyTraceId(row.langfuse_trace_id!)"
              >
                {{ row.langfuse_trace_id.slice(-8) }}
              </span>
            </template>
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
      </el-table>
      <div class="table-pagination">
        <el-pagination
          v-model:current-page="callsPage"
          v-model:page-size="callsSize"
          :page-sizes="[10, 20, 50, 100]"
          :total="callsTotal"
          layout="total, sizes, prev, pager, next, jumper"
          size="small"
          @size-change="loadRecentCalls"
          @current-change="loadRecentCalls"
        />
      </div>
    </div>

    <!-- Langfuse 外部入口（如果启用） -->
    <div v-if="config.langfuse_enabled" class="langfuse-entry glass-card">
      <el-icon :size="20"><Promotion /></el-icon>
      <span>前往 Langfuse 查看完整调用链追踪 →</span>
      <el-button :href="config.langfuse_host" target="_blank" type="primary" size="small" link>
        打开 Langfuse
      </el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, nextTick, reactive, computed, watch } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import {
  ragObservabilityApi,
  type RagOverview,
  type RagStageLatency,
  type RagConfigStatus,
  type RagRecentCall,
} from '@/api/ragObservability'
import { useTheme } from '@/composables/useTheme'

const { theme } = useTheme()
const isDark = computed(() => theme.value === 'dark')

// 实时时钟
const clockText = ref('')
let clockTimer: number | null = null
function tickClock() {
  const d = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  clockText.value = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

// 数字滚动动画：遍历 .stat-value / .ph-metric-val 从 0 滚动到目标
function runNumberAnimations() {
  const els = document.querySelectorAll<HTMLElement>('.rag-observability .stat-value, .rag-observability .ph-metric-val')
  els.forEach((el) => {
    const text = el.textContent || ''
    // 提取第一个数字（含小数）
    const m = text.match(/-?\d+(\.\d+)?/)
    if (!m) return
    const target = parseFloat(m[0])
    const isFloat = m[0].includes('.')
    const decimals = isFloat ? (m[0].split('.')[1] || '').length : 0
    const unit = text.replace(m[0], '')
    const start = performance.now()
    const duration = 900
    function step(now: number) {
      const p = Math.min(1, (now - start) / duration)
      const eased = 1 - Math.pow(1 - p, 3)
      const val = target * eased
      el.firstChild
        ? (el.firstChild.textContent = (isFloat ? val.toFixed(decimals) : Math.round(val)) + unit)
        : (el.textContent = (isFloat ? val.toFixed(decimals) : Math.round(val)) + unit)
      if (p < 1) requestAnimationFrame(step)
    }
    requestAnimationFrame(step)
  })
}

// echarts 主题色
const chartColors = computed(() => ({
  text: isDark.value ? '#909399' : '#64748b',
  textBold: isDark.value ? '#c0c4cc' : '#1f2937',
  axisLine: isDark.value ? '#304156' : '#e5e7eb',
  pieBorder: isDark.value ? '#0c1426' : '#ffffff',
}))

const overview = reactive<RagOverview>({
  window_days: 7,
  api: { total: 0, success: 0, success_rate: 0, avg_ms: 0 },
  messages: { total: 0, with_trace: 0, with_citations: 0, citation_rate: 0 },
  knowledge: { docs_total: 0, docs_ready: 0, chunks: 0 },
})
const stageLatency = reactive<RagStageLatency>({
  window_days: 7,
  message_count: 0,
  stages: [],
  e2e: { count: 0, avg_ms: 0, p50_ms: 0, p95_ms: 0, max_ms: 0 },
  quality: {
    rerank_top_score: { count: 0, avg: 0, buckets: { '<0.5': 0, '0.5-0.7': 0, '0.7-0.9': 0, '0.9-1.0': 0 } },
    groundedness: { count: 0, passed_count: 0, pass_rate: 0, avg_score: 0 },
    citation_rate: 0,
  },
  trend: [],
})
const config = reactive<RagConfigStatus>({
  langfuse_enabled: false,
  langfuse_host: '',
  reranker_provider: '',
  embedding_provider: '',
  llm_fallback_enabled: false,
  elasticsearch_configured: false,
  milvus_allow_lite: false,
})
const recentCalls = ref<RagRecentCall[]>([])
const callsPage = ref(1)
const callsSize = ref(20)
const callsTotal = ref(0)
const severity = ref<'all' | 'rejected' | 'hallucination' | 'low_recall' | 'slow' | 'failed'>('all')

const trendRef = ref()
const stageRef = ref()
let trendChart: echarts.ECharts | null = null
let stageChart: echarts.ECharts | null = null

const successRate = computed(() => overview.api.success_rate)

const groundednessPct = computed(() =>
  Math.round(stageLatency.quality.groundedness.pass_rate * 100),
)
const citationPct = computed(() =>
  Math.round(stageLatency.quality.citation_rate * 100),
)

// 拒答率 = rerank top_score < 0.5 的占比（从 stage-latency quality.buckets 算）
const rerankBucketsTotal = computed(() =>
  Object.values(stageLatency.quality.rerank_top_score.buckets).reduce((a, b) => a + b, 0),
)
const rejectCount = computed(() => stageLatency.quality.rerank_top_score.buckets['<0.5'] || 0)
const rejectRatePct = computed(() =>
  rerankBucketsTotal.value > 0 ? Math.round((rejectCount.value / rerankBucketsTotal.value) * 100) : 0,
)

function rerankBucketPct(bucket: string): number {
  const total = Object.values(stageLatency.quality.rerank_top_score.buckets).reduce((a, b) => a + b, 0)
  if (!total) return 0
  return Math.round(((stageLatency.quality.rerank_top_score.buckets as any)[bucket] || 0) / total * 100)
}
function bucketColorClass(bucket: string): string {
  if (bucket === '<0.5') return 'bad'
  if (bucket === '0.5-0.7') return 'warn'
  return 'ok'
}

function copyTraceId(traceId: string) {
  navigator.clipboard.writeText(traceId).then(() => {
    ElMessage.success('trace_id 已复制')
  }).catch(() => {
    ElMessage.warning('复制失败，请手动选择复制')
  })
}

const ISSUE_LABELS: Record<string, string> = {
  rejected: '拒答',
  hallucination: '疑似幻觉',
  low_recall: '低召回',
  slow: '超时',
  failed: '失败',
}
const ISSUE_TAG_TYPES: Record<string, 'danger' | 'warning' | 'info'> = {
  rejected: 'danger',
  hallucination: 'warning',
  low_recall: 'warning',
  slow: 'info',
  failed: 'danger',
}
function issueLabel(issue: string) {
  return ISSUE_LABELS[issue] || issue
}
function issueTagType(issue: string) {
  return ISSUE_TAG_TYPES[issue] || 'info'
}

async function loadRecentCalls() {
  try {
    const paginated = await ragObservabilityApi.recentCalls(callsPage.value, callsSize.value, severity.value)
    recentCalls.value = paginated.items
    callsTotal.value = paginated.total
  } catch (e) {
    console.warn('异常调用加载失败:', e)
  }
}
function onSeverityChange() {
  callsPage.value = 1
  loadRecentCalls()
}

async function loadData() {
  try {
    const [ov, sl, conf] = await Promise.all([
      ragObservabilityApi.overview(7),
      ragObservabilityApi.stageLatency(7),
      ragObservabilityApi.configStatus(),
    ])
    Object.assign(overview, ov)
    Object.assign(stageLatency, sl)
    Object.assign(config, conf)
    await loadRecentCalls()
    await nextTick()
    renderCharts()
    runNumberAnimations()
  } catch (e) {
    console.warn('RAG 观测数据加载失败:', e)
  }
}

function renderCharts() {
  const c = chartColors.value
  // 趋势图
  if (trendRef.value) {
    trendChart = trendChart || echarts.init(trendRef.value)
    trendChart.setOption({
      tooltip: { trigger: 'axis', backgroundColor: 'rgba(12,20,38,0.92)', borderColor: 'rgba(0,196,140,0.3)', textStyle: { color: '#e4e7ed' } },
      legend: { show: false },
      grid: { left: 40, right: 50, top: 30, bottom: 30 },
      animationDuration: 1200,
      animationEasing: 'cubicOut',
      xAxis: {
        type: 'category',
        data: stageLatency.trend.map((t) => t.day),
        axisLabel: { color: c.text },
        axisLine: { lineStyle: { color: c.axisLine } },
      },
      yAxis: [
        { type: 'value', name: '次数', nameTextStyle: { color: c.text }, axisLabel: { color: c.text }, splitLine: { lineStyle: { color: c.axisLine } } },
        { type: 'value', name: 'ms', nameTextStyle: { color: c.text }, axisLabel: { color: c.text }, splitLine: { show: false } },
      ],
      series: [
        {
          name: '调用次数',
          type: 'bar',
          data: stageLatency.trend.map((t) => t.count),
          barWidth: '45%',
          itemStyle: {
            borderRadius: [6, 6, 0, 0],
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: '#3b82f6' },
              { offset: 0.5, color: '#1e40af' },
              { offset: 1, color: 'rgba(0,196,140,0.08)' },
            ]),
            shadowColor: 'rgba(0,196,140,0.5)',
            shadowBlur: 12,
          },
        },
        {
          name: '平均耗时',
          type: 'line',
          yAxisIndex: 1,
          data: stageLatency.trend.map((t) => t.avg_ms),
          smooth: true,
          symbol: 'circle',
          symbolSize: 8,
          itemStyle: { color: '#2563eb', borderColor: '#fff', borderWidth: 2 },
          lineStyle: { width: 3, color: '#2563eb', shadowColor: 'rgba(37, 99, 235,0.6)', shadowBlur: 10 },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: 'rgba(37, 99, 235,0.35)' },
              { offset: 1, color: 'rgba(37, 99, 235,0.02)' },
            ]),
          },
        },
      ],
    })
  }

  // 阶段耗时：横向条形图（avg_ms + p95_ms 堆叠）
  if (stageRef.value) {
    stageChart = stageChart || echarts.init(stageRef.value)
    const stages = stageLatency.stages
    const labels = stages.map((s) => s.node)
    const avgVals = stages.map((s) => s.avg_ms)
    const p95Vals = stages.map((s) => Math.max(0, s.p95_ms - s.avg_ms)) // p95 超出 avg 的部分
    stageChart.setOption({
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, backgroundColor: 'rgba(12,20,38,0.92)', borderColor: 'rgba(0,196,140,0.3)', textStyle: { color: '#e4e7ed' } },
      legend: { bottom: 0, textStyle: { color: c.text, fontSize: 11 }, itemGap: 10 },
      grid: { left: 90, right: 30, top: 20, bottom: 40 },
      animationDuration: 1200,
      animationEasing: 'cubicOut',
      xAxis: {
        type: 'value',
        name: 'ms',
        nameTextStyle: { color: c.text, fontSize: 11 },
        axisLabel: { color: c.text, fontSize: 11 },
        splitLine: { lineStyle: { color: c.axisLine, type: 'dashed' } },
      },
      yAxis: {
        type: 'category',
        data: labels,
        axisLabel: { color: c.textBold, fontSize: 12, fontWeight: 600 },
        axisLine: { lineStyle: { color: c.axisLine } },
      },
      series: [
        {
          name: 'Avg',
          type: 'bar',
          stack: 'total',
          data: avgVals,
          barWidth: 18,
          itemStyle: {
            borderRadius: [4, 0, 0, 4],
            color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
              { offset: 0, color: '#1e40af' },
              { offset: 1, color: '#0ea5e9' },
            ]),
            shadowColor: 'rgba(0,196,140,0.4)',
            shadowBlur: 8,
          },
          label: {
            show: true,
            position: 'right',
            formatter: (p: any) =>
              p.value > 0 ? `${avgVals[p.dataIndex].toFixed(0)}ms` : '',
            color: c.textBold,
            fontSize: 11,
            fontWeight: 600,
          },
        },
        {
          name: 'P95-Avg',
          type: 'bar',
          stack: 'total',
          data: p95Vals,
          barWidth: 18,
          itemStyle: {
            borderRadius: [0, 6, 6, 0],
            color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
              { offset: 0, color: '#fa8c16' },
              { offset: 1, color: '#ff4d4f' },
            ]),
            shadowColor: 'rgba(250,140,22,0.4)',
            shadowBlur: 8,
          },
        },
      ],
    })
  }
}

// 主题切换时重绘图表
watch(theme, () => {
  renderCharts()
})

function onResize() {
  trendChart?.resize()
  stageChart?.resize()
}

onMounted(() => {
  tickClock()
  clockTimer = window.setInterval(tickClock, 1000)
  loadData()
  window.addEventListener('resize', onResize)
})
onBeforeUnmount(() => {
  if (clockTimer) clearInterval(clockTimer)
  window.removeEventListener('resize', onResize)
  trendChart?.dispose()
  stageChart?.dispose()
})
</script>

<style lang="scss" scoped>
// ============ 全局科技背景 ============
.rag-observability {
  display: flex;
  flex-direction: column;
  gap: 16px;
  position: relative;
  animation: fadeIn 0.5s ease;
  // 深色：深空网格 + 光晕
  html.dark & {
    background:
      radial-gradient(ellipse 80% 50% at 15% 0%, rgba(37, 99, 235, 0.10), transparent 60%),
      radial-gradient(ellipse 60% 40% at 90% 10%, rgba(99, 102, 241, 0.10), transparent 60%),
      linear-gradient(180deg, #070d1c 0%, #0a1124 100%);
    background-attachment: fixed;
    &::before {
      content: '';
      position: fixed; inset: 0; pointer-events: none; z-index: 0;
      background-image:
        linear-gradient(rgba(37, 99, 235, 0.04) 1px, transparent 1px),
        linear-gradient(90deg, rgba(37, 99, 235, 0.04) 1px, transparent 1px);
      background-size: 40px 40px;
      mask-image: radial-gradient(ellipse 80% 60% at 50% 30%, #000 30%, transparent 100%);
    }
  }
  > * { position: relative; z-index: 1; }
}
@keyframes fadeIn {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: none; }
}

// ============ 科技感页头 ============
.page-header {
  display: flex; justify-content: space-between; align-items: center;
  padding: 18px 24px;
  position: relative; overflow: hidden;
  // 左侧装饰光带
  &::before {
    content: ''; position: absolute; left: 0; top: 0; bottom: 0; width: 3px;
    background: linear-gradient(180deg, #3b82f6, #2563eb, #6366f1);
    box-shadow: 0 0 12px rgba(0, 229, 160, 0.6);
  }
}
.ph-left { display: flex; align-items: center; gap: 14px; }
.ph-icon {
  width: 46px; height: 46px; border-radius: 12px;
  display: flex; align-items: center; justify-content: center;
  color: #fff;
  background: linear-gradient(135deg, #1e40af, #2563eb);
  box-shadow: 0 0 18px rgba(37, 99, 235, 0.5), inset 0 1px 0 rgba(255,255,255,0.2);
  animation: iconPulse 3s ease-in-out infinite;
}
@keyframes iconPulse {
  0%, 100% { box-shadow: 0 0 14px rgba(37, 99, 235, 0.4), inset 0 1px 0 rgba(255,255,255,0.2); }
  50% { box-shadow: 0 0 24px rgba(37, 99, 235, 0.7), inset 0 1px 0 rgba(255,255,255,0.2); }
}
.ph-title {
  font-size: 20px; font-weight: 800; letter-spacing: 1px; line-height: 1.2;
  html.dark & { color: #e4e7ed; }
  html:not(.dark) & { color: #1f2937; }
}
.gradient-text {
  background: linear-gradient(90deg, #3b82f6 0%, #2563eb 50%, #6366f1 100%);
  -webkit-background-clip: text; background-clip: text;
  -webkit-text-fill-color: transparent;
  filter: drop-shadow(0 0 8px rgba(99, 102, 241, 0.35));
}
.ph-sub {
  font-size: 12px; margin-top: 3px; display: flex; align-items: center; gap: 6px;
  html.dark & { color: #8b95a7; }
  html:not(.dark) & { color: #64748b; }
}
.live-dot {
  display: inline-block; width: 7px; height: 7px; border-radius: 50%;
  background: #3b82f6;
  box-shadow: 0 0 8px #3b82f6;
  animation: liveBlink 1.6s ease-in-out infinite;
}
@keyframes liveBlink {
  0%, 100% { opacity: 1; box-shadow: 0 0 6px #3b82f6; }
  50% { opacity: 0.35; box-shadow: 0 0 12px #3b82f6; }
}
.ph-right { display: flex; align-items: center; gap: 18px; }
.ph-metric { text-align: center; }
.ph-metric-label { font-size: 11px; margin-bottom: 2px; html.dark & { color: #8b95a7; } html:not(.dark) & { color: #94a3b8; } }
.ph-metric-val {
  font-size: 20px; font-weight: 800; font-family: 'DIN Alternate', 'Segoe UI', sans-serif;
  span { font-size: 11px; font-weight: 500; margin-left: 2px; opacity: 0.8; }
  html.dark & { color: #3b82f6; text-shadow: 0 0 10px rgba(0, 229, 160, 0.4); }
  html:not(.dark) & { color: #00a870; }
  &.ok { html.dark & { color: #3b82f6; } html:not(.dark) & { color: #00a870; } }
}
.ph-divider { width: 1px; height: 34px; background: linear-gradient(180deg, transparent, rgba(128,128,128,0.3), transparent); }
.ph-clock {
  font-family: ui-monospace, Consolas, monospace; font-size: 13px; letter-spacing: 0.5px;
  padding: 6px 12px; border-radius: 6px;
  html.dark & { color: #2563eb; background: rgba(37, 99, 235,0.1); border: 1px solid rgba(37, 99, 235,0.25); text-shadow: 0 0 8px rgba(37, 99, 235,0.4); }
  html:not(.dark) & { color: #2563eb; background: #eef4ff; border: 1px solid #d6e4ff; }
}

// ============ 顶部统计卡片 ============
.stat-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 14px;
}
.stat-card {
  display: flex; align-items: center;
  padding: 18px 20px; gap: 14px;
  position: relative; overflow: hidden;
  border-radius: 14px;
  transition: transform 0.3s cubic-bezier(.2,.8,.2,1), box-shadow 0.3s;
  // 装饰角
  &::before {
    content: ''; position: absolute; top: 0; right: 0; width: 56px; height: 56px;
    background: radial-gradient(circle at top right, rgba(37, 99, 235, 0.18), transparent 70%);
    pointer-events: none;
  }
  &:hover { transform: translateY(-4px); }
  // 入场交错
  animation: cardIn 0.5s cubic-bezier(.2,.8,.2,1) both;
}
.stat-row .stat-card:nth-child(1) { animation-delay: 0.05s; }
.stat-row .stat-card:nth-child(2) { animation-delay: 0.12s; }
.stat-row .stat-card:nth-child(3) { animation-delay: 0.19s; }
.stat-row .stat-card:nth-child(4) { animation-delay: 0.26s; }
.stat-row .stat-card:nth-child(5) { animation-delay: 0.33s; }
@keyframes cardIn {
  from { opacity: 0; transform: translateY(14px); }
  to { opacity: 1; transform: none; }
}
.stat-icon {
  width: 46px; height: 46px; border-radius: 12px;
  display: flex; align-items: center; justify-content: center;
  color: #fff; flex-shrink: 0;
  position: relative;
}
.stat-body { flex: 1; min-width: 0; }
.stat-value {
  font-size: 26px; font-weight: 800; line-height: 1.1;
  font-family: 'DIN Alternate', 'Segoe UI', sans-serif;
  .unit { font-size: 12px; font-weight: 500; margin-left: 4px; opacity: 0.75; }
}
.stat-label { font-size: 12px; margin-top: 4px; letter-spacing: 0.3px; }
.stat-trend {
  position: absolute; top: 14px; right: 18px;
  font-size: 11px; display: flex; align-items: center; gap: 2px;
  &.up { color: #1e40af; } &.down { color: #ff7875; }
}

html.dark {
  .stat-card {
    background: linear-gradient(145deg, rgba(16,24,44,0.85), rgba(10,16,34,0.85));
    border: 1px solid rgba(37, 99, 235, 0.12);
    .stat-value { color: #fff; text-shadow: 0 0 18px rgba(37, 99, 235, 0.25); }
    .unit, .stat-label, .stat-trend { color: #8b95a7; }
    &:hover {
      border-color: rgba(37, 99, 235, 0.4);
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.4), 0 0 20px rgba(37, 99, 235, 0.15);
    }
  }
}
html:not(.dark) {
  .stat-card {
    background: linear-gradient(145deg, #ffffff, #f6f9fc);
    border: 1px solid #e8eef5;
    .stat-value { color: #1f2937; }
    .unit, .stat-label, .stat-trend { color: #64748b; }
    &:hover {
      border-color: #b7ebd9;
      box-shadow: 0 8px 24px rgba(37, 99, 235, 0.15);
    }
  }
}

// ============ 图表区 ============
.chart-row {
  display: grid; grid-template-columns: 2fr 1fr; gap: 16px;
  @media (max-width: 1100px) { grid-template-columns: 1fr; }
}
.chart-card {
  padding: 18px; border-radius: 14px;
  animation: cardIn 0.5s 0.2s both;
}
.chart-header {
  display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;
}
.chart-title {
  font-size: 14px; font-weight: 700; margin-bottom: 8px;
  display: flex; align-items: center; gap: 8px;
  &::before {
    content: ''; width: 3px; height: 14px; border-radius: 2px;
    background: linear-gradient(180deg, #3b82f6, #2563eb);
    box-shadow: 0 0 6px rgba(0, 229, 160, 0.6);
  }
}
.chart { height: 280px; width: 100%; }
.chart-legend {
  display: flex; gap: 16px; font-size: 12px;
  .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 4px; box-shadow: 0 0 6px currentColor; }
  .dot.primary { background: #1e40af; color: #1e40af; } .dot.accent { background: #2563eb; color: #2563eb; }
}
html.dark {
  .chart-title { color: #e4e7ed; }
  .chart-legend { color: #8b95a7; }
}
html:not(.dark) {
  .chart-title { color: #1f2937; }
  .chart-legend { color: #64748b; }
}

// ============ 配置面板 ============
.config-card { padding: 18px; border-radius: 14px; animation: cardIn 0.5s 0.3s both; }
.config-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px;
  margin-bottom: 12px;
}
.config-item {
  display: flex; justify-content: space-between; align-items: center;
  padding: 11px 14px; border-radius: 10px; font-size: 13px;
  transition: all 0.25s;
  &:hover { transform: translateX(3px); }
}
html.dark .config-item {
  background: rgba(12, 20, 38, 0.6);
  border: 1px solid rgba(255,255,255,0.05);
  &.ok { border-color: rgba(37, 99, 235, 0.3); box-shadow: 0 0 12px rgba(37, 99, 235, 0.1) inset; }
  .label { color: #b8c0cc; } .value { color: #3b82f6; font-weight: 600; font-family: 'DIN Alternate', sans-serif; text-shadow: 0 0 8px rgba(0,229,160,0.3); }
}
html:not(.dark) .config-item {
  background: #f8fafc; border: 1px solid #e5e7eb;
  &.ok { border-color: rgba(37, 99, 235, 0.4); background: #f0fdf4; }
  .label { color: #475569; } .value { color: #00a870; font-weight: 600; }
}
.config-hint {
  display: flex; align-items: center; gap: 6px;
  font-size: 12px; padding: 9px 12px; border-radius: 8px;
}
html.dark .config-hint { color: #8b95a7; background: rgba(37, 99, 235, 0.07); border: 1px solid rgba(0,196,140,0.15); }
html:not(.dark) .config-hint { color: #64748b; background: #f0fdf4; border: 1px solid #bbf7d0; }

// ============ 质量指标卡片 ============
.quality-row {
  display: grid; grid-template-columns: 2fr 1fr 1fr; gap: 16px;
  @media (max-width: 1100px) { grid-template-columns: 1fr; }
}
.quality-card { padding: 18px; border-radius: 14px; animation: cardIn 0.5s 0.25s both; }
// 仪表盘卡片：内容水平 + 垂直居中，与左侧较高的分布卡片等高对齐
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
@keyframes shimmer {
  100% { transform: translateX(100%); }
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

// ============ 调用记录表 ============
.table-card { padding: 18px; border-radius: 14px; animation: cardIn 0.5s 0.35s both; }
:deep(.el-table) {
  background: transparent;
  .err-text { color: #ff7875; font-size: 12px; }
  .trace-id {
    font-family: ui-monospace, Consolas, monospace;
    font-size: 11px; padding: 2px 6px; border-radius: 4px; cursor: pointer;
    border: 1px solid transparent; transition: all 0.2s;
    &:hover { transform: scale(1.05); }
  }
  html.dark & {
    .trace-id { color: #7eb6ff; background: rgba(99, 102, 241, 0.15); border-color: rgba(37, 99, 235,0.3); }
    --el-table-bg-color: transparent;
    --el-table-tr-bg-color: transparent;
    --el-table-header-bg-color: rgba(0,196,140,0.06);
    --el-table-border-color: rgba(255,255,255,0.06);
    --el-table-text-color: #c0c4cc;
    --el-table-header-text-color: #8b95a7;
    th { background: rgba(0,196,140,0.06) !important; }
  }
  html:not(.dark) & {
    .trace-id { color: #475569; background: #eef2ff; border-color: #d6e4ff; }
  }
  .muted { color: #94a3b8; font-size: 12px; }
  .table-pagination { display: flex; justify-content: flex-end; margin-top: 12px; }
  .table-header-row { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
  .abnormal-badge {
    display: inline-block; margin-left: 10px; padding: 3px 11px;
    font-size: 12px; font-weight: 600; color: #ff4d4f;
    background: rgba(245, 34, 45, 0.12); border: 1px solid rgba(245,34,45,0.3);
    border-radius: 10px; box-shadow: 0 0 8px rgba(245,34,45,0.2);
    animation: badgePulse 2s ease-in-out infinite;
  }
  @keyframes badgePulse {
    0%, 100% { box-shadow: 0 0 6px rgba(245,34,45,0.2); }
    50% { box-shadow: 0 0 14px rgba(245,34,45,0.45); }
  }
  .query-text {
    display: inline-block; max-width: 320px; overflow: hidden;
    text-overflow: ellipsis; white-space: nowrap;
  }
  .bad { color: #ff4d4f; font-weight: 700; text-shadow: 0 0 6px rgba(255,77,79,0.3); }
  .warn { color: #fa8c16; font-weight: 700; text-shadow: 0 0 6px rgba(250,140,22,0.3); }
  .ok { color: #1e40af; font-weight: 700; }
}

// ============ Langfuse 入口 ============
.langfuse-entry {
  padding: 14px 20px; border-radius: 14px;
  display: flex; align-items: center; gap: 12px;
  font-size: 13px; cursor: pointer;
  transition: all 0.3s;
  position: relative; overflow: hidden;
  &::before {
    content: ''; position: absolute; left: -100%; top: 0; bottom: 0; width: 40%;
    background: linear-gradient(90deg, transparent, rgba(37, 99, 235,0.15), transparent);
    transition: left 0.6s;
  }
  &:hover { transform: translateX(4px); &::before { left: 120%; } }
}
html.dark .langfuse-entry {
  color: #c0c4cc;
  background: linear-gradient(145deg, rgba(16,24,44,0.85), rgba(10,16,34,0.85));
  border: 1px solid rgba(37, 99, 235,0.2);
}
html:not(.dark) .langfuse-entry { color: #475569; background: #fff; border: 1px solid #e5e7eb; }
</style>
