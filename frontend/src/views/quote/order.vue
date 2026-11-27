<template>
  <div class="order-page">
    <div class="page-toolbar glass-card">
      <div class="toolbar-left">
        <el-input v-model="keyword" placeholder="搜索报价单号 / 客户" clearable :prefix-icon="Search" style="width:240px" />
        <el-select v-model="filterStatus" placeholder="全部状态" clearable style="width:120px">
          <el-option label="草稿" value="draft" />
          <el-option label="已提交" value="submitted" />
          <el-option label="已审批" value="approved" />
          <el-option label="已拒绝" value="rejected" />
        </el-select>
        <el-date-picker v-model="filterDate" type="daterange" range-separator="-" start-placeholder="开始" end-placeholder="结束" />
      </div>
      <div class="toolbar-right">
        <el-button :icon="Refresh" @click="load">刷新</el-button>
      </div>
    </div>

    <div class="table-wrap glass-card">
      <el-table :data="filtered" stripe style="width:100%" v-loading="loading">
        <el-table-column prop="quoteNo" label="报价单号" width="160" fixed />
        <el-table-column prop="customerName" label="客户名称" min-width="140" show-overflow-tooltip />
        <el-table-column label="产品清单" min-width="260">
          <template #default="{ row }">
            <div class="sku-chips">
              <el-tag v-for="(s, i) in (row.skus || []).slice(0, 4)" :key="i" size="small" effect="plain">
                {{ s.sku }} × {{ s.qty }}
              </el-tag>
              <span v-if="(row.skus || []).length > 4" class="more">+{{ row.skus.length - 4 }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="金额" width="140" align="right">
          <template #default="{ row }">
            <span class="amount">¥{{ (row.totalAmount).toLocaleString() }}</span>
            <span class="discount" v-if="row.discount !== 1"> · {{ (row.discount * 100).toFixed(0) }}%</span>
          </template>
        </el-table-column>
        <el-table-column prop="createdBy" label="销售" width="90" />
        <el-table-column prop="createdAt" label="创建时间" width="170" />
        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="statusTag(row.status)" effect="dark">{{ statusText(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button link size="small" @click="viewDetail(row)">查看</el-button>
            <el-button link size="small" type="primary" @click="submit(row)" v-if="row.status === 'draft'">提交</el-button>
            <el-button link size="small" type="success" @click="approve(row)" v-if="row.status === 'submitted'">审批</el-button>
            <el-button link size="small" @click="exportPdf(row)">导出</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div class="empty-hint" v-if="!filtered.length">
        <el-empty description="暂无报价订单（报价看板点击「生成报价」后保存到这里）" :image-size="80" />
      </div>
    </div>

    <!-- 详情抽屉 -->
    <el-drawer v-model="detailVisible" title="报价单详情" size="520px">
      <template v-if="current">
        <div class="detail-block">
          <div class="detail-row"><span class="k">报价单号</span><span class="v mono">{{ current.quoteNo }}</span></div>
          <div class="detail-row"><span class="k">客户</span><span class="v">{{ current.customerName || '未填写' }}</span></div>
          <div class="detail-row"><span class="k">销售</span><span class="v">{{ current.createdBy }}</span></div>
          <div class="detail-row"><span class="k">创建时间</span><span class="v">{{ current.createdAt }}</span></div>
          <div class="detail-row"><span class="k">折扣</span><span class="v">{{ (current.discount * 100).toFixed(0) }}%</span></div>
        </div>
        <h4>产品明细</h4>
        <div class="detail-table">
          <div class="dt-row dt-head"><span>SKU</span><span>名称</span><span>数量</span><span>小计</span></div>
          <div v-for="(s, i) in current.skus" :key="i" class="dt-row">
            <span class="mono">{{ s.sku }}</span>
            <span>{{ s.name }}</span>
            <span>{{ s.qty }}</span>
            <span class="right">¥{{ (s.price * s.qty).toLocaleString() }}</span>
          </div>
        </div>
        <div class="detail-total">合计 <b>¥{{ (current.totalAmount).toLocaleString() }}</b></div>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, Search } from '@element-plus/icons-vue'
import request from '@/api/request'

interface QuoteOrder {
  id: number
  quoteNo: string
  customerName: string
  skus: { sku: string; name: string; price: number; qty: number }[]
  totalAmount: number
  discount: number
  createdBy: string
  createdAt: string
  status: 'draft' | 'submitted' | 'approved' | 'rejected'
}

const loading = ref(false)
const keyword = ref('')
const filterStatus = ref('')
const filterDate = ref<string[]>([])
const list = ref<QuoteOrder[]>([])

const filtered = computed(() => {
  let arr = list.value
  if (filterStatus.value) arr = arr.filter(o => o.status === filterStatus.value)
  if (keyword.value.trim()) {
    const k = keyword.value.toLowerCase()
    arr = arr.filter(o => o.quoteNo.toLowerCase().includes(k) || o.customerName.toLowerCase().includes(k))
  }
  return arr
})

const detailVisible = ref(false)
const current = ref<QuoteOrder | null>(null)

function statusTag(s: string) {
  return ({ draft: 'info', submitted: 'warning', approved: 'success', rejected: 'danger' } as any)[s] || 'info'
}
function statusText(s: string) {
  return ({ draft: '草稿', submitted: '已提交', approved: '已审批', rejected: '已拒绝' } as any)[s] || s
}

async function load() {
  loading.value = true
  try {
    // 后端 biz_quote 持久化骨架未接入，从本地 localStorage 读草稿
    const raw = localStorage.getItem('aoneng_quote_orders')
    if (raw) list.value = JSON.parse(raw)
    else {
      // 首次加载给几条 demo，让页面不空
      list.value = [{
        id: 1, quoteNo: 'QT-20261126-0001', customerName: '奥能物流园',
        skus: [
          { sku: 'DC-120K-FC', name: '直流快充桩 120kW 液冷', price: 3499900, qty: 4 },
          { sku: 'INSTALL-BASIC', name: '基础安装', price: 300000, qty: 1 },
          { sku: 'FOUNDATION-MD', name: '中型土建', price: 1200000, qty: 1 },
        ],
        totalAmount: 15899600, discount: 0.88,
        createdBy: 'admin', createdAt: '2026-11-26 10:30:00', status: 'approved',
      }]
      localStorage.setItem('aoneng_quote_orders', JSON.stringify(list.value))
    }
  } finally { loading.value = false }
}

function viewDetail(row: QuoteOrder) { current.value = row; detailVisible.value = true }
function submit(row: QuoteOrder) { row.status = 'submitted'; persist(); ElMessage.success('已提交'); }
function approve(row: QuoteOrder) { row.status = 'approved'; persist(); ElMessage.success('已审批'); }
function exportPdf(row: QuoteOrder) {
  const text = `奥能充电 报价单 ${row.quoteNo}\n客户: ${row.customerName}\n合计: ¥${(row.totalAmount).toLocaleString()}`
  navigator.clipboard?.writeText(text); ElMessage.success('PDF 导出骨架未接入，已复制报价摘要')
}
function persist() { localStorage.setItem('aoneng_quote_orders', JSON.stringify(list.value)) }

onMounted(load)
</script>

<style lang="scss" scoped>
.order-page { display: flex; flex-direction: column; gap: 12px; }
.page-toolbar { display: flex; justify-content: space-between; align-items: center; padding: 12px 16px; }
.toolbar-left { display: flex; gap: 10px; align-items: center; }
.table-wrap { padding: 14px 16px; min-height: 400px; }
.sku-chips { display: flex; flex-wrap: wrap; gap: 4px; }
.more { color: var(--text-secondary); font-size: 11px; }
.amount { color: #1e40af; font-weight: 700; }
.discount { color: #f59e0b; font-size: 11px; }

.detail-block { padding: 12px 0; border-bottom: 1px solid rgba(37,99,235,0.1); }
.detail-row { display: flex; padding: 6px 0; }
.detail-row .k { width: 80px; color: var(--text-secondary); font-size: 13px; }
.detail-row .v { flex: 1; font-size: 13px; }
.mono { font-family: 'JetBrains Mono', monospace; color: #1e40af; font-weight: 600; }

.detail-table { margin-top: 10px; }
.dt-row { display: grid; grid-template-columns: 1fr 2fr 60px 100px; padding: 6px 0; font-size: 13px; border-bottom: 1px dashed rgba(37,99,235,0.08); }
.dt-head { font-weight: 600; color: var(--text-secondary); border-bottom: 1px solid rgba(37,99,235,0.2); }
.right { text-align: right; }
.detail-total { text-align: right; font-size: 15px; margin-top: 14px; padding-top: 10px; border-top: 1px solid rgba(37,99,235,0.2); }
</style>

