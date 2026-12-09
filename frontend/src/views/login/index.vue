<template>
  <div class="login-page" ref="pageRef">
    <!-- 动态背景：网格 + 光晕 + 渐变动画 -->
    <div class="bg-grid"></div>
    <div class="bg-glow glow-1"></div>
    <div class="bg-glow glow-2"></div>
    <div class="bg-glow glow-3"></div>

    <!-- 登录容器：入场动画 -->
    <div class="login-container">
      <!-- 左侧品牌展示 -->
      <div class="brand-panel">
        <div class="brand-logo">
          <div class="logo-circle">
          <img src="@/assets/logo.png" class="logo-img" alt="奥能电源" />
            <span class="logo-ring"></span>
            <span class="logo-ring ring-2"></span>
          </div>
          <div>
            <h1 class="brand-title">奥能电源 </h1>
            <h2 class="brand-sub">智能客服平台</h2>
          </div>
        </div>

        <p class="brand-desc">
          融合检索增强生成与智能体编排，为坐席提供产品咨询、安装评估、故障排查、
          AI 报价与工单流转的一站式智能辅助。
        </p>

        <ul class="feature-list">
          <li v-for="(f, i) in features" :key="f.title" class="feature-item" :style="{ animationDelay: `${0.3 + i * 0.12}s` }">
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
      <div class="login-card">
        <div class="card-accent"></div>
        <div class="card-header">
          <div class="header-emoji">👋</div>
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
          <el-form-item prop="username" class="form-item-anim">
            <el-input
              v-model="form.username"
              placeholder="请输入账号"
              :prefix-icon="User"
              clearable
            />
          </el-form-item>
          <el-form-item prop="password" class="form-item-anim">
            <el-input
              v-model="form.password"
              type="password"
              placeholder="请输入密码"
              :prefix-icon="Lock"
              show-password
              clearable
              @keyup.enter="handleLogin"
            />
          </el-form-item>

          <div class="form-options">
            <el-checkbox v-model="form.remember">记住我</el-checkbox>
            <el-link type="primary" :underline="false" @click="ElMessage.info('请联系管理员重置')">忘记密码？</el-link>
          </div>

          <button
            class="login-btn"
            :class="{ loading }"
            :disabled="loading"
            @click="handleLogin"
          >
            <span class="btn-bg"></span>
            <span class="btn-text">
              <span v-if="!loading">登 录</span>
              <span v-else>
                <svg class="spinner" viewBox="0 0 24 24" fill="none">
                  <circle cx="12" cy="12" r="10" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-dasharray="56" stroke-dashoffset="28" />
                </svg>
                认证中...
              </span>
            </span>
          </button>
        </el-form>

        <div class="demo-tip">
          <el-icon><InfoFilled /></el-icon>
          账号密码由系统管理员分配，若无法登录请联系管理员
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { User, Lock, Lightning, InfoFilled } from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const formRef = ref<FormInstance>()
const loading = ref(false)
const pageRef = ref<HTMLElement>()

const form = reactive({
  username: '',
  password: '',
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

// 入场动画触发
onMounted(() => {
  requestAnimationFrame(() => {
    pageRef.value?.classList.add('entered')
  })
})

async function handleLogin() {
  if (!formRef.value || loading.value) return
  try {
    await formRef.value.validate()
  } catch {
    return
  }
  loading.value = true
  try {
    await userStore.login({ username: form.username.trim(), password: form.password })
    ElMessage.success('登录成功')
    const redirect = (route.query.redirect as string) || '/dashboard'
    router.push(redirect)
  } catch (err: unknown) {
    const msg = err instanceof Error ? err.message : '登录失败'
    // 抖动反馈
    pageRef.value?.classList.add('shake')
    setTimeout(() => pageRef.value?.classList.remove('shake'), 500)
    ElMessage.error(msg)
  } finally {
    loading.value = false
  }
}
</script>

<style lang="scss" scoped>
// ===== 页面容器（明亮背景）=====
.login-page {
  position: relative;
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  background: linear-gradient(135deg, #f0f7ff 0%, #e8f1ff 40%, #f5f3ff 100%);
  opacity: 0;
  transform: translateY(20px);
  transition: opacity 0.8s ease, transform 0.8s ease;

  &.entered {
    opacity: 1;
    transform: translateY(0);
  }

  &.shake {
    animation: shake 0.5s cubic-bezier(.36,.07,.19,.97) both;
  }
}

@keyframes shake {
  10%, 90% { transform: translate3d(-1px, 0, 0); }
  20%, 80% { transform: translate3d(2px, 0, 0); }
  30%, 50%, 70% { transform: translate3d(-4px, 0, 0); }
  40%, 60% { transform: translate3d(4px, 0, 0); }
}

// ===== 动态背景 =====
.bg-grid {
  position: absolute; inset: 0;
  background-image:
    linear-gradient(rgba(37, 99, 235, 0.08) 1px, transparent 1px),
    linear-gradient(90deg, rgba(37, 99, 235, 0.08) 1px, transparent 1px);
  background-size: 48px 48px;
  mask-image: radial-gradient(ellipse at center, #000 30%, transparent 75%);
  -webkit-mask-image: radial-gradient(ellipse at center, #000 30%, transparent 75%);
  animation: gridFade 20s ease-in-out infinite alternate;
}
@keyframes gridFade {
  from { opacity: 0.3; background-position: 0 0; }
  to   { opacity: 0.5; background-position: 4px 4px; }
}

.bg-glow {
  position: absolute;
  border-radius: 50%;
  filter: blur(100px);
  opacity: 0.55;
  pointer-events: none;
}
.glow-1 {
  width: 600px; height: 600px;
  background: radial-gradient(circle, rgba(96, 165, 250, 0.35), transparent 70%);
  top: -200px; left: -100px;
  animation: float 14s ease-in-out infinite;
}
.glow-2 {
  width: 500px; height: 500px;
  background: radial-gradient(circle, rgba(129, 140, 248, 0.28), transparent 70%);
  bottom: -200px; right: -100px;
  animation: float 18s ease-in-out infinite reverse;
}
.glow-3 {
  width: 400px; height: 400px;
  background: radial-gradient(circle, rgba(167, 139, 250, 0.22), transparent 70%);
  top: 50%; left: 60%;
  animation: pulse 8s ease-in-out infinite;
}

@keyframes float {
  0%, 100% { transform: translate(0, 0) scale(1); }
  33% { transform: translate(60px, -40px) scale(1.1); }
  66% { transform: translate(-40px, 30px) scale(0.95); }
}
@keyframes pulse {
  0%, 100% { opacity: 0.25; }
  50% { opacity: 0.55; }
}

// ===== 登录容器（白色卡片玻璃态）=====
.login-container {
  position: relative;
  z-index: 1;
  display: flex;
  width: min(1080px, 92vw);
  height: min(620px, 86vh);
  border-radius: 24px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.8);
  background: rgba(255, 255, 255, 0.72);
  backdrop-filter: blur(24px);
  -webkit-backdrop-filter: blur(24px);
  box-shadow:
    0 8px 40px rgba(37, 99, 235, 0.1),
    0 24px 80px rgba(30, 64, 175, 0.08),
    inset 0 1px 0 rgba(255, 255, 255, 1);
}

// ===== 左侧品牌区 =====
.brand-panel {
  flex: 1.1;
  padding: 48px 44px;
  background: linear-gradient(135deg, rgba(96, 165, 250, 0.15), rgba(167, 139, 250, 0.1));
  border-right: 1px solid rgba(37, 99, 235, 0.08);
  display: flex;
  flex-direction: column;
  position: relative;
  overflow: hidden;

  &::before {
    content: '';
    position: absolute;
    width: 400px; height: 400px;
    border-radius: 50%;
    background: radial-gradient(circle, rgba(96, 165, 250, 0.2), transparent 70%);
    top: -150px; right: -150px;
    animation: float 8s ease-in-out infinite;
  }
}

.brand-logo {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 28px;

  .logo-circle {
    position: relative;
    width: 56px; height: 56px;
    border-radius: 14px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: linear-gradient(135deg, #2563eb, #6366f1);
    color: #fff;
    box-shadow: 0 4px 20px rgba(37, 99, 235, 0.3);
    animation: pulseGlow 3s ease-in-out infinite;
    overflow: hidden;

    .logo-img {
      width: 40px; height: 40px;
      object-fit: contain;
      filter: drop-shadow(0 2px 4px rgba(0, 0, 0, 0.2));
    }

    .logo-ring {
      position: absolute;
      inset: -6px;
      border-radius: 18px;
      border: 1.5px solid rgba(37, 99, 235, 0.35);
      animation: ringPulse 2.4s ease-out infinite;
    }
    .ring-2 { animation-delay: 1.2s; }
  }

  .brand-title {
    font-size: 24px; font-weight: 800; letter-spacing: 1px;
    background: linear-gradient(135deg, #1e3a8a, #2563eb);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    background-clip: text;
  }
  .brand-sub {
    font-size: 14px; color: #64748b; font-weight: 400; letter-spacing: 3px;
    margin-top: 2px;
  }
}

@keyframes ringPulse {
  0% { transform: scale(1); opacity: 1; }
  100% { transform: scale(1.8); opacity: 0; }
}
@keyframes pulseGlow {
  0%, 100% { box-shadow: 0 4px 20px rgba(37, 99, 235, 0.3); }
  50% { box-shadow: 0 4px 32px rgba(37, 99, 235, 0.45); }
}

.brand-desc {
  color: #475569; font-size: 14px; line-height: 1.8; margin-bottom: 32px;
}

.feature-list {
  list-style: none;
  display: flex; flex-direction: column; gap: 18px;
}
.feature-item {
  display: flex; gap: 14px; align-items: flex-start;
  opacity: 0; transform: translateX(-20px);
  animation: slideIn 0.5s ease forwards;

  .feature-icon {
    width: 36px; height: 36px;
    border-radius: 10px;
    display: flex; align-items: center; justify-content: center;
    background: rgba(37, 99, 235, 0.08);
    color: #2563eb;
    border: 1px solid rgba(37, 99, 235, 0.15);
    flex-shrink: 0;
    transition: transform 0.3s ease, box-shadow 0.3s ease;
  }
  &:hover .feature-icon {
    transform: translateY(-2px);
    box-shadow: 0 6px 20px rgba(37, 99, 235, 0.18);
  }
  .feature-title { color: #1e293b; font-size: 14px; font-weight: 600; }
  .feature-text { color: #64748b; font-size: 12px; margin-top: 2px; }
}
@keyframes slideIn {
  to { opacity: 1; transform: translateX(0); }
}

.brand-footer {
  margin-top: auto;
  font-size: 12px;
  .shimmer-text {
    background: linear-gradient(90deg, #94a3b8 0%, #2563eb 50%, #94a3b8 100%);
    background-size: 200% 100%;
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    background-clip: text;
    animation: shimmer 3s linear infinite;
  }
}
@keyframes shimmer {
  from { background-position: 200% 0; }
  to { background-position: -200% 0; }
}

// ===== 右侧登录卡片 =====
.login-card {
  flex: 0.9;
  padding: 48px 44px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  background: rgba(255, 255, 255, 0.88);
  position: relative;
  overflow: hidden;

  .card-accent {
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 3px;
    background: linear-gradient(90deg, #2563eb, #6366f1, #2563eb);
    background-size: 200% 100%;
    animation: shimmer 3s linear infinite;
  }

  .card-header {
    margin-bottom: 32px;
    .header-emoji { font-size: 32px; margin-bottom: 4px; }
    h3 {
      font-size: 24px; color: #1e293b; margin-bottom: 8px;
      font-weight: 700;
    }
    p { color: #64748b; font-size: 13px; }
  }
}

.login-form {
  .form-item-anim {
    animation: formFadeIn 0.5s ease both;
    &:nth-child(1) { animation-delay: 0.2s; }
    &:nth-child(2) { animation-delay: 0.3s; }
  }
  :deep(.el-input__wrapper) {
    height: 46px;
    background: #fff;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    transition: all 0.3s ease;
    box-shadow: none !important;

    &:hover {
      border-color: #93c5fd;
      background: #fff;
    }
    &.is-focus {
      border-color: #2563eb;
      background: #fff;
      box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.12) !important;
    }
  }
  :deep(.el-input__inner) {
    color: #1e293b;
    font-size: 14px;
    &::placeholder { color: #94a3b8; }
  }
  :deep(.el-input__prefix .el-icon) { color: #64748b; }
}
@keyframes formFadeIn {
  from { opacity: 0; transform: translateY(12px); }
  to { opacity: 1; transform: translateY(0); }
}

.form-options {
  display: flex; justify-content: space-between; align-items: center;
  margin-bottom: 24px; font-size: 13px;
  color: #64748b;
}

// ===== 登录按钮 =====
.login-btn {
  position: relative;
  width: 100%; height: 46px;
  border: none; border-radius: 10px;
  cursor: pointer;
  overflow: hidden;
  font-size: 15px; font-weight: 600; letter-spacing: 4px;
  color: #fff;
  background: linear-gradient(90deg, #2563eb, #6366f1);
  transition: transform 0.2s ease, box-shadow 0.3s ease;
  box-shadow: 0 4px 16px rgba(37, 99, 235, 0.3);

  .btn-bg {
    position: absolute; inset: 0;
    background: linear-gradient(90deg, #2563eb, #6366f1, #2563eb);
    background-size: 200% 100%;
    animation: shimmer 4s linear infinite;
  }
  .btn-text {
    position: relative; z-index: 1;
    display: inline-flex; align-items: center; gap: 8px;
  }

  &:hover:not(:disabled) {
    transform: translateY(-1px);
    box-shadow: 0 6px 24px rgba(37, 99, 235, 0.4);
  }
  &:active:not(:disabled) { transform: translateY(0); }

  &.loading {
    cursor: not-allowed;
    opacity: 0.85;
  }

  .spinner {
    width: 18px; height: 18px;
    animation: spin 0.8s linear infinite;
  }
}
@keyframes spin { to { transform: rotate(360deg); } }

.demo-tip {
  margin-top: 24px; padding: 12px 16px;
  font-size: 12px; color: #64748b;
  background: rgba(37, 99, 235, 0.05);
  border: 1px dashed rgba(37, 99, 235, 0.18);
  border-radius: 10px;
  display: flex; align-items: center; gap: 8px;
  transition: border-color 0.3s ease;

  &:hover { border-color: rgba(37, 99, 235, 0.35); }
}

// ===== 响应式 =====
@media (max-width: 820px) {
  .brand-panel { display: none; }
  .login-card { flex: 1; padding: 40px 28px; }
}
@media (max-width: 480px) {
  .login-container { width: 96vw; height: 92vh; border-radius: 16px; }
  .login-card { padding: 32px 20px; }
}
</style>
