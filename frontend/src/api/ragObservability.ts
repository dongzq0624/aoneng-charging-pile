import request from './request'

/** RAG 观测看板 API 封装。 */

export interface RagModuleStat {
  total: number
  success: number
  success_rate: number
}

export interface RagOverview {
  window_days: number
  api: {
    total: number
    success: number
    success_rate: number
    avg_ms: number
  }
  api_by_module: {
    rag: RagModuleStat
    agent: RagModuleStat
    unknown: RagModuleStat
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
    slow_count: number
    slow_rate: number
    slow_threshold_ms: number
  }
  quality: {
    rerank_top_score: {
      count: number
      avg: number
      buckets: Record<string, number>
    }
    reject_rate: number
    low_recall_rate: number
    reject_count: number
    low_recall_count: number
    citation_rate: number
    citation_effective: {
      validated_count: number
      skipped_no_hard_numbers: number
      hard_numbers_total: number
      hard_numbers_matched: number
      weighted_rate: number | null
      avg_rate: number | null
    }
  }
  trend: Array<{ day: string; count: number; avg_ms: number }>
}

export interface RagKnowledgeJob {
  id: number
  name: string
  status: string
  enabled: boolean
  created_at: string | null
}

export interface RagKnowledgeJobsResp {
  docs: RagKnowledgeJob[]
  status_summary: Array<{ status: string; count: number }>
}

export interface RagRecentCall {
  id: number
  session_id: number
  query: string
  answer: string
  created_at: string | null
  issues: string[]
  flow: string
  top_score: number | null
  e2e_ms: number
  severity_score: number
}

export interface Paginated<T> {
  items: T[]
  total: number
  page: number
  size: number
  pages: number
}

export interface RagConfigStatus {
  langsmith_enabled: boolean
  langsmith_project: string
  langsmith_url: string
  langgraph_enabled: boolean
  reranker_provider: string
  embedding_provider: string
  llm_fallback_enabled: boolean
  elasticsearch_configured: boolean
  milvus_allow_lite: boolean
}

export interface AgentOverview {
  window_days: number
  message_count: number
  routing: {
    intent_distribution: Array<{ intent: string; count: number; pct: number }>
    confidence_avg: number
    source_breakdown: Array<{ name: string; count: number }>
    llm_verified_rate: number
  }
  slots: {
    clarify_trigger_rate: number
    install_missing_rate: number
    missing_slot_top: Array<{ name: string; count: number }>
  }
  capacity: {
    evaluated: number
    ok_count: number
    ok_rate: number
    calc_mode: Array<{ name: string; count: number }>
    n_max_avg: number
    n_max_p50: number
    n_max_p90: number
    scenario_top: Array<{ name: string; count: number }>
    variant_planner_rate: number
    recommended_distribution: Array<{ name: string; count: number }>
    fail_reasons: Array<{ name: string; count: number }>
    tf_bins: Array<{ name: string; count: number }>
    sp_bins: Array<{ name: string; count: number }>
    slot_heatmap: Array<{ tf: string; sp: string; count: number }>
  }
  quote: {
    attempted: number
    success: number
    pending: number
    failed: number
    success_rate: number
    failure_reasons: Array<{ name: string; count: number }>
    auto_quote_rate: number
    pdf_rate: number
    amount_avg_yuan: number
    amount_total_yuan: number
    sku_count_avg: number
  }
}

export const ragObservabilityApi = {
  /** 顶部概览（可按 module 分流：all/rag/agent） */
  overview: (days = 7, module: 'all' | 'rag' | 'agent' = 'all'): Promise<RagOverview> =>
    request.get('/rag-observability/overview', { params: { days, module } }) as any,

  /** RAG / Agent 各阶段耗时统计，按 module 分流：all/rag/agent */
  stageLatency: (days = 7, module: 'all' | 'rag' | 'agent' = 'all'): Promise<RagStageLatency> =>
    request.get('/rag-observability/stage-latency', { params: { days, module } }) as any,

  /** Agent 编排业务指标：意图分布 / 槽位 / 容量 / 报价成功率 */
  agentOverview: (days = 7): Promise<AgentOverview> =>
    request.get('/rag-observability/agent-overview', { params: { days } }) as any,

  /** 知识库摄入任务状态（最新 limit 条）+ 全量状态汇总 */
  knowledgeJobs: (limit = 20): Promise<RagKnowledgeJobsResp> =>
    request.get('/rag-observability/knowledge-jobs', { params: { limit } }) as any,

  /** RAG 异常调用排查列表（仅显示有问题的对话，severity: all/rejected/low_recall/slow） */
  recentCalls: (page = 1, size = 20, severity = 'all', module: 'all' | 'rag' | 'agent' = 'all', days = 7): Promise<Paginated<RagRecentCall>> =>
    request.get('/rag-observability/recent-calls', { params: { page, size, severity, module, days } }) as any,

  /** 观测配置状态（LangSmith / ES / 重排后端） */
  configStatus: (): Promise<RagConfigStatus> =>
    request.get('/rag-observability/config-status') as any,
}
