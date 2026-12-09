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
        <!-- 新会话欢迎区 + 快捷问题（只有加载完毕且消息为空才显示） -->
        <div v-if="!messagesLoading && !messages.length" class="welcome-area">
          <div class="welcome-avatar">
            <el-icon :size="36"><Cpu /></el-icon>
          </div>
          <div class="welcome-title">你好，我是奥能 AI 助手</div>
          <div class="welcome-sub">我可以帮你做这些事 👇</div>
          <div class="quick-questions">
            <div
              v-for="q in quickQuestions"
              :key="q.text"
              class="qq-card"
              @click="send(q.text)"
            >
              <div class="qq-icon" :style="{ background: q.iconBg }"><el-icon :size="16"><component :is="q.icon" /></el-icon></div>
              <div class="qq-text">{{ q.text }}</div>
            </div>
          </div>
        </div>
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
              <!-- Agent 结构化产物（报价单卡片等） -->
              <div v-if="m.role === 'assistant' && m.artifacts?.length" class="artifacts">
                <div v-for="(art, i) in m.artifacts" :key="i" class="artifact-card">
                  <template v-if="art.type === 'quote_card'">
                    <div class="qc-header">
                      <el-icon :size="16" color="#1e40af"><Document /></el-icon>
                      <span class="qc-title">报价单已生成</span>
                    </div>
                    <div class="qc-body">
                      <div class="qc-row"><span>报价单号</span><b class="qc-no">{{ art.no }}</b></div>
                      <div class="qc-row" v-if="art.customer"><span>客户</span><b>{{ art.customer }}</b></div>
                      <div class="qc-row qc-total"><span>合计</span><b>¥{{ (art.amount / 100).toLocaleString('zh-CN', { minimumFractionDigits: 2 }) }}</b></div>
                    </div>
                    <div class="qc-actions">
                      <!-- 保存按钮只在 Drawer 查看后提供 — 卡片上只有查看和下载 -->
                      <el-button size="small" type="primary" :icon="View" @click="openQuoteDrawer(art)">查看报价单</el-button>
                      <el-button size="small" :icon="Download" @click="downloadPdf(art.pdf_url, art.no)" :disabled="!art.pdf_url">下载 PDF</el-button>
                    </div>
                  </template>
                  <template v-else-if="art.type === 'product_recommend'">
                    <div class="rec-header">
                      <el-icon :size="16" color="#1e40af"><Search /></el-icon>
                      <span class="rec-title">找到 {{ art.recommendations?.length || 0 }} 组，共 {{ getDedupedRecs(art).length }} 款产品，请按组选择</span>
                      <span v-if="art.preserved_slots?.customer_name" class="rec-customer-tag">
                        📌 已保留客户：{{ art.preserved_slots.customer_name }}
                      </span>
                      <span v-else class="rec-customer-tag warn">⚠️ 客户名缺失，选中后请补充</span>
                    </div>

                    <!-- 按组展示，每组独立选择 -->
                    <div class="rec-groups">
                      <div
                        v-for="(group, gIdx) in (art.recommendations || [])"
                        :key="group.group_key || gIdx"
                        class="rec-group"
                      >
                        <div class="rec-group-title">
                          <span class="group-badge">组 {{ gIdx + 1 }}</span>
                          <span v-if="group.parsed?.kw" class="group-kw">{{ group.parsed.kw }}kW</span>
                          <span v-if="group.parsed?.category" class="group-cat">{{ group.parsed.category }}</span>
                          <span v-if="group.parsed?.qty" class="group-qty">× {{ group.parsed.qty }}套/台</span>
                          <span v-if="getGroupSelected(art, gIdx)" class="group-selected-badge">
                            ✅ 已选 {{ getGroupSelected(art, gIdx).sku }}
                          </span>
                        </div>
                        <div class="rec-list">
                          <div
                            v-for="rec in group.recommendations || []"
                            :key="rec.sku"
                            class="rec-item"
                            :class="{ selected: getGroupSelected(art, gIdx)?.sku === rec.sku }"
                            @click="toggleGroupSelect(art, gIdx, rec)"
                          >
                            <div class="rec-sku">{{ rec.sku }}</div>
                            <div v-if="rec.name" class="rec-name">{{ rec.name }}</div>
                            <div class="rec-meta">
                              <span v-if="rec.kw_display" class="rec-kw">{{ rec.kw_display }}</span>
                              <span class="rec-price">{{ rec.price_display || `¥${Math.round((rec.price_cents || 0) / 100)}` }}</span>
                            </div>
                            <el-button
                              size="small"
                              :type="getGroupSelected(art, gIdx)?.sku === rec.sku ? 'success' : 'primary'"
                              link
                              @click.stop="toggleGroupSelect(art, gIdx, rec)"
                            >
                              {{ getGroupSelected(art, gIdx)?.sku === rec.sku ? '✓ 已选' : '选择 →' }}
                            </el-button>
                          </div>
                        </div>
                      </div>
                    </div>

                    <!-- 底部：全部选完才提交 -->
                    <div class="rec-actions">
                      <span class="rec-hint" v-if="!allGroupsSelected(art)">
                        请先在每一组中选择一款产品型号
                      </span>
                      <span v-else></span>
                      <el-button
                        size="small"
                        type="primary"
                        :disabled="!allGroupsSelected(art)"
                        @click="confirmAllSelections(art)"
                      >
                        确认生成报价单
                      </el-button>
                    </div>
                  </template>
                  <template v-else-if="art.type === 'capacity_report'">
                    <!-- ★ 执行标准（合规约束）+ 冲突警示 -->
                    <div class="cap-standard-bar">
                      <span class="cap-standard-label">执行标准</span>
                      <el-tag size="small" type="warning" effect="plain">{{ art.standard || '国标' }}</el-tag>
                      <el-alert
                        v-if="art.compliance?.conflicts?.length"
                        type="warning"
                        :closable="false"
                        show-icon
                        class="cap-compliance-alert"
                        title="合规提示"
                      >
                        <div v-for="(c, ci) in art.compliance.conflicts" :key="ci">{{ c }}</div>
                      </el-alert>
                    </div>
                    <!-- ★ 用 MarkdownContent 正确渲染后端返回的 Markdown 计算过程 -->
                    <MarkdownContent v-if="art.detail_text" :content="art.detail_text" />
                    <pre v-else class="artifact-json">{{ JSON.stringify(art, null, 2) }}</pre>

                    <!-- ★ 多方案：用户选一套 → 触发产品匹配报价（Round 2）-->
                    <div v-if="art.mode === 'variant_planner' && art.variants?.length" class="variant-picker">
                      <div class="vp-title">👇 请选择一套方案进行产品匹配与报价</div>
                      <div class="vp-grid">
                        <div
                          v-for="v in art.variants"
                          :key="v.label"
                          class="vp-card"
                          :class="{ recommended: v.label === art.recommended }"
                        >
                          <div class="vp-card-head">
                            <span class="vp-label">{{ v.label }}</span>
                            <el-tag v-if="v.label === art.recommended" size="small" type="success" effect="dark">推荐</el-tag>
                            <span v-if="v.fits === false" class="vp-nofit">⚠️ 超容</span>
                          </div>
                          <div class="vp-title-line">{{ v.title }}</div>
                          <div class="vp-specs">
                            <span v-if="v.speed === 'mixed'">
                              <template v-for="(t, ti) in (v.mixed_tiers || [])" :key="ti">
                                {{ t.power_kw || t.kw }}kW×{{ t.qty || t.quantity }}台<template v-if="ti < (v.mixed_tiers || []).length - 1"> + </template>
                              </template>
                            </span>
                            <span v-else>{{ v.power_kw }}kW × {{ v.quantity }}台</span>
                          </div>
                          <div class="vp-meta">
                            <span v-if="v.p_charge_sum_kw != null">{{ v.p_charge_sum_kw }}kW</span>
                            <span v-if="v.utilization_pct != null">利用率 {{ v.utilization_pct }}%</span>
                            <span v-if="v.spots_coverage != null">覆盖车位 {{ v.spots_coverage }}</span>
                          </div>
                          <div v-if="v.suitable_scene" class="vp-scene">{{ v.suitable_scene }}</div>
                          <el-button
                            size="small"
                            type="primary"
                            class="vp-btn"
                            @click="selectVariantScheme(v)"
                          >选择此方案 → 匹配产品</el-button>
                        </div>
                      </div>
                    </div>
                  </template>
                  <template v-else>
                    <MarkdownContent v-if="art.detail_text" :content="art.detail_text" />
                    <pre v-else class="artifact-json">{{ JSON.stringify(art, null, 2) }}</pre>
                  </template>
                </div>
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
      <div v-else class="chat-empty" v-loading="sessionsLoading">
        <template v-if="!sessionsLoading">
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
        </template>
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
            type="primary"产品名称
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

  <!-- ===== Agent 报价单详情抽屉 ===== -->
  <el-drawer v-model="quoteDrawerVisible" title="报价单详情" size="760px" destroy-on-close>
    <template v-if="quoteDrawerArtifact">
      <!-- ★ 对齐图示格式的报价单主体 → -->
      <div class="qsheet">
        <!-- 1. 大标题（居中蓝色加粗） -->
        <h2 class="qsheet-title">奥能充电 产品报价单</h2>
        <!-- 2. 元信息单行（左单号 / 中客户 / 右日期） -->
        <div class="qsheet-meta">
          <span class="meta-left">报价单号：<b class="mono">{{ quoteDrawerArtifact.no }}</b></span>
          <span class="meta-center">客户：<b>{{ quoteDrawerArtifact.customer || '未填写' }}</b></span>
          <span class="meta-right">日期：{{ quoteDrawerArtifact.created_at || (quoteDrawerDetail?.created_at) || new Date().toLocaleString('sv').replace('T',' ').slice(0,19) }}</span>
        </div>
        <!-- 3. 蓝色分隔线 -->
        <hr class="qsheet-divider" />

        <!-- 完整详情 -->
        <div v-if="quoteDrawerLoading" class="qd-loading">
          <el-skeleton :rows="3" animated />
        </div>
        <template v-else-if="quoteDrawerDetail">
          <!-- 章节标题（表格上方） -->
          <div class="qsheet-section-title">
            <span class="qsheet-dot"></span><span class="qsheet-section-name">充电桩产品</span><span class="qsheet-section-count">（{{ quoteDrawerDetail.skus?.length || 0 }} 款）</span>
          </div>
          <!-- ★ 单一网格：SKU / 配件 / 服务 / 合计 共用一套列边界（图示格式） -->
          <table class="qsheet-table">
            <thead>
              <tr>
                <th class="col-idx">#</th>
                <th class="col-name">产品名称</th>
                <th class="col-sku">产品型号</th>
                <th class="col-unit">单位</th>
                <th class="col-qty">数量</th>
                <th class="col-price">单价（元）</th>
                <th class="col-subtotal">总价（元）</th>
                <th class="col-remark">备注</th>
              </tr>
            </thead>
            <tbody>
              <!-- 充电桩产品 -->
              <tr v-for="(s, i) in quoteDrawerDetail.skus" :key="'p'+i">
                <td class="idx">{{ i + 1 }}</td>
                <td class="strong">{{ s.name }}</td>
                <td class="sku-link">{{ s.sku }}</td>
                <td class="center">{{ s.unit || '台' }}</td>
                <td class="center">{{ s.qty }}</td>
                <td class="right">{{ (s.price / 100).toFixed(2) }}</td>
                <td class="right">{{ (((s.subtotal ?? s.price * s.qty)) / 100).toFixed(2) }}</td>
                <td></td>
              </tr>
              <!-- 配件 -->
              <template v-if="quoteDrawerDetail.accessories?.length">
                <tr class="qsheet-subhead"><td colspan="8">
                  <span class="qsheet-dot"></span><span class="qsheet-section-name">配件 / 增值项</span><span class="qsheet-section-count">（{{ quoteDrawerDetail.accessories.length }} 项）</span>
                </td></tr>
                <tr v-for="(a, i) in quoteDrawerDetail.accessories" :key="'a'+i">
                  <td class="idx">{{ i + 1 }}</td>
                  <td class="strong" colspan="4">{{ a.name }}</td>
                  <td></td>
                  <td class="right">{{ (a.price / 100).toFixed(2) }}</td>
                  <td></td>
                </tr>
              </template>
              <!-- 服务 -->
              <template v-if="quoteDrawerDetail.services?.length">
                <tr class="qsheet-subhead"><td colspan="8">
                  <span class="qsheet-dot"></span><span class="qsheet-section-name">服务</span><span class="qsheet-section-count">（{{ quoteDrawerDetail.services.length }} 项）</span>
                </td></tr>
                <tr v-for="(s, i) in quoteDrawerDetail.services" :key="'s'+i">
                  <td class="idx">{{ i + 1 }}</td>
                  <td class="strong" colspan="4">{{ s.name }}</td>
                  <td></td>
                  <td class="right">{{ (s.price / 100).toFixed(2) }}</td>
                  <td></td>
                </tr>
              </template>
            </tbody>
            <!-- ★ 合计行：并入表格网格，边界与列对齐（图示格式） -->
            <tfoot>
              <tr>
                <td colspan="5" class="total-label">
                  合同含税总金额人民币（大写）：{{ quoteDrawerArtifact.total_amount_in_words || quoteDrawerArtifact.amount_yuan }}
                </td>
                <td colspan="3" class="total-amount">
                  ¥{{ (quoteDrawerArtifact.amount / 100).toFixed(2) }}
                </td>
              </tr>
            </tfoot>
          </table>
        </template>
        <div v-else class="qd-fallback">
          <el-alert type="info" :closable="false" title="完整详情加载中...">
            PDF 已生成，您可以先下载查看。
          </el-alert>
        </div>
      </div>

      <!-- 底部操作 -->
      <div class="qd-footer">
        <el-button
          v-if="(quoteDrawerArtifact.status || '').toLowerCase() === 'preview'"
          type="primary"
          :loading="quoteSaving"
          @click="handleQuoteSave(quoteDrawerArtifact)"
        >
          💾 保存到报价订单
        </el-button>
        <el-button v-if="quoteDrawerArtifact.pdf_url" :icon="Download" @click="downloadPdf(quoteDrawerArtifact.pdf_url, quoteDrawerArtifact.no)">下载 PDF</el-button>
      </div>
    </template>
  </el-drawer>
</template>

<script setup lang="ts">
import { ref, computed, nextTick, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search, Plus, User, Cpu, Promotion, Delete, DocumentCopy, VideoPause, QuestionFilled, Tickets, DataAnalysis, ShoppingCart, Document, View, Download, EditPen, DataLine } from '@element-plus/icons-vue'
import { chatApi, type ChatSession } from '@/api/chat'
import { quoteApi, type QuoteDetail } from '@/api/quote'
import { createSSE } from '@/api/sse'
import MarkdownContent from '@/components/MarkdownContent.vue'
import { getDisplayCitations, stripInlineCitationText } from '@/utils/chatCitations'

/** embedded=true 时隐藏左侧会话列表，用于 FloatChat 悬浮入口 */
const props = withDefaults(defineProps<{ embedded?: boolean }>(), { embedded: false })
const $router = useRouter()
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
  artifacts?: any[]  // Agent 结构化产物（如报价单卡片）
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

// 新会话欢迎区 —— 快捷问题（8 条，覆盖全部 Agent 能力）
// 能力矩阵：
//   ① KnowledgeAgent（RAG 知识问答）
//   ② QuoteAgent（单产品报价）
//   ③ InstallAgent（纯安装评估 / 纯多方案对比）
//   ④ InstallAgent → QuoteAgent（install_then_quote 先算后报协作）
//   ⑤ InstallAgent → QuoteAgent（variant_plans_then_quote 先规划后报价协作）
//   ⑥ 多设备混合容量评估 + 报价（7kW 交流 + 120kW 直流同时装）
//   ⑦ 带车位约束的混合规划 + 报价（车位 + 容量双重约束）
// 场景覆盖：小区 / 商场 / 园区 / 多方案 / 纯评估 / 纯报价 / 故障问答 / 混合容量 / 车位约束
const quickQuestions: Array<{ text: string; icon: any; iconBg: string }> = [
  { text: '交流桩常见故障有哪些？', icon: QuestionFilled, iconBg: '#f3e8ff' },
  { text: '帮我生成一份10台 120kW 直流桩报价方案', icon: ShoppingCart, iconBg: '#fee2e2' },
  { text: '小区变压器630kVA，固定负荷为300kW，可以装多少台 7kW 交流桩？', icon: Cpu, iconBg: '#fef9c3' },
  { text: '小区 40 个车位、1250kVA 独立变压器，生成多套配置方案对比', icon: DataLine, iconBg: '#dcfce7' },
  { text: '商场里 10000kVA 变压器，固定负荷 5000kW，可以装多少台120kW直流桩，给我报个价', icon: DataAnalysis, iconBg: '#dbeafe' },
  { text: '我们园区有 80 个车位，变压器 2000kVA，想同时装交流和直流桩，帮我规划方案、报价格', icon: Tickets, iconBg: '#e0e7ff' },
  { text: '商场里 10000kVA 变压器，固定负荷 5000kW，可以同时装多少台120kW和480kW直流桩，给我报个价', icon: Promotion, iconBg: '#ffedd5' },
  { text: '商场里 10000kVA 变压器，固定负荷 5000kW，车位总数为50个，可以同时装多少台120kW和480kW直流桩，给个规划方案', icon: EditPen, iconBg: '#fef3c7' },
]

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
  quote: '报价方案'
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

/** 下载 Agent 生成的报价单 PDF */
function downloadPdf(url: string, quoteNo: string) {
  if (!url) return
  const filename = `${quoteNo || 'quote'}.pdf`
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.target = '_blank'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
}

/** ===== 报价单详情抽屉（点击卡片里的"查看报价单"触发） ===== */
const quoteDrawerVisible = ref(false)
const quoteDrawerLoading = ref(false)
const quoteDrawerArtifact = ref<any>(null)   // 卡片本身的数据（立即可用）
const quoteDrawerDetail = ref<QuoteDetail | null>(null)  // 从后端拉的完整详情（含 SKU/配件/服务）
const quoteSaving = ref(false)               // 保存按钮 loading 锁

/** 前端校验 — agent-save 接口会做同样校验，这里给即时反馈 */
function _validateQuoteSave(art: any): string[] {
  const errs: string[] = []
  // customer 改为可选（后端已同步取消必填校验）
  if (!art?.config?.skus?.length) errs.push('报价项目不能为空（至少 1 款充电桩）')
  if (Number(art?.amount) <= 0) errs.push('报价金额必须 > 0')
  return errs
}

async function handleQuoteSave(art: any) {
  if (quoteSaving.value) return
  // 1. 前端即时校验
  const errs = _validateQuoteSave(art)
  if (errs.length) {
    ElMessageBox.alert(
      errs.map((e, i) => `${i + 1}. ${e}`).join('\n'),
      '报价单校验不通过',
      { type: 'error', confirmButtonText: '知道了' },
    )
    return
  }
  // 2. 二次确认（防误触）
  try {
    await ElMessageBox.confirm(
      `报价单号：${art.no}\n客户：${art.customer}\n合计：¥${(art.amount / 100).toLocaleString('zh-CN')}\n\n保存后可在「报价中心 - 待确认」中查看和进一步操作。`,
      '确认保存到报价订单？',
      { type: 'warning', confirmButtonText: '确认保存', cancelButtonText: '再想想' },
    )
  } catch {
    return
  }

  quoteSaving.value = true
  try {
    const result = await quoteApi.agentSave(art)
    // 更新当前 artifact 的 status，让按钮隐藏
    art.status = 'pending_confirm'
    // 同时更新 Drawer 里的数据
    if (quoteDrawerArtifact.value && quoteDrawerArtifact.value.no === art.no) {
      quoteDrawerArtifact.value.status = 'pending_confirm'
    }
    ElMessage.success({
      message: result.idempotent
        ? `报价单已存在：${result.quote_no}`
        : `✅ 保存成功！报价单号 ${result.quote_no}`,
      duration: 2500,
    })
    // 关闭 Drawer（如果在里面保存的）
    quoteDrawerVisible.value = false
    // 跳转报价中心（带 highlight 参数让看板定位）
    setTimeout(() => {
      $router.push({
        path: '/quote/order',
        query: { tab: 'pending_confirm', highlight: result.quote_no },
      })
    }, 800)
  } catch (err: any) {
    const detail = err?.response?.data?.detail
    let msg = '保存失败，请重试'
    if (typeof detail === 'string') {
      msg = detail
    } else if (detail?.errors?.length) {
      msg = `${detail.message}：${detail.errors.join('；')}`
    }
    ElMessage.error({ message: msg, duration: 4000 })
  } finally {
    quoteSaving.value = false
  }
}

/** 把 preview artifact 里的 quote_view 转成 Drawer 能直接渲染的结构
 *  quote_view 是 backend generate_quote_pdf() 吃的结构，skus/accessories/services 都在里面
 */
function _quoteViewToDetail(art: any): any {
  const v = art?.quote_view
  if (!v) return null
  return {
    id: null,                   // preview 还没入库
    no: art.no,
    status: art.status || 'preview',
    customer: art.customer,
    created_at: v.created_at || art.created_at || '',
    remark: v.remark || art.remark || '',
    amount: art.amount,
    // 关键：preview 模式 skus / accessories 直接从 quote_view 拿
    skus: (v.skus || []).map((s: any) => ({
      sku: s.sku, name: s.name, category: s.category,
      price: s.price, qty: s.qty, unit: s.unit || '套',
      subtotal: s.subtotal ?? s.price * s.qty,
    })),
    accessories: (v.accessories || []).map((a: any) => ({
      name: a.name, price: a.price,
    })),
    services: (v.services || []).map((s: any) => ({
      name: s.name, price: s.price,
    })),
    amount_detail: v.amount_detail || art.detail || {},
  }
}

/** 从 product_recommend artifact 提取去重后的推荐列表（防御性处理 DB 历史脏数据 / 未来 sku_matcher 重复） */
function getDedupedRecs(art: any): any[] {
  const all = (art?.recommendations || []).flatMap((x: any) => x.recommendations || [])
  const seen = new Set<string>()
  const result: any[] = []
  for (const r of all) {
    const sku = r?.sku || ''
    if (!sku || seen.has(sku)) continue
    seen.add(sku)
    result.push(r)
    if (result.length >= 8) break
  }
  return result
}

/** 每组独立选择状态（存在 art._selected 上，按 group_key 索引） */
function getGroupSelected(art: any, gIdx: number): any | null {
  const group = art?.recommendations?.[gIdx]
  if (!group) return null
  return art._selected?.[group.group_key] || null
}

function toggleGroupSelect(art: any, gIdx: number, rec: any) {
  const group = art?.recommendations?.[gIdx]
  if (!group) return
  if (!art._selected) art._selected = {}
  art._selected[group.group_key] = rec
  // 触发 Vue 响应式（直接改嵌套属性不一定触发）
  art._selected = { ...art._selected }
}

function allGroupsSelected(art: any): boolean {
  const groups = art?.recommendations || []
  if (!groups.length) return false
  return groups.every((g: any) => !!art._selected?.[g.group_key])
}

function confirmAllSelections(art: any) {
  const groups = art?.recommendations || []
  const customer = art?.preserved_slots?.customer_name || ''
  if (!allGroupsSelected(art)) return

  // 合成文本：每组 "qty台 SKU"
  const picks: string[] = []
  for (const g of groups) {
    const rec = art._selected[g.group_key]
    const qty = g.parsed?.qty || 1
    picks.push(`${qty}台 ${rec.sku}`)
  }
  const text = customer
    ? `${picks.join(' + ')}，客户${customer}`
    : `${picks.join(' + ')}`
  send(text, 'quote')  // 显式锁定 quote intent，避免 SKU 消息走 KnowledgeAgent
}

function onSelectRecommend(rec: any, art: any) {
  // 合成用户回复 → 自动发给后端
  // 关键：qty 必须紧贴 SKU（如 "5台 ANDC1-120HP2"），后端模式 2 正则才能正确捕获
  const qty = art?.preserved_slots?.requested_qty || 1
  const customer = art?.preserved_slots?.customer_name || ''
  const text = customer
    ? `${qty}台 ${rec.sku}，客户${customer}`
    : `${qty}台 ${rec.sku}。另外，客户名称是？`
  send(text, 'quote')  // 显式锁定 quote intent
}

async function openQuoteDrawer(art: any) {
  quoteDrawerArtifact.value = art
  quoteDrawerDetail.value = null
  quoteDrawerVisible.value = true

  // preview 模式：artifact 自带完整 quote_view → 立即渲染，不查 DB
  const isPreview = (art?.status || '').toLowerCase() === 'preview'
  const inlineDetail = _quoteViewToDetail(art)
  if (isPreview && inlineDetail) {
    quoteDrawerDetail.value = inlineDetail
    quoteDrawerLoading.value = false
    return
  }

  // 已保存的报价单：优先用后端权威数据；拉不到再 fallback 到 quote_view
  quoteDrawerLoading.value = true
  try {
    const detail = await quoteApi.detail(art.no || art.id)
    quoteDrawerDetail.value = detail
  } catch {
    quoteDrawerDetail.value = inlineDetail  // fallback：DB 没有就用 artifact 里的
  } finally {
    quoteDrawerLoading.value = false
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
      artifacts: (m as any).artifacts || [],   // 后端 ChatMessage 持久化的结构化产物（报价单卡片等）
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

// 多方案：用户点击某套方案 → 发送"按方案X匹配产品报价"触发 Round 2 产品匹配
function selectVariantScheme(v: any) {
  if (!v || sending.value) return
  const label = v.label || ''
  const letter = String(label).replace(/^方案\s*/, '')  // "方案 C" → "C"
  ElMessage.success(`已选择 ${label}，正在匹配产品…`)
  void send(`按方案 ${letter} 匹配产品报价`)
}

async function send(overrideText?: any, modeOverride?: string) {
  // 防御：模板里 @keydown.enter="send" 会把 KeyboardEvent 当参数传入
  // KeyboardEvent 不是有效文本 → 忽略，回退读 input.value
  const isKeyboardEvent =
    typeof overrideText === 'object' &&
    overrideText !== null &&
    (overrideText instanceof KeyboardEvent || 'key' in overrideText)
  const textSource = isKeyboardEvent ? undefined : overrideText
  const raw = textSource ?? input.value
  const text = (typeof raw === 'string' ? raw : String(raw ?? '')).trim()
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
    artifacts: [],
    loading: true
  }) - 1
  const assistant = messages.value[assistantIdx]

  try {
    await createSSE({
      url: '/api/chat/stream',
      body: { content: text, session_id: requestSessionId, stream: true, ...(modeOverride ? { mode: modeOverride } : {}) },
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
        } else if (event === 'artifact') {
          assistant.artifacts = assistant.artifacts || []
          assistant.artifacts.push(d)
          scrollBottom()
          // 收到报价单卡片 → 自动打开 Drawer（从选择 SKU 到生成报价单的完整链路）
          if (d?.type === 'quote_card') {
            openQuoteDrawer(d)
          }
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

// ===== 新会话欢迎区 + 快捷问题 =====
.welcome-area {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 60px 24px 40px;
  min-height: 100%;
}
.welcome-avatar {
  width: 72px;
  height: 72px;
  border-radius: 50%;
  background: linear-gradient(135deg, #3b82f6, #1e40af);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 20px;
  box-shadow: 0 4px 16px rgba(30, 64, 175, 0.25);
}
.welcome-title {
  font-size: 22px;
  font-weight: 700;
  color: #1e3a8a;
  margin-bottom: 6px;
}
.welcome-sub {
  font-size: 14px;
  color: #64748b;
  margin-bottom: 32px;
}
.quick-questions {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
  width: 100%;
  max-width: 680px;
}
.qq-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 16px 20px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 14px;
  cursor: pointer;
  transition: all 0.2s ease;

  &:hover {
    border-color: #3b82f6;
    box-shadow: 0 4px 16px rgba(59, 130, 246, 0.12);
    transform: translateY(-2px);
  }
  &:active {
    transform: translateY(0);
  }
}
.qq-icon {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #1e40af;
  flex-shrink: 0;
}
.qq-text {
  font-size: 14px;
  font-weight: 500;
  color: #1e293b;
  line-height: 1.5;
}

html.dark {
  .welcome-avatar {
    background: linear-gradient(135deg, #60a5fa, #3b82f6);
  }
  .welcome-title { color: #dbeafe; }
  .welcome-sub { color: #94a3b8; }
  .qq-card {
    background: rgba(255, 255, 255, 0.04);
    border-color: rgba(255, 255, 255, 0.08);
    &:hover {
      border-color: #60a5fa;
      box-shadow: 0 4px 16px rgba(96, 165, 250, 0.2);
    }
  }
  .qq-icon { color: #60a5fa; }
  .qq-text { color: #e2e8f0; }
}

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
  background: rgba(148, 163, 184, 0.06);
  &:hover { background: rgba(37, 99, 235, 0.1); }
  &.active {
    background: linear-gradient(90deg, rgba(37, 99, 235, 0.2), transparent);
    border-color: rgba(37, 99, 235, 0.35);
  }
  .session-title {
    font-size: 14px; margin-bottom: 6px;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  .session-meta {
    display: flex; align-items: center;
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
  /* 助手回复区域加宽，便于展示宽表格 / 多方案对比 */
  &.assistant .msg-body { max-width: 92%; }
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

/* Agent artifact 卡片（报价单等） */
.artifacts { margin-top: 12px; display: flex; flex-direction: column; gap: 10px; }
.artifact-card {
  border: 1px solid #e2e8f0; border-radius: 10px; padding: 12px 14px;
  background: linear-gradient(135deg, #f0f7ff 0%, #ffffff 100%);
  max-width: 680px; box-shadow: 0 1px 3px rgba(30,58,138,0.06);
}
html.dark .artifact-card { background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%); border-color: #334155; }
.qc-header { display: flex; align-items: center; gap: 6px; margin-bottom: 8px; }
.qc-title { font-size: 13px; font-weight: 700; color: #1e40af; }
.qc-body { display: flex; flex-direction: column; gap: 4px; font-size: 12.5px; }
.qc-row { display: flex; justify-content: space-between; color: #475569; }
.qc-row b { color: #0f172a; font-weight: 600; }
.qc-row.qc-total { margin-top: 4px; padding-top: 4px; border-top: 1px dashed #cbd5e1; }
.qc-row.qc-total b { font-size: 14px; color: #dc2626; font-weight: 800; font-family: 'JetBrains Mono', monospace; }
.qc-no { font-family: 'JetBrains Mono', monospace; font-weight: 700; color: #1e40af !important; }
.qc-actions { margin-top: 10px; display: flex; gap: 8px; }

/* artifact 内的 MarkdownContent 容器（让组件样式生效） */
.artifact-card .markdown-content {
  font-size: 13px;
  color: #334155;
  background: transparent;
  padding: 2px 0 0;
}

/* ===== 容量评估：执行标准栏 + 合规冲突警示（capacity_report）===== */
.cap-standard-bar { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; padding: 8px 10px; background: #fffbeb; border: 1px solid #fde68a; border-radius: 8px; }
html.dark .cap-standard-bar { background: rgba(245,158,11,.12); border-color: #92400e; }
.cap-standard-label { font-size: 12px; font-weight: 700; color: #92400e; }
html.dark .cap-standard-label { color: #fcd34d; }
.cap-compliance-alert { width: 100%; margin-top: 4px; }

/* ===== 容量评估多方案选择卡片（capacity_report）===== */
.variant-picker { margin-top: 14px; padding-top: 12px; border-top: 1px dashed #cbd5e1; }
html.dark .variant-picker { border-top-color: #334155; }
.vp-title { font-size: 13px; font-weight: 700; color: #1e40af; margin-bottom: 10px; }
.vp-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
.vp-card { border: 1px solid #e2e8f0; border-radius: 10px; padding: 10px 12px; background: #fff;
  display: flex; flex-direction: column; gap: 5px; transition: all .15s; cursor: default; }
html.dark .vp-card { background: #0f172a; border-color: #334155; }
.vp-card:hover { border-color: #3b82f6; box-shadow: 0 2px 8px rgba(59,130,246,.15); transform: translateY(-1px); }
.vp-card.recommended { border-color: #10b981; background: linear-gradient(135deg, #ecfdf5 0%, #fff 100%); }
html.dark .vp-card.recommended { background: linear-gradient(135deg, #064e3b 0%, #0f172a 100%); }
.vp-card-head { display: flex; align-items: center; gap: 6px; }
.vp-label { font-size: 14px; font-weight: 800; color: #0f172a; }
html.dark .vp-label { color: #f1f5f9; }
.vp-nofit { font-size: 11px; color: #dc2626; }
.vp-title-line { font-size: 12.5px; font-weight: 600; color: #1e40af; }
.vp-specs { font-size: 12px; color: #334155; font-weight: 600; }
html.dark .vp-specs { color: #cbd5e1; }
.vp-meta { display: flex; flex-wrap: wrap; gap: 10px; font-size: 11px; color: #64748b; }
.vp-scene { font-size: 11px; color: #64748b; line-height: 1.4; }
.vp-btn { margin-top: 4px; }

/* ===== 报价单详情抽屉样式 ===== */
.qd-header { padding: 0 0 16px; border-bottom: 1px solid #e5e7eb; margin-bottom: 16px; }
html.dark .qd-header { border-bottom-color: #334155; }
.qd-title-row { display: flex; align-items: center; gap: 6px; margin-bottom: 8px; }
.qd-title { font-size: 15px; font-weight: 700; color: #1e293b; }
.qd-meta { display: flex; flex-wrap: wrap; gap: 16px; font-size: 13px; color: #64748b; }
.qd-meta b { color: #1e293b; font-weight: 600; }
.qd-total-row { margin-top: 12px; display: flex; justify-content: space-between; align-items: center; padding-top: 10px; border-top: 1px dashed #e2e8f0; }
html.dark .qd-total-row { border-top-color: #334155; }
.qd-total-row span { font-size: 13px; color: #64748b; }
.qd-total { font-size: 20px; font-weight: 800; color: #dc2626; font-family: 'JetBrains Mono', monospace; }
.qd-section { margin-bottom: 18px; }
.qd-section-title { font-size: 13px; font-weight: 700; color: #475569; margin-bottom: 8px; }
.qd-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.qd-table th, .qd-table td { padding: 8px 10px; border: 1px solid #e5e7eb; text-align: left; }
.qd-table thead th { background: #f8fafc; font-weight: 600; color: #475569; }
html.dark .qd-table th, html.dark .qd-table td { border-color: #334155; }
html.dark .qd-table thead th { background: #1e293b; color: #94a3b8; }

/* product_recommend artifact */
.rec-header { display: flex; align-items: center; gap: 6px; margin-bottom: 10px; flex-wrap: wrap; }
.rec-title { font-size: 12.5px; font-weight: 700; color: #1e40af; }
.rec-customer-tag { font-size: 11px; background: #e0f2fe; color: #0369a1; padding: 2px 8px; border-radius: 10px; }
.rec-customer-tag.warn { background: #fef3c7; color: #b45309; }

/* 多组布局 */
.rec-groups { display: flex; flex-direction: column; gap: 14px; }
.rec-group { border: 1px solid #e2e8f0; border-radius: 10px; padding: 10px; background: #fafbfc; }
html.dark .rec-group { background: #0f172a; border-color: #334155; }
.rec-group-title { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; flex-wrap: wrap; font-size: 12px; }
.group-badge { background: #1e40af; color: #fff; font-size: 10px; font-weight: 700; padding: 1px 8px; border-radius: 8px; }
.group-kw { font-weight: 700; color: #0f172a; font-family: 'JetBrains Mono', monospace; }
.group-cat { background: #e0f2fe; color: #0369a1; padding: 1px 8px; border-radius: 8px; font-size: 11px; }
.group-qty { color: #64748b; font-weight: 600; }
.group-selected-badge { color: #16a34a; font-weight: 600; margin-left: auto; }

.rec-list { display: flex; flex-direction: column; gap: 6px; max-height: 300px; overflow-y: auto; }
.rec-item {
  display: flex; align-items: center; gap: 10px; padding: 8px 10px;
  border: 1px solid #e2e8f0; border-radius: 8px; cursor: pointer;
  transition: all .15s; background: #fff;
}
.rec-item:hover { border-color: #3b82f6; background: #eff6ff; transform: translateY(-1px); }
.rec-item.selected { border-color: #16a34a; background: #f0fdf4; }
html.dark .rec-item { background: #1e293b; border-color: #334155; }
html.dark .rec-item:hover { border-color: #3b82f6; background: #1e3a5f; }
html.dark .rec-item.selected { border-color: #16a34a; background: #14532d; }
.rec-sku { font-size: 12.5px; font-weight: 700; font-family: 'JetBrains Mono', monospace; color: #1e293b; min-width: 100px; }
.rec-name { font-size: 11.5px; color: #64748b; margin-top: 2px; line-height: 1.3; }
.rec-meta { display: flex; gap: 8px; flex: 1; font-size: 12px; color: #64748b; }
.rec-kw { background: #e2e8f0; color: #475569; padding: 1px 6px; border-radius: 4px; }
.rec-price { font-weight: 600; color: #dc2626; }
.rec-actions { margin-top: 10px; display: flex; justify-content: space-between; align-items: center; }
.rec-hint { font-size: 12px; color: #94a3b8; }
.qd-table .idx { width: 32px; text-align: center; color: #94a3b8; }
.qd-table .right { text-align: right; font-family: 'JetBrains Mono', monospace; color: #1e293b; font-weight: 600; }
.qd-table .mono { font-family: 'JetBrains Mono', monospace; font-size: 12.5px; color: #1e40af; }
.qd-remark { margin-top: 12px; padding: 10px 12px; background: #f8fafc; border-radius: 6px; font-size: 13px; color: #475569; }
html.dark .qd-remark { background: #1e293b; color: #94a3b8; }
.qd-fallback { margin-bottom: 16px; }
.qd-loading { margin-bottom: 16px; }
.qd-footer { margin-top: auto; padding-top: 16px; border-top: 1px solid #e5e7eb; display: flex; gap: 8px; justify-content: flex-end; }
html.dark .qd-footer { border-top-color: #334155; }
.qd-footer { position: sticky; bottom: 0; background: inherit; }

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

/* ===== Agent 报价单 Drawer — 严格对齐图示格式 ===== */
.qsheet {
  font-family: "PingFang SC", "Microsoft YaHei", sans-serif;
  padding: 0 4px;
  color: #1f2937;
  background: #ffffff;
}
/* 1. 大标题 */
.qsheet-title {
  text-align: center;
  font-size: 26px;
  font-weight: 800;
  color: #1e3a8a;
  margin: 6px 0 18px;
  letter-spacing: 3px;
}
/* 2. 蓝色分隔线（位于元信息下方） */
.qsheet-divider {
  border: none;
  border-top: 2px solid #1e40af;
  margin: 10px 0 16px;
}
/* 3. 元信息三栏 */
.qsheet-meta {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  font-size: 14px;
  color: #334155;
  padding: 0 0 4px;
}
.qsheet-meta b { font-weight: 700; color: #0f172a; }
.qsheet-meta .meta-left   { justify-self: start; }
.qsheet-meta .meta-center { justify-self: center; }
.qsheet-meta .meta-right  { justify-self: end; }
.qsheet-meta .mono { font-family: "JetBrains Mono", "Consolas", monospace; }

/* 4. 章节标题（蓝方块 + 黑色粗体 + 灰色数量） */
.qsheet-section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}
.qsheet-dot {
  display: inline-block;
  width: 11px;
  height: 11px;
  border-radius: 2px;
  background: #1e40af;
  flex: none;
  vertical-align: middle;
}
.qsheet-section-name {
  font-size: 15px;
  font-weight: 700;
  color: #0f172a;
}
.qsheet-section-count {
  font-size: 13px;
  color: #94a3b8;
}

/* 5. 表格（单一网格，含合计行） */
.qsheet-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13.5px;
  table-layout: fixed;
}
.qsheet-table th, .qsheet-table td {
  border: 1px solid #334155;
  padding: 11px 12px;
  text-align: left;
  vertical-align: middle;
  word-break: break-word;
}
.qsheet-table thead th {
  background: #ffffff;
  font-weight: 700;
  color: #0f172a;
  font-size: 13.5px;
  text-align: center;
  white-space: nowrap;
}
/* 列宽比例（对齐图示） */
.qsheet-table thead th.col-idx      { width: 44px; }
.qsheet-table thead th.col-name     { width: 25%; }
.qsheet-table thead th.col-sku      { width: 16%; }
.qsheet-table thead th.col-unit     { width: 7%; }
.qsheet-table thead th.col-qty      { width: 7%; }
.qsheet-table thead th.col-price    { width: 13%; }
.qsheet-table thead th.col-subtotal { width: 15%; }
.qsheet-table thead th.col-remark   { width: 9%; }

.qsheet-table td.idx    { text-align: center; color: #64748b; }
.qsheet-table td.center { text-align: center; }
.qsheet-table td.right  { text-align: right; }
.qsheet-table td.strong { font-weight: 700; color: #0f172a; }
.qsheet-table td.sku-link {
  color: #1e40af;
  font-weight: 700;
  font-family: "JetBrains Mono", "Consolas", monospace;
  font-size: 13px;
}

/* 子标题行（配件 / 服务） */
.qsheet-table tr.qsheet-subhead td {
  background: #f8fafc;
  padding: 8px 12px;
}

/* 6. 合计行（tfoot，边界与表格列对齐） */
.qsheet-table tfoot td {
  background: #ffffff;
  padding: 14px 12px;
  font-weight: 700;
  color: #0f172a;
  font-size: 14px;
}
.qsheet-table tfoot td.total-label { text-align: left; }
.qsheet-table tfoot td.total-amount {
  text-align: right;
  font-size: 18px;
  font-family: "JetBrains Mono", "Consolas", monospace;
}
</style>
