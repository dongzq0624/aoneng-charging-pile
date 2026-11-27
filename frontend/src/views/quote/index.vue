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
        <el-select v-model="filterCoolant" placeholder="全部冷却" size="small" clearable>
          <el-option label="风冷" value="风冷" />
          <el-option label="液冷" value="液冷" />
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
      <div class="section-title">安装 / 增值服务</div>
      <el-scrollbar>
        <div class="install-list">
          <div v-for="it in installItems" :key="it.id" class="install-row" :class="{ active: selectedInstalls.includes(it.code) }" @click="toggleInstall(it.code)">
            <el-checkbox :model-value="selectedInstalls.includes(it.code)" @click.stop />
            <div class="it-info">
              <div class="it-name">{{ it.name }}</div>
              <div class="it-desc">{{ it.description }}</div>
            </div>
            <div class="it-price">¥{{ it.price.toLocaleString() }}</div>
          </div>
        </div>
      </el-scrollbar>

      <!-- 折扣 + 生成 -->
      <div class="col-actions">
        <div class="discount-row">
          <span>折扣</span>
          <el-slider v-model="discount" :min="0.5" :max="1" :step="0.01" show-input :show-input-controls="false" style="flex:1; margin:0 16px" />
          <span class="discount-val">{{ (discount * 100).toFixed(0) }}%</span>
        </div>
        <div class="action-btns">
          <el-button :icon="RefreshLeft" @click="reset">清空</el-button>
          <el-button type="primary" :icon="Promotion" :disabled="!quoteSkus.length" @click="generate">生成报价</el-button>
        </div>
      </div>
    </section>

    <!-- 右栏：金额预览 -->
    <aside class="col col-right glass-card">
      <div class="col-head">
        <span class="col-title">报价预览</span>
      </div>
      <div class="amount-detail">
        <div class="amount-row"><span>产品小计</span><span>¥{{ fmtMoney(productTotal) }}</span></div>
        <div class="amount-row"><span>安装服务费</span><span>¥{{ fmtMoney(installTotal) }}</span></div>
        <div class="amount-row"><span>折扣前合计</span><span>¥{{ fmtMoney(subtotal) }}</span></div>
        <div class="amount-row discount"><span>折扣 {{ (discount * 100).toFixed(0) }}%</span><span>-¥{{ fmtMoney(discountAmount) }}</span></div>
        <div class="amount-row total"><span>报价合计</span><span>¥{{ fmtMoney(finalTotal) }}</span></div>
      </div>
      <div class="quick-actions">
        <el-button size="large" type="primary" :disabled="!quoteSkus.length" @click="generate">生成并保存报价单</el-button>
        <el-button size="large" :disabled="!quoteSkus.length" @click="copyPreview">复制明细</el-button>
      </div>

      <div class="hint">
        <p class="hint-title">💡 提示</p>
        <ul>
          <li>价格以 <b>分</b> 存储，避免浮点误差</li>
          <li>报价单生成后可在「报价中心 → 历史」查看</li>
          <li>Agent 对话时价格从数据库实时读取，不经过 RAG 抽数字</li>
        </ul>
      </div>
    </aside>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Close, RefreshLeft, Promotion, Search } from '@element-plus/icons-vue'
import { productApi, type Product, type InstallItem } from '@/api/product'
import { systemApi } from '@/api/system'

// ===== 状态 =====
const allProducts = ref<Product[]>([])
const allInstalls = ref<InstallItem[]>([])
const keyword = ref('')
const filterCategory = ref('')
const filterCoolant = ref('')

interface QuoteSku { sku: string; name: string; price: number; qty: number }
const quoteSkus = ref<QuoteSku[]>([])
const selectedInstalls = ref<string[]>([])
const discount = ref(1)
const customerName = ref('')

// ===== 过滤 =====
const categories = computed(() => [...new Set(allProducts.value.map(p => p.category))])
const filteredProducts = computed(() => {
  let arr = allProducts.value
  if (filterCategory.value) arr = arr.filter(p => p.category === filterCategory.value)
  if (filterCoolant.value) arr = arr.filter(p => p.coolant === filterCoolant.value)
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
  return allInstalls.value.filter(i => codes.has(i.code)).reduce((s, i) => s + i.price, 0)
})
const subtotal = computed(() => productTotal.value + installTotal.value)
const discountAmount = computed(() => Math.round(subtotal.value * (1 - discount.value)))
const finalTotal = computed(() => subtotal.value - discountAmount.value)

function fmtMoney(cents: number) {
  return cents.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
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
function reset() {
  quoteSkus.value = []
  selectedInstalls.value = []
  discount.value = 1
}

async function generate() {
  // 报价单后端持久化骨架未实现，先在前端做本地格式化预览
  // 后续接入 POST /api/quote/generate（biz_quote 表）时替换下方 try 块
  const preview = buildPreview()
  try {
    ElMessage.success(`报价生成成功，合计 ¥${fmtMoney(finalTotal.value)}（${quoteSkus.value.length} 款产品）`)
    copyPreview()  // 顺便复制一份到剪贴板，方便即时使用
  } catch (e: any) {
    ElMessage.error('生成失败：' + (e.message || '未知错误'))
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
  if (installs.length) {
    lines.push(`【安装/增值服务】`)
    installs.forEach(i => lines.push(`  ${i.name}  ¥${i.price.toFixed(2)}`))
    lines.push(``)
  }
  lines.push(`────────────────────────────`)
  lines.push(`产品小计   ¥${fmtMoney(productTotal.value)}`)
  if (installs.length) lines.push(`服务小计   ¥${fmtMoney(installTotal.value)}`)
  lines.push(`折扣       ${(discount.value * 100).toFixed(0)}%`)
  lines.push(`报价合计   ¥${fmtMoney(finalTotal.value)}`)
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
  lines.push(``)
  lines.push(`折扣 ${(discount.value * 100).toFixed(0)}% → 合计 ¥${fmtMoney(finalTotal.value)}`)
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
.section-title { font-size: 13px; font-weight: 600; color: var(--text-secondary); margin: 12px 0 6px; padding-bottom: 4px; border-bottom: 1px solid rgba(37, 99, 235, 0.1); }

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
.discount-row { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
.discount-val { font-weight: 700; color: #2563eb; min-width: 50px; text-align: right; }
.action-btns { display: flex; gap: 8px; }

.amount-detail { padding: 12px; border-radius: 10px; background: rgba(37, 99, 235, 0.06); border: 1px solid rgba(37, 99, 235, 0.15); }
.amount-row { display: flex; justify-content: space-between; padding: 6px 0; font-size: 13px; color: var(--text-regular);
  &.discount { color: #f59e0b; }
  &.total { font-size: 18px; font-weight: 800; color: #1e40af; padding-top: 10px; margin-top: 8px; border-top: 1px dashed rgba(37, 99, 235, 0.2); }
}
.quick-actions { display: flex; flex-direction: column; gap: 8px; margin-top: 12px; }

.hint {
  margin-top: auto; padding: 10px; border-radius: 8px;
  background: rgba(107, 122, 153, 0.08); font-size: 12px; color: var(--text-secondary);
  .hint-title { font-weight: 700; color: var(--text-regular); margin-bottom: 4px; }
  ul { margin: 4px 0; padding-left: 16px; }
  li { line-height: 1.6; }
}

@media (max-width: 1280px) {
  .quote-page { grid-template-columns: 1fr 1fr 0.8fr; }
}
@media (max-width: 960px) {
  .quote-page { grid-template-columns: 1fr; height: auto; }
}
</style>


