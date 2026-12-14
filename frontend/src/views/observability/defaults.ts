import type {
  AgentOverview,
  RagConfigStatus,
  RagOverview,
  RagStageLatency,
} from '@/api/ragObservability'

export function emptyOverview(): RagOverview {
  return {
    window_days: 7,
    api: { total: 0, success: 0, success_rate: 0, avg_ms: 0 },
    api_by_module: {
      rag: { total: 0, success: 0, success_rate: 0 },
      agent: { total: 0, success: 0, success_rate: 0 },
      unknown: { total: 0, success: 0, success_rate: 0 },
    },
    messages: { total: 0, with_trace: 0, with_citations: 0, citation_rate: 0 },
    knowledge: { docs_total: 0, docs_ready: 0, chunks: 0 },
  }
}

export function emptyStageLatency(): RagStageLatency {
  return {
    window_days: 7,
    message_count: 0,
    stages: [],
    e2e: { count: 0, avg_ms: 0, p50_ms: 0, p95_ms: 0, max_ms: 0, slow_count: 0, slow_rate: 0, slow_threshold_ms: 5000 },
    quality: {
      rerank_top_score: { count: 0, avg: 0, buckets: { '<0.5': 0, '0.5-0.7': 0, '0.7-0.9': 0, '0.9-1.0': 0 } },
      reject_rate: 0,
      low_recall_rate: 0,
      reject_count: 0,
      low_recall_count: 0,
      citation_rate: 0,
      citation_effective: { validated_count: 0, skipped_no_hard_numbers: 0, hard_numbers_total: 0, hard_numbers_matched: 0, weighted_rate: null, avg_rate: null },
    },
    trend: [],
  }
}

export function emptyAgentOverview(): AgentOverview {
  return {
    window_days: 7,
    message_count: 0,
    routing: { intent_distribution: [], confidence_avg: 0, source_breakdown: [], llm_verified_rate: 0 },
    slots: { clarify_trigger_rate: 0, install_missing_rate: 0, missing_slot_top: [] },
    capacity: { evaluated: 0, ok_count: 0, ok_rate: 0, calc_mode: [], n_max_avg: 0, n_max_p50: 0, n_max_p90: 0, scenario_top: [], variant_planner_rate: 0, recommended_distribution: [], fail_reasons: [], tf_bins: [], sp_bins: [], slot_heatmap: [] },
    quote: { attempted: 0, success: 0, failed: 0, pending: 0, success_rate: 0, failure_reasons: [], auto_quote_rate: 0, pdf_rate: 0, amount_avg_yuan: 0, amount_total_yuan: 0, sku_count_avg: 0 },
  }
}

export function emptyConfig(): RagConfigStatus {
  return {
    langsmith_enabled: false,
    langsmith_project: '',
    langsmith_url: '',
    langgraph_enabled: false,
    reranker_provider: '-',
    embedding_provider: '-',
    llm_fallback_enabled: false,
    elasticsearch_configured: false,
    milvus_allow_lite: false,
  }
}
