<template>
  <div class="ticket-page">
    <div class="toolbar glass-card">
      <div class="title">
        <span class="gradient-text">工单中心</span>
        <span class="sub">安装报修 · 工单流转 · 人工协同</span>
      </div>
      <el-button type="primary" :icon="Plus" @click="create">创建工单</el-button>
    </div>

    <div class="board">
      <div v-for="col in columns" :key="col.status" class="board-col glass-card">
        <div class="col-head">
          <span class="col-dot" :style="{ background: col.color }" />
          <span class="col-title">{{ col.status }}</span>
          <span class="col-count">{{ col.items.length }}</span>
        </div>
        <el-scrollbar class="col-body">
          <div v-for="t in col.items" :key="t.id" class="ticket-card">
            <div class="ticket-top">
              <el-tag size="small" :type="t.type === '安装' ? 'primary' : 'danger'" effect="dark">
                {{ t.type }}
              </el-tag>
              <span class="ticket-id">#{{ t.id }}</span>
            </div>
            <div class="ticket-title">{{ t.title }}</div>
            <div class="ticket-desc">{{ t.desc }}</div>
            <div class="ticket-foot">
              <el-avatar :size="22" class="mini-avatar">{{ t.assignee.charAt(0) }}</el-avatar>
              <span class="assignee">{{ t.assignee }}</span>
              <span class="time">{{ t.time }}</span>
            </div>
          </div>
        </el-scrollbar>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { ticketApi, type Ticket } from '@/api/ticket'

const tickets = ref<Ticket[]>([])

// 4 列看板配置：status_code → 展示名 / 颜色
const boardColumns = [
  { status_code: 'pending', status: '待处理', color: '#faad14' },
  { status_code: 'processing', status: '处理中', color: '#1677ff' },
  { status_code: 'resolved', status: '已完成', color: '#00c48c' },
  { status_code: 'closed', status: '已取消', color: '#8c8c8c' }
]

// 按 status_code 分组到对应列
const columns = computed(() =>
  boardColumns.map((col) => ({
    status: col.status,
    color: col.color,
    items: tickets.value.filter((t) => t.status_code === col.status_code)
  }))
)

async function load() {
  try {
    tickets.value = await ticketApi.list()
  } catch {
    ElMessage.error('加载工单列表失败')
  }
}

function create() {
  ElMessage.info('创建工单：需经坐席确认后执行（功能预留）')
}

onMounted(() => {
  load()
})
</script>

<style lang="scss" scoped>
.ticket-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
  height: 100%;
}
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  flex-shrink: 0;
  .title {
    display: flex;
    align-items: baseline;
    gap: 12px;
    .gradient-text {
      font-size: 18px;
      font-weight: 700;
    }
    .sub {
      font-size: 12px;
      color: $text-secondary;
    }
  }
}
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
}
.col-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 14px 16px;
  border-bottom: 1px solid $border-color;
  .col-dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    box-shadow: 0 0 8px currentColor;
  }
  .col-title {
    font-size: 14px;
    font-weight: 600;
    color: $text-primary;
  }
  .col-count {
    margin-left: auto;
    font-size: 12px;
    color: $text-secondary;
    background: rgba(255, 255, 255, 0.06);
    padding: 2px 10px;
    border-radius: 10px;
  }
}
.col-body {
  flex: 1;
  padding: 12px;
  min-height: 0;
}
.ticket-card {
  background: rgba(18, 27, 46, 0.6);
  border: 1px solid $border-color;
  border-radius: 10px;
  padding: 12px;
  margin-bottom: 10px;
  transition: all 0.2s;
  cursor: pointer;
  &:hover {
    border-color: $primary;
    transform: translateY(-2px);
    box-shadow: 0 6px 16px rgba(0, 0, 0, 0.3);
  }
  .ticket-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 8px;
    .ticket-id {
      font-size: 11px;
      color: $text-secondary;
      font-family: monospace;
    }
  }
  .ticket-title {
    font-size: 14px;
    font-weight: 600;
    color: $text-primary;
    margin-bottom: 4px;
  }
  .ticket-desc {
    font-size: 12px;
    color: $text-secondary;
    line-height: 1.5;
    margin-bottom: 10px;
  }
  .ticket-foot {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 11px;
    color: $text-secondary;
    .mini-avatar {
      background: linear-gradient(135deg, $primary, $accent);
      color: #fff;
      font-size: 11px;
    }
    .time {
      margin-left: auto;
    }
  }
}
@media (max-width: 1200px) {
  .board {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
