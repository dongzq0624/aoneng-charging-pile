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
  artifacts?: any[]   // Agent 结构化产物（报价单卡片等）
  created_at?: string
}

export type ChatMode = 'knowledge_qa' | 'install_eval' | 'order_query' | 'quote'

/** 会话与消息接口 */
export const chatApi = {
  /** 获取会话列表 */
  list: (params?: Record<string, unknown>): Promise<ChatSession[]> =>
    request.get('/chat/sessions', { params }),
  /** 创建一个空会话 */
  create: (title = '新会话'): Promise<ChatSession> =>
    request.post('/chat/sessions', { title }),
  /** 删除会话及其消息 */
  remove: (sessionId: number): Promise<void> =>
    request.delete(`/chat/sessions/${sessionId}`),
  /** 获取会话消息 */
  messages: (sessionId: number | string): Promise<ChatMessage[]> =>
    request.get(`/chat/sessions/${sessionId}/messages`),
  /** 上报消息反馈 */
  feedback: (data: { message_id: number; rating: 'up' | 'down'; comment?: string }) =>
    request.post('/chat/feedback', data)
}
