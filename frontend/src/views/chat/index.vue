<template>
  <div class="chat-page">
    <!-- 左侧会话列表 -->
    <div class="session-panel glass-card">
      <div class="panel-head">
        <el-input v-model="search" placeholder="搜索会话" :prefix-icon="Search" clearable />
        <el-button type="primary" :icon="Plus" circle @click="newSession" />
      </div>
      <el-scrollbar class="session-list">
        <div
          v-for="s in sessions"
          :key="s.id"
          class="session-item"
          :class="{ active: activeId === s.id }"
          @click="activeId = s.id"
        >
          <div class="session-title">{{ s.title }}</div>
          <div class="session-meta">
            <span>{{ s.time }}</span>
            <el-tag size="small" :type="s.resolved ? 'success' : 'warning'" effect="dark">
              {{ s.resolved ? '已解决' : '进行中' }}
            </el-tag>
          </div>
        </div>
      </el-scrollbar>
    </div>

    <!-- 右侧对话区 -->
    <div class="chat-panel glass-card">
      <div class="chat-head">
        <div>
          <div class="chat-title">{{ currentSession.title }}</div>
          <div class="chat-sub">
            <el-tag size="small" effect="dark" type="success">AI 坐席在线</el-tag>
            <span class="dot" />
            <span>DeepSeek · RAG 增强</span>
          </div>
        </div>
        <el-button :icon="SwitchButton" @click="transfer">转人工</el-button>
      </div>

      <el-scrollbar ref="scrollRef" class="message-area">
        <div v-for="m in messages" :key="m.id" class="msg-row" :class="m.role">
          <div class="avatar" :class="m.role">
            <el-icon v-if="m.role === 'user'"><User /></el-icon>
            <el-icon v-else><Cpu /></el-icon>
          </div>
          <div class="msg-body">
            <div class="bubble">
              <div v-if="m.role === 'assistant'" class="agent-trace">
                <el-collapse>
                  <el-collapse-item title="Agent 执行链路" name="trace">
                    <div class="trace-node" v-for="(n, i) in m.trace" :key="i">
                      <span class="trace-dot" />{{ n }}
                    </div>
                  </el-collapse-item>
                </el-collapse>
              </div>
              <div class="msg-text" v-html="m.content"></div>
              <div v-if="m.citations?.length" class="citations">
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

      <div class="input-area">
        <el-input
          v-model="input"
          type="textarea"
          :rows="2"
          placeholder="请输入您的问题，例如：充电桩故障码 E08 怎么处理？"
          resize="none"
          @keydown.enter.exact.prevent="send"
        />
        <div class="input-actions">
          <el-button :icon="Paperclip" circle />
          <el-button type="primary" :icon="Promotion" @click="send">发送</el-button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, nextTick, watch, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { Search, Plus, User, Cpu, Promotion, Paperclip, SwitchButton } from '@element-plus/icons-vue'
import { chatApi, type ChatSession } from '@/api/chat'
import { createSSE } from '@/api/sse'

interface Msg {
  id: number
  role: 'user' | 'assistant'
  content: string
  citations: string[]
  trace: string[]
}

const sessions = ref<ChatSession[]>([])
const activeId = ref<number | null>(null)
const search = ref('')
const scrollRef = ref()

// 占位，避免模板在数据加载前访问 currentSession.title 报错
const currentSession = ref<ChatSession>({
  id: 0,
  title: '加载中…',
  time: '',
  resolved: false,
  status: ''
})

const messages = ref<Msg[]>([])
const input = ref('')
let msgId = 1
let abortCtrl: AbortController | null = null

// Agent 执行链路节点 → 可读文案
const nodeLabel: Record<string, string> = {
  intent: '意图识别',
  retrieve: '检索召回',
  rerank: '重排过滤',
  generate: '回答合成'
}
function traceText(node: string, detail: any): string {
  const label = nodeLabel[node] || node
  if (node === 'intent') return `${label} → ${detail?.intent || ''}`
  if (node === 'retrieve') return `${label} → 召回 ${detail?.chunks ?? '?'} 条`
  if (node === 'rerank') return `${label} → ${detail?.passed ? '通过' : '未通过'}`
  if (node === 'generate') return `${label}（带引用）`
  return label
}

function scrollBottom() {
  nextTick(() => {
    const wrap = scrollRef.value?.wrapRef
    if (wrap) wrap.scrollTop = wrap.scrollHeight
  })
}

async function loadSessions() {
  try {
    const list = await chatApi.list()
    sessions.value = list
    if (list.length && activeId.value === null) {
      activeId.value = list[0].id
    }
  } catch {
    ElMessage.error('加载会话列表失败')
  }
}

async function loadMessages(id: number) {
  const s = sessions.value.find((x) => x.id === id)
  if (s) currentSession.value = s
  try {
    const list = await chatApi.messages(id)
    messages.value = list.map((m) => ({
      id: m.id,
      role: m.role as 'user' | 'assistant',
      content: m.content,
      citations: m.citations || [],
      trace: m.trace || []
    }))
    scrollBottom()
  } catch {
    ElMessage.error('加载消息失败')
  }
}

// 点击左侧会话仅改变 activeId（模板不变），由 watch 触发消息加载
watch(activeId, (id) => {
  if (id != null) loadMessages(id)
})

async function send() {
  const text = input.value.trim()
  if (!text) return
  // 中断上一条仍在进行的流
  abortCtrl?.abort()
  abortCtrl = new AbortController()

  messages.value.push({ id: msgId++, role: 'user', content: text, citations: [], trace: [] })
  input.value = ''
  scrollBottom()

  // push 后从数组取回响应式代理引用，后续对 assistant 的改动才能触发渲染
  const assistantIdx = messages.value.push({
    id: msgId++,
    role: 'assistant',
    content: '',
    citations: [],
    trace: []
  }) - 1
  const assistant = messages.value[assistantIdx]

  const body: Record<string, unknown> = { content: text, stream: true }
  if (activeId.value != null) body.session_id = activeId.value

  try {
    await createSSE({
      url: '/api/chat/stream',
      body,
      signal: abortCtrl.signal,
      onMessage({ event, data }) {
        const d = data as any
        if (event === 'agent_trace') {
          assistant.trace.push(traceText(d.node, d.detail))
        } else if (event === 'token') {
          assistant.content += d.delta || ''
          scrollBottom()
        } else if (event === 'citations') {
          const cites = (d.citations || []) as any[]
          assistant.citations = cites
            .map((c) =>
              [c.doc, c.section, c.page != null ? `P${c.page}` : ''].filter(Boolean).join(' · ')
            )
            .filter(Boolean)
        } else if (event === 'done') {
          // done 携带完整 trace，覆盖以保证链路完整
          if (Array.isArray(d.trace) && d.trace.length) {
            assistant.trace = d.trace.map((t: any) => traceText(t.node, t.detail))
          }
          scrollBottom()
        }
      },
      onError(err) {
        ElMessage.error('对话流异常中断')
        console.error('[chat SSE]', err)
      }
    })
  } catch {
    ElMessage.error('发送失败')
  }
}

function newSession() {
  ElMessage.success('新建会话（功能预留）')
}
function transfer() {
  ElMessage.info('已发起转人工，坐席即将接入')
}

onMounted(() => {
  loadSessions()
})

onBeforeUnmount(() => {
  abortCtrl?.abort()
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
  border-bottom: 1px solid $border-color;
}
.session-list {
  flex: 1;
  padding: 8px;
}
.session-item {
  padding: 12px;
  border-radius: 10px;
  cursor: pointer;
  margin-bottom: 6px;
  transition: all 0.2s;
  border: 1px solid transparent;

  &:hover {
    background: rgba(0, 196, 140, 0.06);
  }
  &.active {
    background: linear-gradient(90deg, rgba(0, 196, 140, 0.18), transparent);
    border-color: rgba(0, 196, 140, 0.35);
  }
  .session-title {
    color: $text-primary;
    font-size: 14px;
    margin-bottom: 6px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .session-meta {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 11px;
    color: $text-secondary;
  }
}

.chat-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 14px 18px;
  border-bottom: 1px solid $border-color;
  .chat-title {
    font-size: 16px;
    font-weight: 600;
    color: $text-primary;
  }
  .chat-sub {
    display: flex;
    align-items: center;
    gap: 6px;
    margin-top: 4px;
    font-size: 12px;
    color: $text-secondary;
    .dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: $primary;
      box-shadow: 0 0 8px $primary;
      animation: pulseGlow 2s infinite;
    }
  }
}

.message-area {
  flex: 1;
  padding: 18px;
  min-height: 0;
}
.msg-row {
  display: flex;
  gap: 10px;
  margin-bottom: 18px;
  &.user {
    flex-direction: row-reverse;
  }
  .avatar {
    width: 36px;
    height: 36px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    &.user {
      background: linear-gradient(135deg, $accent, $accent-light);
      color: #fff;
    }
    &.assistant {
      background: linear-gradient(135deg, $primary, $primary-dark);
      color: #fff;
    }
  }
  .msg-body {
    max-width: 72%;
  }
  .bubble {
    padding: 12px 16px;
    border-radius: 12px;
    line-height: 1.7;
    font-size: 14px;
    color: $text-regular;
    .user & {
      background: rgba(22, 119, 255, 0.15);
      border: 1px solid rgba(22, 119, 255, 0.3);
    }
    .assistant & {
      background: rgba(0, 196, 140, 0.08);
      border: 1px solid rgba(0, 196, 140, 0.25);
    }
    :deep(p) {
      margin-bottom: 6px;
    }
    :deep(ol) {
      padding-left: 20px;
    }
  }
}
.agent-trace {
  margin-bottom: 10px;
  :deep(.el-collapse) {
    border: none;
    background: transparent;
  }
  :deep(.el-collapse-item__header) {
    color: $text-secondary;
    font-size: 12px;
    border-bottom: 1px dashed rgba(0, 196, 140, 0.2);
  }
  .trace-node {
    font-size: 12px;
    color: $text-secondary;
    padding: 3px 0;
    display: flex;
    align-items: center;
    gap: 6px;
    .trace-dot {
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: $primary;
    }
  }
}
.citations {
  margin-top: 10px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  .cite-label {
    font-size: 12px;
    color: $text-secondary;
  }
}

.input-area {
  padding: 14px 18px;
  border-top: 1px solid $border-color;
  .input-actions {
    display: flex;
    justify-content: flex-end;
    gap: 8px;
    margin-top: 8px;
  }
}
</style>
