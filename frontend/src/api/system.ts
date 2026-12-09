import request from './request'

export interface SystemConfig {
  model: string
  embedding: string
  reranker: string
  rejectThreshold: number
  topK: number
  hybrid: boolean
  rerank: boolean
}

export interface Prompt {
  id: number
  key: string
  name: string
  version: number
  content: string
  description: string
  updatedAt: string
  is_active: boolean
  gray_percent: number
}

export interface ApiLog {
  id: number
  username: string
  method: string
  url: string
  requestTime: string
  durationMs: number
  result: string
  operationType: string
  statusCode: number
  errorMessage: string
  detail: Record<string, unknown>
}

export interface ApiLogPage {
  items: ApiLog[]
  total: number
}

/** 系统设置相关接口（提示词、配置、权限，预留扩展入口） */
export const systemApi = {
  promptList: (): Promise<Prompt[]> => request.get('/system/prompts'),
  promptSave: (data: Record<string, unknown>): Promise<Prompt> =>
    request.post('/system/prompts', data),
  configGet: (): Promise<SystemConfig> => request.get('/system/config'),
  configSave: (data: Record<string, unknown>): Promise<SystemConfig> =>
    request.post('/system/config', data),
  userList: (params?: { dept_id?: number; role?: string }) =>
    request.get('/rbac/users', { params }),
  apiLogs: (params: { page: number; page_size: number }): Promise<ApiLogPage> =>
    request.get('/system/logs', { params }),
  apiLogDetail: (id: number): Promise<ApiLog> => request.get(`/system/logs/${id}`)
}
