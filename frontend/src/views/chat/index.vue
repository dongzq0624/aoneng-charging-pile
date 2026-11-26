<template>
  <div class="chat-page">
    <!-- 左侧会话列表 -->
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
          <div class="chat-title">{{ activeSession?.title || '会话中心' }}</div>
          <div class="chat-sub">
            <el-tag size="small" effect="dark" type="success">AI 坐席在线</el-tag>
            <span class="dot" />
            <span>DeepSeek · RAG 增强</span>
          </div>
        </div>
        <el-button v-if="activeSession" :icon="Delete" text @click="deleteSession(activeSession.id)">删除会话</el-button>
      </div>

      <el-scrollbar
        v-if="activeSession"
        ref="scrollRef"
        class="message-area"
        v-loading="messagesLoading"
        @scroll="handleMessageScroll"
      >
        <el-empty v-if="!messagesLoading && !messages.length" description="发送消息，开始咨询" :image-size="96" />
        <div v-for="m in messages" :key="m.renderKey" class="msg-row" :class="m.role">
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
          </div>
        </div>
      </el-scrollbar>
      <div v-else class="chat-empty">
        <el-empty description="选择一个会话，或新建会话开始咨询" :image-size="110">
          <el-button type="primary" :icon="Plus" :loading="creating" @click="newSession">新建会话</el-button>
        </el-empty>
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
          <div class="mode-options" role="group" aria-label="选择本条消息的助手能力">
            <button
              v-for="option in modeOptions"
              :key="option.value"
              type="button"
              class="mode-option"
              :class="{ selected: selectedMode === option.value }"
              :aria-pressed="selectedMode === option.value"
              :disabled="sending || activeSession.status === 'closed'"
              @click="selectedMode = option.value"
            >
              <el-icon><component :is="option.icon" /></el-icon>
              <span>{{ option.label }}</span>
            </button>
          </div>
          <el-button
            type="primary"
            class="send-button"
            :icon="Promotion"
            :loading="sending"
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
import { ElMessage } from 'element-plus'
import { Search, Plus, User, Cpu, Promotion, Delete, ChatDotRound, Van, Money, Connection, Service } from '@element-plus/icons-vue'
import { chatApi, type ChatSession, type ChatMode } from '@/api/chat'
import { createSSE } from '@/api/sse'
import MarkdownContent from '@/components/MarkdownContent.vue'
import { getDisplayCitations, stripInlineCitationText } from '@/utils/chatCitations'

interface Msg {
  id: number
  renderKey: number
  role: 'user' | 'assistant'
  content: string
  rawContent?: string
  citations: string[]
  trace: string[]
  loading?: boolean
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
const selectedMode = ref<ChatMode>('knowledge_qa')
const modeOptions: Array<{ value: ChatMode; label: string; icon: any }> = [
  { value: 'knowledge_qa', label: '知识问答', icon: ChatDotRound },
  { value: 'install_eval', label: '安装评估', icon: Connection },
  { value: 'order_query', label: '订单查询', icon: Van },
  { value: 'quote', label: '报价方案', icon: Money },
  { value: 'transfer', label: '转人工', icon: Service }
]
const inputPlaceholder = computed(() => {
  const hints: Record<ChatMode, string> = {
    knowledge_qa: '请输入问题，例如：新员工上班时间是什么？',
    install_eval: '填写电表容量、车位、物业许可和接地条件，例如：7kW 电表，固定车位，有物业许可且可靠接地',
    order_query: '请输入订单号或施工单号',
    quote: '输入产品型号和数量，例如：AEV-7K 2台',
    transfer: '请描述需要人工协助的问题'
  }
  return hints[selectedMode.value]
})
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
      trace: (m.trace || []).map((t: any) => typeof t === 'string' ? t : traceText(t.node, t.detail))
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
      body: { content: text, session_id: requestSessionId, stream: true, mode: selectedMode.value },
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
html.dark .panel-head { border-bottom: 1px solid rgba(0, 196, 140, 0.15); }
html:not(.dark) .panel-head { border-bottom: 1px solid #e5e7eb; }

.session-list { flex: 1; padding: 8px; }
.session-item {
  padding: 12px;
  border-radius: 10px;
  cursor: pointer;
  margin-bottom: 6px;
  transition: all 0.2s;
  border: 1px solid transparent;
  &:hover { background: rgba(0, 196, 140, 0.06); }
  &.active {
    background: linear-gradient(90deg, rgba(0, 196, 140, 0.18), transparent);
    border-color: rgba(0, 196, 140, 0.35);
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
.chat-empty { flex: 1; display: grid; place-items: center; }

.chat-head {
  display: flex; justify-content: space-between; align-items: center;
  padding: 14px 18px;
  .chat-title { font-size: 16px; font-weight: 600; }
  .chat-sub {
    display: flex; align-items: center; gap: 6px;
    margin-top: 4px; font-size: 12px;
    .dot {
      width: 7px; height: 7px; border-radius: 50%;
      background: #00c48c;
      box-shadow: 0 0 8px #00c48c;
      animation: pulseGlow 2s infinite;
    }
  }
}
html.dark .chat-head {
  border-bottom: 1px solid rgba(0, 196, 140, 0.15);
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
    &.user { background: linear-gradient(135deg, #1677ff, #4096ff); }
    &.assistant { background: linear-gradient(135deg, #00c48c, #00a374); }
  }
  .msg-body { max-width: 72%; min-width: 0; }
  .bubble {
    padding: 12px 16px; border-radius: 12px; line-height: 1.7; font-size: 14px;
    :deep(p) { margin-bottom: 6px; }
    :deep(ol) { padding-left: 20px; }
    .msg-text { min-width: 0; }
    .msg-plain { white-space: pre-wrap; overflow-wrap: anywhere; }
  }
}
html.dark .msg-row .bubble { color: #a9b8d4; }
html:not(.dark) .msg-row .bubble { color: #374151; }
.msg-row.user .bubble {
  background: rgba(22, 119, 255, 0.15);
  border: 1px solid rgba(22, 119, 255, 0.3);
}
.msg-row.assistant .bubble {
  background: rgba(0, 196, 140, 0.08);
  border: 1px solid rgba(0, 196, 140, 0.25);
}

.agent-trace {
  margin-bottom: 10px;
  :deep(.el-collapse) { border: none; background: transparent; }
  :deep(.el-collapse-item__header) {
    font-size: 12px;
    border-bottom: 1px dashed rgba(0, 196, 140, 0.2);
  }
  .trace-node {
    font-size: 12px; padding: 3px 0;
    display: flex; align-items: center; gap: 6px;
    .trace-dot { width: 6px; height: 6px; border-radius: 50%; background: #00c48c; }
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
    border-color: rgba(22, 119, 255, 0.48);
    box-shadow: 0 8px 28px rgba(22, 119, 255, 0.1);
  }
}
html:not(.dark) .input-area {
  border: 1px solid #e5e7eb;
  background: #ffffff;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  &:focus-within {
    border-color: rgba(0, 196, 140, 0.5);
    box-shadow: 0 4px 16px rgba(0, 196, 140, 0.12);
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
  &:hover:not(:disabled) { color: #1677ff; }
  &.selected {
    border-color: rgba(22, 119, 255, 0.5);
    background: rgba(22, 119, 255, 0.1);
    color: #1677ff;
  }
  &:focus-visible { outline: 2px solid #1677ff; outline-offset: 2px; }
  &:disabled { cursor: not-allowed; opacity: 0.55; }
}
html.dark .mode-option {
  border: 1px solid rgba(140, 150, 170, 0.28);
  color: #a9b8d4;
}
html:not(.dark) .mode-option {
  border: 1px solid #d1d5db;
  color: #475569;
  &:hover:not(:disabled) { border-color: #1677ff; }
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
