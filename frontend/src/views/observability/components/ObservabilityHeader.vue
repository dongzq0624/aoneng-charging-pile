<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { Clock } from '@element-plus/icons-vue'

const props = withDefaults(defineProps<{
  title: string
  subtitle?: string
  modelValue: number
}>(), { subtitle: '' })
const emit = defineEmits<{ 'update:modelValue': [value: number] }>()

function onModelChange(val: string | number | boolean | undefined) {
  emit('update:modelValue', typeof val === 'number' ? val : Number(val))
}

const dayOptions = [
  { label: '今日', value: 1 },
  { label: '近7天', value: 7 },
  { label: '近30天', value: 30 },
]

const clockText = ref('')
let timer: number | undefined
const updateClock = () => {
  const d = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  clockText.value = `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}
onMounted(() => { updateClock(); timer = window.setInterval(updateClock, 1000) })
onBeforeUnmount(() => { if (timer) clearInterval(timer) })
</script>

<template>
  <div class="page-header">
    <div class="ph-left">
      <div class="ph-title">{{ title }} <span class="gradient-text">实时</span></div>
      <div v-if="subtitle" class="ph-sub">{{ subtitle }}</div>
      <div class="live-dot"><span></span> 实时观测中</div>
    </div>
    <div class="ph-right">
      <div class="day-switcher">
        <el-radio-group
          :model-value="modelValue"
          size="small"
          @update:model-value="onModelChange"
        >
          <el-radio-button v-for="o in dayOptions" :key="o.value" :value="o.value">
            {{ o.label }}
          </el-radio-button>
        </el-radio-group>
      </div>
      <div class="ph-clock"><el-icon><Clock /></el-icon> {{ clockText }}</div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
.page-header {
  display: flex; align-items: center; justify-content: space-between;
  gap: 12px; flex-wrap: wrap;
  padding: 16px 20px; margin-bottom: 4px;
  border-radius: 16px;
  background: linear-gradient(135deg, rgba(30, 64, 175, 0.12), rgba(99, 102, 241, 0.10));
  border: 1px solid rgba(99, 102, 241, 0.18);
  position: relative; overflow: hidden;
  &::after {
    content: ''; position: absolute; inset: 0; pointer-events: none;
    background: radial-gradient(circle at 92% 0%, rgba(99, 102, 241, 0.12), transparent 45%);
  }
}
.ph-left { display: flex; flex-direction: column; gap: 6px; z-index: 1; }
.ph-title {
  font-size: 22px; font-weight: 800; letter-spacing: 1px;
  background: linear-gradient(90deg, #fff, #c7d2fe);
  -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent;
}
html:not(.dark) .ph-title { background: linear-gradient(90deg, #0f172a, #4338ca); -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent; }
.ph-sub { font-size: 12.5px; color: #a5b4fc; font-weight: 600; letter-spacing: 0.5px; }
html:not(.dark) .ph-sub { color: #6366f1; }
.live-dot {
  display: inline-flex; align-items: center; gap: 6px;
  font-size: 11.5px; color: #22c55e; font-weight: 600;
  span {
    width: 8px; height: 8px; border-radius: 50%; background: #22c55e;
    box-shadow: 0 0 8px #22c55e; animation: liveBlink 1.4s ease-in-out infinite;
  }
}
.ph-right { display: flex; align-items: center; gap: 14px; z-index: 1; }
.day-switcher {
  :deep(.el-radio-group) { display: flex; gap: 0; }
  :deep(.el-radio-button__inner) {
    padding: 6px 14px; font-size: 12.5px; font-weight: 600;
    background: rgba(255, 255, 255, 0.05); color: #cbd5e1; border-color: rgba(255, 255, 255, 0.1);
  }
  :deep(.el-radio-button__original-radio:checked + .el-radio-button__inner) {
    background: linear-gradient(135deg, #2563eb, #6366f1); border-color: transparent; box-shadow: none;
  }
}
html:not(.dark) .day-switcher :deep(.el-radio-button__inner) { background: #fff; color: #475569; }
.ph-clock {
  display: flex; align-items: center; gap: 6px;
  font-size: 12px; color: #94a3b8; font-weight: 600;
  background: rgba(255, 255, 255, 0.05); padding: 6px 12px; border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.08);
}
html:not(.dark) .ph-clock { background: #fff; border-color: rgba(0,0,0,0.06); color: #64748b; }
</style>
