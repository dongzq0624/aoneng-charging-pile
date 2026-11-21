import { defineStore } from 'pinia'
import { ref } from 'vue'

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  citations?: Array<{ doc: string; chunk: string }>
  trace?: unknown[]
  loading?: boolean
}

/** 会话 Store（预留业务扩展） */
export const useChatStore = defineStore('chat', () => {
  const sessionId = ref('')
  const messages = ref<ChatMessage[]>([])
  const streaming = ref(false)

  function setSession(id: string) {
    sessionId.value = id
  }
  function pushMessage(msg: ChatMessage) {
    messages.value.push(msg)
  }
  function reset() {
    messages.value = []
    streaming.value = false
  }

  return { sessionId, messages, streaming, setSession, pushMessage, reset }
})
