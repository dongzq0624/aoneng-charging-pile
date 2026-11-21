<template>
  <div class="knowledge-page">
    <!-- 左侧：知识库分类栏 -->
    <aside class="sidebar glass-card">
      <div class="sidebar-head">
        <span class="sidebar-title">知识库分类</span>
        <el-button type="primary" size="small" :icon="Plus" @click="openCreateCategory">新建</el-button>
      </div>
      <div class="cat-list">
        <div
          class="cat-item"
          :class="{ active: !selectedCategory }"
          @click="selectCategory('')"
        >
          <el-icon class="cat-dot"><Folder /></el-icon>
          <span class="cat-name">全部</span>
          <span class="cat-count">{{ totalCount }}</span>
        </div>
        <div
          v-for="c in categories"
          :key="c.id || c.name"
          class="cat-item"
          :class="{ active: selectedCategory === c.name }"
          @click="selectCategory(c.name)"
        >
          <span class="cat-dot" :style="{ background: c.color }"></span>
          <span class="cat-name" :title="c.name">{{ c.name }}</span>
          <span class="cat-count">{{ categoryCounts[c.name] || 0 }}</span>
          <el-icon
            v-if="c.id && c.name !== '未分类'"
            class="cat-del"
            title="删除分类"
            @click.stop="handleDeleteCategory(c)"
            ><Delete
          /></el-icon>
        </div>
        <div v-if="!categories.length" class="cat-empty">暂无分类，点击右上角新建</div>
      </div>
    </aside>

    <!-- 右侧：主内容区 -->
    <div class="main-col">
      <!-- 工具栏 -->
      <div class="toolbar glass-card">
        <div class="toolbar-row">
          <el-input
            v-model="search"
            placeholder="搜索文档名称"
            :prefix-icon="Search"
            clearable
            style="width: 220px"
          />
          <el-tooltip
            v-if="!selectedCategory"
            content="请先在左侧选择目标知识库分类后再上传"
            placement="top"
          >
            <el-button type="primary" :icon="Upload" disabled>上传文档</el-button>
          </el-tooltip>
          <el-upload
            v-else
            :auto-upload="false"
            :show-file-list="false"
            multiple
            :on-change="handleFilesAdded"
            accept=".pdf,.docx,.doc,.txt,.md,.xlsx,.xls,.png,.jpg,.jpeg,.gif,.bmp,.webp"
          >
            <el-button type="primary" :icon="Upload">上传文档</el-button>
          </el-upload>
          <el-button :icon="Refresh" @click="reloadAll">刷新</el-button>
          <el-button
            type="danger"
            :icon="Delete"
            :disabled="!selectedRows.length"
            @click="batchDelete"
          >
            批量删除{{ selectedRows.length ? `（${selectedRows.length}）` : '' }}
          </el-button>
          <span class="hint" v-if="selectedCategory">
            当前分类：<b>{{ selectedCategory }}</b>，新上传文件将自动归入该分类
          </span>
        </div>
      </div>

      <!-- 上传队列 -->
      <div v-if="uploadQueue.length" class="queue-card glass-card">
        <div class="queue-head">
          <span>上传队列 · 共 {{ uploadQueue.length }} 个文件</span>
          <div class="queue-actions">
            <el-button link type="primary" size="small" @click="clearDone">清空已完成</el-button>
            <el-button link type="info" size="small" @click="clearQueue">清空队列</el-button>
          </div>
        </div>
        <div class="queue-list">
          <div v-for="item in uploadQueue" :key="item.uid" class="queue-item">
            <div class="qi-main">
              <el-icon><Document /></el-icon>
              <span class="qi-name" :title="item.name">{{ item.name }}</span>
              <span class="qi-size">{{ formatSize(item.size) }}</span>
              <el-tag size="small" :type="statusTag(item.status)" effect="dark">
                {{ statusLabel(item.status) }}
              </el-tag>
            </div>
            <div class="qi-progress">
              <el-progress
                :percentage="item.progress"
                :stroke-width="8"
                :status="progressStatus(item.status)"
              />
              <span class="qi-percent">
                {{ formatSize(item.loaded) }} / {{ formatSize(item.size) }}（{{ item.progress }}%）
              </span>
              <el-button
                v-if="item.status === 'failed'"
                link
                type="primary"
                size="small"
                @click="retryUpload(item)"
                >重试</el-button
              >
              <el-button
                v-if="item.status === 'uploading' || item.status === 'waiting'"
                link
                type="danger"
                size="small"
                @click="removeQueueItem(item)"
                >取消</el-button
              >
              <el-button
                v-if="item.status === 'success' || item.status === 'failed'"
                link
                type="info"
                size="small"
                @click="removeQueueItem(item)"
                >移除</el-button
              >
            </div>
            <div v-if="item.error" class="qi-error">{{ item.error }}</div>
          </div>
        </div>
      </div>

      <!-- 文档表格 -->
      <div class="table-card glass-card">
        <el-table
          :data="pagedDocs"
          stripe
          v-loading="loading"
          style="width: 100%"
          @selection-change="onSelectionChange"
        >
          <el-table-column type="selection" width="48" />
          <el-table-column label="文档名称" min-width="260">
            <template #default="{ row }">
              <div class="doc-name">
                <el-icon :color="row.color"><Document /></el-icon>
                <span class="doc-title" :title="row.name">{{ row.name }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="category" label="分类" width="120" />
          <el-table-column prop="file_type" label="类型" width="80" align="center">
            <template #default="{ row }">
              <span class="file-type">{{ row.file_type }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="chunks" label="分块数" width="90" align="center" />
          <el-table-column label="状态" width="100" align="center">
            <template #default="{ row }">
              <el-tag :type="statusCodeTag(row.status_code)" effect="dark" size="small">
                {{ row.status }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="updatedAt" label="更新时间" width="160" />
          <el-table-column label="操作" width="240" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="openPreview(row as KnowledgeDoc)">预览</el-button>
              <el-button link type="primary" size="small" @click="openChunk(row as KnowledgeDoc)">分块</el-button>
              <el-button link type="primary" size="small" @click="downloadFile(row as KnowledgeDoc)">下载</el-button>
              <el-button link type="danger" size="small" @click="singleDelete(row as KnowledgeDoc)">删除</el-button>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无文档，请选择分类后上传" />
          </template>
        </el-table>
        <div class="pagination">
          <el-pagination
            background
            layout="total, prev, pager, next"
            :total="filteredDocs.length"
            :page-size="pageSize"
            v-model:current-page="currentPage"
          />
        </div>
      </div>
    </div>

    <!-- 预览弹窗 -->
    <el-dialog
      v-model="previewVisible"
      :title="previewDoc?.name || '文件预览'"
      width="72%"
      top="6vh"
      destroy-on-close
      @closed="onPreviewClosed"
    >
      <div v-loading="previewLoading" class="preview-body">
        <template v-if="!previewLoading && previewData">
          <iframe v-if="previewData.kind === 'pdf'" :src="previewObjectUrl" class="preview-frame" />
          <div v-else-if="previewData.kind === 'image'" class="preview-image-wrap">
            <img :src="previewObjectUrl" class="preview-image" />
          </div>
          <pre v-else-if="previewData.kind === 'text'" class="preview-text">{{ previewData.content }}</pre>
          <div v-else class="preview-empty">
            <el-empty :description="previewData.msg || '该文件暂不支持在线预览'" />
            <el-button type="primary" @click="downloadFile(previewDoc!)">下载原文件</el-button>
          </div>
        </template>
      </div>
      <template #footer>
        <el-button @click="downloadFile(previewDoc!)" :disabled="!previewDoc">下载原文件</el-button>
        <el-button @click="previewVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- 分块弹窗 -->
    <el-dialog v-model="chunkVisible" title="分块处理" width="680px" destroy-on-close @closed="onChunkClosed">
      <div v-if="chunkDoc" class="chunk-panel">
        <div class="chunk-params">
          <span class="param-label">分块大小</span>
          <el-input-number v-model="chunkSize" :min="100" :max="2000" :step="50" size="small" />
          <span class="param-label">重叠</span>
          <el-input-number v-model="chunkOverlap" :min="0" :max="200" :step="10" size="small" />
          <el-button type="primary" size="small" :loading="chunkRunning" @click="triggerChunk">
            {{ chunkDoc.chunks ? '重新分块' : '开始分块' }}
          </el-button>
          <el-button size="small" @click="loadChunkDetail">刷新</el-button>
        </div>
        <div class="chunk-status">
          <span>状态：<el-tag :type="statusCodeTag(chunkDoc.status_code)" effect="dark" size="small">{{ chunkDoc.status }}</el-tag></span>
          <span>分块数：<b>{{ chunkDoc.chunks }}</b></span>
          <el-progress
            v-if="chunkRunning"
            :percentage="100"
            :indeterminate="true"
            :stroke-width="4"
            style="flex: 1; margin-left: 12px"
          />
          <span v-if="chunkRunning" class="running-hint">处理中…</span>
        </div>
        <div class="chunk-list" v-loading="chunkLoading">
          <div v-if="!chunks.length" class="chunk-empty">暂无分块数据</div>
          <div v-for="c in chunks" :key="c.id" class="chunk-item">
            <div class="chunk-meta">#{{ c.id }} · {{ c.section }} · {{ c.tokens }} tokens</div>
            <div class="chunk-content">{{ c.content }}</div>
          </div>
        </div>
      </div>
    </el-dialog>

    <!-- 新建分类弹窗 -->
    <el-dialog v-model="categoryDialogVisible" title="新建知识库分类" width="420px" append-to-body>
      <el-form label-width="80px">
        <el-form-item label="分类名称" required>
          <el-input
            v-model="newCatName"
            placeholder="请输入分类名称，如：常见问题"
            maxlength="32"
            show-word-limit
            @keyup.enter="submitCreateCategory"
          />
        </el-form-item>
        <el-form-item label="分类颜色">
          <div class="color-picker">
            <span
              v-for="col in palette"
              :key="col"
              class="color-swatch"
              :class="{ active: newCatColor === col }"
              :style="{ background: col }"
              @click="newCatColor = col"
            ></span>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="categoryDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="creatingCategory" @click="submitCreateCategory">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Search,
  Refresh,
  Upload,
  Document,
  Delete,
  Plus,
  Folder
} from '@element-plus/icons-vue'
import {
  knowledgeApi,
  type KnowledgeDoc,
  type KnowledgeCategory,
  type KnowledgeChunk,
  type PreviewData
} from '@/api/knowledge'

// ---- 分类 ----
const categories = ref<KnowledgeCategory[]>([])
const selectedCategory = ref('')
const search = ref('')

// 新建分类
const categoryDialogVisible = ref(false)
const creatingCategory = ref(false)
const newCatName = ref('')
const newCatColor = ref('#1677ff')
const palette = [
  '#1677ff', '#00c48c', '#13c2c2', '#722ed1',
  '#fa8c16', '#eb2f96', '#fa541c', '#2f54eb',
  '#a0d911', '#13c2c2'
]

// ---- 文档列表 ----
const docs = ref<KnowledgeDoc[]>([])
const loading = ref(false)

const categoryCounts = computed(() => {
  const m: Record<string, number> = {}
  for (const d of docs.value) m[d.category] = (m[d.category] || 0) + 1
  return m
})
const totalCount = computed(() => docs.value.length)

const filteredDocs = computed(() =>
  docs.value.filter(
    (d) =>
      (!search.value || d.name.toLowerCase().includes(search.value.toLowerCase())) &&
      (!selectedCategory.value || d.category === selectedCategory.value)
  )
)
const currentPage = ref(1)
const pageSize = 10
const pagedDocs = computed(() => {
  const start = (currentPage.value - 1) * pageSize
  return filteredDocs.value.slice(start, start + pageSize)
})
watch([search, selectedCategory], () => {
  currentPage.value = 1
})

// ---- 批量选择 ----
const selectedRows = ref<KnowledgeDoc[]>([])
function onSelectionChange(rows: KnowledgeDoc[]) {
  selectedRows.value = rows
}

async function loadCategories() {
  try {
    const list = await knowledgeApi.categories()
    categories.value = list || []
  } catch {
    /* 保留当前分类列表 */
  }
}

async function load() {
  loading.value = true
  try {
    // 全量加载，前端按分类/搜索过滤，保证侧栏计数与表格一致
    const list = await knowledgeApi.list()
    docs.value = list || []
  } catch {
    ElMessage.error('加载文档列表失败')
  } finally {
    loading.value = false
  }
}

async function reloadAll() {
  await Promise.all([loadCategories(), load()])
}

function selectCategory(name: string) {
  selectedCategory.value = name
}

function openCreateCategory() {
  newCatName.value = ''
  newCatColor.value = palette[Math.floor(Math.random() * palette.length)]
  categoryDialogVisible.value = true
}

async function submitCreateCategory() {
  const name = newCatName.value.trim()
  if (!name) {
    ElMessage.warning('请输入分类名称')
    return
  }
  if (categories.value.some((c) => c.name === name)) {
    ElMessage.error(`分类「${name}」已存在`)
    return
  }
  creatingCategory.value = true
  try {
    const cat = await knowledgeApi.createCategory({ name, color: newCatColor.value })
    ElMessage.success(`分类「${cat.name}」已创建`)
    categoryDialogVisible.value = false
    await loadCategories()
    // 自动选中新建分类，并刷新文档列表
    selectedCategory.value = cat.name
    await load()
  } catch {
    ElMessage.error('创建分类失败')
  } finally {
    creatingCategory.value = false
  }
}

async function handleDeleteCategory(cat: KnowledgeCategory) {
  if (!cat.id || cat.name === '未分类') return
  try {
    await ElMessageBox.confirm(
      `确认删除分类「${cat.name}」？该分类下的文档将归入「未分类」。`,
      '删除分类确认',
      { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  try {
    await knowledgeApi.deleteCategory(cat.id)
    ElMessage.success('分类已删除')
    if (selectedCategory.value === cat.name) selectedCategory.value = ''
    await reloadAll()
  } catch {
    ElMessage.error('删除分类失败')
  }
}

// ---- 上传队列 ----
interface UploadItem {
  uid: string
  name: string
  size: number
  status: 'waiting' | 'uploading' | 'success' | 'failed'
  progress: number
  loaded: number
  error?: string
  raw: File
}
const uploadQueue = ref<UploadItem[]>([])
let processing = false

const ALLOWED_EXT = ['pdf', 'docx', 'doc', 'txt', 'md', 'xlsx', 'xls', 'png', 'jpg', 'jpeg', 'gif', 'bmp', 'webp']
const MAX_SIZE = 50 * 1024 * 1024 // 50MB

function handleFilesAdded(uploadFile: { raw?: File; name?: string; size?: number }) {
  const raw = uploadFile?.raw
  if (!raw) return
  if (!selectedCategory.value) {
    ElMessage.warning('请先在左侧选择目标知识库分类')
    return
  }
  const ext = (raw.name.split('.').pop() || '').toLowerCase()
  if (!ALLOWED_EXT.includes(ext)) {
    ElMessage.error(`不支持的文件类型：.${ext}`)
    return
  }
  if (raw.size > MAX_SIZE) {
    ElMessage.error(`文件过大，最大支持 50MB（当前 ${formatSize(raw.size)}）`)
    return
  }
  uploadQueue.value.push({
    uid: `${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
    name: raw.name,
    size: raw.size,
    status: 'waiting',
    progress: 0,
    loaded: 0,
    raw
  })
  processQueue()
}

async function processQueue() {
  if (processing) return
  processing = true
  try {
    let item = uploadQueue.value.find((i) => i.status === 'waiting')
    while (item) {
      await uploadOne(item)
      item = uploadQueue.value.find((i) => i.status === 'waiting')
    }
  } finally {
    processing = false
  }
}

async function uploadOne(item: UploadItem) {
  item.status = 'uploading'
  item.progress = 0
  item.loaded = 0
  item.error = undefined
  const fd = new FormData()
  fd.append('file', item.raw)
  fd.append('category', selectedCategory.value)
  try {
    await knowledgeApi.uploadWithProgress(fd, (p, l) => {
      item.progress = p
      item.loaded = l
    })
    item.status = 'success'
    item.progress = 100
    item.loaded = item.size
    ElMessage.success(`${item.name} 上传成功`)
    await reloadAll()
  } catch (e) {
    item.status = 'failed'
    item.error = (e as Error)?.message || '上传失败'
  }
}

function retryUpload(item: UploadItem) {
  item.status = 'waiting'
  item.error = undefined
  item.progress = 0
  item.loaded = 0
  processQueue()
}

function removeQueueItem(item: UploadItem) {
  const idx = uploadQueue.value.findIndex((i) => i.uid === item.uid)
  if (idx > -1) uploadQueue.value.splice(idx, 1)
}

function clearDone() {
  uploadQueue.value = uploadQueue.value.filter((i) => i.status !== 'success')
}

function clearQueue() {
  uploadQueue.value = []
}

function statusLabel(s: UploadItem['status']) {
  return { waiting: '等待中', uploading: '上传中', success: '成功', failed: '失败' }[s]
}
function statusTag(s: UploadItem['status']) {
  return { waiting: 'info', uploading: 'warning', success: 'success', failed: 'danger' }[s] as any
}
function progressStatus(s: UploadItem['status']) {
  if (s === 'success') return 'success'
  if (s === 'failed') return 'exception'
  return ''
}
function statusCodeTag(code: string) {
  if (code === 'ready') return 'success'
  if (code === 'failed') return 'danger'
  return 'warning'
}

function formatSize(bytes: number) {
  if (!bytes) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

// ---- 预览 ----
const previewVisible = ref(false)
const previewDoc = ref<KnowledgeDoc | null>(null)
const previewData = ref<PreviewData | null>(null)
const previewLoading = ref(false)
const previewObjectUrl = ref('')

async function openPreview(row: KnowledgeDoc) {
  previewDoc.value = row
  previewVisible.value = true
  previewLoading.value = true
  previewData.value = null
  revokePreviewUrl()
  try {
    const data = await knowledgeApi.preview(row.id)
    previewData.value = data
    if (data.kind === 'pdf' || data.kind === 'image') {
      const blob = await knowledgeApi.downloadBlob(row.id)
      previewObjectUrl.value = URL.createObjectURL(blob)
    }
  } catch {
    previewData.value = { kind: 'none', msg: '预览加载失败' }
  } finally {
    previewLoading.value = false
  }
}

function revokePreviewUrl() {
  if (previewObjectUrl.value) {
    URL.revokeObjectURL(previewObjectUrl.value)
    previewObjectUrl.value = ''
  }
}

function onPreviewClosed() {
  revokePreviewUrl()
  previewData.value = null
  previewDoc.value = null
}

// ---- 下载 ----
async function downloadFile(row: KnowledgeDoc) {
  try {
    const blob = await knowledgeApi.downloadBlob(row.id)
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = row.name
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  } catch {
    ElMessage.error('下载失败')
  }
}

// ---- 分块 ----
const chunkVisible = ref(false)
const chunkDoc = ref<KnowledgeDoc | null>(null)
const chunks = ref<KnowledgeChunk[]>([])
const chunkSize = ref(500)
const chunkOverlap = ref(50)
const chunkRunning = ref(false)
const chunkLoading = ref(false)
let chunkTimer: number | null = null

function openChunk(row: KnowledgeDoc) {
  chunkDoc.value = { ...row }
  chunks.value = []
  chunkVisible.value = true
  chunkSize.value = 500
  chunkOverlap.value = 50
  loadChunkDetail()
  if (row.status_code === 'processing' || row.status_code === 'pending') {
    startChunkPolling()
  }
}

async function loadChunkDetail() {
  if (!chunkDoc.value) return
  chunkLoading.value = true
  try {
    const [doc, list] = await Promise.all([
      knowledgeApi.get(chunkDoc.value.id),
      knowledgeApi.chunks(chunkDoc.value.id)
    ])
    chunkDoc.value = doc
    chunks.value = list || []
    if (doc.status_code !== 'processing' && doc.status_code !== 'pending') {
      stopChunkPolling()
    }
  } catch {
    ElMessage.error('加载分块信息失败')
  } finally {
    chunkLoading.value = false
  }
}

async function triggerChunk() {
  if (!chunkDoc.value) return
  if (chunkRunning.value) return
  chunkRunning.value = true
  try {
    await knowledgeApi.triggerChunk(chunkDoc.value.id, {
      chunk_size: chunkSize.value,
      chunk_overlap: chunkOverlap.value
    })
    ElMessage.success('分块任务已启动')
    startChunkPolling()
  } catch {
    chunkRunning.value = false
  }
}

function startChunkPolling() {
  stopChunkPolling()
  chunkTimer = window.setInterval(async () => {
    await loadChunkDetail()
    if (
      chunkDoc.value &&
      chunkDoc.value.status_code !== 'processing' &&
      chunkDoc.value.status_code !== 'pending'
    ) {
      chunkRunning.value = false
      stopChunkPolling()
    }
  }, 1500)
}

function stopChunkPolling() {
  if (chunkTimer !== null) {
    clearInterval(chunkTimer)
    chunkTimer = null
  }
}

function onChunkClosed() {
  stopChunkPolling()
  chunkRunning.value = false
  chunkDoc.value = null
  chunks.value = []
}

// ---- 删除 ----
async function singleDelete(row: KnowledgeDoc) {
  try {
    await ElMessageBox.confirm(`确认删除文档「${row.name}」？将同步清除其分块数据，且不可恢复。`, '删除确认', {
      type: 'warning',
      confirmButtonText: '确认删除',
      cancelButtonText: '取消'
    })
  } catch {
    return
  }
  try {
    await knowledgeApi.remove(row.id)
    ElMessage.success('删除成功')
    await reloadAll()
  } catch {
    ElMessage.error('删除失败')
  }
}

async function batchDelete() {
  if (!selectedRows.value.length) return
  try {
    await ElMessageBox.confirm(
      `确认删除选中的 ${selectedRows.value.length} 个文档？将同步清除其分块数据，且不可恢复。`,
      '批量删除确认',
      { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  try {
    await knowledgeApi.batchRemove(selectedRows.value.map((r) => r.id))
    ElMessage.success('批量删除成功')
    selectedRows.value = []
    await reloadAll()
  } catch {
    ElMessage.error('批量删除失败')
  }
}

onMounted(() => {
  loadCategories()
  load()
})

onBeforeUnmount(() => {
  stopChunkPolling()
  revokePreviewUrl()
})
</script>

<style lang="scss" scoped>
.knowledge-page {
  display: flex;
  gap: 16px;
  height: 100%;
  min-height: 0;
}
.sidebar {
  width: 232px;
  flex-shrink: 0;
  padding: 14px 12px;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.sidebar-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
  padding: 0 4px;
}
.sidebar-title {
  color: $text-primary;
  font-weight: 600;
  font-size: 15px;
}
.cat-list {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.cat-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 8px;
  cursor: pointer;
  color: $text-secondary;
  transition: all 0.18s;
  position: relative;

  &:hover {
    background: rgba(255, 255, 255, 0.06);
    color: $text-primary;

    .cat-del {
      opacity: 1;
    }
  }
  &.active {
    background: rgba(22, 119, 255, 0.16);
    color: $text-primary;

    .cat-dot {
      box-shadow: 0 0 0 3px rgba(255, 255, 255, 0.15);
    }
  }
}
.cat-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex-shrink: 0;
  display: inline-flex;
}
.cat-name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
}
.cat-count {
  font-size: 11px;
  color: $text-secondary;
  background: rgba(255, 255, 255, 0.08);
  padding: 1px 8px;
  border-radius: 10px;
  flex-shrink: 0;
}
.cat-del {
  opacity: 0;
  font-size: 14px;
  color: #f56c6c;
  transition: opacity 0.18s;
  &:hover {
    color: #ff7875;
  }
}
.cat-empty {
  text-align: center;
  color: $text-secondary;
  font-size: 12px;
  padding: 24px 0;
}
.main-col {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: 0;
}
.toolbar {
  display: flex;
  padding: 14px 18px;
  flex-shrink: 0;
}
.toolbar-row {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  width: 100%;
}
.hint {
  color: $text-secondary;
  font-size: 12px;
  b {
    color: $text-primary;
  }
}
.queue-card {
  padding: 14px 18px;
  flex-shrink: 0;
}
.queue-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
  color: $text-primary;
  font-weight: 600;
}
.queue-actions {
  display: flex;
  gap: 8px;
}
.queue-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 220px;
  overflow-y: auto;
}
.queue-item {
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 8px;
  padding: 10px 14px;
  background: rgba(255, 255, 255, 0.03);
}
.qi-main {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
  color: $text-primary;
}
.qi-name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.qi-size {
  color: $text-secondary;
  font-size: 12px;
}
.qi-progress {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.qi-progress :deep(.el-progress) {
  flex: 1;
  min-width: 180px;
}
.qi-percent {
  color: $text-secondary;
  font-size: 12px;
  white-space: nowrap;
}
.qi-error {
  color: #f56c6c;
  font-size: 12px;
  margin-top: 4px;
}
.table-card {
  flex: 1;
  padding: 18px;
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}
.doc-name {
  display: flex;
  align-items: center;
  gap: 8px;
  color: $text-primary;
}
.doc-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.file-type {
  text-transform: uppercase;
  font-size: 11px;
  color: $text-secondary;
  background: rgba(255, 255, 255, 0.06);
  padding: 2px 8px;
  border-radius: 4px;
}
.pagination {
  margin-top: 16px;
  display: flex;
  justify-content: flex-end;
}
.preview-body {
  min-height: 320px;
  max-height: 70vh;
  overflow: auto;
}
.preview-frame {
  width: 100%;
  height: 70vh;
  border: none;
  background: #fff;
}
.preview-image-wrap {
  display: flex;
  justify-content: center;
}
.preview-image {
  max-width: 100%;
  max-height: 70vh;
}
.preview-text {
  white-space: pre-wrap;
  word-break: break-all;
  color: $text-primary;
  background: rgba(0, 0, 0, 0.2);
  padding: 14px;
  border-radius: 6px;
  max-height: 70vh;
  overflow: auto;
  font-size: 13px;
  line-height: 1.7;
}
.preview-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
  padding: 40px 0;
}
.chunk-panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.chunk-params {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.param-label {
  color: $text-secondary;
  font-size: 13px;
}
.chunk-status {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  color: $text-primary;
}
.running-hint {
  color: #faad14;
  font-size: 12px;
}
.chunk-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 50vh;
  overflow-y: auto;
}
.chunk-empty {
  text-align: center;
  color: $text-secondary;
  padding: 30px 0;
}
.chunk-item {
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 6px;
  padding: 8px 12px;
  background: rgba(255, 255, 255, 0.03);
}
.chunk-meta {
  color: $text-secondary;
  font-size: 12px;
  margin-bottom: 4px;
}
.chunk-content {
  color: $text-primary;
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
}
.color-picker {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}
.color-swatch {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  cursor: pointer;
  border: 2px solid transparent;
  transition: transform 0.15s;
  &:hover {
    transform: scale(1.12);
  }
  &.active {
    border-color: #fff;
    box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.4);
  }
}
@media (max-width: 768px) {
  .knowledge-page {
    flex-direction: column;
  }
  .sidebar {
    width: 100%;
    max-height: 200px;
  }
}
</style>
