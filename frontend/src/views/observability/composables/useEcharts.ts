import { computed, nextTick, onBeforeUnmount, onMounted, watch, type Ref } from 'vue'
import * as echarts from 'echarts'
import { useTheme } from '@/composables/useTheme'

/** 观测看板图表主题配色（与原看板一致）。 */
export function useChartColors() {
  const { theme } = useTheme()
  return computed(() => {
    const dark = theme.value === 'dark'
    return {
      dark,
      text: dark ? '#909399' : '#64748b',
      textBold: dark ? '#c0c4cc' : '#1f2937',
      axisLine: dark ? '#304156' : '#e5e7eb',
      pieBorder: dark ? '#0c1426' : '#ffffff',
    }
  })
}

/**
 * 观测看板图表统一生命周期封装：init / setOption / resize / 主题切换 / dispose。
 *
 * render 自带 nextTick 兜底——解决 v-if 延迟渲染场景下 watch 回调在 DOM patch 之前
 * 执行（Vue 3 watch 默认 pre flush）导致 elRef 为 null 的竞态问题。
 *
 * @param elRef  图表容器 ref
 * @param optionFactory 返回最新 option 的工厂（读取最新响应式数据）
 */
export function useChart(
  elRef: Ref<HTMLElement | null>,
  optionFactory: () => echarts.EChartsOption,
) {
  const { theme } = useTheme()
  let chart: echarts.ECharts | null = null

  const render = () => {
    // 先走同步路径（onMounted 场景 DOM 已就绪，直接渲染最快）
    if (elRef.value) {
      if (!chart) {
        chart = echarts.init(elRef.value, theme.value === 'dark' ? 'dark' : undefined, { renderer: 'canvas' })
      }
      chart.setOption(optionFactory(), true)
      chart.resize()
      return
    }
    // DOM 还没渲染出来（v-if 延迟、watch pre flush 竞态），等 DOM patch 完再试
    nextTick(() => {
      if (!elRef.value) return
      if (!chart) {
        chart = echarts.init(elRef.value, theme.value === 'dark' ? 'dark' : undefined, { renderer: 'canvas' })
      }
      chart.setOption(optionFactory(), true)
      chart.resize()
    })
  }

  const handleResize = () => chart?.resize()

  onMounted(() => {
    render()
    window.addEventListener('resize', handleResize)
  })
  onBeforeUnmount(() => {
    window.removeEventListener('resize', handleResize)
    chart?.dispose()
    chart = null
  })
  watch(theme, () => {
    chart?.dispose()
    chart = null
    render()
  })

  return { render }
}
