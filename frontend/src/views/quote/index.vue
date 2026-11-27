<template>
  <div class="quote-page">
    <!-- 左栏：产品目录 -->
    <aside class="col col-left glass-card">
      <div class="col-head">
        <span class="col-title">充电桩产品目录</span>
        <el-input v-model="keyword" placeholder="输入设备名称/规格型号" clearable :prefix-icon="Search" size="small" />
      </div>
      <div class="filters">
        <el-select v-model="filterCategory" placeholder="全部类型" size="small" clearable>
          <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
        </el-select>
      </div>
      <el-scrollbar>
        <div class="product-list">
          <div v-for="p in filteredProducts" :key="p.id" class="product-card" @click="addProduct(p)">
            <div class="pc-top">
              <span class="pc-sku">{{ p.sku }}</span>
              <el-tag size="small" effect="dark">{{ p.category }}</el-tag>
            </div>
            <div class="pc-name">{{ p.name }}</div>
            <div class="pc-meta">
              <span>{{ p.powerKw }}kW</span>
              <span>{{ p.voltage }}</span>
              <span>{{ p.gunCount }}枪</span>
              <span v-if="p.coolant === '液冷'" class="tag-coolant">液冷</span>
            </div>
            <div class="pc-price">¥{{ p.price.toLocaleString() }}</div>
            <div class="pc-add">点击加入 +</div>
          </div>
          <el-empty v-if="!filteredProducts.length" description="暂无产品" :image-size="60" />
        </div>
      </el-scrollbar>
    </aside>

    <!-- 中栏：报价拼装 -->
    <section class="col col-mid glass-card">
      <div class="col-head">
        <span class="col-title">报价拼装</span>
        <el-input v-model="customerName" placeholder="客户名称（可选）" size="small" style="width: 200px" />
      </div>

      <!-- 已选产品 -->
      <div class="section-title">产品明细</div>
      <el-scrollbar>
        <div class="sku-list">
          <div v-for="(item, idx) in quoteSkus" :key="idx" class="sku-row">
            <div class="sku-info">
              <span class="sku-sku">{{ item.sku }}</span>
              <span class="sku-name">{{ item.name }}</span>
            </div>
            <div class="sku-ctrls">
              <span class="sku-price">¥{{ item.price.toLocaleString() }}</span>
              <el-input-number v-model="item.qty" :min="1" :max="99" size="small" :controls="false" />
              <span class="sku-sub">= ¥{{ ((item.price * item.qty)).toLocaleString() }}</span>
              <el-icon class="sku-del" @click="quoteSkus.splice(idx, 1)"><Close /></el-icon>
            </div>
          </div>
          <div v-if="!quoteSkus.length" class="empty-hint">从左侧产品目录点击加入</div>
        </div>
      </el-scrollbar>

      <!-- 安装服务 -->
      <div class="section-title">
        配件/安装/增值服务
        <el-button link type="primary" size="small" :icon="Plus" style="margin-left:auto" @click="openCustomForm">添加自定义项</el-button>
      </div>
      <el-scrollbar>
        <div class="install-list">
          <!-- 静态安装项 -->
          <div v-for="it in allInstalls" :key="it.code" class="install-row" :class="{ active: selectedInstalls.includes(it.code) }" @click="toggleInstall(it.code)">
            <el-checkbox :model-value="selectedInstalls.includes(it.code)" @change="() => toggleInstall(it.code)" @click.stop />
            <div class="it-info">
              <div class="it-name">{{ it.name }}</div>
              <div class="it-desc">{{ it.description }}</div>
            </div>
            <div class="it-price">¥{{ it.price.toLocaleString() }}</div>
          </div>
          <!-- 自定义项 -->
          <div v-for="(ci, idx) in customInstalls" :key="'c-'+ci.id" class="install-row custom">
            <el-tag size="small" type="warning" effect="plain" style="margin-right:6px">自定义</el-tag>
            <div class="it-info">
              <div class="it-name">{{ ci.name }}</div>
            </div>
            <div class="it-price">¥{{ ci.price.toLocaleString() }}</div>
            <el-input-number v-model="ci.qty" :min="1" :max="99" size="small" :controls="false" />
            <span class="sku-sub">= ¥{{ (ci.price * ci.qty).toLocaleString() }}</span>
            <el-icon class="sku-del" @click="removeCustomInstall(idx)"><Close /></el-icon>
          </div>
          <div v-if="!allInstalls.length && !customInstalls.length" class="empty-hint">从上方静态项勾选，或点「添加自定义项」</div>
        </div>
      </el-scrollbar>
    </section>

    <!-- 右栏：报价单预览 -->
    <aside class="col col-right glass-card">
      <div class="col-head">
        <span class="col-title">报价单预览</span>
      </div>

      <div class="qv-body">
        <!-- 标题 -->
        <div class="qv-title">奥能充电 产品报价单</div>
        <!-- 客户（可选） -->
        <div v-if="customerName" class="qv-meta">客户：<b>{{ customerName }}</b></div>

        <!-- 充电桩产品表格 -->
        <table v-if="quoteSkus.length" class="qv-table">
          <thead>
            <tr><th style="width:32px">#</th><th>设备名称</th><th style="width:80px">规格型号</th><th style="width:52px">单位</th><th style="width:52px">数量</th><th style="width:90px">单价</th><th style="width:90px">总价</th></tr>
          </thead>
          <tbody>
            <tr v-for="(s, i) in quoteSkus" :key="s.sku">
              <td>{{ i + 1 }}</td>
              <td class="qv-name">{{ s.name }}</td>
              <td class="qv-sku">{{ s.sku }}</td>
              <td>套</td>
              <td>{{ s.qty }}</td>
              <td class="right">¥{{ fmtMoney(s.price) }}</td>
              <td class="right qv-sub">¥{{ fmtMoney(s.price * s.qty) }}</td>
            </tr>
          </tbody>
          <tfoot>
            <tr>
              <td colspan="6" class="qv-grand-label">合同含税价总金额人民币（大写）：{{ numToChinese(subtotal) }}</td>
              <td class="right qv-grand-val">¥{{ fmtMoney(subtotal) }}</td>
            </tr>
          </tfoot>
        </table>
        <div v-else class="qv-empty">从左侧选择充电桩产品</div>

        <!-- 安装/增值项（静态 + 自定义） -->
        <template v-if="selectedInstalls.length || customInstalls.length">
          <div class="qv-sec-title">● 配件 / 增值项</div>
          <table class="qv-table qv-table-narrow">
            <thead>
              <tr><th style="width:32px">#</th><th>名称</th><th style="width:90px">单价</th><th style="width:52px">数量</th><th style="width:90px">小计</th></tr>
            </thead>
            <tbody>
              <tr v-for="(it, i) in mergedInstalls" :key="'m'+i">
                <td>{{ i + 1 }}</td>
                <td>{{ it.name }}</td>
                <td class="right">¥{{ fmtMoney(it.unitPrice) }}</td>
                <td>{{ it.qty }}</td>
                <td class="right qv-sub">¥{{ fmtMoney(it.unitPrice * it.qty) }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr>
                <td colspan="4" class="qv-grand-label">合同含税价总金额人民币（大写）：{{ numToChinese(installTotal) }}</td>
                <td class="right qv-grand-val">¥{{ fmtMoney(installTotal) }}</td>
              </tr>
            </tfoot>
          </table>
        </template>

        
      </div>

      <div class="quick-actions">
        <el-button size="large" type="primary" :disabled="!quoteSkus.length" @click="generate">生成并保存报价单</el-button>
        <el-button size="large" :disabled="!quoteSkus.length" @click="copyPreview">复制明细</el-button>
        <el-button size="small" :icon="RefreshLeft" @click="reset">清空</el-button>
      </div>
    </aside>

    <!-- 添加自定义项弹窗 -->
    <el-dialog v-model="customFormVisible" title="添加配件/增值项" width="min(480px, 520px)" :close-on-click-modal="false" top="28vh">
      <el-form label-width="80px">
        <el-form-item label="名称">
          <el-input v-model="customName" placeholder="如：漏保开关、液冷模块、3年质保" maxlength="40" show-word-limit />
        </el-form-item>
        <el-form-item label="金额（元）">
          <el-input-number v-model="customPrice" :min="0" :step="100" :precision="2" style="width:100%" placeholder="请输入单价" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="customFormVisible = false">取消</el-button>
        <el-button type="primary" :icon="Plus" @click="addCustomInstall">添加</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Close, RefreshLeft, Promotion, Search, Plus, Delete } from '@element-plus/icons-vue'
import { productApi, type Product, type InstallItem } from '@/api/product'
import { systemApi } from '@/api/system'
import { quoteApi } from '@/api/quote'

const router = useRouter()

// ===== 状态 =====
const allProducts = ref<Product[]>([])
const allInstalls = ref<InstallItem[]>([])
const keyword = ref('')
const filterCategory = ref('')

interface QuoteSku { sku: string; name: string; price: number; qty: number }
interface CustomInstall { id: number; name: string; price: number; qty: number }
const quoteSkus = ref<QuoteSku[]>([])
const selectedInstalls = ref<string[]>([])
const customInstalls = ref<CustomInstall[]>([])
const nextCustomId = ref(1)
const customerName = ref('')
// 添加自定义项表单
const customFormVisible = ref(false)
const customName = ref('')
const customPrice = ref(0)

// ===== 过滤 =====
const categories = computed(() => [...new Set(allProducts.value.map(p => p.category))])
const filteredProducts = computed(() => {
  let arr = allProducts.value
  if (filterCategory.value) arr = arr.filter(p => p.category === filterCategory.value)
  if (keyword.value.trim()) {
    const k = keyword.value.toLowerCase()
    arr = arr.filter(p => p.sku.toLowerCase().includes(k) || p.name.toLowerCase().includes(k))
  }
  return arr
})

// ===== 金额计算（确定性，直接算） =====
const productTotal = computed(() => quoteSkus.value.reduce((s, i) => s + i.price * i.qty, 0))
const installTotal = computed(() => {
  const codes = new Set(selectedInstalls.value)
  const staticTotal = allInstalls.value.filter(i => codes.has(i.code)).reduce((s, i) => s + i.price, 0)
  const customTotal = customInstalls.value.reduce((s, i) => s + i.price * i.qty, 0)
  return staticTotal + customTotal
})
const subtotal = computed(() => productTotal.value + installTotal.value)

// 合并静态勾选 + 自定义项（用于右栏表格渲染）
const mergedInstalls = computed(() => {
  const codes = new Set(selectedInstalls.value)
  const statics = allInstalls.value.filter(i => codes.has(i.code)).map(i => ({
    name: i.name, unitPrice: i.price, qty: 1,
  }))
  const customs = customInstalls.value.map(i => ({
    name: i.name, unitPrice: i.price, qty: i.qty,
  }))
  return [...statics, ...customs]
})

function fmtMoney(cents: number) {
  return cents.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

// 人民币大写转换
function numToChinese(cents: number): string {
  if (cents <= 0) return '零元整'
  const digits = ['零', '壹', '贰', '叁', '肆', '伍', '陆', '柒', '捌', '玖']
  const bigUnits = ['', '万', '亿']
  const decUnits = ['角', '分']
  const yuan = Math.floor(cents / 100)
  const dec = Math.round(cents % 100)
  const dec1 = Math.floor(dec / 10)
  const dec2 = dec % 10

  function group(n: number): string {
    if (n === 0) return ''
    const s = n.toString().padStart(4, '0')
    let r = ''
    for (let i = 0; i < 4; i++) {
      const d = parseInt(s[i])
      if (d === 0) { if (!r.endsWith('零')) r += '零' }
      else {
        const unit = ['仟', '佰', '拾', ''][i]
        r += digits[d] + unit
      }
    }
    return r.replace(/零+$/, '')
  }
  let yuanStr = ''
  if (yuan === 0) yuanStr = ''
  else {
    let idx = 0
    let y = yuan
    const groups: string[] = []
    while (y > 0) {
      const g = group(y % 10000)
      groups.unshift(g ? g + bigUnits[idx] : '')
      y = Math.floor(y / 10000)
      idx++
    }
    yuanStr = groups.join('').replace(/零+/g, '零').replace(/零(?=(万|亿))/g, '$1')
    yuanStr += '元'
  }
  let decStr = ''
  if (dec1 === 0 && dec2 === 0) decStr = '整'
  else {
    if (dec1 > 0) decStr += digits[dec1] + decUnits[0]
    else if (yuanStr && dec2 > 0) decStr += '零'
    if (dec2 > 0) decStr += digits[dec2] + decUnits[1]
  }
  return yuanStr + decStr
}

// ===== 操作 =====
function addProduct(p: Product) {
  const exist = quoteSkus.value.find(i => i.sku === p.sku)
  if (exist) { exist.qty++; return }
  quoteSkus.value.push({ sku: p.sku, name: p.name, price: p.price, qty: 1 })
}
function toggleInstall(code: string) {
  const i = selectedInstalls.value.indexOf(code)
  if (i >= 0) selectedInstalls.value.splice(i, 1); else selectedInstalls.value.push(code)
}
function openCustomForm() {
  customName.value = ''
  customPrice.value = 0
  customFormVisible.value = true
}
function addCustomInstall() {
  const name = customName.value.trim()
  if (!name) { ElMessage.warning('请输入名称'); return }
  const price = Math.round(Number(customPrice.value) || 0)
  if (price <= 0) { ElMessage.warning('请输入金额'); return }
  customInstalls.value.push({ id: nextCustomId.value++, name, price, qty: 1 })
  customFormVisible.value = false
  ElMessage.success('已添加自定义项')
}
function removeCustomInstall(idx: number) {
  customInstalls.value.splice(idx, 1)
}
function reset() {
  quoteSkus.value = []
  selectedInstalls.value = []
  customInstalls.value = []
}

async function generate() {
  if (!quoteSkus.value.length) {
    ElMessage.warning('请先选择至少一款产品')
    return
  }
  try {
    // 构造安装服务配置（后端 config.install_items 接受数组）
    const codes = new Set(selectedInstalls.value)
    const installs = allInstalls.value.filter(i => codes.has(i.code))

    const resp: any = await quoteApi.generate({
      customer_name: customerName.value || '',
      config: {
        skus: quoteSkus.value.map(i => ({
          sku: i.sku, name: i.name, price: Math.round(i.price), qty: i.qty,
        })),
        install_items: installs.map(i => ({
          code: i.code, name: i.name, price: Math.round(i.price),
        })),
        custom_installs: customInstalls.value.map(i => ({
          name: i.name, price: Math.round(i.price), qty: i.qty,
        })),
      },
    })
    const data = resp?.data || resp
    const no = data?.no || ''
    ElMessage.success(`报价单 ${no} 已生成，合计 ¥${fmtMoney(data?.amount || subtotal.value)}`)
    // 跳转报价订单 → 待确认 Tab
    setTimeout(() => {
      router.push({ path: '/quote/order', query: { tab: 'pending_confirm' } })
    }, 600)
  } catch (e: any) {
    ElMessage.error('生成失败：' + (e?.response?.data?.message || e.message || '未知错误'))
  }
}

function buildPreview() {
  const lines: string[] = []
  lines.push(`============================`)
  lines.push(`     奥能充电 产品报价单`)
  lines.push(`============================`)
  if (customerName.value) lines.push(`客户：${customerName.value}`)
  lines.push(`日期：${new Date().toLocaleDateString('zh-CN')}`)
  lines.push(``)
  lines.push(`【产品明细】`)
  quoteSkus.value.forEach(i => {
    const sub = i.price * i.qty
    lines.push(`  ${i.sku}  ${i.name} × ${i.qty}`)
    lines.push(`      单价 ¥${i.price.toFixed(2)}  小计 ¥${sub.toFixed(2)}`)
  })
  lines.push(``)
  const codes = new Set(selectedInstalls.value)
  const installs = allInstalls.value.filter(i => codes.has(i.code))
  const hasExtra = installs.length || customInstalls.value.length
  if (hasExtra) {
    lines.push(`【安装/增值服务】`)
    installs.forEach(i => lines.push(`  ${i.name}  ¥${i.price.toFixed(2)}`))
    customInstalls.value.forEach(i => {
      const sub = i.price * i.qty
      lines.push(`  ${i.name} × ${i.qty}  ¥${sub.toFixed(2)}`)
    })
    lines.push(``)
  }
  lines.push(`────────────────────────────`)
  lines.push(`产品小计   ¥${fmtMoney(productTotal.value)}`)
  if (installs.length) lines.push(`服务小计   ¥${fmtMoney(installTotal.value)}`)
  lines.push(`报价合计   ¥${fmtMoney(subtotal.value)}`)
  lines.push(`============================`)
  return lines.join('\n')
}

function copyPreview() {
  const lines: string[] = []
  lines.push(`=== 奥能充电 报价单 ===`)
  if (customerName.value) lines.push(`客户：${customerName.value}`)
  lines.push(``)
  lines.push(`【产品】`)
  quoteSkus.value.forEach(i => lines.push(`  ${i.sku} ${i.name} × ${i.qty} = ¥${fmtMoney(i.price * i.qty)}`))
  const codes = new Set(selectedInstalls.value)
  allInstalls.value.filter(i => codes.has(i.code)).forEach(i => lines.push(`【服务】${i.name} = ¥${fmtMoney(i.price)}`))
  customInstalls.value.forEach(i => lines.push(`【自定义】${i.name} × ${i.qty} = ¥${fmtMoney(i.price * i.qty)}`))
  lines.push('')
  lines.push(`合计 ¥${fmtMoney(subtotal.value)}`)
  navigator.clipboard?.writeText(lines.join('\n')).then(() => ElMessage.success('已复制到剪贴板'))
}

async function load() {
  try {
    const res = await productApi.list({ pageSize: 0, status: 1 })
    allProducts.value = res.items
    allInstalls.value = await productApi.installList()
  } catch (e) {
    console.error(e)
  }
}
onMounted(load)
</script>

<style lang="scss" scoped>
.quote-page {
  display: grid;
  grid-template-columns: 1fr 1.2fr 0.9fr;
  gap: 12px;
  height: calc(100vh - 200px);
  min-height: 560px;
}
.col { display: flex; flex-direction: column; padding: 12px; overflow: hidden; }
.col-left, .col-mid, .col-right { border-radius: 14px; }
.col-head {
  display: flex; align-items: center; gap: 8px; margin-bottom: 10px; flex-wrap: wrap;
}
.col-title { font-weight: 600; font-size: 15px; color: var(--text-primary); }
.section-title { font-size: 13px; font-weight: 600; color: var(--text-secondary); margin: 12px 0 6px; padding-bottom: 4px; border-bottom: 1px solid rgba(37, 99, 235, 0.1); display: flex; align-items: center; }

.filters { display: flex; gap: 8px; margin-bottom: 8px; }

.product-list { display: flex; flex-direction: column; gap: 8px; padding-right: 4px; }
.product-card {
  padding: 10px 12px; border-radius: 10px; cursor: pointer;
  background: rgba(37, 99, 235, 0.04); border: 1px solid rgba(37, 99, 235, 0.12);
  transition: all 0.2s;
  &:hover { background: rgba(37, 99, 235, 0.12); border-color: rgba(37, 99, 235, 0.3); transform: translateX(2px); }
}
.pc-top { display: flex; justify-content: space-between; align-items: center; }
.pc-sku { font-family: 'JetBrains Mono', monospace; font-weight: 700; color: #1e40af; font-size: 13px; }
.pc-name { font-size: 14px; font-weight: 600; margin: 4px 0 6px; }
.pc-meta { display: flex; gap: 8px; font-size: 11px; color: var(--text-secondary); margin-bottom: 4px; }
.tag-coolant { color: #2563eb; }
.pc-price { font-weight: 700; color: #2563eb; font-size: 16px; }
.pc-add { font-size: 11px; color: var(--text-secondary); opacity: 0; transition: opacity 0.2s; }
.product-card:hover .pc-add { opacity: 1; }

.sku-list, .install-list { display: flex; flex-direction: column; gap: 6px; padding-right: 4px; }
.sku-row {
  display: flex; justify-content: space-between; align-items: center; gap: 8px;
  padding: 8px 10px; border-radius: 8px;
  background: rgba(37, 99, 235, 0.06); border: 1px solid rgba(37, 99, 235, 0.12);
}
.sku-info { display: flex; flex-direction: column; }
.sku-sku { font-family: monospace; font-weight: 700; color: #1e40af; font-size: 12px; }
.sku-name { font-size: 13px; }
.sku-ctrls { display: flex; align-items: center; gap: 10px; font-size: 13px; }
.sku-price { color: var(--text-secondary); }
.sku-sub { color: #2563eb; font-weight: 600; }
.sku-del { cursor: pointer; color: #6b7a99; &:hover { color: #ef4444; } }
.empty-hint { color: var(--text-secondary); text-align: center; padding: 16px; font-size: 12px; }

.install-row {
  display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 8px; cursor: pointer;
  border: 1px solid rgba(37, 99, 235, 0.12); transition: all 0.2s;
  &.active { background: rgba(37, 99, 235, 0.12); border-color: rgba(37, 99, 235, 0.3); }
}
.it-info { flex: 1; }
.it-name { font-size: 13px; font-weight: 600; }
.it-desc { font-size: 11px; color: var(--text-secondary); }
.it-price { font-weight: 700; color: #2563eb; }

.col-actions { margin-top: auto; padding-top: 12px; border-top: 1px solid rgba(37, 99, 235, 0.15); }
.action-btns { display: flex; gap: 8px; }

/* === 右栏：报价单预览 === */
.qv-body { flex: 1; overflow-y: auto; padding: 4px 2px; display: flex; flex-direction: column; gap: 10px; }
.qv-title { text-align: center; font-size: 18px; font-weight: 800; color: #0f172a; letter-spacing: 2px; padding-bottom: 8px; border-bottom: 1.5px solid #111; }
.qv-meta { text-align: center; font-size: 12px; color: #475569; padding-top: 4px; }
.qv-sec-title { font-size: 12px; font-weight: 600; color: #0f172a; margin: 6px 0 2px; }
.qv-empty { text-align: center; padding: 30px 10px; color: #94a3b8; font-size: 12px; border: 1px dashed #e2e8f0; border-radius: 6px; }

.qv-table { width: 100%; border-collapse: collapse; font-size: 12.5px; color: #0f172a; }
.qv-table th, .qv-table td { border: 1px solid #111; padding: 7px 10px; vertical-align: middle; }
.qv-table thead th { font-weight: 700; text-align: left; background: transparent; }
.qv-table tbody tr:hover { background: rgba(37, 99, 235, 0.04); }
.qv-table-narrow th, .qv-table-narrow td { padding: 6px 10px; font-size: 12px; }
.qv-name { font-weight: 600; }
.qv-sku { font-family: 'JetBrains Mono', monospace; color: #1e40af; font-weight: 600; }
.qv-sub { font-weight: 700; color: #1e40af; }
.qv-table tfoot td { border-top: 1.5px solid #111; font-weight: 600; }

.qv-grand-label { font-size: 11px; color: #0f172a; font-weight: 600; letter-spacing: 0.3px; }
.qv-grand-val { font-size: 15px; font-weight: 800; color: #0f172a; font-family: 'JetBrains Mono', monospace; }

.qv-grand-row { margin-top: 8px; padding: 8px 10px; background: rgba(37, 99, 235, 0.08); border: 1px solid #111; font-size: 12.5px; font-weight: 600; display: flex; justify-content: space-between; }

.quick-actions { display: flex; flex-direction: column; gap: 8px; margin-top: 10px; padding-top: 12px; border-top: 1px solid rgba(37, 99, 235, 0.15); }

@media (max-width: 1280px) {
  .quote-page { grid-template-columns: 1fr 1fr 0.8fr; }
}
@media (max-width: 960px) {
  .quote-page { grid-template-columns: 1fr; height: auto; }
}
</style>


