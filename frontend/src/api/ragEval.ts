import request from './request'

/** RAG 评测中心 API 封装。 */

export interface EvalRunResult {
  id: number
  total_queries: number
  retrieval_metrics: Record<string, number>
  generation_metrics: Record<string, number>
  bad_case_count: number
  gen_bad_case_count: number
  config_fingerprint: string
  remark: string | null
  created_at: string
}

export interface EvalHistoryItem {
  id: number
  trigger_by: string | null
  total_queries: number
  // 检索侧
  recall_at_1: number
  recall_at_3: number
  recall_at_5: number
  mrr: number
  bad_case_count: number
  // 生成侧（RAGAS 三指标）
  faithfulness: number
  answer_relevance: number
  answer_correctness: number
  gen_bad_case_count: number
  config_fingerprint: string
  remark: string | null
  created_at: string
  evaluation_type?: string
  status?: string
}

export interface EvalDetail {
  id: number
  total_queries: number
  created_at: string
  remark: string | null
  config_fingerprint: string

  // 检索侧
  retrieval_metrics: Record<string, number>
  by_category: Record<string, any>
  per_query: any[]
  bad_cases: any[]
  bad_case_count: number

  // 生成侧（RAGAS 三指标）
  generation_metrics: {
    faithfulness: number
    answer_relevance: number
    answer_correctness: number
  }
  gen_by_category: Record<string, any>
  gen_per_query: any[]
  gen_bad_cases: any[]
  gen_bad_case_count: number
}

export interface EvalCompareResult {
  a: {
    id: number
    trigger_by: string | null
    metrics: Record<string, number>
    generation_metrics: Record<string, number>
    bad_case_count: number
    gen_bad_case_count: number
    config_fingerprint: string
    remark: string | null
    created_at: string
  }
  b: {
    id: number
    trigger_by: string | null
    metrics: Record<string, number>
    generation_metrics: Record<string, number>
    bad_case_count: number
    gen_bad_case_count: number
    config_fingerprint: string
    remark: string | null
    created_at: string
  }
  diff: Record<string, number>
}

/** 触发一次评测（阻塞约 2-4 分钟：检索侧 20-30s + 生成侧 50 条×并发 8 约 2-3min）。 */
export function runRagEval(options: { remark?: string; concurrency?: number } = {}) {
  const params = new URLSearchParams()
  if (options.concurrency != null) params.set('concurrency', String(options.concurrency))
  const query = params.toString()
  const suffix = query ? `?${query}` : ''
  const body: { remark?: string } = {}
  if (options.remark) body.remark = options.remark
  return request.post<any, EvalRunResult>(`/rag-eval/run${suffix}`, body, {
    timeout: 10 * 60 * 1000, // 10min，生成侧 50 条 LLM judge 较重
  })
}

/** Run the production Agent graph and inspect its SSE event outcomes. */
export function runAgentEval(options: { concurrency?: number; judge?: boolean } = {}) {
  const params = new URLSearchParams()
  if (options.concurrency != null) params.set('concurrency', String(options.concurrency))
  if (options.judge != null) params.set('judge', String(options.judge))
  const query = params.toString()
  const suffix = query ? `?${query}` : ''
  return request.post<any, any>(`/rag-eval/agent/run${suffix}`, {}, { timeout: 10 * 60 * 1000 })
}

/** 评测历史列表。 */
export function listRagEvalHistory(limit = 20) {
  return request.get<any, { items: EvalHistoryItem[]; total: number }>(
    `/rag-eval/history?limit=${limit}`,
  )
}

/** 单次评测详情。 */
export function getRagEvalDetail(id: number) {
  return request.get<any, EvalDetail>(`/rag-eval/history/${id}`)
}

export function rerunAgentEval(id: number) {
  return request.post<any, any>(`/rag-eval/history/${id}/rerun`, {}, { timeout: 10 * 60 * 1000 })
}

/** 对比两次评测。 */
export function compareRagEval(a: number, b: number) {
  return request.get<any, EvalCompareResult>(
    `/rag-eval/compare?id_a=${a}&id_b=${b}`,
  )
}
