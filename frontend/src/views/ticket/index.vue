<template>
  <div class="ticket-page">
    <!-- ========== 顶部工具栏 ========== -->
    <div class="toolbar glass-card">
      <div class="toolbar-left">
        <div class="title">
          <span class="gradient-text">工单中心</span>
          <span class="sub">安装报修 · 工单流转 · 人工协同</span>
        </div>
        <div class="stats-tags">
          <el-tag
            class="stat-tag"
            :class="{ active: statusFilter === 'pending' }"
            effect="plain"
            @click="statusFilter = statusFilter === 'pending' ? null : 'pending'"
          >
            <span class="stat-dot pending" />
            待处理 <b>{{ stats.pending }}</b>
          </el-tag>
          <el-tag
            class="stat-tag"
            :class="{ active: statusFilter === 'processing' }"
            effect="plain"
            @click="statusFilter = statusFilter === 'processing' ? null : 'processing'"
          >
            <span class="stat-dot processing" />
            处理中 <b>{{ stats.processing }}</b>
          </el-tag>
          <el-tag
            class="stat-tag"
            :class="{ active: statusFilter === 'resolved' }"
            effect="plain"
            @click="statusFilter = statusFilter === 'resolved' ? null : 'resolved'"
          >
            <span class="stat-dot resolved" />
            已解决 <b>{{ stats.resolved }}</b>
          </el-tag>
          <el-tag
            class="stat-tag"
            :class="{ active: statusFilter === 'closed' }"
            effect="plain"
            @click="statusFilter = statusFilter === 'closed' ? null : 'closed'"
          >
            <span class="stat-dot closed" />
            已关闭 <b>{{ stats.closed }}</b>
          </el-tag>
        </div>
      </div>
      <div class="toolbar-right">
        <el-input
          v-model="keyword"
          class="search"
          :placeholder="'搜索工单号 / 标题 / 描述'"
          clearable
          :prefix-icon="Search"
          @keyup.enter="handleQuery"
          @clear="handleQuery"
        />
        <el-radio-group v-model="viewMode" size="default" class="view-toggle">
          <el-radio-button value="board">
            <el-icon><Grid /></el-icon> 看板
          </el-radio-button>
          <el-radio-button value="table">
            <el-icon><List /></el-icon> 表格
          </el-radio-button>
        </el-radio-group>
        <el-button type="primary" :icon="Plus" @click="openCreate">创建工单</el-button>
      </div>
    </div>

    <!-- ========== 筛选区（可折叠） ========== -->
    <el-card class="filter-card glass-card" :body-style="{ padding: filterExpanded ? '16px 20px' : '0 20px' }" shadow="never">
      <div class="filter-head" @click="filterExpanded = !filterExpanded">
        <span class="filter-title">筛选条件</span>
        <el-icon class="expand-icon" :class="{ up: filterExpanded }">
          <ArrowUp />
        </el-icon>
      </div>
      <div v-show="filterExpanded" class="filter-body">
        <el-form :model="filters" inline label-width="72px" size="default">
          <el-form-item label="状态">
            <el-select v-model="filters.status" placeholder="全部" clearable style="width: 160px">
              <el-option label="待处理" value="pending" />
              <el-option label="处理中" value="processing" />
              <el-option label="已解决" value="resolved" />
              <el-option label="已关闭" value="closed" />
            </el-select>
          </el-form-item>
          <el-form-item label="类型">
            <el-select v-model="filters.type" placeholder="全部" clearable style="width: 160px">
              <el-option label="安装" value="install" />
              <el-option label="售后" value="after_sales" />
              <el-option label="投诉" value="complaint" />
            </el-select>
          </el-form-item>
          <el-form-item label="优先级">
            <el-select v-model="filters.priority" placeholder="全部" clearable style="width: 160px">
              <el-option label="低" value="low" />
              <el-option label="正常" value="normal" />
              <el-option label="高" value="high" />
              <el-option label="紧急" value="urgent" />
            </el-select>
          </el-form-item>
          <el-form-item label="处理人">
            <el-select v-model="filters.handler_id" placeholder="全部" clearable style="width: 180px" filterable>
              <el-option
                v-for="u in userOptions"
                :key="u.id"
                :label="u.name"
                :value="u.id"
              />
            </el-select>
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :icon="Search" @click="handleQuery">查询</el-button>
            <el-button :icon="Refresh" @click="handleReset">重置</el-button>
          </el-form-item>
        </el-form>
      </div>
    </el-card>

    <!-- ========== 看板视图 ========== -->
    <div v-if="viewMode === 'board'" class="board">
      <div v-for="col in boardColumns" :key="col.status_code" class="board-col glass-card">
        <div class="col-head">
          <span class="col-dot" :style="{ background: col.color, boxShadow: `0 0 10px ${col.color}` }" />
          <span class="col-title">{{ col.label }}</span>
          <span class="col-count">{{ col.items.length }}</span>
        </div>
        <el-scrollbar class="col-body">
          <div
            v-for="t in col.items"
            :key="t.id"
            class="ticket-card"
            @click="openDetail(t)"
          >
            <div class="ticket-top">
              <el-tag size="small" :type="typeTag(t.type)" effect="dark">{{ t.type_label }}</el-tag>
              <el-tag
                size="small"
                :type="priorityTag(t.priority)"
                effect="plain"
                class="pri-tag"
              >
                {{ priorityLabel(t.priority) }}
              </el-tag>
            </div>
            <div class="ticket-title">{{ t.title }}</div>
            <div v-if="t.description" class="ticket-desc">{{ t.description }}</div>
            <div class="ticket-foot">
              <el-avatar :size="22" class="mini-avatar">
                {{ (t.handler?.name || '未').charAt(0) }}
              </el-avatar>
              <span class="assignee">{{ t.handler?.name || '未分配' }}</span>
              <span class="time">{{ formatTime(t.created_at) }}</span>
            </div>
          </div>
        </el-scrollbar>
      </div>
    </div>

    <!-- ========== 表格视图 ========== -->
    <div v-else class="table-wrap glass-card">
      <el-table :data="tableItems" v-loading="loading" stripe style="width: 100%">
        <el-table-column prop="ticket_no" label="工单号" width="150">
          <template #default="{ row }">
            <span class="mono">#{{ row.ticket_no }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="type" label="类型" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="typeTag(row.type)" effect="dark">{{ row.type_label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="title" label="标题" min-width="200" show-overflow-tooltip />
        <el-table-column prop="priority" label="优先级" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="priorityTag(row.priority)">{{ priorityLabel(row.priority) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="handler" label="处理人" width="140">
          <template #default="{ row }">
            <div class="handler-cell">
              <el-avatar :size="24" class="mini-avatar">
                {{ (row.handler?.name || '未').charAt(0) }}
              </el-avatar>
              <span>{{ row.handler?.name || '未分配' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTag(row.status)">{{ row.status_label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="contact" label="联系方式" width="140" show-overflow-tooltip />
        <el-table-column prop="created_at" label="创建时间" width="170">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row as TicketOut)">详情</el-button>
            <el-button link type="primary" size="small" @click="openEdit(row as TicketOut)">编辑</el-button>
            <el-button link type="primary" size="small" @click="openDetailAndFlow(row as TicketOut)">流转</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div class="pager">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :page-sizes="[10, 20, 50]"
          :total="total"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @size-change="loadList"
          @current-change="loadList"
        />
      </div>
    </div>

    <!-- ========== 创建/编辑 弹窗 ========== -->
    <el-dialog
      v-model="editDialog.visible"
      :title="editDialog.isCreate ? '创建工单' : '编辑工单'"
      width="560px"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <el-form :model="editDialog.form" label-width="100px" :rules="editRules" ref="editFormRef">
        <el-form-item label="工单类型" prop="type">
          <el-radio-group v-model="editDialog.form.type">
            <el-radio value="install">安装</el-radio>
            <el-radio value="after_sales">售后</el-radio>
            <el-radio value="complaint">投诉</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="优先级" prop="priority">
          <el-select v-model="editDialog.form.priority" style="width: 100%">
            <el-option label="低" value="low" />
            <el-option label="正常" value="normal" />
            <el-option label="高" value="high" />
            <el-option label="紧急" value="urgent" />
          </el-select>
        </el-form-item>
        <el-form-item label="标题" prop="title">
          <el-input v-model="editDialog.form.title" maxlength="255" show-word-limit placeholder="请简要描述问题" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="editDialog.form.description"
            type="textarea"
            :rows="3"
            maxlength="1000"
            show-word-limit
            placeholder="详细描述问题现象、复现步骤等"
          />
        </el-form-item>
        <el-form-item label="联系人">
          <el-input v-model="editDialog.form.contact" placeholder="姓名 / 电话" />
        </el-form-item>
        <el-form-item label="位置">
          <el-input v-model="editDialog.form.location" placeholder="站点名称 / 地址" />
        </el-form-item>
        <el-form-item label="设备信息">
          <el-input v-model="editDialog.form.device_info" placeholder="桩编号 / 型号 / 固件版本等" />
        </el-form-item>
        <el-form-item label="处理人">
          <el-select
            v-model="editDialog.form.handler_id"
            placeholder="选择运维工程师"
            clearable
            filterable
            allow-create
            default-first-option
            style="width: 100%"
          >
            <el-option
              v-for="u in userOptions"
              :key="u.id"
              :label="u.name || u.username"
              :value="u.id"
            >
              <div style="display:flex;justify-content:space-between;align-items:center;width:100%">
                <span>{{ u.name || u.username }}</span>
                <el-tag size="small" effect="plain" type="warning">运维</el-tag>
              </div>
            </el-option>
          </el-select>
          <div class="form-hint">留空创建后可在详情页转派</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="editDialog.saving" @click="handleSubmitEdit">保存</el-button>
      </template>
    </el-dialog>

    <!-- ========== 详情抽屉 ========== -->
    <el-drawer
      v-model="detailDrawer.visible"
      direction="rtl"
      size="720px"
      destroy-on-close
      class="detail-drawer"
    >
      <template v-if="detailDrawer.data">
        <!-- ===== 顶部标题区 ===== -->
        <div class="dd-header">
          <div class="dd-title-row">
            <div class="dd-title">{{ detailDrawer.data.title }}</div>
            <div class="dd-actions">
              <el-button link type="primary" @click="openEdit(detailDrawer.data)">
                <el-icon><Edit /></el-icon> 编辑
              </el-button>
              <el-button
                v-if="userStore.isAdmin"
                link type="danger"
                :icon="Delete"
                @click="handleDelete(detailDrawer.data!)"
              >
                删除
              </el-button>
            </div>
          </div>
          <div class="dd-meta-row">
            <el-tag size="small" :type="typeTag(detailDrawer.data.type)" effect="dark">
              {{ detailDrawer.data.type_label }}
            </el-tag>
            <el-tag
              size="small"
              :type="priorityTag(detailDrawer.data.priority)"
              effect="light"
              class="dd-pri"
            >
              {{ priorityLabel(detailDrawer.data.priority) }}
            </el-tag>
            <el-tag
              size="small"
              :type="statusTag(detailDrawer.data.status)"
              effect="plain"
              class="dd-status"
            >
              {{ detailDrawer.data.status_label }}
            </el-tag>
            <span class="dd-sep">·</span>
            <span class="dd-ticket-no mono">#{{ detailDrawer.data.ticket_no }}</span>
            <span class="dd-sep">·</span>
            <span class="dd-time">{{ formatTime(detailDrawer.data.created_at) }}</span>
          </div>
        </div>

        <!-- ===== 基础信息卡片 ===== -->
        <div class="dd-info-card">
          <div class="dd-info-grid">
            <div class="dd-info-item">
              <span class="dd-ico">
                <el-icon><User /></el-icon>
              </span>
              <div class="dd-ico-body">
                <div class="dd-ico-lbl">处理人</div>
                <div class="dd-ico-val">
                  <el-avatar :size="20" class="mini-avatar">
                    {{ (detailDrawer.data.handler?.name || '未').charAt(0) }}
                  </el-avatar>
                  {{ detailDrawer.data.handler?.name || '未分配' }}
                  <el-button link type="primary" size="small" class="dd-assign" @click="openAssign(detailDrawer.data!)">
                    转派
                  </el-button>
                </div>
              </div>
            </div>
            <div class="dd-info-item">
              <span class="dd-ico">
                <el-icon><ChatDotRound /></el-icon>
              </span>
              <div class="dd-ico-body">
                <div class="dd-ico-lbl">联系方式</div>
                <div class="dd-ico-val">{{ detailDrawer.data.contact || '—' }}</div>
              </div>
            </div>
            <div class="dd-info-item">
              <span class="dd-ico">
                <el-icon><Location /></el-icon>
              </span>
              <div class="dd-ico-body">
                <div class="dd-ico-lbl">位置</div>
                <div class="dd-ico-val">{{ detailDrawer.data.location || '—' }}</div>
              </div>
            </div>
            <div class="dd-info-item">
              <span class="dd-ico">
                <el-icon><Monitor /></el-icon>
              </span>
              <div class="dd-ico-body">
                <div class="dd-ico-lbl">设备信息</div>
                <div class="dd-ico-val">{{ detailDrawer.data.device_info || '—' }}</div>
              </div>
            </div>
          </div>

          <div class="dd-time-row">
            <span class="dd-time-label">创建</span>
            <span class="dd-time-val">{{ formatTime(detailDrawer.data.created_at) }}</span>
            <span class="dd-time-label">更新</span>
            <span class="dd-time-val">{{ formatTime(detailDrawer.data.updated_at) }}</span>
          </div>
        </div>

        <!-- ===== 问题描述 ===== -->
        <div v-if="detailDrawer.data.description" class="dd-desc">
          <div class="dd-desc-header">问题描述</div>
          <div class="dd-desc-body">{{ detailDrawer.data.description }}</div>
        </div>

        <!-- ===== 状态流转操作 ===== -->
        <div class="dd-flow">
          <template v-if="detailDrawer.data.status === 'pending'">
            <el-button type="primary" class="flow-main" @click="openFlow('processing')">
              <el-icon><Select /></el-icon>接单处理
            </el-button>
            <el-button @click="openAssign(detailDrawer.data)">转派</el-button>
          </template>
          <template v-else-if="detailDrawer.data.status === 'processing'">
            <el-button type="success" class="flow-main" @click="openFlow('resolved')">
              <el-icon><CircleCheck /></el-icon>标记已解决
            </el-button>
            <el-button @click="openAssign(detailDrawer.data)">转派</el-button>
          </template>
          <template v-else-if="detailDrawer.data.status === 'resolved'">
            <el-button type="primary" class="flow-main" @click="openFlow('closed', true)">
              <el-icon><Check /></el-icon>关闭工单
            </el-button>
            <el-button plain @click="openFlow('processing')">重开处理</el-button>
          </template>
          <template v-else-if="detailDrawer.data.status === 'closed'">
            <el-button type="primary" class="flow-main" plain @click="openFlow('processing')">
              <el-icon><RefreshLeft /></el-icon>重开工单
            </el-button>
          </template>
        </div>

        <!-- ===== Tab 区 ===== -->
        <el-tabs v-model="detailDrawer.tab" class="dd-tabs">
          <!-- 评论区 -->
          <el-tab-pane name="comments">
            <template #label>
              <span>评论</span>
              <el-badge v-if="detailDrawer.data.comments?.length" :value="detailDrawer.data.comments.length" class="tab-badge" />
            </template>
            <el-timeline v-if="detailDrawer.data.comments?.length" class="dd-comment-tl">
              <el-timeline-item
                v-for="c in detailDrawer.data.comments"
                :key="c.id"
                :timestamp="formatTime(c.created_at)"
                placement="top"
                type="primary"
              >
                <div class="dd-comment">
                  <div class="dd-comment-head">
                    <el-avatar :size="24" class="mini-avatar">
                      {{ (c.user?.name || '系').charAt(0) }}
                    </el-avatar>
                    <span class="dd-comment-user">{{ c.user?.name || '系统' }}</span>
                  </div>
                  <div class="dd-comment-body">{{ c.content }}</div>
                </div>
              </el-timeline-item>
            </el-timeline>
            <el-empty v-else description="暂无评论" :image-size="60" />

            <!-- 发评论 -->
            <div class="dd-comment-form">
              <el-input
                v-model="commentDraft.content"
                type="textarea"
                :rows="2"
                maxlength="1000"
                show-word-limit
                placeholder="输入评论或备注内容..."
                resize="none"
              />
              <div class="dd-comment-bar">
                <div class="dd-comment-tip">💬 工单处理备注（所有参与方可见）</div>
                <div class="dd-comment-right">
                  <el-upload
                    :auto-upload="false"
                    :show-file-list="false"
                    :on-change="handlePickAttachment"
                  >
                    <el-button size="small" :icon="Paperclip">附件</el-button>
                  </el-upload>
                  <el-button type="primary" size="small" :icon="ChatDotRound" :loading="commentDraft.sending" @click="sendComment">
                    发送
                  </el-button>
                </div>
              </div>
            </div>
          </el-tab-pane>

          <!-- 附件区 -->
          <el-tab-pane name="attachments">
            <template #label>
              <span>附件</span>
              <el-badge v-if="detailDrawer.data.attachments?.length" :value="detailDrawer.data.attachments.length" class="tab-badge" />
            </template>
            <div v-if="detailDrawer.data.attachments?.length" class="dd-attachments">
              <div v-for="row in detailDrawer.data.attachments" :key="row.id" class="dd-att-item">
                <div class="dd-att-ico">
                  <el-icon><FolderOpened /></el-icon>
                </div>
                <div class="dd-att-info">
                  <div class="dd-att-name">{{ row.filename }}</div>
                  <div class="dd-att-meta">
                    {{ formatSize(row.size_bytes) }} · {{ row.uploader?.name || '系统' }} · {{ formatTime(row.created_at) }}
                  </div>
                </div>
                <div class="dd-att-ops">
                  <el-button link type="primary" size="small" :href="row.url" target="_blank">下载</el-button>
                  <el-button link type="danger" size="small" @click="removeAttachment(row)">删除</el-button>
                </div>
              </div>
            </div>
            <el-empty v-else description="暂无附件" :image-size="60" />
          </el-tab-pane>

          <!-- 操作日志 -->
          <el-tab-pane label="操作日志" name="logs">
            <el-timeline v-if="detailDrawer.data.logs?.length" class="dd-log-tl">
              <el-timeline-item
                v-for="l in detailDrawer.data.logs"
                :key="l.id"
                :timestamp="formatTime(l.created_at)"
                placement="top"
                :hollow="false"
              >
                <div class="dd-log">
                  <div class="dd-log-head">
                    <el-tag size="small" effect="plain" type="info" class="dd-log-action">{{ l.action }}</el-tag>
                    <span class="dd-log-op">{{ l.operator?.name || '系统' }}</span>
                  </div>
                  <div v-if="l.note" class="dd-log-note">{{ l.note }}</div>
                </div>
              </el-timeline-item>
            </el-timeline>
            <el-empty v-else description="暂无日志" :image-size="60" />
          </el-tab-pane>
        </el-tabs>
      </template>
    </el-drawer>

    <!-- ========== 流转/分配 弹窗 ========== -->
    <el-dialog
      v-model="flowDialog.visible"
      :title="flowDialog.title"
      width="440px"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <el-form :model="flowDialog.form" label-width="80px">
        <el-form-item v-if="flowDialog.mode === 'assign'" label="处理人">
          <el-select v-model="flowDialog.form.handler_id" placeholder="选择处理人" style="width: 100%" filterable>
            <el-option
              v-for="u in userOptions"
              :key="u.id"
              :label="u.name"
              :value="u.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="备注">
          <el-input
            v-model="flowDialog.form.note"
            type="textarea"
            :rows="3"
            maxlength="500"
            placeholder="可填写备注说明（关闭工单必填）"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="flowDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="flowDialog.submitting" @click="handleSubmitFlow">确认</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import {
  Search,
  Plus,
  Refresh,
  RefreshLeft,
  Grid,
  List,
  ArrowUp,
  User,
  Paperclip,
  ChatDotRound,
  Select,
  CircleCheck,
  Check,
  Delete,
  Edit,
  Location,
  Monitor,
  FolderOpened,
} from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'
import { systemApi } from '@/api/system'
import {
  ticketApi,
  type TicketOut,
  type TicketDetail,
  type TicketType,
  type TicketPriority,
  type TicketStatus,
  type TicketStats,
  type TicketUser,
} from '@/api/ticket'

const userStore = useUserStore()

// ============ 基础状态 ============
const loading = ref(false)
const viewMode = ref<'board' | 'table'>('board')
const filterExpanded = ref(true)
const keyword = ref('')
const statusFilter = ref<TicketStatus | null>(null)

const stats = reactive<TicketStats>({
  pending: 0, processing: 0, resolved: 0, closed: 0, total: 0,
  mine_pending: 0, mine_processing: 0, mine_resolved: 0,
})

// ============ 列表 & 筛选 ============
const tableItems = ref<TicketOut[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(10)

const filters = reactive({
  status: null as TicketStatus | null,
  type: null as TicketType | null,
  priority: null as TicketPriority | null,
  handler_id: null as number | null,
})

// 看板列配置
const boardColumns = computed(() => {
  const cols = [
    { status_code: 'pending' as TicketStatus, label: '待处理', color: '#faad14' },
    { status_code: 'processing' as TicketStatus, label: '处理中', color: '#2563eb' },
    { status_code: 'resolved' as TicketStatus, label: '已解决', color: '#1e40af' },
    { status_code: 'closed' as TicketStatus, label: '已关闭', color: '#8c8c8c' },
  ]
  return cols.map(c => ({
    ...c,
    items: tableItems.value.filter(t => t.status === c.status_code),
  }))
})

// ============ 类型映射 ============
function typeTag(t: TicketType) {
  return { install: 'primary', after_sales: 'success', complaint: 'danger' }[t] as 'primary' | 'success' | 'danger'
}
function priorityTag(p: TicketPriority) {
  return { low: 'info', normal: '', high: 'warning', urgent: 'danger' }[p] as any
}
function priorityLabel(p: TicketPriority) {
  return { low: '低', normal: '正常', high: '高', urgent: '紧急' }[p]
}
function statusTag(s: TicketStatus) {
  return { pending: 'warning', processing: 'primary', resolved: 'success', closed: 'info' }[s] as any
}
function formatTime(s: string) {
  if (!s) return '-'
  return s.replace('T', ' ').slice(0, 19)
}
function formatSize(bytes: number) {
  if (!bytes) return '0 B'
  const u = ['B', 'KB', 'MB', 'GB']
  let i = 0
  let v = bytes
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++ }
  return v.toFixed(v >= 100 ? 0 : 1) + ' ' + u[i]
}

// ============ 数据加载 ============
async function loadStats() {
  try {
    Object.assign(stats, await ticketApi.stats())
  } catch {
    /* ignore */
  }
}
async function loadList() {
  loading.value = true
  try {
    const params = {
      page: page.value,
      size: pageSize.value,
      status: statusFilter.value || filters.status,
      type: filters.type,
      priority: filters.priority,
      handler_id: filters.handler_id,
      keyword: keyword.value || null,
    }
    const res = await ticketApi.list(params)
    tableItems.value = res.items
    total.value = res.total
  } catch (e: any) {
    ElMessage.error('加载工单列表失败')
  } finally {
    loading.value = false
  }
}
async function loadUsers() {
  try {
    // 工单处理人 = 运维工程师角色
    const res = await systemApi.userList({ role: 'engineer' }) as any
    userOptions.value = Array.isArray(res) ? res : (res?.items || res?.data || [])
  } catch {
    userOptions.value = []
  }
}
const userOptions = ref<TicketUser[]>([])

function handleQuery() { page.value = 1; loadList() }
function handleReset() {
  keyword.value = ''
  statusFilter.value = null
  filters.status = null
  filters.type = null
  filters.priority = null
  filters.handler_id = null
  page.value = 1
  loadList()
}

// ============ 创建/编辑 ============
const editFormRef = ref<FormInstance>()
const editRules: FormRules = {
  type: [{ required: true, message: '请选择工单类型', trigger: 'change' }],
  priority: [{ required: true, message: '请选择优先级', trigger: 'change' }],
  title: [{ required: true, message: '请输入标题', trigger: 'blur' }, { max: 255, message: '标题最多 255 字' }],
}
const editDialog = reactive({
  visible: false,
  isCreate: true,
  saving: false,
  form: {
    type: 'install' as TicketType,
    priority: 'normal' as TicketPriority,
    title: '',
    description: '',
    contact: '',
    location: '',
    device_info: '',
    handler_id: null as number | null,
  },
  current: null as TicketOut | null,
})

function openCreate() {
  Object.assign(editDialog.form, {
    type: 'install', priority: 'normal',
    title: '', description: '', contact: '', location: '', device_info: '',
    handler_id: null,
  })
  editDialog.isCreate = true
  editDialog.current = null
  editDialog.visible = true
}
function openEdit(t: TicketOut) {
  editDialog.current = t
  editDialog.isCreate = false
  Object.assign(editDialog.form, {
    type: t.type,
    priority: t.priority,
    title: t.title,
    description: t.description || '',
    contact: t.contact || '',
    location: t.location || '',
    device_info: t.device_info || '',
    handler_id: t.handler?.id || null,
  })
  editDialog.visible = true
}
async function handleSubmitEdit() {
  await editFormRef.value?.validate()
  editDialog.saving = true
  try {
    if (editDialog.isCreate) {
      await ticketApi.create({ ...editDialog.form })
      ElMessage.success('创建成功')
    } else if (editDialog.current) {
      await ticketApi.update(editDialog.current.ticket_no, { ...editDialog.form })
      ElMessage.success('更新成功')
      // 如果详情抽屉开着，刷新详情
      if (detailDrawer.visible && detailDrawer.current === editDialog.current.ticket_no) {
        await loadDetail(editDialog.current.ticket_no)
      }
    }
    editDialog.visible = false
    await Promise.all([loadList(), loadStats()])
  } catch (e: any) {
    if (e?.message && !e.message.includes('validate')) ElMessage.error(e.message || '保存失败')
  } finally {
    editDialog.saving = false
  }
}

// ============ 详情抽屉 ============
const detailDrawer = reactive({
  visible: false,
  data: null as TicketDetail | null,
  tab: 'comments',
  current: '',
})

async function loadDetail(ticketNo: string) {
  detailDrawer.data = await ticketApi.detail(ticketNo)
}
function openDetail(t: TicketOut) {
  detailDrawer.current = t.ticket_no
  detailDrawer.visible = true
  detailDrawer.tab = 'comments'
  loadDetail(t.ticket_no)
}
function openDetailAndFlow(t: TicketOut) { openDetail(t) }

// ============ 评论 ============
const commentDraft = reactive({
  content: '',
  sending: false,
})
async function sendComment() {
  if (!commentDraft.content.trim()) { ElMessage.warning('请输入评论内容'); return }
  if (!detailDrawer.data) return
  commentDraft.sending = true
  try {
    await ticketApi.addComment(detailDrawer.data.ticket_no, {
      content: commentDraft.content.trim(),
    })
    commentDraft.content = ''
    await loadDetail(detailDrawer.data.ticket_no)
    ElMessage.success('评论已发送')
  } catch (e: any) {
    ElMessage.error(e?.message || '发送失败')
  } finally {
    commentDraft.sending = false
  }
}

async function handlePickAttachment(file: any) {
  if (!detailDrawer.data) return
  try {
    await ticketApi.uploadAttachment(detailDrawer.data.ticket_no, file.raw || file)
    await loadDetail(detailDrawer.data.ticket_no)
    ElMessage.success('附件已上传')
  } catch (e: any) {
    ElMessage.error(e?.message || '上传失败')
  }
}
async function removeAttachment(row: any) {
  try {
    await ElMessageBox.confirm('确认删除该附件？', '提示', { type: 'warning' })
    await ticketApi.deleteAttachment(row.id)
    if (detailDrawer.data) await loadDetail(detailDrawer.data.ticket_no)
    ElMessage.success('已删除')
  } catch { /* cancel */ }
}

// ============ 流转 / 转派 ============
const flowDialog = reactive({
  visible: false,
  mode: 'flow' as 'flow' | 'assign',
  title: '',
  targetStatus: null as TicketStatus | null,
  submitting: false,
  form: {
    handler_id: null as number | null,
    note: '',
  },
})

function openFlow(target: TicketStatus, requireNote = false) {
  if (target === 'closed') {
    flowDialog.title = '关闭工单'
  } else if (target === 'processing') {
    flowDialog.title = detailDrawer.data?.status === 'closed' ? '重开工单' : '接单 / 处理'
  } else if (target === 'resolved') {
    flowDialog.title = '标记已解决'
  } else {
    flowDialog.title = '状态流转'
  }
  flowDialog.mode = 'flow'
  flowDialog.targetStatus = target
  flowDialog.form.note = ''
  ;(flowDialog as any).requireNote = requireNote
  flowDialog.visible = true
}

function openAssign(t: TicketOut | TicketDetail) {
  flowDialog.mode = 'assign'
  flowDialog.title = '转派处理人'
  flowDialog.targetStatus = null
  flowDialog.form.note = ''
  flowDialog.form.handler_id = t.handler?.id ?? null
  ;(flowDialog as any).requireNote = false
  flowDialog.visible = true
}

async function handleSubmitFlow() {
  if (!detailDrawer.data) return
  const requireNote = (flowDialog as any).requireNote
  if (requireNote && !flowDialog.form.note.trim()) {
    ElMessage.warning('关闭工单需填写备注')
    return
  }
  flowDialog.submitting = true
  try {
    if (flowDialog.mode === 'flow' && flowDialog.targetStatus) {
      await ticketApi.changeStatus(detailDrawer.data.ticket_no, {
        target_status: flowDialog.targetStatus,
        note: flowDialog.form.note.trim() || undefined,
      })
    } else if (flowDialog.mode === 'assign') {
      await ticketApi.assign(detailDrawer.data.ticket_no, {
        handler_id: flowDialog.form.handler_id,
        note: flowDialog.form.note.trim() || undefined,
      })
    }
    flowDialog.visible = false
    ElMessage.success('操作成功')
    await Promise.all([
      loadDetail(detailDrawer.data.ticket_no),
      loadList(),
      loadStats(),
    ])
  } catch (e: any) {
    ElMessage.error(e?.message || '操作失败')
  } finally {
    flowDialog.submitting = false
  }
}

async function handleDelete(t: TicketOut) {
  try {
    await ElMessageBox.confirm(`确认删除工单 #${t.ticket_no}？此操作不可恢复。`, '危险操作', {
      type: 'error', confirmButtonText: '删除', cancelButtonText: '取消',
    })
    await ticketApi.delete(t.ticket_no)
    detailDrawer.visible = false
    ElMessage.success('已删除')
    await Promise.all([loadList(), loadStats()])
  } catch { /* cancel */ }
}

// ============ 初始化 ============
onMounted(async () => {
  await Promise.all([loadList(), loadStats(), loadUsers()])
})
</script>

<style lang="scss" scoped>
.form-hint {
  font-size: 12px;
  color: #94a3b8;
  margin-top: 4px;
}
html.dark .form-hint { color: #6b7a99; }
// ========= 通用 =========
.ticket-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
  height: 100%;
}
.mono { font-family: 'JetBrains Mono', Menlo, monospace; letter-spacing: 0.3px; }
.flex { display: inline-flex; align-items: center; gap: 6px; }

// ========= 顶部工具栏 =========
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 14px 20px;
  gap: 16px;
  flex-wrap: wrap;
  flex-shrink: 0;

  .toolbar-left {
    display: flex;
    align-items: center;
    gap: 18px;
    flex-wrap: wrap;
  }
  .toolbar-right {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }
  .title {
    display: flex;
    align-items: baseline;
    gap: 12px;
    .gradient-text {
      font-size: 18px;
      font-weight: 700;
      background: linear-gradient(135deg, #1e40af, #2563eb, #6366f1);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      background-clip: text;
    }
    .sub {
      font-size: 12px;
      color: $text-secondary;
    }
  }

  .stats-tags { display: flex; gap: 8px; flex-wrap: wrap; }
  .stat-tag {
    cursor: pointer;
    transition: all 0.2s;
    &:hover { transform: translateY(-1px); }
    &.active { border-color: #2563eb !important; background: rgba(37, 99, 235, 0.12) !important; }
    b { font-weight: 700; margin-left: 4px; }
  }
  .stat-dot {
    display: inline-block;
    width: 8px; height: 8px;
    border-radius: 50%;
    margin-right: 4px;
    vertical-align: middle;
    &.pending    { background: #faad14; }
    &.processing { background: #2563eb; }
    &.resolved   { background: #10b981; }
    &.closed     { background: #8c8c8c; }
  }

  .search { width: 260px; }
  .view-toggle { margin: 0 4px; }
}

// ========= 筛选区 =========
.filter-card {
  :deep(.el-card__body) { padding: 0; }
}
.filter-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 20px;
  cursor: pointer;
  user-select: none;
  border-bottom: 1px solid transparent;
  .filter-title { font-weight: 600; font-size: 13px; }
  .expand-icon { transition: transform 0.2s; }
  .expand-icon.up { transform: rotate(180deg); }
}
.filter-body {
  padding: 16px 20px;
}

// ========= 看板 =========
.board {
  flex: 1;
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  min-height: 0;
}
.board-col {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  padding: 0;
  min-height: 0;
}
.col-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 14px 16px;
  border-bottom: 1px solid rgba(37, 99, 235, 0.15);
  flex-shrink: 0;
  .col-dot {
    width: 9px; height: 9px; border-radius: 50%;
  }
  .col-title { font-size: 14px; font-weight: 600; }
  .col-count {
    margin-left: auto;
    font-size: 12px;
    background: rgba(128, 128, 128, 0.12);
    padding: 2px 10px;
    border-radius: 10px;
  }
}
html.dark .col-head {
  border-bottom-color: rgba(37, 99, 235, 0.15);
  .col-title { color: #e6f1ff; }
  .col-count { color: #a9b8d4; background: rgba(255,255,255,0.06); }
}
html:not(.dark) .col-head {
  border-bottom-color: #e5e7eb;
  .col-title { color: #1f2937; }
  .col-count { color: #64748b; background: #f1f5f9; }
}
.col-body { flex: 1; padding: 12px; min-height: 0; }

.ticket-card {
  border-radius: 10px;
  padding: 12px;
  margin-bottom: 10px;
  transition: all 0.2s;
  cursor: pointer;
  &:hover { transform: translateY(-2px); }
  .ticket-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 8px;
    gap: 6px;
    .pri-tag { flex-shrink: 0; }
  }
  .ticket-title {
    font-size: 14px; font-weight: 600;
    margin-bottom: 4px;
    overflow: hidden; text-overflow: ellipsis;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
  }
  .ticket-desc {
    font-size: 12px; line-height: 1.5;
    margin-bottom: 10px;
    overflow: hidden; text-overflow: ellipsis;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
  }
  .ticket-foot {
    display: flex; align-items: center; gap: 6px;
    font-size: 11px;
    .time { margin-left: auto; }
  }
  .mini-avatar {
    background: linear-gradient(135deg, #1e40af, #2563eb);
    color: #fff; font-size: 11px;
  }
}
html.dark .ticket-card {
  background: rgba(18, 27, 46, 0.6);
  border: 1px solid rgba(37, 99, 235, 0.15);
  &:hover { border-color: #1e40af; box-shadow: 0 6px 16px rgba(0,0,0,0.3); }
  .ticket-title { color: #e6f1ff; }
  .ticket-desc, .ticket-foot { color: #a9b8d4; }
}
html:not(.dark) .ticket-card {
  background: #fff;
  border: 1px solid #e5e7eb;
  &:hover { border-color: #1e40af; box-shadow: 0 4px 14px rgba(37,99,235,0.15); }
  .ticket-title { color: #1f2937; }
  .ticket-desc, .ticket-foot { color: #64748b; }
}

// ========= 表格 =========
.table-wrap {
  padding: 0;
  overflow: hidden;
  :deep(.el-table) {
    background: transparent;
    th.el-table__cell { background: transparent !important; }
  }
  .handler-cell { display: inline-flex; align-items: center; gap: 6px; }
}
.pager {
  display: flex;
  justify-content: flex-end;
  padding: 12px 20px 16px;
}

// ========= 详情抽屉 =========
:deep(.detail-drawer .el-drawer__header) { display: none; }
:deep(.detail-drawer .el-drawer__body) {
  padding: 20px 24px 24px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  overflow-y: auto;
}

// --- 顶部标题区 ---
.dd-header {
  padding-bottom: 14px;
  border-bottom: 1px solid rgba(37, 99, 235, 0.12);
}
.dd-title-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.dd-title {
  font-size: 18px;
  font-weight: 600;
  line-height: 1.3;
  color: $text-primary;
}
.dd-actions {
  display: flex;
  gap: 2px;
  flex-shrink: 0;
}
.dd-meta-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
  flex-wrap: wrap;
  font-size: 12px;
  color: $text-secondary;
}
.dd-sep { opacity: 0.4; }
.dd-ticket-no {
  font-family: 'JetBrains Mono', Menlo, monospace;
  font-size: 12px;
  padding: 1px 7px;
  background: rgba(37, 99, 235, 0.1);
  border-radius: 4px;
  color: #2563eb;
}
.dd-time { opacity: 0.85; }

// --- 基础信息卡片 ---
.dd-info-card {
  padding: 16px 18px;
  border-radius: 12px;
  border: 1px solid rgba(37, 99, 235, 0.12);
}
.dd-info-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px 18px;
}
.dd-info-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 8px;
  transition: background 0.15s;
  &:hover { background: rgba(37, 99, 235, 0.1); }
}
.dd-ico {
  width: 28px; height: 28px;
  display: flex; align-items: center; justify-content: center;
  flex-shrink: 0;
  border-radius: 8px;
  background: linear-gradient(135deg, #1e40af, #2563eb);
  color: #fff;
  font-size: 14px;
}
.dd-ico-body { flex: 1; min-width: 0; }
.dd-ico-lbl {
  font-size: 11px;
  color: $text-secondary;
  margin-bottom: 3px;
  letter-spacing: 0.3px;
}
.dd-ico-val {
  font-size: 13px;
  font-weight: 500;
  color: $text-primary;
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  .mini-avatar { background: linear-gradient(135deg, #1e40af, #2563eb); color: #fff; font-size: 10px; }
}
.dd-assign { margin-left: auto; }

.dd-time-row {
  display: flex;
  gap: 16px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed rgba(37, 99, 235, 0.18);
  font-size: 12px;
}
.dd-time-label {
  color: $text-secondary;
  width: 28px;
  flex-shrink: 0;
}
.dd-time-val { color: $text-primary; font-family: 'JetBrains Mono', Menlo, monospace; font-size: 12px; }

// --- 问题描述 ---
.dd-desc {
  border-left: 3px solid #2563eb;
  padding: 10px 14px;
  border-radius: 0 8px 8px 0;
}
.dd-desc-header {
  font-size: 11px;
  font-weight: 600;
  color: #2563eb;
  letter-spacing: 0.5px;
  margin-bottom: 6px;
  text-transform: uppercase;
}
.dd-desc-body {
  font-size: 13px;
  line-height: 1.75;
  color: $text-primary;
  white-space: pre-wrap;
}

// --- 流转操作 ---
.dd-flow {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid rgba(37, 99, 235, 0.12);
  flex-wrap: wrap;
}
.flow-main { font-weight: 600; }

// --- Tab 区 ---
.dd-tabs {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  :deep(.el-tabs__nav) { border: none !important; gap: 6px; }
  :deep(.el-tabs__item) {
    padding: 8px 14px;
    border-radius: 8px 8px 0 0;
    font-weight: 500;
  }
  :deep(.el-tabs__item.is-active) {
    background: rgba(37, 99, 235, 0.1);
    color: #2563eb;
  }
  :deep(.el-tabs__active-bar) { background-color: #2563eb; height: 2px; }
  :deep(.el-tabs__content) { flex: 1; overflow-y: auto; padding: 8px 4px 4px; }
}
.tab-badge {
  margin-left: 4px;
  :deep(.el-badge__content) {
    font-size: 10px;
    height: 16px;
    line-height: 16px;
    padding: 0 5px;
    border: none;
    background: #2563eb;
  }
}

// --- 评论时间线 ---
.dd-comment-tl { padding-right: 10px; }
.dd-comment {
  padding: 10px 14px;
  border-radius: 10px;
  border: 1px solid rgba(0, 0, 0, 0.06);
  transition: box-shadow 0.15s, border-color 0.15s;
  &:hover { box-shadow: 0 2px 8px rgba(37, 99, 235, 0.1); }
  &.inner {
    border-color: rgba(250, 173, 20, 0.35);
  }
}
.dd-comment-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}
.dd-comment-user { font-weight: 600; font-size: 13px; }
.dd-comment-kind { margin-left: auto; font-size: 11px; }
.dd-comment-body {
  font-size: 13px;
  line-height: 1.7;
  white-space: pre-wrap;
  color: $text-primary;
}

// --- 评论输入 ---
.dd-comment-form {
  margin-top: 14px;
  border-top: 1px dashed rgba(37, 99, 235, 0.18);
  border-radius: 10px;
  padding: 12px;
}
.dd-comment-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 10px;
  flex-wrap: wrap;
  gap: 8px;
}
.dd-comment-right { display: flex; gap: 8px; }

// --- 附件卡片列表 ---
.dd-attachments { display: flex; flex-direction: column; gap: 8px; }
.dd-att-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 14px;
  border-radius: 10px;
  border: 1px solid rgba(0, 0, 0, 0.06);
  transition: border-color 0.15s, box-shadow 0.15s;
  &:hover { border-color: rgba(37, 99, 235, 0.4); box-shadow: 0 2px 6px rgba(37, 99, 235, 0.1); }
}
.dd-att-ico {
  width: 36px; height: 36px;
  display: flex; align-items: center; justify-content: center;
  border-radius: 8px;
  background: linear-gradient(135deg, #3b82f6, #6366f1);
  color: #fff;
  font-size: 18px;
  flex-shrink: 0;
}
.dd-att-info { flex: 1; min-width: 0; }
.dd-att-name {
  font-size: 13px;
  font-weight: 500;
  color: $text-primary;
  overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap;
}
.dd-att-meta {
  font-size: 11px;
  color: $text-secondary;
  margin-top: 2px;
}
.dd-att-ops { display: flex; gap: 2px; flex-shrink: 0; }

// --- 日志时间线 ---
.dd-log-tl { padding-right: 10px; }
.dd-log {
  padding: 8px 12px;
  border-radius: 8px;
  transition: background 0.12s;
}
.dd-log-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
}
.dd-log-action { font-size: 11px !important; }
.dd-log-op { font-size: 12px; color: $text-secondary; }
.dd-log-note {
  font-size: 13px;
  color: $text-primary;
  line-height: 1.6;
}

// ========= 深浅主题 =========
html:not(.dark) {
  // --- 字体颜色覆盖（暗主题变量在白底上不可读） ---
  .dd-title { color: #1f2937; }
  .dd-meta-row { color: #64748b; }
  .dd-ico-lbl { color: #94a3b8; }
  .dd-ico-val { color: #1f2937; }
  .dd-time-label { color: #94a3b8; }
  .dd-time-val { color: #374151; }
  .dd-desc-body { color: #1f2937; }
  .dd-comment-user { color: #334155; }
  .dd-comment-body { color: #374151; }
  .dd-att-name { color: #1f2937; }
  .dd-att-meta { color: #94a3b8; }
  .dd-log-op { color: #94a3b8; }
  .dd-log-note { color: #374151; }
  .dd-ticket-no { background: rgba(37, 99, 235, 0.08); color: #1d4ed8; }

  // --- 背景/边框 ---
  .dd-info-card {
    background: #ffffff;
    border-color: #e5e7eb;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04);
  }
  .dd-info-item {
    background: #f8fafc;
    border: 1px solid #f1f5f9;
    &:hover { background: #eff6ff; border-color: rgba(37, 99, 235, 0.3); }
  }
  .dd-desc {
    background: linear-gradient(135deg, #eff6ff 0%, #ffffff 100%);
  }
  .dd-flow {
    background: #f8fafc;
  }
  .dd-comment {
    background: #ffffff;
    border-color: #e5e7eb;
    &.inner {
      background: linear-gradient(135deg, #fff7ed, #ffffff);
      border-color: rgba(250, 173, 20, 0.4);
    }
  }
  .dd-comment-form {
    background: #f8fafc;
  }
  .dd-att-item {
    background: #ffffff;
    border-color: #e5e7eb;
  }
  .dd-log {
    background: #f8fafc;
    &:hover { background: #f1f5f9; }
  }
  .dd-header { border-bottom-color: #e5e7eb; }
  .dd-time-row { border-top-color: #e5e7eb; }
  :deep(.dd-tabs .el-tabs__item) {
    color: #64748b;
  }
  :deep(.dd-tabs .el-tabs__item.is-active) {
    background: #eff6ff;
    color: #1d4ed8;
  }
}

html.dark {
  // --- 字体颜色（使用暗黑主题 SCSS 变量即可，显式覆盖兜底） ---
  .dd-title { color: #e6f1ff; }
  .dd-meta-row { color: #6b7a99; }
  .dd-ico-lbl { color: #6b7a99; }
  .dd-ico-val { color: #e6f1ff; }
  .dd-time-label { color: #6b7a99; }
  .dd-time-val { color: #e6f1ff; }
  .dd-desc-body { color: #e6f1ff; }
  .dd-comment-user { color: #c8d4e8; }
  .dd-comment-body { color: #e6f1ff; }
  .dd-att-name { color: #e6f1ff; }
  .dd-att-meta { color: #6b7a99; }
  .dd-log-op { color: #6b7a99; }
  .dd-log-note { color: #c8d4e8; }

  .dd-info-card {
    background: rgba(18, 27, 46, 0.6);
    border-color: rgba(37, 99, 235, 0.18);
  }
  .dd-info-item {
    background: rgba(37, 99, 235, 0.06);
    border: 1px solid transparent;
    &:hover { background: rgba(37, 99, 235, 0.14); }
  }
  .dd-desc {
    background: linear-gradient(135deg, rgba(37, 99, 235, 0.12) 0%, rgba(18, 27, 46, 0.4) 100%);
  }
  .dd-flow {
    background: rgba(37, 99, 235, 0.08);
  }
  .dd-comment {
    background: rgba(18, 27, 46, 0.6);
    border-color: rgba(255, 255, 255, 0.06);
    &.inner {
      background: linear-gradient(135deg, rgba(250, 173, 20, 0.08), rgba(18, 27, 46, 0.5));
      border-color: rgba(250, 173, 20, 0.3);
    }
  }
  .dd-comment-form {
    background: rgba(37, 99, 235, 0.05);
  }
  .dd-att-item {
    background: rgba(18, 27, 46, 0.6);
    border-color: rgba(255, 255, 255, 0.06);
    &:hover { border-color: rgba(37, 99, 235, 0.4); box-shadow: 0 2px 6px rgba(0,0,0,0.3); }
  }
  .dd-log {
    background: rgba(255, 255, 255, 0.03);
    &:hover { background: rgba(255, 255, 255, 0.06); }
  }
  .dd-header { border-bottom-color: rgba(255, 255, 255, 0.08); }
  .dd-time-row { border-top-color: rgba(255, 255, 255, 0.08); }
  :deep(.dd-tabs .el-tabs__item) {
    color: #a9b8d4;
  }
  :deep(.dd-tabs .el-tabs__item.is-active) {
    background: rgba(37, 99, 235, 0.15);
    color: #60a5fa;
  }
}

// ========= 响应式 =========
@media (max-width: 1200px) {
  .board { grid-template-columns: repeat(2, 1fr); }
  .toolbar {
    .search { width: 200px; }
    .view-toggle { display: none; }
  }
}
@media (max-width: 960px) {
  .board { grid-template-columns: 1fr; }
  .toolbar {
    .toolbar-left, .toolbar-right { width: 100%; justify-content: flex-start; }
    .search { width: 100%; }
  }
  .dd-info-grid { grid-template-columns: 1fr; }
  .dd-title-row { flex-direction: column; }
}
</style>
