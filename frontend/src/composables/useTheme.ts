/** 主题切换 composable —— Element Plus dark mode + localStorage 持久化。 */
import { ref, watch, onMounted } from 'vue'

const THEME_KEY = 'aoneng_theme'
type Theme = 'light' | 'dark'

// 项目默认就是深色科技风，所以 ref 默认值 + 首次加载 fallback 都走 dark
const theme = ref<Theme>('dark')

function applyTheme(t: Theme) {
  const html = document.documentElement
  if (t === 'dark') {
    html.classList.add('dark')
    html.setAttribute('data-theme', 'dark')
  } else {
    html.classList.remove('dark')
    html.setAttribute('data-theme', 'light')
  }
}

export function useTheme() {
  onMounted(() => {
    // 1. localStorage 有值 → 用它（尊重用户上次选择）
    // 2. 否则跟随系统偏好，系统也没偏好 → dark（保持项目默认科技深色风）
    const saved = localStorage.getItem(THEME_KEY) as Theme | null
    if (saved === 'dark' || saved === 'light') {
      theme.value = saved
    } else if (window.matchMedia('(prefers-color-scheme: light)').matches) {
      theme.value = 'light'
    } else {
      theme.value = 'dark'
    }
    applyTheme(theme.value)
  })

  watch(theme, (t) => {
    applyTheme(t)
    localStorage.setItem(THEME_KEY, t)
  })

  function toggle() {
    theme.value = theme.value === 'dark' ? 'light' : 'dark'
  }

  function setTheme(t: Theme) {
    theme.value = t
  }

  return { theme, toggle, setTheme }
}
