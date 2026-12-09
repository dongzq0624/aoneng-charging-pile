import request from './request'

/** 工单类型（与后端 Ticket.type 对齐） */
export type TicketType = 'install' | 'after_sales' | 'complaint'
/** 工单优先级 */
export type TicketPriority = 'low' | 'normal' | 'high' | 'urgent'
/** 工单状态（与后端 Ticket.status 对齐 + STATUS_TRANSITIONS 状态机） */
export type TicketStatus = 'pending' | 'processing' | 'resolved' | 'closed'

export interface TicketUser { id: number; name: string; role: string }

export interface TicketOut {
  id: number
  ticket_no: string
  type: TicketType
  type_label: string
  title: string
  description?: string
  status: TicketStatus
  status_label: string
  priority: TicketPriority
  handler?: TicketUser | null
  contact: string
  location: string
  device_info: string
  closed_by_id?: number | null
  extra?: Record<string, unknown> | null
  created_at: string
  updated_at: string
}

export interface TicketCommentOut {
  id: number
  content: string
  kind: 'reply' | 'note'
  user?: TicketUser | null
  created_at: string
}

export interface TicketAttachmentOut {
  id: number
  filename: string
  content_type: string
  size_bytes: number
  url: string
  uploader?: TicketUser | null
  created_at: string
}

export interface TicketLogOut {
  id: number
  action: string
  detail?: Record<string, unknown> | null
  note: string
  operator?: TicketUser | null
  created_at: string
}

export interface TicketDetail extends TicketOut {
  comments: TicketCommentOut[]
  attachments: TicketAttachmentOut[]
  logs: TicketLogOut[]
}

export interface TicketListResponse {
  total: number
  page: number
  size: number
  items: TicketOut[]
}

export interface TicketStats {
  pending: number
  processing: number
  resolved: number
  closed: number
  total: number
  mine_pending: number
  mine_processing: number
  mine_resolved: number
}

// ===== 请求 =====

export interface TicketCreatePayload {
  type?: TicketType
  title: string
  description?: string
  priority?: TicketPriority
  contact?: string
  location?: string
  device_info?: string
  handler_id?: number | null
  extra?: Record<string, unknown> | null
}

export interface TicketUpdatePayload {
  title?: string
  description?: string
  priority?: TicketPriority
  contact?: string
  location?: string
  device_info?: string
  handler_id?: number | null
}

export interface TicketStatusPayload {
  target_status: TicketStatus
  note?: string
}

export interface TicketAssignPayload {
  handler_id: number | null
  note?: string
}

export interface TicketCommentPayload {
  content: string
  kind?: 'reply' | 'note'
}

export interface TicketListParams {
  page?: number
  size?: number
  status?: TicketStatus | null
  type?: TicketType | null
  priority?: TicketPriority | null
  handler_id?: number | null
  keyword?: string | null
}

// ===== API =====

export const ticketApi = {
  /** 列表（分页 + 筛选） */
  list: (params: TicketListParams = {}): Promise<TicketListResponse> =>
    request.get('/tickets', { params }),
  /** 看板统计 */
  stats: (): Promise<TicketStats> =>
    request.get('/tickets/stats'),
  /** 创建 */
  create: (data: TicketCreatePayload): Promise<TicketOut> =>
    request.post('/tickets', data),
  /** 详情（含评论/附件/日志） */
  detail: (ticketNo: string): Promise<TicketDetail> =>
    request.get(`/tickets/${ticketNo}`),
  /** 编辑（只能改业务字段，状态流转用 status） */
  update: (ticketNo: string, data: TicketUpdatePayload): Promise<TicketOut> =>
    request.put(`/tickets/${ticketNo}`, data),
  /** 删除（仅 admin） */
  delete: (ticketNo: string): Promise<void> =>
    request.delete(`/tickets/${ticketNo}`),
  /** 状态流转（接单/解决/关闭/重开） */
  changeStatus: (ticketNo: string, data: TicketStatusPayload): Promise<TicketOut> =>
    request.post(`/tickets/${ticketNo}/status`, data),
  /** 转派/分配处理人 */
  assign: (ticketNo: string, data: TicketAssignPayload): Promise<TicketOut> =>
    request.post(`/tickets/${ticketNo}/assign`, data),

  // -- 评论 --
  addComment: (ticketNo: string, data: TicketCommentPayload): Promise<TicketCommentOut> =>
    request.post(`/tickets/${ticketNo}/comments`, data),
  deleteComment: (commentId: number): Promise<void> =>
    request.delete(`/tickets/comments/${commentId}`),

  // -- 附件（上传走 FormData） --
  uploadAttachment: (ticketNo: string, file: File, commentId?: number | null): Promise<TicketAttachmentOut> => {
    const fd = new FormData()
    fd.append('file', file)
    if (commentId) fd.append('comment_id', String(commentId))
    return request.post(`/tickets/${ticketNo}/attachments`, fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  deleteAttachment: (attId: number): Promise<void> =>
    request.delete(`/tickets/attachments/${attId}`),

  // -- 操作日志 --
  logs: (ticketNo: string): Promise<TicketLogOut[]> =>
    request.get(`/tickets/${ticketNo}/logs`),
}
