<template>
  <div class="order-page">
    <!-- 状态 Tab 栏 -->
    <div class="tabs-wrap glass-card">
      <el-tabs v-model="activeTab" @tab-change="onTabChange">
        <el-tab-pane :label="`待确认 (${counts.pending})`" name="pending_confirm" />
        <el-tab-pane :label="`已确认 (${counts.confirmed})`" name="confirmed" />
        <el-tab-pane :label="`已完成 (${counts.completed})`" name="completed" />
      </el-tabs>
    </div>

    <div class="page-toolbar glass-card">
      <div class="toolbar-left">
        <el-input v-model="keyword" placeholder="搜索报价单号 / 客户" clearable :prefix-icon="Search" style="width:240px" @keyup.enter="load" />
      </div>
      <div class="toolbar-right">
        <el-button :icon="Refresh" @click="load">刷新</el-button>
      </div>
    </div>

    <div class="table-wrap glass-card">
      <el-table :data="filtered" stripe style="width:100%" v-loading="loading">
        <el-table-column prop="no" label="报价单号" width="180" fixed />
        <el-table-column prop="customer" label="客户名称"   />
        <el-table-column label="金额"  >
          <template #default="{ row }">
            <span class="amount">¥{{ row.amount.toLocaleString('zh-CN', { minimumFractionDigits: 2 }) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="date" label="创建时间"   />
        <el-table-column label="状态" width="110" align="center">
          <template #default="{ row }">
            <el-tag :type="statusTag(row.status_code)" effect="dark">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作"   fixed="right" width="340">
          <template #default="{ row }">
            <el-button link size="small" type="primary" :icon="View" @click="viewDetail(row as QuoteListItem)">查看</el-button>
            <el-button link size="small" type="primary" :icon="Edit" @click="openEdit(row as QuoteListItem)">编辑</el-button>
            <!-- 待确认 → 确认按钮 -->
            <el-button v-if="row.status_code === 'pending_confirm'" link size="small" type="success" :icon="Check" @click="confirmQuote(row as QuoteListItem)">确认</el-button>
            <!-- 已确认 → 完成按钮 -->
            <el-button v-if="row.status_code === 'confirmed'" link size="small" type="warning" :icon="Check" @click="completeQuote(row as QuoteListItem)">完成</el-button>
            <el-button link size="small" type="success" :icon="Download" @click="exportPdf(row as QuoteListItem)">导出</el-button>
            <el-button link size="small" type="danger" :icon="Delete" @click="deleteQuote(row as QuoteListItem)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div class="empty-hint" v-if="!filtered.length && !loading">
        <el-empty description="暂无报价单（报价看板点击「生成报价」后保存到这里）" :image-size="80" />
      </div>
    </div>

    <!-- 详情抽屉 —— 报价单样式 -->
    <el-drawer v-model="detailVisible" title="报价单详情" size="760px">
      <template v-if="detail">
        <!-- 头部信息 -->
        <div class="q-header">
          <h2>奥能充电 产品报价单</h2>
          <div class="q-meta">
            <span>报价单号：<b>{{ detail.no }}</b></span>
            <span>客户：<b>{{ detail.customer || '未填写' }}</b></span>
            <span>日期：{{ detail.created_at }}</span>
          </div>
        </div>

        <!-- ===== 第一段：充电桩产品（来源产品目录） ===== -->
        <div v-if="(detail.skus || []).length" class="q-section">
          <div class="q-section-title">
            <span class="q-section-dot dot-product"></span>充电桩产品
            <span class="q-section-sub">（{{ detail.skus.length }} 款）</span>
          </div>
          <table class="q-items">
            <thead>
              <tr>
                <th style="width:36px">#</th>
                 <th style="width:250px">产品名称</th>
                <th style="width:150px">产品型号</th>
                <th style="width:60px">单位</th>
                <th style="width:60px">数量</th>
                <th style="width:120px;text-align:right">单价（元）</th>
                <th style="width:120px;text-align:right">总价（元）</th>
                <th style="width:80px">备注</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(s, i) in detail.skus" :key="'p'+i">
                <td class="idx">{{ i + 1 }}</td>
                 
                <td>
                  <div class="p-name">{{ s.name }}</div>
                 </td>
                <td class="mono">{{ s.sku }}</td>
                <td>{{ s.unit || '套' }}</td>
                <td>{{ s.qty }}</td>
                <td class="right">{{ (s.price / 100).toFixed(2) }}</td>
                <td class="right">{{ ((s.subtotal ?? s.price * s.qty) / 100).toFixed(2) }}</td>
                <td>{{ s.remark || '' }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr class="q-grand-row">
                <td colspan="5" class="q-grand-label">合同含税价总金额人民币（大写）：{{ numToChinese(detail.amount) }}</td>
                <td colspan="3" class="right q-grand-val">¥{{ detail.amount.toFixed(2) }}</td>
              </tr>
            </tfoot>
          </table>
        </div>

        <!-- ===== 第二段：配件 ===== -->
        <div v-if="(detail.accessories || []).length" class="q-section">
          <div class="q-section-title">
            <span class="q-section-dot dot-acc"></span>配件 / 增值项
            <span class="q-section-sub">（{{ detail.accessories.length }} 项）</span>
          </div>
          <table class="q-items q-items-compact">
            <thead>
              <tr>
                <th style="width:36px">#</th>
                <th>名称</th>
                <th style="width:100px;text-align:right">费用（元）</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(a, i) in detail.accessories" :key="'a'+i">
                <td class="idx">{{ i + 1 }}</td>
                <td class="acc-name">{{ a.name }}</td>
                <td class="right">{{ a.price > 0 ? (a.price / 100).toFixed(2) : '--' }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr class="q-grand-row">
                <td colspan="2" class="q-grand-label">合同含税价总金额人民币（大写）：{{ numToChinese((detail.amount_detail?.accessory_total ?? 0) / 100) }}</td>
                <td colspan="1" class="right q-grand-val">¥{{ ((detail.amount_detail?.accessory_total ?? 0) / 100).toFixed(2) }}</td>
              </tr>
            </tfoot>
          </table>
        </div>

        <!-- ===== 第三段：服务 ===== -->
        <div v-if="(detail.services || []).length" class="q-section">
          <div class="q-section-title">
            <span class="q-section-dot dot-svc"></span>服务
            <span class="q-section-sub">（{{ detail.services.length }} 项）</span>
          </div>
          <table class="q-items q-items-compact">
            <thead>
              <tr>
                <th style="width:36px">#</th>
                <th>名称</th>
                <th style="width:100px;text-align:right">费用（元）</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(sv, i) in detail.services" :key="'s'+i">
                <td class="idx">{{ i + 1 }}</td>
                <td class="svc-name">{{ sv.name }}</td>
                <td class="right">{{ sv.price > 0 ? (sv.price / 100).toFixed(2) : '--' }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr class="q-grand-row">
                <td colspan="2" class="q-grand-label">合同含税价总金额人民币（大写）：{{ numToChinese((detail.amount_detail?.service_total ?? 0) / 100) }}</td>
                <td colspan="1" class="right q-grand-val">¥{{ ((detail.amount_detail?.service_total ?? 0) / 100).toFixed(2) }}</td>
              </tr>
            </tfoot>
          </table>
        </div>

        <!-- 备注 -->
        <div class="q-remark" v-if="detail.remark">
          <b>备注：</b>{{ detail.remark }}
        </div>
      </template>
    </el-drawer>

    <!-- 编辑抽屉 —— 客户名称 + 备注 -->
    <el-drawer v-model="editVisible" title="编辑报价单" size="520px" destroy-on-close>
      <template v-if="editForm">
        <el-form label-width="90px" label-position="right">
          <el-form-item label="报价单号">
            <el-input :model-value="editForm.no" disabled />
          </el-form-item>
          <el-form-item label="客户名称">
            <el-input v-model="editForm.customer_name" placeholder="可留空（可选）" maxlength="128" show-word-limit />
          </el-form-item>
          <el-form-item label="备注">
            <el-input v-model="editForm.remark" type="textarea" :rows="4" placeholder="可选" maxlength="500" show-word-limit />
          </el-form-item>
        </el-form>
      </template>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" :loading="editSaving" @click="saveEdit">保存</el-button>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Search, Delete, View, Download, Check, Edit } from '@element-plus/icons-vue'
import { quoteApi, type QuoteDetail, type QuoteListItem } from '@/api/quote'

const route = useRoute()

const loading = ref(false)
const keyword = ref('')
const activeTab = ref((route.query.tab as string) || 'pending_confirm')  // 支持从看板跳转指定 Tab
const list = ref<QuoteListItem[]>([])

// 各状态数量（用于 Tab 角标）
const counts = computed(() => ({
  pending: list.value.filter(o => o.status_code === 'pending_confirm').length,
  confirmed: list.value.filter(o => o.status_code === 'confirmed').length,
  completed: list.value.filter(o => o.status_code === 'completed').length,
}))

// Tab + 搜索过滤
const filtered = computed(() => {
  let arr = list.value
  // 状态 Tab 过滤
  arr = arr.filter(o => o.status_code === activeTab.value)
  // 关键词过滤
  if (keyword.value.trim()) {
    const k = keyword.value.toLowerCase()
    arr = arr.filter(o => o.no.toLowerCase().includes(k) || (o.customer || '').toLowerCase().includes(k))
  }
  return arr
})

const detailVisible = ref(false)
const detail = ref<QuoteDetail | null>(null)

// 编辑抽屉
const editVisible = ref(false)
const editSaving = ref(false)
const editForm = ref<{ id: number; no: string; customer_name: string; remark: string } | null>(null)

function statusTag(code: string) {
  return ({ draft: 'info', pending_confirm: 'warning', confirmed: 'success', expired: 'danger' } as any)[code] || 'info'
}

/** 判断是否历史格式数据——后端为旧数据生成的伪 SKU 以 LEGACY- 开头 */
function isLegacySku(sku: string) {
  return typeof sku === 'string' && sku.startsWith('LEGACY-')
}
function truncate(s: string, max: number) {
  if (!s) return ''
  return s.length > max ? s.slice(0, max) + '…' : s
}
/** 解析产品图路径：相对路径自动补前导 /，http(s) 原样 */
function resolveImg(p: string) {
  if (!p) return ''
  if (/^https?:\/\//i.test(p) || /^data:/i.test(p)) return p
  return p.startsWith('/') ? p : '/' + p
}

async function load() {
  loading.value = true
  try {
    const resp: any = await quoteApi.list()
    list.value = resp?.data || resp || []
  } catch (e: any) {
    ElMessage.error('加载报价单失败：' + (e?.response?.data?.message || e.message))
  } finally {
    loading.value = false
  }
}

function onTabChange(_tab: string | number) {
  // 状态 Tab 切换完全由前端 filtered computed 驱动，无需重请求
}

async function confirmQuote(row: QuoteListItem) {
  try {
    await ElMessageBox.confirm(
      `确定将报价单 <b>${row.no}</b>（${row.customer}）状态更新为「已确认」？`,
      '确认报价单',
      { type: 'warning', confirmButtonText: '确认', cancelButtonText: '取消', dangerouslyUseHTMLString: true }
    )
    await quoteApi.updateStatus(row.id, 'confirmed')
    ElMessage.success('报价单已确认')
    await load()
  } catch { /* 用户取消 */ }
}

async function completeQuote(row: QuoteListItem) {
  try {
    await ElMessageBox.confirm(
      `确定将报价单 <b>${row.no}</b>（${row.customer}）状态更新为「已完成」？<br/>此操作后报价单无法再次修改状态。`,
      '完成报价单',
      { type: 'warning', confirmButtonText: '完成', cancelButtonText: '取消', dangerouslyUseHTMLString: true }
    )
    await quoteApi.updateStatus(row.id, 'completed')
    ElMessage.success('报价单已完成')
    await load()
  } catch { /* 用户取消 */ }
}

async function viewDetail(row: QuoteListItem) {
  try {
    const resp: any = await quoteApi.detail(row.id)
    detail.value = resp?.data || resp
    detailVisible.value = true
  } catch (e: any) {
    ElMessage.error('加载详情失败：' + (e?.response?.data?.message || e.message))
  }
}

async function exportPdf(row: QuoteListItem) {
  try {
    // request.ts 拦截器对 blob 响应透传完整 response（保留 headers）
    const resp: any = await quoteApi.exportPdf(row.id)
    const blob: Blob = resp.data instanceof Blob ? resp.data : new Blob([resp.data], { type: 'application/pdf' })
    let fname = `奥能电源_报价单_${row.no}.pdf`
    try {
      const cd = resp.headers?.['content-disposition'] || resp.headers?.['Content-Disposition'] || ''
      const m = cd.match(/filename\*=UTF-8''(.+)/i) || cd.match(/filename="?(.+?)"?$/i)
      if (m && m[1]) fname = decodeURIComponent(m[1])
    } catch { /* ignore */ }
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url; a.download = fname
    document.body.appendChild(a); a.click(); a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 500)
    ElMessage.success('PDF 已导出')
  } catch (e: any) {
    ElMessage.error('导出失败：' + (e?.response?.data?.message || e.message))
  }
}

async function deleteQuote(row: QuoteListItem) {
  try {
    await ElMessageBox.confirm(
      `确定删除报价单 <b>${row.no}</b>（${row.customer || '未填写客户'}，¥${row.amount.toFixed(2)}）？此操作不可恢复。`,
      '删除确认',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning', dangerouslyUseHTMLString: true },
    )
  } catch { return }
  try {
    await quoteApi.delete(row.id)
    ElMessage.success('报价单已删除')
    await load()
  } catch (e: any) {
    ElMessage.error('删除失败：' + (e?.response?.data?.message || e.message))
  }
}

async function openEdit(row: QuoteListItem) {
  try {
    // 拉完整详情（含 remark）
    const resp: any = await quoteApi.detail(row.id)
    const d: QuoteDetail = resp?.data || resp
    editForm.value = {
      id: row.id,
      no: d.no,
      customer_name: d.customer || '',
      remark: d.remark || '',
    }
    editVisible.value = true
  } catch (e: any) {
    ElMessage.error('加载报价单失败：' + (e?.response?.data?.message || e.message))
  }
}

async function saveEdit() {
  if (!editForm.value) return
  const f = editForm.value
  if (f.customer_name && f.customer_name.length > 128) {
    ElMessage.warning('客户名称不能超过 128 字符')
    return
  }
  editSaving.value = true
  try {
    await quoteApi.update(f.id, {
      customer_name: f.customer_name,
      remark: f.remark,
    })
    ElMessage.success('报价单已更新')
    editVisible.value = false
    await load()
    // 如果详情抽屉开着，也刷新一下
    if (detailVisible.value) {
      const resp: any = await quoteApi.detail(f.id)
      detail.value = resp?.data || resp
    }
  } catch (e: any) {
    ElMessage.error('保存失败：' + (e?.response?.data?.message || e.message))
  } finally {
    editSaving.value = false
  }
}

// ===== 人民币金额转中文大写（轻量实现，支持到分） =====
function numToChinese(amount: number): string {
  if (!amount && amount !== 0) return ''
  const digits = ['零', '壹', '贰', '叁', '肆', '伍', '陆', '柒', '捌', '玖']
  const units = ['', '拾', '佰', '仟']
  const bigUnits = ['', '万', '亿', '兆']

  const yuan = Math.floor(amount)
  const fen = Math.round((amount - yuan) * 100)
  const jiao = Math.floor(fen / 10)
  const fenLast = fen % 10

  if (yuan === 0 && jiao === 0 && fenLast === 0) return '零元整'

  let result = ''
  if (yuan > 0) {
    const yuanStr = String(yuan)
    const groups: string[] = []
    // 每 4 位一组
    for (let i = yuanStr.length; i > 0; i -= 4) {
      groups.unshift(yuanStr.substring(Math.max(0, i - 4), i))
    }
    groups.forEach((g, gi) => {
      let groupStr = ''
      const padded = g.padStart(4, '0')
      for (let i = 0; i < 4; i++) {
        const d = parseInt(padded[i])
        if (d === 0) {
          if (groupStr && !groupStr.endsWith('零')) groupStr += '零'
        } else {
          groupStr += digits[d] + units[3 - i]
        }
      }
      groupStr = groupStr.replace(/零+$/, '')
      if (groupStr) {
        groupStr += bigUnits[groups.length - 1 - gi]
        result += groupStr
      } else if (result && !result.endsWith('零') && gi < groups.length - 1) {
        result += '零'
      }
    })
    result += '元'
  }

  if (jiao > 0 || fenLast > 0) {
    if (jiao > 0) result += digits[jiao] + '角'
    else if (yuan > 0) result += '零'
    if (fenLast > 0) result += digits[fenLast] + '分'
  } else {
    result += '整'
  }
  return result
}

onMounted(load)
</script>

<style lang="scss" scoped>
.order-page { display: flex; flex-direction: column; gap: 12px; }
.tabs-wrap { padding: 4px 6px 0 6px; }
.tabs-wrap :deep(.el-tabs__nav-wrap) { padding-left: 2px; }
.page-toolbar { display: flex; justify-content: space-between; align-items: center; padding: 10px 14px; }
.toolbar-left { display: flex; gap: 10px; align-items: center; }
.table-wrap { padding: 14px 16px; min-height: 400px; }
.sku-chips { display: flex; flex-wrap: wrap; gap: 4px; }
.more { color: var(--text-secondary); font-size: 11px; }
.amount { color: #1e40af; font-weight: 700; }

.mono { font-family: 'JetBrains Mono', monospace; color: #1e40af; font-weight: 600; }
.right { text-align: right; }

/* ===== 报价单样式 ===== */
.q-header { text-align: center; margin-bottom: 20px; padding-bottom: 14px; border-bottom: 2px solid #1e3a8a;
  h2 { font-size: 22px; font-weight: 800; color: #1e3a8a; margin: 0 0 12px; letter-spacing: 3px; }
  .q-meta { display: flex; justify-content: space-around; font-size: 13px; color: #475569; gap: 24px;
    b { color: #0f172a; font-weight: 600; } }
}

.q-section { margin-bottom: 20px; }
.q-section-title {
  display: flex; align-items: center; gap: 10px; margin-bottom: 10px;
  font-size: 14px; font-weight: 700; color: #0f172a; padding-left: 4px;
}
.q-section-dot {
  width: 10px; height: 10px; border-radius: 2px; display: inline-block;
  &.dot-product { background: #2563eb; }
  &.dot-acc     { background: #f59e0b; }
  &.dot-svc     { background: #10b981; }
}
.q-section-sub { font-weight: 400; color: #94a3b8; font-size: 12px; margin-left: 4px; }

.q-items { width: 100%; border-collapse: collapse; border-spacing: 0;
  font-size: 13px;
  th, td { border: 1px solid #111; padding: 8px 12px; vertical-align: middle; }
  thead tr th { font-weight: 600; color: #111; font-size: 13px; }
  tbody tr { background: #ffffff; }
  .idx { text-align: center; color: #6b7280; font-weight: 500; font-size: 12px; }
  .img-cell { text-align: center; padding: 6px 8px; }
  .p-thumb { width: 54px; height: 40px; object-fit: cover; border-radius: 0;
    border: 1px solid #e5e7eb; background: #f8fafc; display: inline-block; }
  .p-name { font-weight: 600; color: #111; line-height: 1.4; }
  .cat-tag { margin-top: 3px; }
  &.q-items-compact th, &.q-items-compact td { padding: 7px 12px; }
  .acc-name, .svc-name { color: #374151; font-weight: 500; }
}

.q-grand-row td {
  border-top: 1px solid #111 !important;
  font-weight: 700;
  &.q-grand-label { text-align: left; color: #111; font-size: 13px; }
  &.q-grand-val { font-size: 15px; color: #111; font-family: 'JetBrains Mono', 'Menlo', monospace; }
}

.q-remark { margin-top: 16px; padding: 12px 16px; background: #f1f5f9; border-radius: 8px;
  border-left: 3px solid #2563eb; font-size: 13px; color: #475569; line-height: 1.7; }
</style>
