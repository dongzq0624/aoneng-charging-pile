<template>
  <el-dialog
    v-model="visible"
    width="640px"
    :close-on-click-modal="true"
    :close-on-press-escape="true"
    destroy-on-close
    top="8vh"
    class="rag-dialog"
  >
    <template #header>
      <div class="dlg-header">
        <div class="dlg-title">
          <div class="title-icon"><el-icon :size="18"><SetUp /></el-icon></div>
          <div>
            <div class="title-main">RAG 模型配置</div>
            <div class="title-sub">参数变更在 <strong>下一次对话</strong> 立即生效，摄入参数需重入库</div>
          </div>
        </div>
      </div>
    </template>

    <div class="dlg-body" v-loading="loading">
      <div class="info-banner">
        <el-icon :size="16" class="info-icon"><InfoFilled /></el-icon>
        <div class="info-text">生产调整请谨慎，建议先在 RAG 观测看板验证 precision@5 变化</div>
      </div>

      <!-- 摄入参数 -->
      <div class="section-title">
        <span class="section-bar"></span>摄入参数（改完需重新入库生效）
      </div>
      <div class="field-row">
        <div class="field-card">
          <div class="field-label">父块 Token <span class="hint-text">PARENT_CHUNK_TOKENS</span></div>
          <el-input-number v-model="cfg.parentChunkTokens" :min="400" :max="1600" :step="50" controls-position="right" class="num-input" />
          <div class="val-hint">越大 → 上下文越完整，但 Milvus 召回粒度粗</div>
        </div>
        <div class="field-card">
          <div class="field-label">子块 Token <span class="hint-text">CHILD_CHUNK_TOKENS</span></div>
          <el-input-number v-model="cfg.childChunkTokens" :min="100" :max="400" :step="25" controls-position="right" class="num-input" />
          <div class="val-hint">越小 → 召回精度越高，但向量库膨胀 + 检索变慢</div>
        </div>
      </div>
      <div class="field-row">
        <div class="field-card">
          <div class="field-label">父子块重叠 <span class="hint-text">CHILD_CHUNK_OVERLAP</span></div>
          <el-slider v-model="cfg.chunkOverlap" :min="0" :max="0.4" :step="0.05" show-input :show-input-controls="false" class="slider" />
          <div class="val-hint">保证切分边界不丢信息，推荐 0.2</div>
        </div>
        <div class="field-card">
          <div class="field-label">Embedding Batch <span class="hint-text">EMBEDDING_BATCH_SIZE</span></div>
          <el-input-number v-model="cfg.embeddingBatchSize" :min="1" :max="32" :step="1" controls-position="right" class="num-input" />
          <div class="val-hint">摄入时 embedding API 每批行数</div>
        </div>
      </div>

      <!-- 检索/拒答参数 -->
      <div class="section-title">
        <span class="section-bar"></span>检索 &amp; 拒答参数（实时生效）
      </div>
      <div class="field-row">
        <div class="field-card">
          <div class="field-label">Cross-encoder Top-K <span class="hint-text">RERANK_TOP_K</span></div>
          <el-input-number v-model="cfg.rerankTopK" :min="1" :max="10" :step="1" controls-position="right" class="num-input" />
          <div class="val-hint">Rerank 后保留多少 chunks。当前默认 3，配合 score_floor 过滤画册弱相关</div>
        </div>
        <div class="field-card slider-card">
          <div class="field-label">
            <span class="label-dot"></span>拒答阈值
            <span class="val-badge">{{ cfg.relevanceThreshold.toFixed(2) }}</span>
          </div>
          <el-slider v-model="cfg.relevanceThreshold" :min="0.40" :max="0.70" :step="0.02" :show-tooltip="false" class="custom-slider" />
          <div class="val-hint">Cross-encoder rerank_score 低于此值直接拒答 · <strong>最敏感参数</strong></div>
        </div>
      </div>
      <div class="field-row">
        <div class="field-card slider-card">
          <div class="field-label">
            <span class="label-dot"></span>最小关键词覆盖率
            <span class="val-badge">{{ cfg.minTermCoverage.toFixed(2) }}</span>
          </div>
          <el-slider v-model="cfg.minTermCoverage" :min="0.10" :max="0.40" :step="0.02" :show-tooltip="false" class="custom-slider" />
          <div class="val-hint">无 rerank 时的降级拒答阈值</div>
        </div>
      </div>

      <!-- 生成参数 -->
      <div class="section-title">
        <span class="section-bar"></span>生成参数（实时生效）
      </div>
      <div class="field-row">
        <div class="field-card">
          <div class="field-label">主模型 <span class="hint-text">DEEPSEEK_CHAT_MODEL</span></div>
          <el-select v-model="cfg.model" class="model-select" placeholder="选择模型">
            <el-option label="deepseek-chat （日常问答 · 推荐）" value="deepseek-chat" />
            <el-option label="deepseek-reasoner （复杂推理 · 维修步骤）" value="deepseek-reasoner" />
          </el-select>
        </div>
        <div class="field-card slider-card">
          <div class="field-label">
            <span class="label-dot"></span>LLM 温度
            <span class="val-badge">{{ cfg.temperature.toFixed(1) }}</span>
          </div>
          <el-slider v-model="cfg.temperature" :min="0.1" :max="0.8" :step="0.1" :show-tooltip="false" class="custom-slider" />
          <div class="val-hint">RAG 推荐 0.3（低温度·更确定性·少幻觉）</div>
        </div>
      </div>
      <div class="field-row">
        <div class="field-card">
          <div class="field-label">Context 预算 <span class="hint-text">CONTEXT_MAX_CHARS</span></div>
          <el-input-number v-model="cfg.contextMaxChars" :min="3000" :max="24000" :step="1000" controls-position="right" class="num-input" />
          <div class="val-hint">注入给 LLM 的 context 总字符数上限</div>
        </div>
        <div class="field-card">
          <div class="field-label">历史注入轮数 <span class="hint-text">HISTORY_MAX_TURNS</span></div>
          <el-input-number v-model="cfg.historyMaxTurns" :min="2" :max="20" :step="1" controls-position="right" class="num-input" />
          <div class="val-hint">多轮对话 history 注入 LLM 的轮数</div>
        </div>
      </div>
      <div class="field-row">
        <div class="field-card">
          <div class="field-label">LLM 最大输出 Token <span class="hint-text">LLM_MAX_TOKENS</span></div>
          <el-input-number v-model="cfg.maxTokens" :min="256" :max="4096" :step="128" controls-position="right" class="num-input" />
          <div class="val-hint">限制回答长度，防长文扯远</div>
        </div>
      </div>

      <!-- 只读：架构级硬编码（参考） -->
      <div class="section-title">
        <span class="section-bar"></span>架构级硬编码（参考，不开放配置）
      </div>
      <div class="field-row">
        <div class="field-card readonly-card">
          <div class="field-label"><span class="label-dot"></span>Embedding</div>
          <div class="readonly-val"><el-icon :size="14" class="lock-icon"><Lock /></el-icon>{{ cfg.embeddingModel }}</div>
        </div>
        <div class="field-card readonly-card">
          <div class="field-label"><span class="label-dot"></span>Reranker</div>
          <div class="readonly-val"><el-icon :size="14" class="lock-icon"><Lock /></el-icon>{{ cfg.rerankerModel }}</div>
        </div>
      </div>
      <div class="field-row">
        <div class="field-card readonly-card">
          <div class="field-label"><span class="label-dot"></span>Milvus Collection</div>
          <div class="readonly-val"><el-icon :size="14" class="lock-icon"><Lock /></el-icon>{{ cfg.milvusCollection }}</div>
        </div>
        <div class="field-card readonly-card">
          <div class="field-label"><span class="label-dot"></span>RRF</div>
          <div class="readonly-val">
            <el-icon :size="14" class="lock-icon"><Lock /></el-icon>k={{ cfg.rrfK }} · Milvus×{{ cfg.rrfWeightMilvus }} · BM25×{{ cfg.rrfWeightBm25 }}
          </div>
        </div>
      </div>
      <div class="field-row">
        <div class="field-card readonly-card">
          <div class="field-label"><span class="label-dot"></span>召回 Top-K</div>
          <div class="readonly-val">
            <el-icon :size="14" class="lock-icon"><Lock /></el-icon>vector={{ cfg.vectorTopK }} · bm25={{ cfg.bm25TopK }} · pre_rerank={{ cfg.preRerankTopK }}
          </div>
        </div>
        <div class="field-card readonly-card">
          <div class="field-label"><span class="label-dot"></span>Score Floor</div>
          <div class="readonly-val">
            <el-icon :size="14" class="lock-icon"><Lock /></el-icon>max({{ cfg.scoreFloorBase }}, top×{{ cfg.scoreFloorRatio }})
          </div>
        </div>
      </div>
    </div>

    <template #footer>
      <div class="dlg-footer">
        <span class="footer-hint">摄入参数修改后需重新入库 · 其余参数立即生效</span>
        <div class="footer-btns">
          <el-button @click="visible = false">取消</el-button>
          <el-button type="primary" :loading="saving" :icon="Check" @click="save">保存配置</el-button>
        </div>
      </div>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, reactive, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Check, Lock, InfoFilled, SetUp } from '@element-plus/icons-vue'
import { systemApi } from '@/api/system'

interface RagCfg {
  model: string
  parentChunkTokens: number
  childChunkTokens: number
  chunkOverlap: number
  embeddingBatchSize: number
  // 检索/拒答
  rerankTopK: number
  relevanceThreshold: number
  minTermCoverage: number
  // 生成
  contextMaxChars: number
  historyMaxTurns: number
  temperature: number
  maxTokens: number
  // 只读回显（架构级硬编码）
  embeddingModel: string
  rerankerModel: string
  milvusCollection: string
  vectorTopK: number
  bm25TopK: number
  preRerankTopK: number
  rrfK: number
  rrfWeightMilvus: number
  rrfWeightBm25: number
  scoreFloorBase: number
  scoreFloorRatio: number
}

const visible = ref(false)
const loading = ref(false)
const saving = ref(false)

const DEFAULT: RagCfg = {
  model: 'deepseek-chat',
  parentChunkTokens: 300,
  childChunkTokens: 120,
  chunkOverlap: 0.2,
  embeddingBatchSize: 8,
  rerankTopK: 3,
  relevanceThreshold: 0.50,
  minTermCoverage: 0.25,
  contextMaxChars: 12000,
  historyMaxTurns: 8,
  temperature: 0.3,
  maxTokens: 1024,
  embeddingModel: '',
  rerankerModel: '',
  milvusCollection: '',
  vectorTopK: 20,
  bm25TopK: 20,
  preRerankTopK: 20,
  rrfK: 60,
  rrfWeightMilvus: 2.0,
  rrfWeightBm25: 1.0,
  scoreFloorBase: 0.25,
  scoreFloorRatio: 0.3,
}
const cfg = reactive<RagCfg>({ ...DEFAULT })

function open() { visible.value = true }

watch(visible, (v) => { if (v) load() })

async function load() {
  loading.value = true
  try {
    const data = await systemApi.configGet()
    Object.assign(cfg, data)
  } catch { /* 保留默认值 */ }
  finally { loading.value = false }
}

async function save() {
  saving.value = true
  try {
    // 只提交可写字段（RAG_CONFIG_FIELDS 清单）
    const body = {
      model: cfg.model,
      parentChunkTokens: cfg.parentChunkTokens,
      childChunkTokens: cfg.childChunkTokens,
      chunkOverlap: cfg.chunkOverlap,
      embeddingBatchSize: cfg.embeddingBatchSize,
      rerankTopK: cfg.rerankTopK,
      relevanceThreshold: cfg.relevanceThreshold,
      minTermCoverage: cfg.minTermCoverage,
      contextMaxChars: cfg.contextMaxChars,
      historyMaxTurns: cfg.historyMaxTurns,
      temperature: cfg.temperature,
      maxTokens: cfg.maxTokens,
    }
    await systemApi.configSave(body)
    ElMessage.success('RAG 参数已保存，下一次对话立即生效')
    visible.value = false
  } catch { ElMessage.error('保存配置失败') }
  finally { saving.value = false }
}

defineExpose({ open })
</script>

<!-- style 省略，与上一个版本完全一致 -->
<style lang="scss" scoped>
/* ---------- Dialog 壳 ---------- */
.rag-dialog {
  :deep(.el-dialog) { border-radius: 16px; padding: 0; overflow: hidden; border: 1px solid transparent; }
  :deep(.el-dialog__header) { margin: 0; padding: 0; }
  :deep(.el-dialog__body) { padding: 0; }
  :deep(.el-dialog__footer) { padding: 16px 24px; border-top: 1px solid transparent; }
  :deep(.el-dialog__close) { top: 14px; right: 18px; }
}

/* ---------- Header ---------- */
.dlg-header {
  padding: 20px 24px 14px;
  .dlg-title { display: flex; align-items: center; gap: 12px; }
  .title-icon {
    width: 40px; height: 40px; border-radius: 12px;
    display: flex; align-items: center; justify-content: center;
    color: #fff;
    background: linear-gradient(135deg, #00c48c, #1677ff);
    box-shadow: 0 4px 14px rgba(0, 196, 140, 0.35);
    animation: pulseGlow 3s ease-in-out infinite;
  }
  .title-main { font-size: 17px; font-weight: 700; letter-spacing: 0.5px; }
  .title-sub { font-size: 12px; margin-top: 2px; opacity: 0.55; }
  .title-sub strong { font-weight: 600; }
}
@keyframes pulseGlow {
  0%, 100% { box-shadow: 0 4px 14px rgba(0, 196, 140, 0.35); }
  50% { box-shadow: 0 6px 22px rgba(0, 196, 140, 0.55); }
}

/* ---------- Body ---------- */
.dlg-body { padding: 8px 24px 8px; }
.info-banner {
  display: flex; align-items: flex-start; gap: 10px;
  padding: 12px 14px; margin-bottom: 14px; border-radius: 10px;
  font-size: 12.5px; line-height: 1.6;
  border-left: 3px solid #00c48c;
  .info-icon { flex-shrink: 0; margin-top: 1px; }
}

/* ---------- Section ---------- */
.section-title {
  display: flex; align-items: center; gap: 10px;
  font-size: 13px; font-weight: 700;
  margin: 18px 0 10px;
  .section-bar {
    width: 3px; height: 14px; border-radius: 2px;
    background: linear-gradient(180deg, #00c48c, #1677ff);
  }
}

/* ---------- Form ---------- */
.field-row {
  display: grid; grid-template-columns: 1fr 1fr; gap: 12px;
}
.field-card {
  padding: 14px 16px; border-radius: 12px;
  border: 1px solid transparent; background: transparent;
  transition: border-color 0.25s ease, box-shadow 0.25s ease;
}
.field-label {
  display: flex; align-items: center; gap: 8px;
  font-size: 13px; font-weight: 600; margin-bottom: 10px;
  flex-wrap: wrap;
  .label-dot { width: 4px; height: 4px; border-radius: 50%; background: #00c48c; }
  .hint-text { font-size: 11px; font-weight: 400; font-family: Consolas, Menlo, monospace; opacity: 0.45; }
}
.val-badge {
  margin-left: auto; padding: 1px 8px; border-radius: 10px;
  font-family: Consolas, Menlo, monospace; font-size: 12px;
  background: rgba(0, 196, 140, 0.12); color: #00a374;
}
.val-hint { font-size: 11.5px; opacity: 0.55; margin-top: 6px; line-height: 1.5; }
.num-input { width: 100%; :deep(.el-input__wrapper) { border-radius: 8px; } }
.model-select {
  :deep(.el-select__wrapper) {
    height: 40px; border-radius: 10px;
    box-shadow: 0 0 0 1px rgba(0, 196, 140, 0.18) inset !important;
    transition: all 0.25s;
    &.is-focus { box-shadow: 0 0 0 2px rgba(0, 196, 140, 0.45) inset, 0 0 0 3px rgba(0, 196, 140, 0.12) !important; }
  }
}
.readonly-card {
  .readonly-val {
    display: flex; align-items: center; gap: 6px;
    padding: 9px 12px; border-radius: 8px;
    font-family: Consolas, Menlo, monospace; font-size: 13px;
  }
  .lock-icon { opacity: 0.6; }
}
.slider-card { .custom-slider { padding: 0 4px; } }
:deep(.el-slider__runway) { height: 6px; border-radius: 3px; }
:deep(.el-slider__bar) { border-radius: 3px; background: linear-gradient(90deg, #00c48c, #1677ff); }
:deep(.el-slider__button) {
  width: 16px; height: 16px; background: #fff;
  border: 2px solid #00c48c; box-shadow: 0 0 0 4px rgba(0, 196, 140, 0.15);
}
.slider { width: 100%; }

/* ---------- Footer ---------- */
.dlg-footer {
  display: flex; align-items: center; justify-content: space-between;
  .footer-hint { font-size: 12px; opacity: 0.55; }
  .footer-btns { display: flex; gap: 10px; }
  :deep(.el-button--primary) {
    padding: 10px 22px; border-radius: 10px; border: none;
    background: linear-gradient(90deg, #00c48c, #1677ff);
    box-shadow: 0 4px 14px rgba(0, 196, 140, 0.35);
    &:hover { box-shadow: 0 6px 20px rgba(0, 196, 140, 0.5); transform: translateY(-1px); }
  }
}

/* ---------- 主题分支 ---------- */
html.dark {
  .rag-dialog {
    :deep(.el-dialog) {
      background: linear-gradient(160deg, #0e1830 0%, #0a1122 100%);
      border-color: rgba(0, 196, 140, 0.15);
      box-shadow: 0 24px 80px rgba(0, 0, 0, 0.6), 0 0 40px rgba(0, 196, 140, 0.08);
    }
    :deep(.el-dialog__close) { color: #a9b8d4; &:hover { color: #e6f1ff; } }
  }
  .dlg-header { border-bottom-color: rgba(0, 196, 140, 0.12); }
  .title-main { color: #e6f1ff; }
  .title-sub { color: #6b7a99; }
  .info-banner { background: rgba(0, 196, 140, 0.08); color: #7fdfc1; }
  .section-title { color: #e6f1ff; }
  .field-card {
    background: rgba(255, 255, 255, 0.025);
    border-color: rgba(255, 255, 255, 0.05);
    &:hover { border-color: rgba(0, 196, 140, 0.25); }
  }
  .field-label { color: #e6f1ff; }
  .readonly-card {
    .readonly-val { background: rgba(255, 255, 255, 0.04); color: #a9b8d4; border: 1px solid rgba(255, 255, 255, 0.06); }
  }
  :deep(.el-slider__runway) { background: rgba(255, 255, 255, 0.08); }
}
html:not(.dark) {
  .rag-dialog {
    :deep(.el-dialog) {
      background: #ffffff; border-color: #e5e7eb;
      box-shadow: 0 24px 60px rgba(15, 23, 42, 0.15);
    }
    :deep(.el-dialog__close) { color: #64748b; &:hover { color: #0f172a; } }
  }
  .dlg-header { border-bottom-color: #f1f5f9; }
  .title-main { color: #0f172a; }
  .title-sub { color: #94a3b8; }
  .info-banner { background: #ecfdf5; color: #047857; border-left-color: #10b981; }
  .section-title { color: #0f172a; }
  .field-card {
    background: #f8fafc; border-color: #e5e7eb;
    &:hover { border-color: #cbd5e1; box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04); }
  }
  .field-label { color: #1f2937; }
  .readonly-card {
    .readonly-val { background: #f1f5f9; color: #475569; border: 1px solid #e2e8f0; }
  }
  .val-badge { background: #ecfdf5; color: #059669; }
  :deep(.el-slider__runway) { background: #e2e8f0; }
}

/* ---------- 响应式 ---------- */
@media (max-width: 640px) {
  .field-row { grid-template-columns: 1fr; }
  .rag-dialog { :deep(.el-dialog) { width: 94vw !important; } }
}
</style>
