<template>
  <div class="logs-page">
    <div class="page-heading">
      <div>
        <h1>接口日志</h1>
        <p>查看接口调用时间、耗时和执行结果；详情中的密码、令牌等敏感字段已脱敏。</p>
      </div>
      <el-button :icon="Refresh" :loading="loading" @click="loadLogs">刷新</el-button>
    </div>

    <div class="table-panel glass-card" v-loading="loading">
      <el-table :data="logs" row-key="id" empty-text="暂无接口调用记录" style="width: 100%">
        <el-table-column prop="username" label="用户名" min-width="120" show-overflow-tooltip />
        <el-table-column label="请求方法" width="110">
          <template #default="{ row }">
            <el-tag size="small" effect="plain" :type="methodType(row.method)">{{ row.method }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="url" label="请求 URL" min-width="250" show-overflow-tooltip />
        <el-table-column prop="requestTime" label="请求时间" min-width="175" />
        <el-table-column label="执行时长" width="125" align="right">
          <template #default="{ row }">{{ formatDuration(row.durationMs) }}</template>
        </el-table-column>
        <el-table-column label="操作结果" width="115">
          <template #default="{ row }">
            <el-tag size="small" :type="row.result === '成功' ? 'success' : 'danger'" effect="dark">
              {{ row.result }} · {{ row.statusCode }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="operationType" label="操作类型" width="120" />
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" :icon="View" @click="showDetail(row.id)">详情</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pagination-row">
        <span>共 {{ total }} 条调用记录</span>
        <el-pagination
          v-model:current-page="page"
          :page-size="pageSize"
          :total="total"
          layout="prev, pager, next, jumper"
          background
          @current-change="loadLogs"
        />
      </div>
    </div>

    <el-dialog v-model="detailVisible" title="接口调用详情" width="min(760px, 94vw)" destroy-on-close>
      <el-skeleton v-if="detailLoading" :rows="6" animated />
      <template v-else-if="selectedLog">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="用户名">{{ selectedLog.username }}</el-descriptions-item>
          <el-descriptions-item label="操作类型">{{ selectedLog.operationType }}</el-descriptions-item>
          <el-descriptions-item label="请求方法">{{ selectedLog.method }}</el-descriptions-item>
          <el-descriptions-item label="执行结果">
            {{ selectedLog.result }}（HTTP {{ selectedLog.statusCode }}）
          </el-descriptions-item>
          <el-descriptions-item label="请求时间">{{ selectedLog.requestTime }}</el-descriptions-item>
          <el-descriptions-item label="执行时长">{{ formatDuration(selectedLog.durationMs) }}</el-descriptions-item>
          <el-descriptions-item label="请求 URL" :span="2">{{ selectedLog.url }}</el-descriptions-item>
          <el-descriptions-item v-if="selectedLog.errorMessage" label="错误" :span="2">
            {{ selectedLog.errorMessage }}
          </el-descriptions-item>
        </el-descriptions>
        <h3 class="detail-heading">请求上下文</h3>
        <pre class="detail-json">{{ JSON.stringify(selectedLog.detail, null, 2) }}</pre>
      </template>
      <el-empty v-else description="无法读取该条日志详情" />
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, View } from '@element-plus/icons-vue'
import { systemApi, type ApiLog } from '@/api/system'

const logs = ref<ApiLog[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const loading = ref(false)
const detailLoading = ref(false)
const detailVisible = ref(false)
const selectedLog = ref<ApiLog | null>(null)

function methodType(method: string): 'info' | 'success' | 'warning' | 'danger' {
  const types: Record<string, 'info' | 'success' | 'warning' | 'danger'> = {
    GET: 'info', POST: 'success', PUT: 'warning', PATCH: 'warning', DELETE: 'danger'
  }
  return types[method] || 'info'
}

function formatDuration(value: number) {
  return value < 1000 ? `${value.toFixed(1)} ms` : `${(value / 1000).toFixed(2)} s`
}

async function loadLogs() {
  loading.value = true
  try {
    const result = await systemApi.apiLogs({ page: page.value, page_size: pageSize })
    logs.value = result.items
    total.value = result.total
  } catch {
    ElMessage.error('加载接口日志失败')
  } finally {
    loading.value = false
  }
}

async function showDetail(id: number) {
  detailVisible.value = true
  detailLoading.value = true
  selectedLog.value = null
  try {
    selectedLog.value = await systemApi.apiLogDetail(id)
  } catch {
    ElMessage.error('加载日志详情失败')
  } finally {
    detailLoading.value = false
  }
}

onMounted(loadLogs)
</script>

<style lang="scss" scoped>
.logs-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}
.page-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 4px 2px;
  h1 { margin: 0; color: $text-primary; font-size: 22px; }
  p { margin: 6px 0 0; color: $text-secondary; font-size: 13px; }
}
.table-panel {
  min-width: 0;
  padding: 16px;
  overflow: hidden;
}
.pagination-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding-top: 16px;
  color: $text-secondary;
  font-size: 13px;
}
.detail-heading {
  margin: 20px 0 10px;
  color: $text-primary;
  font-size: 15px;
}
.detail-json {
  max-height: 260px;
  margin: 0;
  padding: 12px;
  overflow: auto;
  border: 1px solid $border-color;
  border-radius: 8px;
  background: rgba(7, 11, 22, 0.72);
  color: $text-regular;
  font: 12px/1.6 ui-monospace, Consolas, monospace;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
@media (max-width: 760px) {
  .table-panel { padding: 8px; }
  .pagination-row { align-items: flex-start; flex-direction: column; }
  .page-heading { align-items: flex-start; flex-direction: column; }
}
</style>
