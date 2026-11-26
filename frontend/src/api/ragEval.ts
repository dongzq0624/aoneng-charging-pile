import request from './request'

/** RAG 评测中心 API 封装。 */

export interface EvalRunResult {
  id: number
  total_queries: number
  metrics: Record<string, number>
  bad_case_count: number
  bad_cases: any[]
  config_fingerprint: string
  remark: string | null
  created_at: string
}

export interface EvalHistoryItem {
  id: number
  trigger_by: string | null
  total_queries: number
  recall_at_1: number
  recall_at_3: number
  recall_at_5: number
  mrr: number
  bad_case_count: number
  config_fingerprint: string
  remark: string | null
  created_at: string
}

export interface EvalDetail extends EvalRunResult {
  by_category: Record<string, any>
  per_query: any[]
}

export interface EvalCompareResult {
  a: Omit<EvalRunResult, 'bad_cases'>
  b: Omit<EvalRunResult, 'bad_cases'>
  diff: Record<string, number>
}

/** 触发一次评测（同步阻塞约 15-30s）。 */
export function runRagEval(remark?: string) {
  const body: { remark?: string } = {}
  if (remark) body.remark = remark
  return request.post<any, EvalRunResult>('/rag-eval/run', body)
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

/** 对比两次评测。 */
export function compareRagEval(a: number, b: number) {
  return request.get<any, EvalCompareResult>(
    `/rag-eval/compare?id_a=${a}&id_b=${b}`,
  )
}
