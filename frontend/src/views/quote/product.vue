<template>
  <div class="product-page">
    <div class="page-toolbar glass-card">
      <div class="toolbar-left">
        <el-input v-model="keyword" placeholder="输入产品名称/产品型号" clearable :prefix-icon="Search" style="width:240px" size="default" @clear="onFilterChange" @keyup.enter="onFilterChange" />
        <el-select v-model="filterStatus" placeholder="状态" style="width:110px" size="default" @change="onFilterChange">
          <el-option label="全部状态" :value="-1" />
          <el-option label="在售" :value="1" />
          <el-option label="预售" :value="2" />
          <el-option label="停产" :value="0" />
        </el-select>
        <el-select v-model="filterCategory" placeholder="全部类型" clearable style="width:140px" size="default" @change="onFilterChange">
          <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
        </el-select>
        <el-select v-model="filterCoolant" placeholder="全部冷却" clearable style="width:120px" size="default" @change="onFilterChange">
          <el-option label="风冷" value="风冷" />
          <el-option label="液冷" value="液冷" />
        </el-select>
        <el-select v-model="filterStandard" placeholder="全部标准" clearable style="width:120px" size="default" @change="onFilterChange">
          <el-option label="国标" value="国标" />
          <el-option label="欧标" value="欧标" />
          <el-option label="美标" value="美标" />
        </el-select>
        <el-button type="primary" :icon="Plus" @click="openCreate">新增产品</el-button>
      </div>
      <div class="toolbar-right">
        <el-radio-group v-model="viewMode" size="default" class="view-toggle">
          <el-radio-button value="table">
            <el-icon><Grid /></el-icon><span>表格</span>
          </el-radio-button>
          <el-radio-button value="card">
            <el-icon><Menu /></el-icon><span>卡片</span>
          </el-radio-button>
        </el-radio-group>
        
      </div>
    </div>

    <div v-if="viewMode === 'table'" class="table-wrap glass-card">
      <el-table :data="listItems" stripe style="width:100%" v-loading="loading">
        <el-table-column prop="name" label="产品名称" min-width="300" fixed show-overflow-tooltip />
        <el-table-column prop="sku" label="产品型号" min-width="120" show-overflow-tooltip />
        <el-table-column prop="category" label="类型" width="100">
          <template #default="{ row }">
            <el-tag :type="catTag(row.category)" size="small">{{ row.category }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="充电标准" width="92" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.standard" :type="stdTag(row.standard)" effect="plain" size="small">{{ row.standard }}</el-tag>
            <span v-else style="color:#94a3b8">-</span>
          </template>
        </el-table-column>
        <el-table-column label="额定功率" width="100" align="center">
          <template #default="{ row }">
            <span class="param-pill">{{ row.powerKw }}kW</span>
          </template>
        </el-table-column>
        <el-table-column label="单价" min-width="120" align="right">
          <template #default="{ row }">¥{{ Number(row.price || 0).toLocaleString() }}</template>
        </el-table-column>
        <el-table-column label="质保" min-width="80" align="center">
          <template #default="{ row }">{{ row.warrantyMonth }}月</template>
        </el-table-column>
        <el-table-column label="状态" min-width="80" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.status === 1" type="success" effect="dark">在售</el-tag>
            <el-tag v-else-if="row.status === 2" type="warning" effect="dark">预售</el-tag>
            <el-tag v-else type="info" effect="dark">停产</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" min-width="200" fixed="right">
          <template #default="{ row }">
            <el-button link size="small" type="primary" :icon="View" @click="openDetail(row as Product)">详情</el-button>
            <el-button link size="small" type="primary" :icon="EditPen" @click="openEdit(row as Product)">编辑</el-button>
            <el-button link size="small" type="danger" :icon="Delete" @click="doDelete(row as Product)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div class="pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :page-sizes="[10, 20, 50]"
          :total="backendTotal"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @current-change="onPageChange"
          @size-change="onFilterChange"
        />
      </div>
    </div>

    <!-- 卡片视图 -->
    <div v-else class="card-wrap glass-card" v-loading="loading">
      <div class="card-grid">
        <div v-for="row in listItems" :key="row.id" class="product-card" :class="'cat-' + row.category">
          <div class="card-img" @click="openDetail(row as Product)">
            <template v-if="resolveImg(row.image) && !brokenImgs.has(row.sku)">
              <img :src="resolveImg(row.image)" :alt="row.name" @error="onImgError(row)" />
            </template>
            <div v-else class="card-img-placeholder">
              <span class="ph-emoji">{{ catEmoji(row.category) }}</span>
              <span class="ph-text">暂无图片</span>
            </div>
            <el-tag v-if="row.status === 1" type="success" effect="dark" size="small" class="card-status">在售</el-tag>
            <el-tag v-else-if="row.status === 2" type="warning" effect="dark" size="small" class="card-status">预售</el-tag>
            <el-tag v-else type="info" effect="dark" size="small" class="card-status">停产</el-tag>
          </div>
          <div class="card-body">
            <div class="card-cat">
              <el-tag :type="catTag(row.category)" effect="plain" size="small">{{ row.category }}</el-tag>
              <span class="card-warranty">质保 {{ row.warrantyMonth }} 月</span>
            </div>
            <div class="card-name" :title="row.name" @click="openDetail(row as Product)">{{ row.name }}</div>
            <div class="card-sku">型号：{{ row.sku }}</div>
            <div class="card-params">
              <span v-if="row.standard" class="param-pill" :class="stdClass(row.standard)">{{ row.standard }}</span>
              <span class="param-pill">{{ row.powerKw }}kW</span>
              <span v-if="row.voltage" class="param-pill">{{ row.voltage }}</span>
              <span class="param-pill">{{ row.gunCount }}枪</span>
              <span v-if="row.coolant" class="param-pill" :class="{ cool: row.coolant === '液冷' }">{{ row.coolant }}</span>
              <span v-if="row.protection" class="param-pill">{{ row.protection }}</span>
            </div>
            <div class="card-footer">
              <div class="card-price">
                <span class="price-symbol">¥</span>
                <span class="price-num">{{ Number(row.price || 0).toLocaleString() }}</span>
              </div>
              <div class="card-actions">
                <el-button link size="small" type="primary" @click="openDetail(row as Product)">详情</el-button>
                <el-button link size="small" @click="openEdit(row as Product)">编辑</el-button>
                <el-button link size="small" type="danger" @click="doDelete(row as Product)">删除</el-button>
              </div>
            </div>
          </div>
        </div>
        <el-empty v-if="!listItems.length" description="暂无产品" :image-size="80" />
      </div>
      <div class="pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :page-sizes="[12, 24, 48]"
          :total="backendTotal"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @current-change="onPageChange"
          @size-change="onFilterChange"
        />
      </div>
    </div>

    <!-- 新增/编辑弹窗 -->
    <el-dialog v-model="dialogVisible" :title="editing ? '编辑产品' : '新增充电桩产品'" width="820px" destroy-on-close class="product-dialog">
      <el-form ref="formRef" :model="form" :rules="formRules" size="default" class="product-form">
        <!-- 📋 基本信息 -->
        <div class="form-section">
          <div class="section-title"><el-icon><Document /></el-icon>基本信息</div>
          <el-row :gutter="20">
            <el-col :span="12">
              <el-form-item label="产品名称" prop="name" required>
                <el-input v-model="form.name" placeholder="如 一体式直流充电机 120kW" size="large" />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="产品型号" prop="sku" required>
                <el-input v-model="form.sku" :disabled="!!editing" placeholder="如 ANDC1-120HP2" size="large" />
              </el-form-item>
            </el-col>
          </el-row>
          <el-row :gutter="20">
            <el-col :span="12">
              <el-form-item label="产品类型" prop="category" required>
                <el-select v-model="form.category" style="width:100%" size="large" @change="onCategoryChange">
                  <el-option label="交流桩" value="交流桩" />
                  <el-option label="直流桩" value="直流桩" />
                  <el-option label="大功率柔性群充" value="大功率柔性群充" />
                  <el-option label="移动充储机器人" value="移动充储机器人" />
                  <el-option label="智慧储充车" value="智慧储充车" />
                 </el-select>
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="单价" prop="price">
                <el-input-number v-model="form.price" :min="0" :precision="2" :step="100" size="large" style="width:100%">
                  <template #suffix><span>元</span></template>
                </el-input-number>
              </el-form-item>
            </el-col>
            
          </el-row>
          <el-row :gutter="20">
            <el-col :span="12">
              <el-form-item label="质保期">
                <el-input-number v-model="form.warrantyMonth" :min="0" :step="6" size="large" style="width:100%">
                  <template #suffix><span>个月</span></template>
                </el-input-number>
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="状态" prop="status">
                <el-radio-group v-model="form.status" size="default">
                  <el-radio-button :value="1">在售</el-radio-button>
                  <el-radio-button :value="2">预售</el-radio-button>
                  <el-radio-button :value="0">停产</el-radio-button>
                </el-radio-group>
              </el-form-item>
            </el-col>
          </el-row>
          <el-row :gutter="20">
            <el-col :span="20">
              <el-form-item label="产品图片">
                <el-input v-model="form.image" placeholder="图片相对路径，如 products/ac-h7k.png；或完整 https URL" size="large" />
              </el-form-item>
            </el-col>
            <el-col :span="4">
              <div class="image-preview">
                <img v-if="resolveImg(form.image)" :src="resolveImg(form.image)" alt="预览" />
                <div v-else class="image-preview-empty">无图</div>
              </div>
            </el-col>
          </el-row>
        </div>

        <!-- 📑 完整规格（按类别分组，可编辑） -->
        <div class="form-section spec-editor">
          <div class="section-title">
            <el-icon><List /></el-icon>完整规格
            <span class="section-sub">{{ categoryHint }}</span>
            <div class="spec-actions">
              <el-button size="small" text type="primary" :icon="Plus" @click="addSpecRow">新增规格项</el-button>
            </div>
          </div>

          <template v-if="groupedSpecsForEdit.length">
            <div v-for="group in groupedSpecsForEdit" :key="group.key" class="spec-group">
              <div class="spec-group-title">
                <el-icon><component :is="ICON_MAP[group.icon]" /></el-icon>
                {{ group.title }}
                <span class="spec-group-count">{{ group.items.length }}</span>
              </div>
              <div class="spec-rows">
                <div v-for="(item, idx) in group.items" :key="group.key + '-' + idx" class="spec-row">
                  <span v-if="item.label" class="spec-label">{{ item.label }}</span>
                  <el-input v-else v-model="item.label" placeholder="规格项" style="flex:0 0 160px" />
                  <el-input v-model="item.value" placeholder="请输入规格值" style="flex:1" />
                  <el-button :icon="Delete" circle size="small" type="danger" plain @click="removeSpecRow(item)" />
                </div>
              </div>
            </div>
          </template>
          <div v-else class="spec-empty">
            <el-empty :image-size="60" description="暂无规格，请选择产品类型后自动加载" />
          </div>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :icon="Check" @click="submit">保存产品</el-button>
      </template>
    </el-dialog>

    <!-- 详情抽屉 -->
    <el-drawer v-model="detailVisible" size="680px" :with-header="false" class="detail-drawer" destroy-on-close v-loading="loadingDetail">
      <template v-if="detail">
        <!-- 🖼️ 产品大图 -->
        <div v-if="resolveImg(detail.image)" class="detail-hero">
          <img :src="resolveImg(detail.image)" :alt="detail.name" />
        </div>
        <!-- 🔝 产品头部 -->
        <div class="detail-header" :class="'cat-' + detail.category">
          <div class="detail-title-wrap">
            <div class="detail-cat">
              <el-tag :type="catTag(detail.category)" effect="dark" size="small">{{ detail.category }}</el-tag>
              <el-tag v-if="detail.subType" type="info" effect="plain" size="small">{{ detail.subType }}</el-tag>
            </div>
            <div class="detail-name">{{ detail.name }}</div>
            <div class="detail-sku">产品型号：{{ detail.sku }}</div>
          </div>
          <div class="detail-power">
            <span class="pw-num">{{ detail.powerKw }}</span>
            <span class="pw-unit">kW</span>
          </div>
        </div>

        <!-- 📦 价格卡片 -->
        <div class="detail-price-card">
          <div class="pc-item">
            <div class="pc-label">目录单价</div>
            <div class="pc-value">¥{{ Number(detail.price || 0).toLocaleString() }}</div>
          </div>
          <div class="pc-item">
            <div class="pc-label">质保</div>
            <div class="pc-value">{{ detail.warrantyMonth }} 个月</div>
          </div>
          <div class="pc-item">
            <div class="pc-label">状态</div>
            <div class="pc-value">
              <el-tag v-if="detail.status === 1" type="success" effect="dark" size="small">在售</el-tag>
              <el-tag v-else-if="detail.status === 2" type="warning" effect="dark" size="small">预售</el-tag>
              <el-tag v-else type="info" effect="dark" size="small">停产</el-tag>
            </div>
          </div>
        </div>

        <!-- 📑 完整规格（按类别分组） -->
        <template v-if="detail.specJson?.length">
          <div v-for="group in groupedSpecs" :key="group.key" class="detail-section detail-spec">
            <div class="ds-title">
              <el-icon><component :is="ICON_MAP[group.icon]" /></el-icon>
              {{ group.title }}
              <span class="ds-count">{{ group.items.length }}</span>
            </div>
            <table class="spec-table">
              <tbody>
                <tr v-for="(item, idx) in group.items" :key="idx">
                  <td class="sp-label">{{ item.label }}</td>
                  <td class="sp-value">{{ item.value }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Check, Cpu, Document, EditPen, List, Money, Monitor, Plus, Search, Delete, Lightning, Lock, Connection, More, Grid, Menu, View, Download } from '@element-plus/icons-vue'
import request from '@/api/request'
import { productApi, type Product } from '@/api/product'
import { PRODUCT_SPEC_TEMPLATES, SUPPORTED_CATEGORIES, buildEmptySpecsFromTemplate, resolveGroupKeyByLabel } from '@/config/product-spec-templates'

const loading = ref(false)
const loadingDetail = ref(false)
const keyword = ref('')
const filterStatus = ref(1)   // 默认在售：1在售 / 2预售 / 0停产 / -1全部
const filterCategory = ref('')
const filterCoolant = ref('')
const filterStandard = ref('国标')
const page = ref(1); const pageSize = ref(10)

// 列表主数据源（由后端分页接口填充）
const listItems = ref<Product[]>([])
const backendTotal = ref(0)

// 分类选项：直接从本地规格模板的 SUPPORTED_CATEGORIES 取（最权威来源）
// 不再依赖后端任何接口，确保新增产品类型时只需更新模板文件即可
const categories = computed(() => SUPPORTED_CATEGORIES)

const viewMode = ref<'table' | 'card'>(localStorage.getItem('aoneng_product_view') as 'table' | 'card' || 'table')
const brokenImgs = ref<Set<string>>(new Set())

// 筛选 / 页码 变化 → 重置 page=1 后重新拉取第一个接口
function onFilterChange() {
  page.value = 1
  load()
}

// 按需拉全量缓存已移除：产品类型 → 规格字段 100% 来自本地配置模板，零后端请求

// 视图模式持久化
watch(viewMode, v => localStorage.setItem('aoneng_product_view', v))

// 产品图片路径解析：相对路径补前导 /，http(s)/data/绝对路径原样
function resolveImg(img: string | undefined): string {
  if (!img) return ''
  if (/^https?:\/\//i.test(img) || img.startsWith('data:') || img.startsWith('/')) return img
  return '/' + img.replace(/^\/+/, '')
}
function onImgError(row: Product) {
  // Set 不是响应式的，需重新赋值触发视图更新
  const next = new Set(brokenImgs.value)
  next.add(row.sku)
  brokenImgs.value = next
}

const dialogVisible = ref(false)
const editing = ref<Product | null>(null)

// 详情抽屉
const detailVisible = ref(false)
const detail = ref<Product | null>(null)
async function openDetail(row: Product) {
  loadingDetail.value = true
  try {
    const full = await productApi.get(encodeURIComponent(row.sku))
    if (full) detail.value = full
    detailVisible.value = true
  } finally {
    loadingDetail.value = false
  }
}
function catEmoji(c: string | undefined) {
  return ({ '交流桩': '🔌', '直流桩': '⚡', '大功率柔性群充': '🚀', '移动充储机器人': '🤖', '智慧储充车': '🔋' } as any)[c ?? ''] || '🔧'
}
function complexityStars(n: number) {
  return '★'.repeat(n) + '☆'.repeat(5 - n)
}

// 规格分组规则（label 关键词 → 类别）
const SPEC_GROUPS = [
  {
    key: 'electric', title: '电气系统', icon: 'Cpu',
    keywords: ['输入电源', '输入电压', '额定电压', '额定功率', '额定输入电流', '额定输出电流',
               '输出电压', '恒功率', '功率因数', '峰值效率', '冷却方式', '输出电流', '额定电流', 'Imax', '功率',
               '输入回路'],
  },
  {
    key: 'charge', title: '充电功能', icon: 'Lightning',
    keywords: ['充电接口', '充电方式', '联网方式', '充电模式', '运营平台', '充电协议',
               '显示功能', '急停开关', '声控功能', '状态指示', '信号指示灯', '人机界面', '接口'],
  },
  {
    key: 'safety', title: '安全认证', icon: 'Lock',
    keywords: ['保护功能', '安规认证', '计量认证', '计量方式', 'RCD', '安装认证', '保护', '认证'],
  },
  {
    key: 'mechanical', title: '机械环境', icon: 'Monitor',
    keywords: ['外壳材质', '外观尺寸', '防护等级', '工作温度', '存储环境', '相对湿度',
               '海拔', '安装方式', '搬运', '散热方式', '冷却方式', '可选项', '重量'],
  },
  {
    key: 'cable', title: '线缆规格', icon: 'Connection',
    keywords: ['供电电缆', '建议输出线规格', '充电线长', '线缆'],
  },
]

type SpecItem = { label: string; value: string }
type SpecGroup = { key: string; title: string; icon: string; items: SpecItem[] }

const groupedSpecs = computed<SpecGroup[]>(() => {
  if (!detail.value?.specJson?.length) return []
  const all = detail.value.specJson
  const buckets: Record<string, SpecItem[]> = {}
  const unknown: SpecItem[] = []

  for (const item of all) {
    const label = item.label ?? ''
    let matched = false
    for (const g of SPEC_GROUPS) {
      if (g.keywords.some(k => label.includes(k))) {
        buckets[g.key] = buckets[g.key] || []
        buckets[g.key].push(item)
        matched = true
        break
      }
    }
    if (!matched) unknown.push(item)
  }

  const result: SpecGroup[] = []
  for (const g of SPEC_GROUPS) {
    if (buckets[g.key]?.length) {
      result.push({ key: g.key, title: g.title, icon: g.icon, items: buckets[g.key] })
    }
  }
  if (unknown.length) {
    result.push({ key: 'other', title: '其他参数', icon: 'More', items: unknown })
  }
  return result
})

// 图标字符串 → 组件（供 <component :is> 动态渲染）
const ICON_MAP: Record<string, any> = { Cpu, Lightning, Lock, Monitor, Connection, More }

// 表单验证
const formRef = ref<any>(null)
const formRules = {
  name: [
    { required: true, message: '请输入产品名称', trigger: 'blur' },
    { min: 2, max: 60, message: '长度 2-60 字符', trigger: 'blur' },
  ],
  sku: [
    { required: true, message: '请输入产品型号', trigger: 'blur' },
    { pattern: /^[A-Za-z0-9\-_]+$/, message: '仅支持字母、数字、-、_', trigger: 'blur' },
  ],
  category: [
    { required: true, message: '请选择产品类型', trigger: 'change' },
  ],
  price: [
    { type: 'number', min: 0, message: '单价不能为负', trigger: 'blur' },
  ],
  status: [
    { required: true, message: '请选择状态', trigger: 'change' },
  ],
}

const form = reactive<Partial<Product> & {
  specJson: Array<{ label: string; value: string }>
}>({
  sku: '', name: '', category: '交流桩',
  image: '',
  powerKw: 0, warrantyMonth: 36, price: 0, status: 1, description: '',
  specJson: [],
})

// 编辑模式用的分组 spec（和详情抽屉的 groupedSpecs 同规则，但是从 form.specJson 取）
const groupedSpecsForEdit = computed<SpecGroup[]>(() => {
  const all = form.specJson || []
  if (!all.length) return []
  const buckets: Record<string, typeof all> = {}
  const unknown: typeof all = []
  for (const item of all) {
    const label = item.label ?? ''
    let matched = false
    for (const g of SPEC_GROUPS) {
      if (g.keywords.some(k => label.includes(k))) {
        buckets[g.key] = buckets[g.key] || []
        buckets[g.key].push(item)
        matched = true; break
      }
    }
    if (!matched) unknown.push(item)
  }
  const result: SpecGroup[] = []
  for (const g of SPEC_GROUPS) {
    if (buckets[g.key]?.length) result.push({ key: g.key, title: g.title, icon: g.icon, items: buckets[g.key] })
  }
  if (unknown.length) result.push({ key: 'other', title: '其他参数', icon: 'More', items: unknown })
  return result
})

function catTag(c: string) {
  // Element Plus tag type: success=绿, primary=蓝, danger=红, warning=橙, info=灰
  return ({ '交流桩': 'success', '直流桩': 'primary', '大功率柔性群充': 'danger', '移动充储机器人': 'info', '智慧储充车': 'warning' } as any)[c] || 'info'
}
// 充电标准列的 tag 颜色：国标=绿 / 欧标=蓝 / 美标=橙
function stdTag(s: string) {
  return ({ '国标': 'success', '欧标': 'primary', '美标': 'warning' } as any)[s] || 'info'
}
// 卡片视图标准 pill 的颜色 class
function stdClass(s: string) {
  return ({ '国标': 'std-gb', '欧标': 'std-eu', '美标': 'std-us' } as any)[s] || ''
}

// 翻页 → 直接用当前 page 发请求（不重置！）
function onPageChange() {
  load()
}

async function load() {
  loading.value = true
  try {
    // 只调第一个接口：分页 + 筛选参数，返回当前页数据 + 总数
    const res = await productApi.list({
      keyword: keyword.value.trim() || undefined,
      category: filterCategory.value || undefined,
      coolant: filterCoolant.value || undefined,
      standard: filterStandard.value || undefined,
      status: filterStatus.value,
      pageNum: page.value,
      pageSize: pageSize.value,
    })
    listItems.value = res.items
    backendTotal.value = res.total
  } finally {
    loading.value = false
  }
}

async function openCreate() {
  editing.value = null
  Object.assign(form, {
    sku: '', name: '', category: '交流桩',
    image: '',
    powerKw: 0, warrantyMonth: 36, price: 0, status: 1, description: '',
    // 从本地固定模板加载规格字段（全程零后端请求）
    specJson: buildEmptySpecsFromTemplate('交流桩'),
  })
  nextTick(() => {
    dialogVisible.value = true
    formRef.value?.clearValidate?.()
    extractPowerKwFromSpecs()
  })
}
async function openEdit(row: Product) {
  const full = await productApi.get(encodeURIComponent(row.sku))
  if (!full) { ElMessage.error('获取产品详情失败'); return }
  editing.value = full
  const data = JSON.parse(JSON.stringify(full))
  // price 后端已返回元，直接用
  data.price = Number(data.price ?? 0) || 0
  data.powerKw = Number(data.powerKw ?? 0) || 0
  data.warrantyMonth = Number(data.warrantyMonth ?? 36) || 36
  Object.assign(form, data)
  if (!form.specJson || !Array.isArray(form.specJson)) form.specJson = []
  nextTick(() => {
    dialogVisible.value = true
    formRef.value?.clearValidate?.()
    extractPowerKwFromSpecs()
  })
}

// 从规格里的"额定功率"行反向提取数值 → 写入 form.powerKw（给后端用）
function extractPowerKwFromSpecs() {
  if (!form.specJson?.length) return
  for (const s of form.specJson) {
    if (s.label?.includes('额定功率') && s.value) {
      const v = String(s.value)
      // 优先匹配 kW 前那个数："2×22 kW" → 22；"120 kW" → 120
      const m = v.match(/[×x*]?\s*(\d+(?:\.\d+)?)\s*(?:kW|千瓦|kWh)/i)
      if (m) { form.powerKw = parseFloat(m[1]); break }
      // 兜底：取最后一个数
      const all = v.match(/\d+(?:\.\d+)?/g)
      if (all) { form.powerKw = parseFloat(all[all.length - 1]); break }
    }
  }
}
async function submit() {
  // 1. 表单验证
  if (formRef.value) {
    try {
      await formRef.value.validate()
    } catch {
      ElMessage.warning('请检查表单必填项')
      return
    }
  }
  // 2. 规格非空校验（至少 1 项）
  const specs = (form.specJson || []).filter(s => s.label?.trim())
  if (!specs.length) {
    ElMessage.warning('请选择产品类型或添加至少 1 条规格参数')
    return
  }
  // 3. 清理空项 + 组装 specs（按分组带 group_name + sort_index）
  const grouped = groupedSpecsForEdit.value
  const flatSpecs: Array<{ group_name: string; label: string; value: string; sort_index: number }> = []
  grouped.forEach(g => {
    g.items.forEach((item, idx) => {
      if (item.label?.trim()) {
        flatSpecs.push({
          group_name: g.key,
          label: item.label.trim(),
          value: item.value?.trim() ?? '',
          sort_index: idx,
        })
      }
    })
  })
  // 4. 只发主表字段 + specs，其余去掉
  const payload = {
    sku: form.sku,
    name: form.name,
    category: form.category,
    image: form.image ?? '',
    price: Number(form.price || 0),
    warranty_month: Number(form.warrantyMonth || 36),
    status: Number(form.status ?? 1),
    description: form.description ?? '',
    specs: flatSpecs,
  }
  const sku = encodeURIComponent(editing.value?.sku ?? form.sku ?? '')
  const api = editing.value
    ? request.put(`/product/${sku}`, payload)
    : request.post('/product', payload)
  try {
    await api
    ElMessage.success(editing.value ? '更新成功' : '新增成功')
    dialogVisible.value = false
    await load()
  } catch (e) { ElMessage.error('保存失败') }
}

// ===== 动态规格编辑器 =====
const categoryHint = computed(() => {
  const n = form.specJson?.length || 0
  return n ? `共 ${n} 项，可编辑` : '从同类产品模板恢复'
})

async function onCategoryChange(newCat: string) {
  if (editing.value) return   // 编辑已有产品时禁止自动替换规格模板
  if (!newCat) return
  const tpl = PRODUCT_SPEC_TEMPLATES[newCat]
  if (!tpl) {
    form.specJson = []
    ElMessage.warning(`未找到「${newCat}」对应的规格模板`)
    return
  }
  // ⚠️ 先清空旧规格再加载新模板 —— 避免不同产品类型的规格字段数据混淆
  form.specJson = []
  form.specJson = buildEmptySpecsFromTemplate(newCat)
  extractPowerKwFromSpecs()
  ElMessage.info(`已切换到「${newCat}」规格模板（${form.specJson.length} 项）`)
}

// 保留函数名作为兼容入口（内部直接走本地模板，不再拉后端）
async function loadCategoryTemplate(cat: string) {
  const tpl = PRODUCT_SPEC_TEMPLATES[cat]
  if (!tpl) { form.specJson = []; return }
  form.specJson = buildEmptySpecsFromTemplate(cat)
  extractPowerKwFromSpecs()
}

function addSpecRow() {
  form.specJson = form.specJson || []
  form.specJson.push({ label: '', value: '' })
}
function removeSpecRow(item: { label: string; value: string }) {
  const arr = form.specJson!
  const i = arr.indexOf(item)
  if (i >= 0) arr.splice(i, 1)
}
async function doDelete(row: Product) {
  if (!row?.sku) {
    ElMessage.error('该产品缺少产品型号，无法删除'); return
  }
  await ElMessageBox.confirm(`确认删除 ${row.sku}？`, '提示', { type: 'warning' })
  try {
    const sku = encodeURIComponent(row.sku)
    await request.delete(`/product/${sku}`)
    ElMessage.success('已删除'); await load()
  } catch (e) { ElMessage.error('删除失败') }
}

onMounted(load)
</script>

<style lang="scss" scoped>
.product-page { display: flex; flex-direction: column; gap: 12px; }
.page-toolbar { display: flex; justify-content: space-between; align-items: center; padding: 12px 16px; }
.toolbar-left { display: flex; gap: 10px; }
.table-wrap { padding: 14px 16px; }
.param-line { display: flex; gap: 4px; flex-wrap: wrap; }
.param-pill {
  font-size: 11px; padding: 2px 7px; border-radius: 10px;
  background: rgba(37, 99, 235, 0.08); color: #1e40af;
  &.cool { background: rgba(34, 197, 94, 0.1); color: #15803d; }
}
.pagination { display: flex; justify-content: flex-end; margin-top: 12px; }

/* ===== 新增/编辑弹窗样式 ===== */
.product-form { display: flex; flex-direction: column; gap: 8px; }

.form-section {
  padding: 16px 18px; margin-bottom: 12px;
  border: 1px solid rgba(37, 99, 235, 0.1); border-radius: 12px;
  background: rgba(37, 99, 235, 0.025);
}
.product-form { :deep(.el-form-item) { margin-bottom: 14px; } }
.section-title {
  display: flex; align-items: center; gap: 6px;
  font-weight: 700; font-size: 13px; color: #1e40af;
  margin-bottom: 10px; padding-bottom: 8px;
  border-bottom: 1px dashed rgba(37, 99, 235, 0.2);
  .el-icon { font-size: 14px; }
  .price-note { font-weight: 400; font-size: 11px; color: var(--text-secondary); margin-left: auto; }
  .section-sub {
    font-weight: 400; font-size: 11px; color: #64748b;
    background: rgba(37,99,235,0.06); padding: 2px 8px; border-radius: 10px;
  }
  .spec-actions { margin-left: auto; display: flex; gap: 4px; }
}

/* 动态规格编辑器 */
.spec-editor { background: rgba(37, 99, 235, 0.04); border-color: rgba(37, 99, 235, 0.15); }
.spec-group { margin-bottom: 14px; }
.spec-group:last-child { margin-bottom: 0; }
.spec-group-title {
  display: flex; align-items: center; gap: 6px;
  font-size: 12px; font-weight: 700; color: #1e40af;
  padding: 8px 10px; margin-bottom: 6px;
  background: linear-gradient(90deg, rgba(37,99,235,0.08), rgba(37,99,235,0));
  border-radius: 6px;
  .el-icon { font-size: 14px; }
}
.spec-group-count {
  margin-left: auto; font-size: 10px; font-weight: 500;
  color: #64748b; background: rgba(37,99,235,0.08);
  padding: 1px 7px; border-radius: 8px;
}
.spec-rows { display: flex; flex-direction: column; gap: 5px; padding-left: 4px; }
.spec-row {
  display: flex; align-items: center; gap: 6px;
  background: #fff; border: 1px solid #e2e8f0; border-radius: 6px;
  padding: 3px 5px; transition: all 0.15s;
}
.spec-label {
  flex: 0 0 120px; padding: 4px 10px;
  font-size: 13px; font-weight: 500; color: #334155;
  // background: #f1f5f9; border-radius: 4px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.spec-row:focus-within { border-color: #3b82f6; box-shadow: 0 0 0 2px rgba(59,130,246,0.1); }
.spec-empty { padding: 10px 0; }

.unit-hint {
  font-size: 11px; color: #6b7a99; margin-left: 6px; font-weight: 600;
}

/* ===== 详情抽屉 ===== */
.detail-drawer :deep(.el-drawer__body) { padding: 0; overflow-y: auto; background: #f6f8fd; }

.detail-header {
  padding: 24px 24px 20px; display: flex; gap: 16px; align-items: flex-start;
  background: linear-gradient(135deg, #1e40af 0%, #3b82f6 100%);
  color: #fff; position: relative; overflow: hidden;
  &::before {
    content: ''; position: absolute; right: -60px; bottom: -60px;
    width: 200px; height: 200px; border-radius: 50%;
    background: rgba(255,255,255,0.08);
  }
  &::after {
    content: ''; position: absolute; right: 40px; top: -40px;
    width: 120px; height: 120px; border-radius: 50%;
    background: rgba(255,255,255,0.06);
  }
  &.cat-直流桩 { background: linear-gradient(135deg, #7c3aed 0%, #a855f7 100%); }
  &.cat-大功率柔性群充 { background: linear-gradient(135deg, #dc2626 0%, #f97316 100%); }
  &.cat-智慧储充车 { background: linear-gradient(135deg, #047857 0%, #10b981 100%); }
  &.cat-移动充储机器人 { background: linear-gradient(135deg, #0891b2 0%, #06b6d4 100%); }
}
.detail-title-wrap { flex: 1; min-width: 0; }
.detail-cat { display: flex; gap: 6px; margin-bottom: 8px; }
.detail-name { font-size: 18px; font-weight: 700; line-height: 1.3; margin-bottom: 4px; }
.detail-sku { font-size: 12px; opacity: 0.85; font-family: monospace; }
.detail-power { text-align: right; position: relative; z-index: 1;
  .pw-num { font-size: 36px; font-weight: 800; line-height: 1; }
  .pw-unit { font-size: 13px; opacity: 0.85; margin-left: 2px; }
}

.detail-price-card {
  margin: -16px 16px 0; padding: 14px 16px; border-radius: 12px;
  background: #fff; box-shadow: 0 4px 20px rgba(30, 64, 175, 0.08);
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px;
  position: relative; z-index: 2;
}
.pc-item { text-align: center; }
.pc-label { font-size: 11px; color: #6b7a99; margin-bottom: 4px; }
.pc-value { font-size: 15px; font-weight: 700; color: #1e293b; }

.detail-section {
  margin: 16px; padding: 14px 16px; border-radius: 12px;
  background: #fff; border: 1px solid rgba(37,99,235,0.08);
}
.ds-title {
  display: flex; align-items: center; gap: 6px;
  font-weight: 700; font-size: 13px; color: #1e40af; margin-bottom: 12px;
  .el-icon { font-size: 14px; }
}
.ds-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px 16px; }
.ds-item {
  display: flex; flex-direction: column; gap: 2px;
  padding: 6px 10px; border-radius: 8px;
  background: rgba(37,99,235,0.03);
}
.ds-label { font-size: 11px; color: #6b7a99; }
.ds-val { font-size: 13px; font-weight: 600; color: #1e293b; }
.ds-val.cool { color: #15803d; }
.ds-desc { font-size: 13px; color: #475569; line-height: 1.7; white-space: pre-wrap; }

.ds-count {
  margin-left: auto; font-size: 11px; font-weight: 500;
  color: #64748b; background: rgba(37,99,235,0.06);
  padding: 2px 8px; border-radius: 10px;
}

/* 完整规格表 */
.detail-spec { padding-bottom: 20px; }
.spec-table { width: 100%; border-collapse: separate; border-spacing: 0; }
.spec-table tr { display: flex; }
.spec-table tr:not(:last-child) td { border-bottom: 1px solid rgba(37,99,235,0.06); }
.sp-label {
  flex: 0 0 108px; padding: 9px 12px; font-size: 12px;
  color: #64748b; background: rgba(37,99,235,0.02);
  border-right: 1px solid rgba(37,99,235,0.06);
}
.sp-value {
  flex: 1; padding: 9px 12px; font-size: 12.5px;
  color: #1e293b; font-weight: 500; line-height: 1.55;
  word-break: break-all; white-space: pre-wrap;
}

/* ── 视图切换 ── */
.view-toggle { margin-right: 10px; }
.view-toggle .el-radio-button__inner { display: inline-flex; align-items: center; gap: 4px; }

/* ── 卡片视图 ── */
.card-wrap { padding: 18px; }
.card-grid {
  display: grid; gap: 16px;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
}
.product-card {
  display: flex; flex-direction: column;
  background: #fff; border: 1px solid rgba(37,99,235,0.10);
  border-radius: 14px; overflow: hidden;
  transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease;
}
.product-card:hover {
  transform: translateY(-3px);
  box-shadow: 0 12px 28px rgba(37,99,235,0.14);
  border-color: rgba(37,99,235,0.32);
}
/* 类别色条（卡片顶部 3px） */
.product-card::before {
  content: ''; display: block; height: 3px; width: 100%;
  background: linear-gradient(90deg, #94a3b8, #cbd5e1);
}
.product-card.cat-交流桩::before { background: linear-gradient(90deg, #0ea5e9, #38bdf8); }
.product-card.cat-直流桩::before { background: linear-gradient(90deg, #2563eb, #60a5fa); }
.product-card.cat-大功率柔性群充::before { background: linear-gradient(90deg, #dc2626, #f87171); }
.product-card.cat-智慧储充车::before { background: linear-gradient(90deg, #16a34a, #4ade80); }
.product-card.cat-移动充储机器人::before { background: linear-gradient(90deg, #0891b2, #22d3ee); }

.card-img {
  position: relative; height: 180px; cursor: pointer;
  background: linear-gradient(135deg, #f1f5f9, #e2e8f0);
  overflow: hidden;
}
.card-img img { width: 100%; height: 100%; object-fit: cover; transition: transform .35s ease; }
.product-card:hover .card-img img { transform: scale(1.05); }
.card-img-placeholder {
  width: 100%; height: 100%; display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: 6px; color: #94a3b8;
}
.card-img-placeholder .ph-emoji { font-size: 44px; opacity: .55; }
.card-img-placeholder .ph-text { font-size: 12px; }
.card-status { position: absolute; top: 10px; left: 10px; }

.card-body { padding: 12px 14px 14px; display: flex; flex-direction: column; flex: 1; }
.card-cat { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.card-warranty { font-size: 11px; color: #94a3b8; }
.card-name {
  font-size: 15px; font-weight: 700; color: #0f172a; line-height: 1.35;
  cursor: pointer; margin-bottom: 3px;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}
.card-name:hover { color: #2563eb; }
.card-sku { font-size: 12px; color: #64748b; margin-bottom: 10px; font-family: 'JetBrains Mono', Consolas, monospace; }
.card-params { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
.param-pill {
  font-size: 11px; padding: 3px 9px; border-radius: 999px;
  background: rgba(37,99,235,0.07); color: #1d4ed8; font-weight: 600;
  border: 1px solid rgba(37,99,235,0.12);
}
.param-pill.cool { background: rgba(22,163,74,0.08); color: #15803d; border-color: rgba(22,163,74,0.18); }
.param-pill.std-gb { background: rgba(22,163,74,0.08); color: #15803d; border-color: rgba(22,163,74,0.18); }
.param-pill.std-eu { background: rgba(37,99,235,0.07); color: #1d4ed8; border-color: rgba(37,99,235,0.12); }
.param-pill.std-us { background: rgba(234,88,12,0.08); color: #c2410c; border-color: rgba(234,88,12,0.18); }
.card-footer { margin-top: auto; display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.card-price { display: flex; align-items: baseline; color: #dc2626; }
.card-price .price-symbol { font-size: 13px; font-weight: 700; }
.card-price .price-num { font-size: 20px; font-weight: 800; letter-spacing: .5px; }
.card-actions { display: flex; gap: 2px; }

/* ── 详情大图 ── */
.detail-hero {
  width: 100%; max-height: 320px; overflow: hidden; border-radius: 12px;
  margin-bottom: 14px; background: #f1f5f9;
}
.detail-hero img { width: 100%; height: 100%; object-fit: cover; display: block; }

/* ── 表单图片预览 ── */
.image-preview {
  width: 72px; height: 72px; border-radius: 8px; overflow: hidden;
  border: 1px dashed rgba(37,99,235,0.25); background: #f8fafc;
  display: flex; align-items: center; justify-content: center;
}
.image-preview img { width: 100%; height: 100%; object-fit: cover; }
.image-preview-empty { font-size: 11px; color: #94a3b8; }
</style>


