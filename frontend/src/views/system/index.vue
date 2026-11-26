<template>
  <div class="system-page">
    <div class="page-heading">
      <div>
        <h1>RAG模型配置</h1>
        <p>维护检索模型与知识库检索参数。</p>
      </div>
      <el-tag type="success" effect="dark">配置中心</el-tag>
    </div>
    <div class="row">
      <!-- RAG 模型与检索配置 -->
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
import { reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Check } from '@element-plus/icons-vue'
import { systemApi, type SystemConfig } from '@/api/system'

const config = reactive<SystemConfig>({
  model: 'deepseek-chat',
  embedding: 'bge-large-zh-v1.5',
  reranker: 'bge-reranker-large',
  rejectThreshold: 0.5,
  topK: 5,
  hybrid: true,
  rerank: true
})

async function loadConfig() {
  try {
    const data = await systemApi.configGet()
    Object.assign(config, data)
  } catch {
    ElMessage.error('加载系统配置失败')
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
  loadConfig()
})
</script>

<style lang="scss" scoped>
.system-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.page-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 4px 2px;
  h1 { margin: 0; color: $text-primary; font-size: 22px; }
  p { margin: 6px 0 0; color: $text-secondary; font-size: 13px; }
}
.row {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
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
.config-form {
  margin-top: 8px;
}
</style>
