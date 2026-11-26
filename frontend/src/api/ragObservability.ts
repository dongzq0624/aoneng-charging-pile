import request from './request'

/** RAG 观测看板 API 封装。 */

export interface RagOverview {
  window_days: number
  api: {
    total: number
    success: number
    success_rate: number
    avg_ms: number
  }
  messages: {
    total: number
    with_trace: number
    with_citations: number
    citation_rate: number
  }
  knowledge: {
    docs_total: number
    docs_ready: number
    chunks: number
  }
}

export interface RagStageLatency {
  window_days: number
  message_count: number
  stages: Array<{
    node: string
    count: number
    avg_ms: number
    p50_ms: number
    p95_ms: number
    max_ms: number
  }>
  e2e: {
    count: number
    avg_ms: number
    p50_ms: number
    p95_ms: number
    max_ms: number
  }
  quality: {
    rerank_top_score: {
      count: number
      avg: number
      buckets: Record<string, number>
    }
    groundedness: {
      count: number
      passed_count: number
      pass_rate: number
      avg_score: number
    }
    citation_rate: number
  }
  trend: Array<{ day: string; count: number; avg_ms: number }>
}

export interface RagKnowledgeJob {
  id: number
  name: string
  status: string
  enabled: boolean
  uploaded_at: string | null
}

export interface RagRecentCall {
  id: number
  session_id: number
  query: string
  answer: string
  created_at: string | null
  issues: string[]
  top_score: number | null
  groundedness_score: number | null
  e2e_ms: number
  langfuse_trace_id?: string | null
}

export interface Paginated<T> {
  items: T[]
  total: number
  page: number
  size: number
  pages: number
}

export interface RagConfigStatus {
  langfuse_enabled: boolean
  langfuse_host: string
  reranker_provider: string
  embedding_provider: string
  llm_fallback_enabled: boolean
  elasticsearch_configured: boolean
  milvus_allow_lite: boolean
}

export const ragObservabilityApi = {
  /** 顶部概览：API 成功率 / 平均耗时 / 引用覆盖率 / 知识库体量 */
  overview: (days = 7): Promise<RagOverview> =>
    request.get('/rag-observability/overview', { params: { days } }) as any,

  /** RAG 各阶段调用统计 + 耗时趋势 */
  stageLatency: (days = 7): Promise<RagStageLatency> =>
    request.get('/rag-observability/stage-latency', { params: { days } }) as any,

  /** 知识库摄入任务状态（最新 20 条） */
  knowledgeJobs: (limit = 20) =>
    request.get('/rag-observability/knowledge-jobs', { params: { limit } }),

  /** RAG 异常调用排查列表（仅显示有问题的对话，severity: all/rejected/hallucination/low_recall/slow） */
  recentCalls: (page = 1, size = 20, severity = 'all'): Promise<Paginated<RagRecentCall>> =>
    request.get('/rag-observability/recent-calls', { params: { page, size, severity } }) as any,

  /** 观测配置状态（Langfuse / ES / 重排后端） */
  configStatus: (): Promise<RagConfigStatus> =>
    request.get('/rag-observability/config-status') as any,
}
