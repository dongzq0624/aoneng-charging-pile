<template>
  <div class="quote-page">
    <div class="toolbar glass-card">
      <div class="title">
        <span class="gradient-text">AI 报价中心</span>
        <span class="sub">确定性计算引擎 + LLM 文案生成</span>
      </div>
      <el-button type="primary" :icon="Plus" @click="create">新建报价</el-button>
    </div>

    <div class="quote-grid">
      <div v-for="q in quotes" :key="q.id" class="quote-card glass-card">
        <div class="quote-head">
          <span class="quote-no">{{ q.no }}</span>
          <el-tag :type="statusType(q.status)" effect="dark" size="small">{{ q.status }}</el-tag>
        </div>
        <div class="quote-customer">{{ q.customer }}</div>
        <div class="quote-config">
          <div v-for="c in q.config" :key="c" class="config-item">
            <el-icon><Check /></el-icon>{{ c }}
          </div>
        </div>
        <div class="quote-amount">
          <span class="amount gradient-text">¥ {{ q.amount.toLocaleString() }}</span>
          <span class="amount-label">含税总价</span>
        </div>
        <div class="quote-foot">
          <span>{{ q.date }}</span>
          <div class="actions">
            <el-button link type="primary" size="small" :icon="View">详情</el-button>
            <el-button link type="primary" size="small" :icon="Download">导出</el-button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus, Check, View, Download } from '@element-plus/icons-vue'
import { quoteApi, type Quote } from '@/api/quote'

const quotes = ref<Quote[]>([])

async function load() {
  try {
    quotes.value = await quoteApi.list()
  } catch {
    ElMessage.error('加载报价列表失败')
  }
}

function statusType(s: string): 'success' | 'warning' | 'info' | undefined {
  if (s === '已确认') return 'success'
  if (s === '已完成') return undefined
  return 'warning'
}
function create() {
  ElMessage.info('新建报价：将进入槽位收集流程（功能预留）')
}

onMounted(() => {
  load()
})
</script>

<style lang="scss" scoped>
.quote-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  .title {
    display: flex;
    align-items: baseline;
    gap: 12px;
    .gradient-text {
      font-size: 18px;
      font-weight: 700;
    }
    .sub { font-size: 12px; }
  }
}
html.dark .toolbar .sub { color: #6b7a99; }
html:not(.dark) .toolbar .sub { color: #94a3b8; }

.quote-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 16px;
}
.quote-card {
  padding: 20px;
  display: flex;
  flex-direction: column;
  animation: fadeInUp 0.5s ease both;
}
.quote-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  .quote-no { font-size: 12px; font-family: monospace; }
}
html.dark .quote-no { color: #6b7a99; }
html:not(.dark) .quote-no { color: #94a3b8; }
.quote-customer {
  font-size: 16px;
  font-weight: 600;
  margin-bottom: 14px;
}
html.dark .quote-customer { color: #e6f1ff; }
html:not(.dark) .quote-customer { color: #1f2937; }
.quote-config {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 16px;
  .config-item {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 13px;
    .el-icon { color: #00c48c; }
  }
}
html.dark .quote-config .config-item { color: #a9b8d4; }
html:not(.dark) .quote-config .config-item { color: #475569; }

.quote-amount {
  border-top: 1px dashed;
  padding-top: 14px;
  margin-bottom: 14px;
  display: flex;
  align-items: baseline;
  gap: 8px;
  .amount {
    font-size: 30px;
    font-weight: 800;
    font-family: 'DIN Alternate', sans-serif;
  }
  .amount-label { font-size: 12px; }
}
html.dark .quote-amount {
  border-top-color: rgba(0, 196, 140, 0.18);
  .amount-label { color: #6b7a99; }
}
html:not(.dark) .quote-amount {
  border-top-color: #d1d5db;
  .amount-label { color: #94a3b8; }
}
.quote-foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
  .actions { display: flex; gap: 4px; }
}
html.dark .quote-foot { color: #6b7a99; }
html:not(.dark) .quote-foot { color: #94a3b8; }
</style>
