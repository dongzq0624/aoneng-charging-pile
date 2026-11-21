import request from './request'

export interface ChatSession {
  id: number
  title: string
  time: string
  resolved: boolean
  status: string
}

export interface ChatMessage {
  id: number
  role: 'user' | 'assistant' | string
  content: string
  citations: string[]
  trace: string[]
}

/** 会话相关接口（预留扩展入口） */
export const chatApi = {
  /** 获取会话列表 */
  list: (params?: Record<string, unknown>): Promise<ChatSession[]> =>
    request.get('/chat/sessions', { params }),
  /** 获取会话消息 */
  messages: (sessionId: number | string): Promise<ChatMessage[]> =>
    request.get(`/chat/sessions/${sessionId}/messages`),
  /** 上报消息反馈 */
  feedback: (data: { messageId: string; rating: 'up' | 'down'; comment?: string }) =>
    request.post('/chat/feedback', data)
}
