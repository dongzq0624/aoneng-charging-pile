import request from './request'

export interface Ticket {
  id: string
  ticket_no: string
  type: string
  title: string
  desc: string
  status: string
  status_code: string
  priority: string
  assignee: string
  time: string
}

/** 工单中心相关接口（预留扩展入口） */
export const ticketApi = {
  list: (params?: Record<string, unknown>): Promise<Ticket[]> =>
    request.get('/tickets', { params }),
  create: (data: Record<string, unknown>) => request.post('/tickets', data),
  detail: (id: string | number) => request.get(`/tickets/${id}`),
  transfer: (id: string | number, data: Record<string, unknown>) =>
    request.post(`/tickets/${id}/transfer`, data)
}
