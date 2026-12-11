<script setup lang="ts">
withDefaults(defineProps<{
  title: string
  subtitle?: string
  icon?: string
  color?: 'purple' | 'blue' | 'cyan' | 'slate'
}>(), { subtitle: '', icon: 'DataAnalysis', color: 'purple' })
</script>

<template>
  <div class="section-title" :class="color">
    <el-icon :size="16"><component :is="icon" /></el-icon>
    {{ title }}
    <span v-if="subtitle" class="section-sub">{{ subtitle }}</span>
  </div>
</template>

<style lang="scss" scoped>
.section-title {
  display: flex; align-items: center; gap: 8px;
  font-size: 13px; font-weight: 700; color: #e2e8f0;
  padding-left: 10px; position: relative; margin-bottom: 8px;
  &::before {
    content: ''; position: absolute; left: 0; top: 50%; transform: translateY(-50%);
    width: 3px; height: 14px; border-radius: 2px;
    background: linear-gradient(180deg, #a855f7, #6366f1);
  }
  &.blue::before { background: linear-gradient(180deg, #2563eb, #0ea5e9); }
  &.cyan::before { background: linear-gradient(180deg, #06b6d4, #14b8a6); }
  &.slate::before { background: linear-gradient(180deg, #64748b, #94a3b8); }
}
.section-sub { font-size: 10.5px; color: #8b95a7; font-weight: 500; margin-left: auto; letter-spacing: 0.5px; }
html:not(.dark) .section-title { color: #1f2937; }
html:not(.dark) .section-sub { color: #94a3b8; }
</style>
