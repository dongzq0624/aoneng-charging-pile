import request from './request'

export interface Quote {
  id: number
  no: string
  status: string
  status_code: string
  customer: string
  config: string[]
  amount: number
  date: string
}

/** 报价中心相关接口（预留扩展入口） */
export const quoteApi = {
  generate: (data: Record<string, unknown>) => request.post('/quote/generate', data),
  list: (params?: Record<string, unknown>): Promise<Quote[]> =>
    request.get('/quote/list', { params }),
  detail: (id: string | number) => request.get(`/quote/${id}`),
  exportPdf: (id: string | number) =>
    request.get(`/quote/${id}/export`, { responseType: 'blob' })
}
