import { fetchEventSource } from '@microsoft/fetch-event-source'
import { getToken } from '@/utils/auth'

/** 单条 SSE 事件：event 为事件名（start / agent_trace / token / citations / done 等），data 为已解析的载荷 */
export interface SSEMessage {
  event: string
  data: unknown
}

export interface SSERequestOptions {
  url: string
  body?: Record<string, unknown>
  onMessage: (msg: SSEMessage) => void
  onError?: (err: unknown) => void
  onClose?: () => void
  signal?: AbortSignal
}

/**
 * SSE 流式请求封装（基于 fetch-event-source，支持自定义 header / 断线重连）
 * 用于 AI 对话流式输出、Agent 执行链路推送
 */
export function createSSE(opts: SSERequestOptions): Promise<void> {
  return fetchEventSource(opts.url, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${getToken()}`
    },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
    signal: opts.signal,
    openWhenHidden: true,
    async onopen(response) {
      if (response.ok && response.headers.get('content-type')?.includes('text/event-stream')) {
        return
      }
      throw new Error(`SSE 连接失败：${response.status}`)
    },
    onmessage(ev) {
      if (!ev.data) return
      let data: unknown
      try {
        data = JSON.parse(ev.data)
      } catch {
        data = ev.data
      }
      opts.onMessage({ event: ev.event, data })
    },
    onerror(err) {
      opts.onError?.(err)
    },
    onclose() {
      opts.onClose?.()
    }
  })
}
