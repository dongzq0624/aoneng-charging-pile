<template>
  <div class="chat-page" :class="{ embedded: props.embedded }">
    <!-- 左侧会话列表（所有模式都显示，embedded 下自动切换紧凑样式） -->
    <div class="session-panel glass-card">
      <div class="panel-head">
        <el-input v-model="search" placeholder="搜索会话" :prefix-icon="Search" clearable />
        <el-button type="primary" :icon="Plus" circle :loading="creating" title="新建会话" @click="newSession" />
      </div>
      <el-scrollbar class="session-list">
        <div
          v-for="s in sessions"
          :key="s.id"
          class="session-item"
          :class="{ active: activeId === s.id }"
          @click="selectSession(s.id)"
        >
          <div class="session-title-row">
            <div class="session-title">{{ s.title }}</div>
            <el-popconfirm title="删除这个会话及其消息？" @confirm.stop="deleteSession(s.id)">
              <template #reference>
                <el-button
                  class="session-delete"
                  :icon="Delete"
                  text
                  circle
                  size="small"
                  title="删除会话"
                  @click.stop
                />
              </template>
            </el-popconfirm>
          </div>
          <div class="session-meta">
            <span>{{ s.time }}</span>
            <el-tag size="small" :type="s.resolved ? 'success' : 'warning'" effect="dark">
              {{ s.resolved ? '已解决' : '进行中' }}
            </el-tag>
          </div>
        </div>
      </el-scrollbar>
      <el-empty v-if="!sessionsLoading && !filteredSessions.length" description="暂无会话" :image-size="72" />
    </div>

    <!-- 右侧对话区 -->
    <div class="chat-panel glass-card">
      <div class="chat-head">
        <div>
          <div class="chat-title">{{ props.embedded ? activeSession?.title || '新对话' : (activeSession?.title || '会话中心') }}</div>
        </div>
        <div v-if="activeSession && !props.embedded" class="chat-head-actions">
          <el-button :icon="Plus" text @click="newSession">新会话</el-button>
          <el-button :icon="Delete" text @click="deleteSession(activeSession.id)">删除会话</el-button>
        </div>
      </div>

      <el-scrollbar
        v-if="activeSession"
        ref="scrollRef"
        class="message-area"
        v-loading="messagesLoading"
        @scroll="handleMessageScroll"
      >
        <el-empty v-if="!messagesLoading && !messages.length" description="发送消息，开始咨询" :image-size="96" />
        <div v-for="m in messages" :key="m.renderKey" class="msg-row" :class="[m.role, m.loading ? 'loading-row' : '']">
          <div class="avatar" :class="m.role">
            <el-icon v-if="m.role === 'user'"><User /></el-icon>
            <el-icon v-else><Cpu /></el-icon>
          </div>
          <div class="msg-body">
            <div class="bubble">
              <!-- Agent 执行链路（生产隐藏，保留数据供未来 debug 功能） -->
              <!--
              <div v-if="m.role === 'assistant'" class="agent-trace">
                <el-collapse>
                  <el-collapse-item title="Agent 执行链路" name="trace">
                    <div class="trace-node" v-for="(n, i) in m.trace" :key="i">
                      <span class="trace-dot" />{{ n }}
                    </div>
                  </el-collapse-item>
                </el-collapse>
              </div>
              -->
              <MarkdownContent
                v-if="m.role === 'assistant'"
                class="msg-text"
                :content="m.content || (m.loading ? '正在生成回复…' : '')"
              />
              <div v-else class="msg-text msg-plain">{{ m.content }}</div>
              <!-- 引用来源：保留，清晰展示检索依据 -->
              <div v-if="m.role === 'assistant' && m.citations?.length" class="citations">
                <span class="cite-label">引用来源：</span>
                <el-tag
                  v-for="c in m.citations"
                  :key="c"
                  size="small"
                  effect="plain"
                  class="cite-tag"
                >
                  {{ c }}
                </el-tag>
              </div>
            </div>
            <!-- 底部 meta：时间 + 操作按钮，hover 时显操作，豆包同款 -->
            <div class="msg-meta" :class="m.role">
              <span v-if="m.created_at && !m.loading" class="msg-time">{{ fmtTime(m.created_at) }}</span>
              <span v-else class="msg-time" />
              <div class="msg-actions">
                <el-tooltip content="复制" placement="top">
                  <el-button link class="act-btn" @click="copyMessage(m)">
                    <el-icon><DocumentCopy /></el-icon>
                  </el-button>
                </el-tooltip>
                <el-tooltip v-if="m.role === 'user'" content="重新发送" placement="top">
                  <el-button link class="act-btn" @click="resendUserMessage(m)">
                    <el-icon><Promotion /></el-icon>
                  </el-button>
                </el-tooltip>
                <el-tooltip content="删除" placement="top">
                  <el-button link class="act-btn danger" @click="deleteMessage(m)">
                    <el-icon><Delete /></el-icon>
                  </el-button>
                </el-tooltip>
              </div>
            </div>
          </div>
        </div>
      </el-scrollbar>
      <div v-else class="chat-empty">
        <!-- 炫酷 AI 欢迎页 -->
        <div class="welcome-hero">
          <div class="welcome-blob blob-1" />
          <div class="welcome-blob blob-2" />
          <div class="welcome-blob blob-3" />
          <div class="welcome-content">
            <div class="welcome-mascot">
              <div class="mascot-ring ring-1" />
              <div class="mascot-ring ring-2" />
              <div class="mascot-core">
                <el-icon :size="32"><Cpu /></el-icon>
              </div>
            </div>
            <div class="welcome-title">
              <span class="gradient-text">你好，我是奥能 AI 助手</span>
            </div>
            <div class="welcome-sub">我可以帮你做这些事 👇</div>
            <div class="suggest-grid">
              <div
                v-for="s in suggestions"
                :key="s.text"
                class="suggest-card"
                @click="fillInput(s.text)"
              >
                <el-icon :size="18" class="suggest-icon" :style="{ color: s.color }">
                  <component :is="s.icon" />
                </el-icon>
                <div class="suggest-text">{{ s.text }}</div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div v-if="activeSession" class="input-area">
        <el-input
          v-model="input"
          type="textarea"
          :rows="2"
          :placeholder="inputPlaceholder"
          resize="none"
          :disabled="sending || activeSession.status === 'closed'"
          @keydown.enter.exact.prevent="send"
        />
        <div class="composer-toolbar">
          <!-- 发送中 → 红色停止按钮；空闲 → 蓝色发送按钮 -->
          <el-button
            v-if="sending"
            type="danger"
            class="send-button"
            :icon="VideoPause"
            aria-label="停止生成"
            @click="stopSending"
          >
            停止
          </el-button>
          <el-button
            v-else
            type="primary"
            class="send-button"
            :icon="Promotion"
            :disabled="!input.trim() || activeSession.status === 'closed'"
            aria-label="发送消息"
            @click="send"
          >
            发送
          </el-button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, nextTick, watch, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search, Plus, User, Cpu, Promotion, Delete, DocumentCopy, VideoPause, QuestionFilled, Tickets, DataAnalysis, ShoppingCart } from '@element-plus/icons-vue'
import { chatApi, type ChatSession } from '@/api/chat'
import { createSSE } from '@/api/sse'
import MarkdownContent from '@/components/MarkdownContent.vue'
import { getDisplayCitations, stripInlineCitationText } from '@/utils/chatCitations'

/** embedded=true 时隐藏左侧会话列表，用于 FloatChat 悬浮入口 */
const props = withDefaults(defineProps<{ embedded?: boolean }>(), { embedded: false })
const emit = defineEmits<{
  (e: 'request-fullscreen'): void
  (e: 'close'): void
}>()

interface Msg {
  id: number
  renderKey: number
  role: 'user' | 'assistant'
  content: string
  rawContent?: string
  citations: string[]
  trace: string[]
  loading?: boolean
  created_at?: string
}

const sessions = ref<ChatSession[]>([])
const activeId = ref<number | null>(null)
const search = ref('')
const scrollRef = ref()
const followOutput = ref(true)
const sessionsLoading = ref(false)
const messagesLoading = ref(false)
const creating = ref(false)
const sending = ref(false)
const activeSession = computed(() => sessions.value.find((s) => s.id === activeId.value) || null)
const filteredSessions = computed(() => {
  const needle = search.value.trim().toLowerCase()
  return needle ? sessions.value.filter((s) => s.title.toLowerCase().includes(needle)) : sessions.value
})
const messages = ref<Msg[]>([])
const input = ref('')
const inputPlaceholder = '请输入问题，AI 会自动识别意图并路由到对应能力'

/** 欢迎页建议问题 — 点击自动填入输入框（无 activeSession 时会先自动新建会话） */
const suggestions = [
  { text: '交流桩常见故障有哪些？', icon: QuestionFilled, color: '#2563eb' },
  { text: '帮我生成一份 60kW 直流桩报价方案', icon: ShoppingCart, color: '#1e40af' },
  { text: '充电桩安装需要什么条件？', icon: Tickets, color: '#7c3aed' },
  { text: '对比一下 60kW 和 120kW 直流桩的参数', icon: DataAnalysis, color: '#f59e0b' }
]

function fillInput(text: string) {
  // 无 activeSession 时先自动创建，再发送
  if (!activeSession.value) {
    newSession().then(() => {
      input.value = text
      setTimeout(send, 100)
    })
  } else {
    input.value = text
  }
}
// Temporary keys cannot collide with persisted (positive) message IDs.
let msgId = -1
let abortCtrl: AbortController | null = null
let messageLoadVersion = 0
let streamFlushTimer: number | null = null
let pendingAssistantContent = ''
const STREAM_RENDER_INTERVAL_MS = 40

// Agent 执行链路节点 → 可读文案
const nodeLabel: Record<string, string> = {
  intent: '意图识别',
  retrieve: '检索召回',
  rerank: '重排过滤',
  generate: '回答合成',
  slot_filling: '补充信息',
  tool_call: '能力执行',
  human_confirm: '确认步骤'
}
const modeLabel: Record<string, string> = {
  knowledge_qa: '知识问答',
  install_eval: '安装评估',
  order_query: '订单查询',
  quote: '报价方案',
  transfer: '转人工'
}
function traceText(node: string, detail: any): string {
  const label = nodeLabel[node] || node
  if (node === 'intent') return `${label} → ${modeLabel[detail?.intent] || detail?.intent || ''}`
  if (node === 'retrieve') return `${label} → 召回 ${detail?.chunks ?? '?'} 条`
  if (node === 'rerank') return `${label} → ${detail?.passed ? '通过' : '未通过'}`
  if (node === 'generate') return `${label}（带引用）`
  if (node === 'slot_filling') {
    return detail?.complete ? `${label} → 已完成` : `${label} → 请补充 ${detail?.missing?.join('、') || '信息'}`
  }
  if (node === 'tool_call') return `${label} → ${detail?.tool || 'Agent 能力'}`
  return label
}

/** 时间格式化：当天 HH:mm，非当天 MM-DD HH:mm */
function fmtTime(iso?: string): string {
  if (!iso) return ''
  try {
    const d = new Date(iso)
    if (isNaN(d.getTime())) return ''
    const now = new Date()
    const isToday = d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate()
    const pad = (n: number) => String(n).padStart(2, '0')
    const hhmm = `${pad(d.getHours())}:${pad(d.getMinutes())}`
    return isToday ? hhmm : `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${hhmm}`
  } catch { return '' }
}

/** 复制消息内容到剪贴板 */
async function copyMessage(m: Msg) {
  try {
    await navigator.clipboard.writeText(m.content)
    ElMessage.success('已复制')
  } catch {
    // fallback
    const ta = document.createElement('textarea')
    ta.value = m.content
    document.body.appendChild(ta); ta.select()
    document.execCommand('copy')
    document.body.removeChild(ta)
    ElMessage.success('已复制')
  }
}

/** 删除单条消息（当前仅前端删 — 后端 ChatMessage 删接口暂未实现，做前端即时删除 + 提示） */
async function deleteMessage(m: Msg) {
  try {
    await ElMessageBox.confirm('确认删除这条消息？', '删除确认', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
  } catch { return }
  messages.value = messages.value.filter((x) => x.id !== m.id)
  ElMessage.success('已删除')
}

/** 重新发送（仅用户消息有效 — 把输入框替换为原内容并发送） */
function resendUserMessage(m: Msg) {
  input.value = m.content
  send()
}

function scrollBottom(force = false) {
  if (!force && !followOutput.value) return
  nextTick(() => {
    const wrap = scrollRef.value?.wrapRef
    if (!wrap) return
    requestAnimationFrame(() => {
      if (force || followOutput.value) wrap.scrollTop = wrap.scrollHeight
    })
  })
}

function handleMessageScroll() {
  const wrap = scrollRef.value?.wrapRef
  if (!wrap) return
  followOutput.value = wrap.scrollHeight - wrap.scrollTop - wrap.clientHeight < 96
}

function flushAssistantContent(assistant: Msg, immediate = false) {
  // Throttle, not debounce: continuous tokens must still paint every 40ms.
  if (!immediate && streamFlushTimer !== null) return
  if (streamFlushTimer !== null) window.clearTimeout(streamFlushTimer)
  streamFlushTimer = null
  const update = () => {
    if (pendingAssistantContent) {
      assistant.rawContent = (assistant.rawContent || '') + pendingAssistantContent
      assistant.content = stripInlineCitationText(assistant.rawContent)
      pendingAssistantContent = ''
      scrollBottom()
    }
  }
  if (immediate) update()
  else streamFlushTimer = window.setTimeout(() => {
    streamFlushTimer = null
    update()
  }, STREAM_RENDER_INTERVAL_MS)
}

function replaceAssistantContent(assistant: Msg, content: string) {
  if (streamFlushTimer !== null) window.clearTimeout(streamFlushTimer)
  streamFlushTimer = null
  pendingAssistantContent = ''
  assistant.rawContent = content
  assistant.content = content
}

async function loadSessions() {
  sessionsLoading.value = true
  try {
    const list = await chatApi.list()
    sessions.value = list
    if (list.length && activeId.value === null) {
      activeId.value = list[0].id
    } else if (activeId.value !== null && !list.some((s) => s.id === activeId.value)) {
      activeId.value = list[0]?.id ?? null
    }
  } catch {
    ElMessage.error('加载会话列表失败')
  } finally {
    sessionsLoading.value = false
  }
}

async function loadMessages(id: number) {
  const version = ++messageLoadVersion
  messagesLoading.value = true
  messages.value = []
  try {
    const list = await chatApi.messages(id)
    if (version !== messageLoadVersion || activeId.value !== id) return
    messages.value = list.map((m) => ({
      id: m.id,
      renderKey: m.id,
      role: m.role as 'user' | 'assistant',
      content: stripInlineCitationText(m.content || ''),
      citations: getDisplayCitations(m.citations, m.content || ''),
      trace: (m.trace || []).map((t: any) => typeof t === 'string' ? t : traceText(t.node, t.detail)),
      created_at: m.created_at
    }))
    followOutput.value = true
    scrollBottom(true)
  } catch {
    if (version === messageLoadVersion) ElMessage.error('加载消息失败')
  } finally {
    if (version === messageLoadVersion) messagesLoading.value = false
  }
}

watch(activeId, (id) => {
  abortCtrl?.abort()
  if (streamFlushTimer !== null) window.clearTimeout(streamFlushTimer)
  streamFlushTimer = null
  pendingAssistantContent = ''
  sending.value = false
  if (id != null) loadMessages(id)
  else {
    messageLoadVersion += 1
    messages.value = []
  }
})

function selectSession(id: number) {
  if (activeId.value !== id) activeId.value = id
}

async function newSession() {
  if (creating.value) return
  creating.value = true
  try {
    const session = await chatApi.create()
    sessions.value.unshift(session)
    activeId.value = session.id
  } catch {
    ElMessage.error('新建会话失败')
  } finally {
    creating.value = false
  }
}

async function deleteSession(id: number) {
  try {
    await chatApi.remove(id)
    sessions.value = sessions.value.filter((s) => s.id !== id)
    if (activeId.value === id) activeId.value = sessions.value[0]?.id ?? null
    ElMessage.success('会话已删除')
  } catch {
    ElMessage.error('删除会话失败')
  }
}

/** 停止正在进行的流式响应 — 已接收内容保留，不可断点续传 */
function stopSending() {
  if (!sending.value || !abortCtrl) return
  // 找到最后一条 loading 的 assistant 消息（就是当前正在流式输出的那条）
  const lastAssistant = [...messages.value].reverse().find((m) => m.role === 'assistant' && m.loading)
  abortCtrl.abort()
  abortCtrl = null
  // flush 剩余缓冲到 lastAssistant（如果还有 pending token 没渲染）
  if (lastAssistant) {
    flushAssistantContent(lastAssistant, true)
    lastAssistant.loading = false
    // 已接收内容完整保留在 lastAssistant.content 里，不截断
  }
  sending.value = false
  ElMessage.info('已停止，部分回复已保留')
}

async function send() {
  const text = input.value.trim()
  if (!text || !activeSession.value || sending.value) return
  if (text.length > 8000) {
    ElMessage.warning('消息不能超过 8000 个字符')
    return
  }
  sending.value = true
  const requestController = new AbortController()
  const requestSessionId = activeSession.value.id
  abortCtrl = requestController

  const userKey = msgId--
  messages.value.push({ id: userKey, renderKey: userKey, role: 'user', content: text, citations: [], trace: [] })
  const userMessage = messages.value[messages.value.length - 1]
  input.value = ''
  followOutput.value = true
  scrollBottom(true)

  // push 后从数组取回响应式代理引用，后续对 assistant 的改动才能触发渲染
  const assistantKey = msgId--
  const assistantIdx = messages.value.push({
    id: assistantKey,
    renderKey: assistantKey,
    role: 'assistant',
    content: '',
    citations: [],
    trace: [],
    loading: true
  }) - 1
  const assistant = messages.value[assistantIdx]

  try {
    await createSSE({
      url: '/api/chat/stream',
      body: { content: text, session_id: requestSessionId, stream: true },
      signal: requestController.signal,
      onMessage({ event, data }) {
        if (requestController.signal.aborted) return
        const d = data as any
        if (event === 'start') {
          if (typeof d.user_message_id === 'number') userMessage.id = d.user_message_id
        } else if (event === 'agent_trace') {
          assistant.trace.push(traceText(d.node, d.detail))
        } else if (event === 'token') {
          pendingAssistantContent += String(d.delta || '')
          flushAssistantContent(assistant)
        } else if (event === 'citations') {
          assistant.citations = getDisplayCitations(d.citations, assistant.rawContent || '')
        } else if (event === 'done') {
          if (typeof d.assistant_message_id === 'number') assistant.id = d.assistant_message_id
          flushAssistantContent(assistant, true)
          // Citations may arrive before the final throttled token flush.
          assistant.citations = getDisplayCitations(d.citations || assistant.citations, assistant.rawContent || '')
          // done 携带完整 trace，覆盖以保证链路完整
          if (Array.isArray(d.trace) && d.trace.length) {
            assistant.trace = d.trace.map((t: any) => traceText(t.node, t.detail))
          }
          assistant.loading = false
          scrollBottom()
        } else if (event === 'error') {
          replaceAssistantContent(assistant, d.message || '客服暂时无法回复，请稍后重试')
          assistant.loading = false
        }
      },
      onError(err) {
        if (!requestController.signal.aborted) ElMessage.error('对话流异常中断')
        console.error('[chat SSE]', err)
        throw err
      }
    })
    // The persisted IDs arrive in start/done. Keep the in-memory thread in place
    // so a user reading older messages is not pulled to the bottom by a reload.
    if (activeId.value === requestSessionId) await loadSessions()
  } catch {
    if (!requestController.signal.aborted) {
      flushAssistantContent(assistant, true)
      assistant.loading = false
      replaceAssistantContent(assistant, '发送失败，请检查网络后重试。')
      ElMessage.error('发送失败')
    }
  } finally {
    if (abortCtrl === requestController) {
      flushAssistantContent(assistant, true)
      assistant.loading = false
      sending.value = false
    }
  }
}

onMounted(() => {
  loadSessions()
})

onBeforeUnmount(() => {
  abortCtrl?.abort()
  if (streamFlushTimer !== null) window.clearTimeout(streamFlushTimer)
  streamFlushTimer = null
  pendingAssistantContent = ''
})
</script>

<style lang="scss" scoped>
.chat-page {
  display: grid;
  grid-template-columns: 280px 1fr;
  gap: 16px;
  height: 100%;

  // embedded = 弹窗内嵌模式：会话列放宽 + 轻量面板感
  &.embedded {
    grid-template-columns: 260px 1fr;
    gap: 12px;

    .session-panel {
      padding: 0;
      background: rgba(0, 0, 0, 0.025) !important;
      border: 1px solid rgba(0, 0, 0, 0.05) !important;
      border-radius: 12px !important;
      box-shadow: none !important;
      backdrop-filter: none !important;
    }
    html.dark & .session-panel {
      background: rgba(255, 255, 255, 0.03) !important;
      border-color: rgba(255, 255, 255, 0.06) !important;
    }

    .panel-head {
      padding: 12px 12px 10px;
      gap: 8px;
      border-bottom: 1px solid rgba(0, 0, 0, 0.05);
    }
    html.dark & .panel-head { border-bottom-color: rgba(255, 255, 255, 0.06); }

    .session-list { padding: 6px; }
    .session-item { padding: 10px 10px; margin-bottom: 4px; border-radius: 8px; }
    .session-item .session-title { font-size: 13px; margin-bottom: 4px; }
    .session-item .session-meta { font-size: 11px; }

    .chat-panel {
      background: transparent !important;
      border: none !important;
      backdrop-filter: none !important;
      box-shadow: none !important;
      padding: 0;
    }
    .chat-head { padding: 12px 16px; }
    .chat-head .chat-title { font-size: 15px; }
    .message-area { padding: 16px; }
    .input-area { margin: 10px; padding: 10px 12px 12px; border-radius: 16px; }
  }
}
.session-panel,
.chat-panel {
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.panel-head {
  display: flex;
  gap: 8px;
  padding: 14px;
}
html.dark .panel-head { border-bottom: 1px solid rgba(37, 99, 235, 0.15); }
html:not(.dark) .panel-head { border-bottom: 1px solid #e5e7eb; }

.session-list { flex: 1; padding: 8px; }
.session-item {
  padding: 12px;
  border-radius: 10px;
  cursor: pointer;
  margin-bottom: 6px;
  transition: all 0.2s;
  border: 1px solid transparent;
  &:hover { background: rgba(37, 99, 235, 0.06); }
  &.active {
    background: linear-gradient(90deg, rgba(37, 99, 235, 0.18), transparent);
    border-color: rgba(37, 99, 235, 0.35);
  }
  .session-title {
    font-size: 14px; margin-bottom: 6px;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  .session-meta {
    display: flex; justify-content: space-between; align-items: center;
    font-size: 11px;
  }
}
html.dark .session-item {
  .session-title { color: #e6f1ff; }
  .session-meta { color: #6b7a99; }
}
html:not(.dark) .session-item {
  .session-title { color: #1f2937; }
  .session-meta { color: #94a3b8; }
}
.session-title-row { display: flex; align-items: center; gap: 4px; }
.session-title-row .session-title { flex: 1; min-width: 0; }
.session-delete { flex: 0 0 28px; width: 28px; height: 28px; opacity: 0; }
html.dark .session-delete { color: #6b7a99; }
html:not(.dark) .session-delete { color: #94a3b8; }
.session-item:hover .session-delete,
.session-item.active .session-delete { opacity: 1; }
.chat-empty { flex: 1; display: flex; overflow: hidden; position: relative; }

// ============= 炫酷欢迎页 =============
.welcome-hero {
  flex: 1;
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  background:
    radial-gradient(ellipse at 30% 20%, rgba(37, 99, 235, 0.06), transparent 50%),
    radial-gradient(ellipse at 70% 80%, rgba(99, 102, 241, 0.06), transparent 50%);
}
html.dark .welcome-hero {
  background:
    radial-gradient(ellipse at 30% 20%, rgba(37, 99, 235, 0.1), transparent 50%),
    radial-gradient(ellipse at 70% 80%, rgba(99, 102, 241, 0.1), transparent 50%);
}

// 浮动渐变 blob
.welcome-blob {
  position: absolute;
  border-radius: 50%;
  filter: blur(60px);
  opacity: 0.5;
  pointer-events: none;

  &.blob-1 {
    width: 280px; height: 280px;
    background: radial-gradient(circle, #1e40af, transparent 70%);
    top: 10%; left: 8%;
    animation: float-blob 12s ease-in-out infinite;
  }
  &.blob-2 {
    width: 240px; height: 240px;
    background: radial-gradient(circle, #2563eb, transparent 70%);
    bottom: 5%; right: 10%;
    animation: float-blob 14s ease-in-out infinite reverse;
  }
  &.blob-3 {
    width: 180px; height: 180px;
    background: radial-gradient(circle, #7c3aed, transparent 70%);
    top: 50%; left: 60%;
    animation: float-blob 10s ease-in-out infinite;
  }
}
html.dark .welcome-blob { opacity: 0.35; }

@keyframes float-blob {
  0%, 100% { transform: translate(0, 0) scale(1); }
  33% { transform: translate(30px, -20px) scale(1.1); }
  66% { transform: translate(-20px, 25px) scale(0.95); }
}

.welcome-content {
  position: relative;
  z-index: 2;
  text-align: center;
  padding: 20px;
  max-width: 520px;
}

// AI 吉祥物（环形脉冲 + 中心图标）
.welcome-mascot {
  position: relative;
  width: 96px;
  height: 96px;
  margin: 0 auto 20px;
  display: flex;
  align-items: center;
  justify-content: center;

  .mascot-ring {
    position: absolute;
    border-radius: 50%;
    border: 2px solid rgba(37, 99, 235, 0.3);

    &.ring-1 {
      width: 96px; height: 96px;
      animation: ring-pulse 3s ease-out infinite;
    }
    &.ring-2 {
      width: 96px; height: 96px;
      animation: ring-pulse 3s ease-out infinite 1.5s;
    }
  }

  .mascot-core {
    width: 56px; height: 56px;
    border-radius: 16px;
    background: linear-gradient(135deg, #1e40af, #2563eb);
    color: #fff;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow:
      0 8px 24px rgba(37, 99, 235, 0.4),
      0 0 0 4px rgba(255,255,255,0.9);
    animation: core-float 4s ease-in-out infinite;
  }
}
html.dark .welcome-mascot .mascot-core {
  box-shadow: 0 8px 24px rgba(37, 99, 235, 0.5), 0 0 0 4px rgba(15, 23, 42, 0.9);
}

@keyframes ring-pulse {
  0% { transform: scale(0.8); opacity: 0.8; }
  100% { transform: scale(1.6); opacity: 0; }
}
@keyframes core-float {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-6px); }
}

.welcome-title {
  font-size: 20px;
  font-weight: 700;
  margin-bottom: 8px;

  .gradient-text {
    background: linear-gradient(135deg, #1e40af, #2563eb, #7c3aed);
    -webkit-background-clip: text;
    background-clip: text;
    -webkit-text-fill-color: transparent;
    background-size: 200% 100%;
    animation: gradient-shift 4s ease infinite;
  }
}
html.dark .welcome-title .gradient-text {
  background: linear-gradient(135deg, #3b82f6, #60a5fa, #a78bfa);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
  background-size: 200% 100%;
  animation: gradient-shift 4s ease infinite;
}

@keyframes gradient-shift {
  0%, 100% { background-position: 0% 50%; }
  50% { background-position: 100% 50%; }
}

.welcome-sub {
  font-size: 13px;
  color: #94a3b8;
  margin-bottom: 20px;
}
html.dark .welcome-sub { color: #6b7a99; }

// 建议问题卡片
.suggest-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  max-width: 440px;
  margin: 0 auto;
}

.suggest-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  border-radius: 12px;
  cursor: pointer;
  transition: all 0.25s ease;
  text-align: left;
  border: 1px solid transparent;
  background: rgba(255, 255, 255, 0.7);
  backdrop-filter: blur(8px);

  .suggest-icon {
    flex-shrink: 0;
    width: 32px; height: 32px;
    border-radius: 8px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: rgba(0, 0, 0, 0.04);
  }
  .suggest-text {
    font-size: 12.5px;
    font-weight: 500;
    line-height: 1.4;
    color: #374151;
  }

  &:hover {
    transform: translateY(-2px);
    border-color: rgba(37, 99, 235, 0.4);
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.08);
    background: #fff;
  }

  &:active { transform: translateY(0); }
}
html.dark .suggest-card {
  background: rgba(255, 255, 255, 0.04);
  border-color: rgba(255, 255, 255, 0.06);
  .suggest-icon { background: rgba(255, 255, 255, 0.06); }
  .suggest-text { color: #cbd5e1; }

  &:hover {
    background: rgba(255, 255, 255, 0.08);
    border-color: rgba(37, 99, 235, 0.4);
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.4);
  }
}

@media (max-width: 520px) {
  .suggest-grid { grid-template-columns: 1fr; }
}

.chat-head {
  display: flex; justify-content: space-between; align-items: center;
  padding: 14px 18px;
  .chat-title { font-size: 16px; font-weight: 600; }
  .chat-head-actions { display: flex; gap: 4px; }
  .chat-sub {
    display: flex; align-items: center; gap: 6px;
    margin-top: 4px; font-size: 12px;
    .dot {
      width: 7px; height: 7px; border-radius: 50%;
      background: #1e40af;
      box-shadow: 0 0 8px #1e40af;
      animation: pulseGlow 2s infinite;
    }
  }
}
html.dark .chat-head {
  border-bottom: 1px solid rgba(37, 99, 235, 0.15);
  .chat-title { color: #e6f1ff; }
  .chat-sub { color: #6b7a99; }
}
html:not(.dark) .chat-head {
  border-bottom: 1px solid #e5e7eb;
  .chat-title { color: #1f2937; }
  .chat-sub { color: #94a3b8; }
}

.message-area { flex: 1; padding: 18px; min-height: 0; }
.msg-row {
  display: flex; gap: 10px; margin-bottom: 18px;
  &.user { flex-direction: row-reverse; }
  .avatar {
    width: 36px; height: 36px; border-radius: 10px;
    display: flex; align-items: center; justify-content: center; flex-shrink: 0;
    color: #fff; font-size: 13px;
    &.user { background: linear-gradient(135deg, #2563eb, #3b82f6); }
    &.assistant { background: linear-gradient(135deg, #1e40af, #1e3a8a); }
  }
  .msg-body { max-width: 72%; min-width: 0; }
  .bubble {
    padding: 12px 16px; border-radius: 12px; line-height: 1.7; font-size: 14px;
    :deep(p) { margin-bottom: 6px; }
    :deep(ol) { padding-left: 20px; }
    .msg-text { min-width: 0; }
    .msg-plain { white-space: pre-wrap; overflow-wrap: anywhere; }
  }
  /* 豆包风格：bubble 下方左对齐（assistant）/ 右对齐（user）时间 + hover 显操作按钮 */
  .msg-meta {
    display: flex; align-items: center; gap: 8px;
    margin-top: 6px; padding: 0 4px;
    opacity: 0; transition: opacity 0.18s ease;
    &.user { flex-direction: row-reverse; }
  }
  &:hover .msg-meta { opacity: 1; }
  /* loading 中的新消息也隐藏 meta */
  &.loading-row .msg-meta { opacity: 0 !important; }
  .msg-time {
    font-size: 11px; color: #9aa5b8; flex-shrink: 0;
  }
  html:not(.dark) .msg-time { color: #94a3b8; }
  .msg-actions { display: flex; align-items: center; gap: 2px; }
  .act-btn {
    padding: 2px 4px !important; font-size: 12px; height: 22px;
    border-radius: 6px; color: #9aa5b8;
    &:hover { color: #fff; background: rgba(99, 102, 241, 0.25); }
    &.danger:hover { color: #fff; background: rgba(239, 68, 68, 0.3); }
  }
  html:not(.dark) .act-btn {
    color: #94a3b8;
    &:hover { color: #2563eb; background: rgba(99, 102, 241, 0.08); }
    &.danger:hover { color: #dc2626; background: rgba(239, 68, 68, 0.08); }
  }
}
html.dark .msg-row .bubble { color: #a9b8d4; }
html:not(.dark) .msg-row .bubble { color: #374151; }
.msg-row.user .bubble {
  background: rgba(99, 102, 241, 0.15);
  border: 1px solid rgba(99, 102, 241, 0.3);
}
.msg-row.assistant .bubble {
  background: rgba(37, 99, 235, 0.08);
  border: 1px solid rgba(37, 99, 235, 0.25);
}

.agent-trace {
  margin-bottom: 10px;
  :deep(.el-collapse) { border: none; background: transparent; }
  :deep(.el-collapse-item__header) {
    font-size: 12px;
    border-bottom: 1px dashed rgba(37, 99, 235, 0.2);
  }
  .trace-node {
    font-size: 12px; padding: 3px 0;
    display: flex; align-items: center; gap: 6px;
    .trace-dot { width: 6px; height: 6px; border-radius: 50%; background: #1e40af; }
  }
}
html.dark .agent-trace {
  :deep(.el-collapse-item__header), .trace-node { color: #6b7a99; }
}
html:not(.dark) .agent-trace {
  :deep(.el-collapse-item__header), .trace-node { color: #94a3b8; }
}

.citations {
  margin-top: 10px;
  display: flex; flex-wrap: wrap; align-items: center; gap: 6px;
  .cite-label { font-size: 12px; }
}
html.dark .citations .cite-label { color: #6b7a99; }
html:not(.dark) .citations .cite-label { color: #94a3b8; }

.input-area {
  margin: 12px 16px 16px;
  padding: 10px 14px 12px;
  border-radius: 18px;
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
  :deep(.el-textarea__inner) {
    padding: 6px 4px 10px; border: 0; background: transparent;
    box-shadow: none; font-size: 15px;
  }
  .input-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 8px; }
}
html.dark .input-area {
  border: 1px solid rgba(140, 150, 170, 0.3);
  background: rgba(255, 255, 255, 0.035);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.08);
  &:focus-within {
    border-color: rgba(99, 102, 241, 0.48);
    box-shadow: 0 8px 28px rgba(99, 102, 241, 0.1);
  }
}
html:not(.dark) .input-area {
  border: 1px solid #e5e7eb;
  background: #ffffff;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  &:focus-within {
    border-color: rgba(37, 99, 235, 0.5);
    box-shadow: 0 4px 16px rgba(37, 99, 235, 0.12);
  }
}

.composer-toolbar {
  display: flex; align-items: center; justify-content: space-between;
  gap: 12px; min-height: 42px;
}
.mode-options { flex: 1; min-width: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.mode-option {
  display: inline-flex; min-height: 44px;
  align-items: center; justify-content: center; gap: 7px;
  padding: 0 13px; white-space: nowrap;
  border-radius: 999px;
  background: transparent;
  font: inherit; font-size: 13px; cursor: pointer;
  transition: color 0.18s ease, background-color 0.18s ease, border-color 0.18s ease;
  &:hover:not(:disabled) { color: #2563eb; }
  &.selected {
    border-color: rgba(99, 102, 241, 0.5);
    background: rgba(99, 102, 241, 0.1);
    color: #2563eb;
  }
  &:focus-visible { outline: 2px solid #2563eb; outline-offset: 2px; }
  &:disabled { cursor: not-allowed; opacity: 0.55; }
}
html.dark .mode-option {
  border: 1px solid rgba(140, 150, 170, 0.28);
  color: #a9b8d4;
}
html:not(.dark) .mode-option {
  border: 1px solid #d1d5db;
  color: #475569;
  &:hover:not(:disabled) { border-color: #2563eb; }
}

.send-button { min-height: 40px; border-radius: 999px; }

@media (max-width: 768px) {
  .chat-page {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: minmax(150px, 28%) minmax(0, 1fr);
  }
  .input-area { margin: 10px; padding: 8px 10px 10px; }
  .composer-toolbar { align-items: flex-end; flex-wrap: wrap; }
  .mode-options { gap: 6px; }
  .mode-option { min-height: 44px; padding: 0 10px; font-size: 12px; }
}
</style>
