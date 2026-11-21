<template>
  <div class="system-page">
    <div class="row">
      <!-- 提示词管理 -->
      <div class="panel glass-card">
        <div class="panel-head">
          <span class="panel-title gradient-text">提示词管理</span>
          <el-tag size="small" type="success" effect="dark">在线编辑 · 无需重启</el-tag>
        </div>
        <div class="prompt-bar">
          <el-select v-model="activePrompt" style="width: 100%" @change="switchPrompt">
            <el-option
              v-for="p in prompts"
              :key="p.key"
              :label="p.name"
              :value="p.key"
            />
          </el-select>
          <div class="version">
            <el-tag size="small" effect="plain">v{{ current.version }}</el-tag>
            <span class="version-time">更新于 {{ current.updatedAt }}</span>
          </div>
        </div>
        <el-input
          v-model="current.content"
          type="textarea"
          :rows="12"
          class="prompt-editor"
          placeholder="请输入系统提示词..."
        />
        <div class="prompt-actions">
          <el-button :icon="RefreshLeft" @click="reset">恢复</el-button>
          <el-button :icon="VideoPlay">灰度 10%</el-button>
          <el-button type="primary" :icon="Check" @click="save">保存发布</el-button>
        </div>
      </div>

      <!-- 系统配置 -->
      <div class="panel glass-card">
        <div class="panel-head">
          <span class="panel-title gradient-text">RAG / 模型配置</span>
        </div>
        <el-form :model="config" label-width="120px" class="config-form">
          <el-form-item label="主模型">
            <el-select v-model="config.model" style="width: 100%">
              <el-option label="deepseek-chat（日常问答）" value="deepseek-chat" />
              <el-option label="deepseek-reasoner（复杂推理）" value="deepseek-reasoner" />
            </el-select>
          </el-form-item>
          <el-form-item label="Embedding 模型">
            <el-input v-model="config.embedding" disabled />
          </el-form-item>
          <el-form-item label="Rerank 模型">
            <el-input v-model="config.reranker" disabled />
          </el-form-item>
          <el-form-item label="拒答阈值">
            <el-slider v-model="config.rejectThreshold" :min="0" :max="1" :step="0.01" show-input />
          </el-form-item>
          <el-form-item label="检索 Top-K">
            <el-input-number v-model="config.topK" :min="1" :max="20" />
          </el-form-item>
          <el-form-item label="混合检索">
            <el-switch v-model="config.hybrid" active-text="向量+BM25" />
          </el-form-item>
          <el-form-item label="Rerank 重排序">
            <el-switch v-model="config.rerank" active-text="已启用" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :icon="Check" @click="saveConfig">保存配置</el-button>
          </el-form-item>
        </el-form>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { RefreshLeft, VideoPlay, Check } from '@element-plus/icons-vue'
import { systemApi, type Prompt, type SystemConfig } from '@/api/system'

// 占位提示词，避免数据加载前 current 为空导致模板访问报错
const placeholder: Prompt = {
  id: 0,
  key: '',
  name: '加载中…',
  version: 0,
  content: '',
  description: '',
  updatedAt: '',
  is_active: false,
  gray_percent: 0
}

const prompts = ref<Prompt[]>([placeholder])
const activePrompt = ref('')
const current = computed(
  () => prompts.value.find((p) => p.key === activePrompt.value) ?? placeholder
)

const config = reactive<SystemConfig>({
  model: 'deepseek-chat',
  embedding: 'bge-large-zh-v1.5',
  reranker: 'bge-reranker-large',
  rejectThreshold: 0.5,
  topK: 5,
  hybrid: true,
  rerank: true
})

async function loadPrompts() {
  try {
    const list = await systemApi.promptList()
    prompts.value = list.length ? list : [placeholder]
    if (!list.some((p) => p.key === activePrompt.value)) {
      activePrompt.value = list[0]?.key ?? ''
    }
  } catch {
    ElMessage.error('加载提示词失败')
  }
}

async function loadConfig() {
  try {
    const data = await systemApi.configGet()
    Object.assign(config, data)
  } catch {
    ElMessage.error('加载系统配置失败')
  }
}

function switchPrompt() {
  ElMessage.info(`已切换到「${current.value.name}」`)
}
function reset() {
  // 重新拉取线上版本以恢复内容
  loadPrompts()
  ElMessage.info('已恢复为线上版本')
}
async function save() {
  const cur = current.value
  if (!cur.key) return
  try {
    await systemApi.promptSave({ key: cur.key, name: cur.name, content: cur.content })
    ElMessage.success(`提示词已保存，新版本 v${cur.version + 1}`)
    loadPrompts()
  } catch {
    ElMessage.error('保存提示词失败')
  }
}
async function saveConfig() {
  try {
    await systemApi.configSave({ ...config })
    ElMessage.success('系统配置已保存')
  } catch {
    ElMessage.error('保存配置失败')
  }
}

onMounted(() => {
  loadPrompts()
  loadConfig()
})
</script>

<style lang="scss" scoped>
.system-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.row {
  display: grid;
  grid-template-columns: 1.4fr 1fr;
  gap: 16px;
}
.panel {
  padding: 20px;
  display: flex;
  flex-direction: column;
}
.panel-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
  .panel-title {
    font-size: 17px;
    font-weight: 700;
  }
}
.prompt-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  .version {
    display: flex;
    align-items: center;
    gap: 8px;
    white-space: nowrap;
    .version-time {
      font-size: 11px;
      color: $text-secondary;
    }
  }
}
.prompt-editor {
  :deep(.el-textarea__inner) {
    font-family: 'Consolas', 'Monaco', monospace;
    font-size: 13px;
    line-height: 1.7;
  }
}
.prompt-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 14px;
}
.config-form {
  margin-top: 8px;
}
@media (max-width: 1100px) {
  .row {
    grid-template-columns: 1fr;
  }
}
</style>
