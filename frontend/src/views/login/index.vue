<template>
  <div class="login-page">
    <!-- 背景粒子 -->
    <div class="particles">
      <span
        v-for="i in 24"
        :key="i"
        class="particle"
        :style="particleStyle(i)"
      ></span>
    </div>

    <div class="login-container">
      <!-- 左侧品牌展示 -->
      <div class="brand-panel">
        <div class="brand-logo">
          <div class="logo-circle">
            <el-icon :size="34"><Lightning /></el-icon>
          </div>
          <div>
            <h1 class="brand-title gradient-text">充电桩 RAG+Agent</h1>
            <h2 class="brand-sub">智能客服平台</h2>
          </div>
        </div>

        <p class="brand-desc">
          融合检索增强生成与智能体编排，为坐席提供产品咨询、安装评估、故障排查、
          AI 报价与工单流转的一站式智能辅助。
        </p>

        <ul class="feature-list">
          <li v-for="f in features" :key="f.title" class="feature-item">
            <div class="feature-icon"><el-icon><component :is="f.icon" /></el-icon></div>
            <div>
              <div class="feature-title">{{ f.title }}</div>
              <div class="feature-text">{{ f.text }}</div>
            </div>
          </li>
        </ul>

        <div class="brand-footer">
          <span class="shimmer-text">Powered by DeepSeek · LangGraph · Milvus</span>
        </div>
      </div>

      <!-- 右侧登录卡片 -->
      <div class="login-card glass-card glow-border">
        <div class="card-header">
          <h3>欢迎登录</h3>
          <p>请输入您的账号信息进入坐席工作台</p>
        </div>

        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          size="large"
          class="login-form"
          @keyup.enter="handleLogin"
        >
          <el-form-item prop="username">
            <el-input
              v-model="form.username"
              placeholder="请输入账号"
              :prefix-icon="User"
              clearable
            />
          </el-form-item>
          <el-form-item prop="password">
            <el-input
              v-model="form.password"
              type="password"
              placeholder="请输入密码"
              :prefix-icon="Lock"
              show-password
              clearable
            />
          </el-form-item>

          <div class="form-options">
            <el-checkbox v-model="form.remember">记住我</el-checkbox>
            <el-link type="primary" :underline="false">忘记密码？</el-link>
          </div>

          <el-button
            type="primary"
            class="login-btn"
            :loading="loading"
            @click="handleLogin"
          >
            <span v-if="!loading">登 录</span>
            <span v-else>登录中...</span>
          </el-button>
        </el-form>

        <div class="demo-tip">
          <el-icon><InfoFilled /></el-icon>
          演示账号：<b>admin</b> / <b>123456</b>（mock 模式任意非空账号也可登录）
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { User, Lock, Lightning, InfoFilled } from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const formRef = ref<FormInstance>()
const loading = ref(false)

const form = reactive({
  username: 'admin',
  password: '123456',
  remember: true
})

const rules: FormRules = {
  username: [{ required: true, message: '请输入账号', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }]
}

const features = [
  { icon: 'Search', title: '混合检索 + Rerank', text: '向量与关键词双通道召回，重排序精准命中' },
  { icon: 'Cpu', title: 'Agent 智能编排', text: '意图识别、工具调用、槽位填充全链路可视化' },
  { icon: 'DataAnalysis', title: '效果可量化', text: '离线评估集 + 全链路追踪，Bad Case 闭环优化' }
]

// 粒子样式（随机位置、大小、延迟）
function particleStyle(i: number) {
  const left = (i * 37) % 100
  const top = (i * 53) % 100
  const size = 3 + (i % 4) * 2
  const delay = (i % 8) * 0.6
  const duration = 8 + (i % 5) * 2
  return {
    left: `${left}%`,
    top: `${top}%`,
    width: `${size}px`,
    height: `${size}px`,
    animationDelay: `${delay}s`,
    animationDuration: `${duration}s`
  }
}

async function handleLogin() {
  if (!formRef.value) return
  try {
    await formRef.value.validate()
  } catch {
    return
  }
  loading.value = true
  try {
    await userStore.login({ username: form.username, password: form.password })
    ElMessage.success('登录成功')
    const redirect = (route.query.redirect as string) || '/dashboard'
    router.push(redirect)
  } catch (err: unknown) {
    const msg = err instanceof Error ? err.message : '登录失败'
    ElMessage.error(msg)
  } finally {
    loading.value = false
  }
}
</script>

<style lang="scss" scoped>
.login-page {
  position: relative;
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

// 背景粒子
.particles {
  position: absolute;
  inset: 0;
  pointer-events: none;
  z-index: 0;
}
.particle {
  position: absolute;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(0, 196, 140, 0.8), transparent);
  animation: float linear infinite;
  opacity: 0.6;
}

.login-container {
  position: relative;
  z-index: 1;
  display: flex;
  width: min(1080px, 92vw);
  height: min(620px, 86vh);
  border-radius: 20px;
  overflow: hidden;
  border: 1px solid $border-glow;
  box-shadow: 0 0 60px rgba(0, 196, 140, 0.15), 0 20px 60px rgba(0, 0, 0, 0.5);
  animation: fadeInUp 0.6s ease both;
}

// 左侧品牌区
.brand-panel {
  flex: 1.1;
  padding: 48px 44px;
  background: linear-gradient(135deg, rgba(0, 196, 140, 0.1), rgba(22, 119, 255, 0.08));
  border-right: 1px solid $border-color;
  display: flex;
  flex-direction: column;
  position: relative;
  overflow: hidden;

  &::before {
    content: '';
    position: absolute;
    width: 300px;
    height: 300px;
    border-radius: 50%;
    background: radial-gradient(circle, rgba(0, 196, 140, 0.25), transparent 70%);
    top: -100px;
    right: -100px;
    animation: float 6s ease-in-out infinite;
  }
}

.brand-logo {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 28px;

  .logo-circle {
    width: 56px;
    height: 56px;
    border-radius: 14px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: linear-gradient(135deg, $primary, $accent);
    color: #fff;
    box-shadow: 0 0 24px rgba(0, 196, 140, 0.6);
    animation: pulseGlow 3s ease-in-out infinite;
  }

  .brand-title {
    font-size: 24px;
    font-weight: 800;
    letter-spacing: 1px;
  }
  .brand-sub {
    font-size: 14px;
    color: $text-secondary;
    font-weight: 400;
    letter-spacing: 3px;
    margin-top: 2px;
  }
}

.brand-desc {
  color: $text-regular;
  font-size: 14px;
  line-height: 1.8;
  margin-bottom: 32px;
}

.feature-list {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.feature-item {
  display: flex;
  gap: 14px;
  align-items: flex-start;

  .feature-icon {
    width: 36px;
    height: 36px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: rgba(0, 196, 140, 0.12);
    color: $primary-light;
    border: 1px solid rgba(0, 196, 140, 0.25);
    flex-shrink: 0;
  }
  .feature-title {
    color: $text-primary;
    font-size: 14px;
    font-weight: 600;
  }
  .feature-text {
    color: $text-secondary;
    font-size: 12px;
    margin-top: 2px;
  }
}

.brand-footer {
  margin-top: auto;
  font-size: 12px;
}

// 右侧登录卡片
.login-card {
  flex: 0.9;
  padding: 48px 44px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  background: rgba(12, 19, 34, 0.85);

  .card-header {
    margin-bottom: 32px;
    h3 {
      font-size: 24px;
      color: $text-primary;
      margin-bottom: 8px;
    }
    p {
      color: $text-secondary;
      font-size: 13px;
    }
  }
}

.login-form {
  :deep(.el-input__wrapper) {
    height: 44px;
  }
}

.form-options {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 22px;
  font-size: 13px;
}

.login-btn {
  width: 100%;
  height: 44px;
  font-size: 15px;
  font-weight: 600;
  letter-spacing: 4px;
  background: linear-gradient(90deg, $primary, $accent) !important;
  border: none !important;
}

.demo-tip {
  margin-top: 20px;
  padding: 10px 14px;
  font-size: 12px;
  color: $text-secondary;
  background: rgba(0, 196, 140, 0.06);
  border: 1px dashed rgba(0, 196, 140, 0.25);
  border-radius: 8px;
  display: flex;
  align-items: center;
  gap: 6px;

  b {
    color: $primary-light;
  }
}

// 响应式：窄屏隐藏左侧品牌区
@media (max-width: 820px) {
  .brand-panel {
    display: none;
  }
  .login-card {
    flex: 1;
  }
}
</style>
