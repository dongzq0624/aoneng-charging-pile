# 充电桩 RAG+Agent 智能客服平台
> 项目定位：**B端内部运营坐席平台**，面向客服、运营、管理员；业务能力：产品选型咨询、安装条件评估、故障问答、订单状态查询、AI自动报价、工单流转、知识库管理、人工协同。
> 核心约束：前端 Element Plus、RAG 采用**QA 边界优先 + 父子分块 + N路混合召回（向量+BM25）+ Cross-Encoder 重排 + Groundedness 自证**策略、LLM 主源 DeepSeek + 备源阿里云百炼；技术底座：Vue3+TS + FastAPI + LangGraph + Milvus + Elasticsearch
> RAG 端到端耗时：pipeline.retrieve **0.4-2.0s**，全链路（含 LLM 生成）**3-5s**

---

## 一、整体架构总览

```
前端（Vue3 + TS + Element Plus）
        ↓ HTTP / SSE / WebSocket
后端服务（Python FastAPI）
├─ 权限与会话网关
├─ LangGraph Agent 状态机（意图路由 → RAG 检索 → 重排 → Groundedness 自证 → 生成 → 溯源）
├─ RAG 检索管线（自定义 pipeline，非 LangChain）
│   ├─ query_rewrite（DeepSeek LLM → 3 变体 + Redis 24h 缓存 + Cosine 语义边界过滤）
│   ├─ hybrid_retrieval（asyncio.gather N+N 路并行：N 路 Milvus 向量 + N 路 ES BM25）
│   │   ├─ Milvus COSINE 向量 top-20 × N 路（对每个改写变体各跑一次，queries[:3]）
│   │   ├─ Elasticsearch BM25 top-20 × N 路（对每个改写变体各跑一次，ik_smart 中文分词）
│   │   └─ MySQL 内存 BM25（ES 不可用时兜底）
│   ├─ RRF 融合（k=60，Milvus×2.0 / BM25×1.0 加权）
│   ├─ Cross-Encoder 重排（阿里云 qwen3.7-text-rerank API）→ top_k=5
│   ├─ 阈值过滤（top_score ≥ 0.5 + score_floor = max(0.25, top×0.3)）
│   └─ Groundedness 自证（LLM 回答是否基于检索内容，不阻断主链路，仅做 state 标记）
├─ 业务模块：会话中心 / 知识库 / 报价中心 / 工单中心 / RAG 观测看板
├─ Langfuse 全链路观测（query_rewrite / hybrid_retrieval / cross_encoder_rerank / llm_chat / groundedness 五层 trace）
├─ 异步任务调度（Celery + RabbitMQ，骨架已搭，可切换同步摄入）
        ↓
存储层：MySQL 8.0 + Redis 7.2 + Milvus（远程）+ Elasticsearch 8.12.2 + MinIO + RabbitMQ
        ↓
大模型层：
  ├─ 主源：DeepSeek（deepseek-chat）
  └─ 备源：阿里云百炼（qwen-plus），主源失败自动切换
Embedding：阿里云百炼 qwen3.7-text-embedding-flash（1024 维，~18ms/条）
         本地 bge-large-zh-v1.5（CPU 兜底，~5s/条）
Rerank：阿里云百炼 qwen3.7-text-rerank API
```

---

## 二、前端技术选型（Vue3 + TypeScript + Element Plus）

| 分类 | 组件 | 选型说明 |
| ---- | ---- | ---- |
| 基础框架 | Vue3 + TypeScript | 组合式 API，强类型约束，适配复杂后台表单、流式对话渲染 |
| 构建工具 | Vite | 开发热更新、生产打包；`VITE_USE_MOCK=false` 对接真实后端 |
| UI 组件库 | Element Plus | 统一 UI；菜单、表格、表单、上传、抽屉、标签、步骤、分页组件全覆盖 |
| 状态管理 | Pinia | 模块化拆分：会话 Store、知识库 Store、工单 Store、全局配置 Store（persist 持久化） |
| 路由 | Vue Router 4 | 权限路由，RBAC 控制菜单（管理员/运营/坐席）；含 `/rag-observability` 观测看板 |
| 网络请求 | Axios + EventSource | Axios 处理普通接口（拦截器对齐 `{code, data, message}` 响应格式）；EventSource 封装 SSE，四事件流（token / agent_trace / citations / done） |
| 图表可视化 | ECharts | 首页大屏、会话趋势、意图分布、RAG 观测看板（stage-latency / 调用记录） |
| 样式方案 | SCSS + CSS 变量 | 统一主题，东八区时间由后端格式化返回字符串，前端直接 prop 渲染 |
| 部署 | Nginx | 静态资源托管、gzip 压缩；开发环境 8090 端口 `/api` 代理后端 8000 |

### 页面清单（完整）
平台首页大屏 · 会话中心（含 SSE 流式对话 + 引用来源渲染）· 知识库管理（文件上传 + 摄入状态）· RAG 观测看板（stage_latency / recent_calls / config_status）· 报价中心 · 工单中心 · 系统设置 · 坐席工作台

---

## 三、后端技术选型（Python FastAPI）

| 分类 | 组件 | 选型说明 |
| ---- | ---- | ---- |
| Web 服务框架 | FastAPI + Uvicorn | 原生 async 异步，完美支持 SSE 长连接；自动 OpenAPI；Pydantic v2 校验 |
| 响应序列化 | ORJSONResponse | 自定义 `_East8ORJSONResponse`，补全东八区 `+08:00` 时区偏移 |
| Agent 编排引擎 | LangGraph | 状态机编排；节点：intent → retrieve → rerank → groundedness → generate；每步 yield agent_trace 给前端可视化 |
| RAG 检索管线 | **自研 pipeline** | 非 LangChain；模块化为 `pipeline.retrieve(query, top_k)`，方便独立调用和替换 |
| 文档解析 | pypdf + python-docx + openpyxl | 解析 PDF / Word / Excel；`clean_document_text()` 噪声过滤（页码、目录、页眉页脚、纯标点） |
| Token 计数 | tiktoken cl100k_base | 真实 token 计数 |
| 参数校验 | Pydantic v2 | Agent 工具入参/出参、报价、工单、订单查询参数校验 |
| 鉴权认证 | PyJWT | JWT 鉴权，RBAC 三级角色隔离 |
| ORM | SQLAlchemy 2.0 + async driver | `TimestampMixin` 用 Python 端 `_naive_now()` 返回 naive datetime，避免 MySQL DATETIME 时区转换偏差 |
| 日志框架 | Loguru + Langfuse | 结构化日志 + 全链路 trace；未启用 Langfuse 时使用 `_NoOpObservation` 零开销降级 |
| 异步任务队列 | Celery + RabbitMQ | 骨架已搭（`worker.py`），可配置切换同步摄入；处理耗时任务：批量文档向量化、PDF 报价生成 |
| 依赖管理 | uv（非包模式 package=false） | Python 包版本用 `>=` 放宽，兼容不同预编译包情况 |

### Agent 内置工具集
1. `tool_query_product`：充电桩产品参数、价格、规格查询
2. `tool_install_evaluate`：安装条件评估，校验车位、电表、物业、线路条件
3. `tool_query_order`：订单、安装施工进度查询
4. `tool_generate_quote`：根据配置自动生成结构化报价方案
5. `tool_create_ticket`：创建安装/售后报修工单
6. `tool_transfer_human`：会话转接人工坐席，同步全部对话上下文

---

## 四、RAG 全链路架构（重点）

### 4.1 核心策略
**父子分块 + QA 边界优先 + N路混合召回 + Cross-Encoder 重排 + Groundedness 自证**

- **QA 编号边界识别**（`chunking._QA_PATTERN`）：正则 `r"^\s*\d{1,3}[\.、)]\s+"`（re.MULTILINE）匹配 "27. 国内主流 PCS 有哪些品牌？" 这类问答编号。带 QA 编号的文档（如储能知识百问）**每个问答独立成 parent**，不跨 segment 合并；非 QA 文档回退到"段落累积至 token 上限"。已通过 SOH/DOD/PCS 品牌修复验证 — 跨 QA 合并会导致 Milvus cosine 被稀释（clean 0.8063 vs polluted 0.7749），独立 parent 后 cos 提升到 0.9954
- **子块**（检索块）向量化 → Milvus 相似度召回
- **父块**（上下文块）存储全文 → Milvus 扩展 schema 直接内嵌（免 MySQL JOIN）
- **N路 Milvus 向量**（对每个 query_rewrite 变体各跑一次，queries[:3]）+ **N路 ES BM25**（ik_smart 中文分词）+ **RRF 加权融合**（Milvus×2.0 / BM25×1.0）
- **Cross-Encoder 重排**（阿里云 qwen3.7-text-rerank API）区分相关/弱相关/不相关 → top_k=5（枚举类 query 如"有哪些款式"需要更多上下文，top_k=3 太窄会砍掉产品目录汇总页）
- **阈值过滤**干掉弱相关 chunk（score_floor = max(0.25, top_score × 0.3)；top_score ≥ 0.5 通过）
- **Groundedness 自证**：generate 后 LLM 检查回答是否完全基于检索内容，不阻断主链路，仅在 state 里打 groundedness_score

### 4.2 上传链路：文档 → 三库存储

```mermaid
flowchart TD
    A[📄 PDF / DOCX / XLSX 文件] --> B["① 文档解析 + clean_document_text 噪声过滤<br/><span style=color:#888>过滤：页码 · 目录条目 · 纯标点 · 页眉页脚</span>"]
    B --> C["② tiktoken cl100k_base + QA 边界优先父子分块<br/>父块 300 token · 子块 120 token × 20% 重叠<br/><span style=color:#888>语义边界：QA 编号优先（数字+. / 、 / ）），其次段落换行</span>"]
    C --> D["③ 阿里云百炼 qwen3.7-text-embedding-flash<br/>1024 维 · 批大小 8 · API 超时 30s · 重试 2 次"]
    D --> E{④ 三库并行写入}
    E --> E1["Milvus<br/>子块向量 + 扩展 8 字段 schema<br/>含 content · doc_name · section · page"]
    E --> E2["MySQL<br/>kb_chunk 父块元数据 + kb_doc 文档元数据"]
    E --> E3["Elasticsearch<br/>bulk_index_parent_chunks · ik_smart 索引"]
    E1 & E2 & E3 --> F[✅ 标记文档 ready]
```

### 4.3 存储 Schema 设计

**Milvus `aoneng_chunks` Collection**

| 字段 | 类型 | 说明 |
|------|------|------|
| id | VARCHAR(64) PK | 子块唯一 ID，格式 `{doc_id}-{uuid}-p{parent_idx}-c{child_idx}` |
| vector | FLOAT_VECTOR(1024) | 子块 embedding 向量 |
| parent_id | VARCHAR(64) | 父块 ID（聚父块用） |
| doc_id | INT64 | 文档 ID |
| content | VARCHAR(65535) | **父块全文**（命中后直接返回免 MySQL JOIN） |
| doc_name | VARCHAR(512) | **文档文件名**（免 JOIN） |
| section | VARCHAR(256) | **章节名称** |
| page | INT64 | **页码** |

索引：AUTOINDEX + INVERTED(doc_id)

**MySQL `kb_chunk` 表**
- 主键 `id`，字段：`parent_id`, `doc_id`, `content`, `section`, `page`, `chunk_order`

**Elasticsearch `aoneng_parent_chunks` 索引**
- Mapping：`parent_id`(keyword), `doc_id`(long), `doc`(keyword), `section`(text), `page`(integer), `content`(text analyzer=ik_smart)
- IK Analyzer：`ik_smart` 最小分词 + `ik_max_word` 最大分词（自定义 analyzer）

### 4.4 查询链路（8 步）

```mermaid
flowchart TD
    A["👤 用户提问 + mode=knowledge_qa"] --> B["① 意图路由<br/>前端传 mode → 直接锁定 knowledge_qa<br/><span style=color:#888>跳过 LLM 意图识别</span>"]

    B --> C["② query_rewrite（DeepSeek LLM）<br/>Redis 24h 缓存命中直接返回 3 变体<br/>未命中 → LLM 生成 → Cosine 语义边界过滤（<0.55 丢弃）→ Redis SET 24h"]

    C --> D{"③ hybrid_retrieval<br/><span style=color:#888>asyncio.gather 并行，路数 = N（向量）+ N（BM25）</span>"}

    D --> D1["Milvus 向量 search_children（query 1）<br/>top_k=20 · COSINE · AUTOINDEX · ⚡~200ms<br/>扩展 schema 免 MySQL JOIN"]
    D --> D2["Milvus 向量 search_children（query 2）"]
    D --> D3["Milvus 向量 search_children（query 3）<br/><span style=color:#888>聚父块：同 parent_id 只保留最高分</span>"]
    D --> D4["ES BM25（query 1）<br/>bm25_search top_k=20 · ik_smart · ⚡~50ms"]
    D --> D5["ES BM25（query 2）"]
    D --> D6["ES BM25（query 3）"]

    D1 & D2 & D3 & D4 & D5 & D6 --> E["④ RRF 加权融合<br/>Reciprocal Rank Fusion k=60<br/>Milvus 路权重 2.0，BM25 路权重 1.0<br/>同 parent_id 多路分数累加 → 输出约 30-50 候选"]

    E --> F["⑤ Cross-Encoder Rerank<br/>阿里云 qwen3.7-text-rerank API<br/>prefilter top 20 → 打分 → top_k=5<br/><span style=color:#888>QA 文档独立 parent + 短 token 分块，rerank top1 命中率 ≥ 0.80</span>"]

    F --> G["⑥ rerank_node 阈值校验 + 弱相关过滤<br/>✅ top_score ≥ 0.5 通过<br/>score_floor = max(0.25, top_score × 0.3)"]

    G --> H["⑦ Groundedness 自证（不阻断主链路）<br/>LLM 检查回答是否基于检索内容 → groundedness_score<br/>groundedness < 0.5 时前端可提示"]

    H --> I["⑧ Prompt 路由 + LLM 主备生成<br/>8 模板按 intent 路由 · context 预算 12000 字符<br/>temperature=0.3 · max_tokens=1024（低温度，更确定性）<br/>citations 直接从 reranked_chunks 构建<br/>主源 DeepSeek → 备源阿里云百炼 qwen-plus"]

    I --> J{"⑨ SSE 四事件流"}
    J --> J1["token<br/>LLM 逐字流式输出"]
    J --> J2["agent_trace<br/>各节点摘要"]
    J --> J3["citations<br/>[{doc, section, page}, ...]"]
    J --> J4["done<br/>完整 trace + session 结束"]

    J1 & J2 & J3 & J4 --> K["💾 chat_message 持久化<br/>answer + citations + agent_trace"]

    style D fill:#fff,stroke:#999,stroke-dasharray: 5 5
    style J fill:#fff,stroke:#999,stroke-dasharray: 5 5
```

### 4.5 Prompt 模板路由（8 个）

| intent | template_key | 场景 |
|--------|-------------|------|
| knowledge_qa | `knowledge_qa` | 知识库问答 |
| quote | `quote_generation` | AI 自动报价 |
| install_eval | `install_evaluation` | 安装条件评估 |
| transfer_handoff | `transfer_handoff` | 转人工坐席 |
| clarify | `multi_turn_clarification` | 多轮澄清 |
| fault | `fault_qa` | 故障问答 |
| product | `product_query` | 产品参数咨询 |
| default | `default_fallback` | 兜底 |

### 4.6 配置参数（全部收敛到 Settings，运行时可热更新）

所有参数定义在 `backend/app/core/config.py`，通过 `POST /api/system/config` 实时回写，下一次对话立即生效。

```python
# ===== 分块（tiktoken cl100k_base） =====
PARENT_CHUNK_TOKENS = 300           # QA 文档独立 parent 后，每个问答自然 ≤ 300 token
CHILD_CHUNK_TOKENS = 120            # 检索用子块，窗口切分
CHILD_CHUNK_OVERLAP = 0.2

# ===== 检索管线 =====
VECTOR_SEARCH_TOP_K = 20            # Milvus 每路向量检索拉取量
BM25_SEARCH_TOP_K = 20              # ES BM25 每路拉取量
PRE_RERANK_TOP_K = 20               # Cross-Encoder 预筛选候选量
RERANK_TOP_K = 5                    # Cross-Encoder 重排后保留量（枚举类 query 需更多上下文）
RAG_RELEVANCE_THRESHOLD = 0.5       # rerank_node top_score 阈值（拒答判定）
RAG_MIN_QUERY_TERM_COVERAGE = 0.25  # term_coverage 兜底阈值

# ===== RRF 融合 =====
RRF_K = 60                          # Reciprocal Rank Fusion k
RRF_WEIGHT_MILVUS = 2.0             # Milvus 路权重（向量为主）
RRF_WEIGHT_BM25 = 1.0               # BM25 路权重

# ===== 弱相关过滤 =====
SCORE_FLOOR_BASE = 0.25             # score_floor = max(BASE, top_score × RATIO)
SCORE_FLOOR_RATIO = 0.3

# ===== 生成 =====
CONTEXT_MAX_CHARS = 12000           # generate 阶段 context 预算字符数
HISTORY_MAX_TURNS = 8               # generate 阶段历史轮数注入
LLM_TEMPERATURE = 0.3               # RAG 场景低温度 → 确定性强、少幻觉
LLM_MAX_TOKENS = 1024               # 限制输出长度，防长文扯远

# ===== Embedding =====
EMBEDDING_BATCH_SIZE = 8
EMBEDDING_ENCODE_TIMEOUT_SECONDS = 60.0
MILVUS_INSERT_BATCH_SIZE = 32

# ===== 其他硬编码常量（不在 Settings） =====
CHARS_PER_TOKEN = 1.6               # 中文字符/token 换算系数
LLM_REQUEST_TIMEOUT_SECONDS = 30.0  # client.py 调用超时
QUERY_REWRITE_CACHE_TTL = 86400     # query_rewrite Redis 缓存 24h
```

### 4.7 RAG 可观测性

| 组件 | 用途 |
|------|------|
| Langfuse v5 | 五层 trace：query_rewrite / hybrid_retrieval / cross_encoder_rerank / llm_chat / groundedness |
| | 双后端 LLM 各自生成独立 generation observation（主源成功/备源兜底） |
| RAG 观测看板（前端） | /rag-observability 页面：overview 5 卡 + stage_latency ECharts + recent_calls 分页表格（10/20/50/100）+ config_status |
| RAG 自动评估脚本 | `app/eval/run_eval.py`，20 条标注集（定义/品牌/故障/安装/对比 5 类），输出 Recall@1/3/5、MRR、NDCG@5、关键词命中率，自动标记 bad cases |
| `_NoOpObservation` | 未配置 Langfuse 时零开销降级，不影响主链路 |

---

## 五、大模型 & Embedding 选型

### 5.1 LLM：DeepSeek（主）+ 阿里云百炼（备）

| 角色 | 模型 | 用途 |
|------|------|------|
| **主源** | `deepseek-chat` | 日常问答、故障解答、产品咨询、对话回复 |
| **备源** | `qwen-plus`（阿里云百炼） | 主源超时/报错自动切换；独立 generation observation 记录兜底 |

- 接入方式：OpenAI 兼容接口
- 提示词模板：8 套按 intent 路由，context 预算 12000 字符，temperature=0.3（低温度，更确定性），max_tokens=1024
- 主备自动切换：`LLM_FALLBACK_ENABLED=true`，主源每次调用带 Langfuse generation，备源也是独立 generation observation
- 降级设计：任何 LLM 调用失败时在 Langfuse 里记录 error generation，前端仍收到回答（只是来源换成备源）

### 5.2 Embedding 向量模型

| 角色 | 模型 | 维度 | 单条约耗时 |
|------|------|------|-----------|
| **主** | 阿里云百炼 `qwen3.7-text-embedding-flash` | 1024 | ~18ms |
| 离线兜底 | 本地 `bge-large-zh-v1.5` | 1024 | ~5s（撞 60s 超时，不建议） |

- 向量维度：1024（主备一致，与 Milvus 集合维度对齐，切换模型无需重建集合）
- 背景：纯 CPU 机器本地推理 bge-large-zh 单条约 5-6 秒，撞 60s 超时导致知识库分块频繁失败；改用阿里云 API 后提速约 300 倍
- 部署：`EMBEDDING_PROVIDER=auto` 自动选择后端

### 5.3 Cross-Encoder Rerank

| 角色 | 模型 | 用途 |
|------|------|------|
| **主** | 阿里云百炼 `qwen3.7-text-rerank` API | 30-50 候选父块打分排序 → top_k=5 |
| 兜底 | 本地 `bge-reranker-large` | 未配置 API 时自动回退（需 flagembedding 安装） |

- 准确区分相关度：0.90 相关 vs 0.10 不相关

---

## 六、数据存储选型

| 存储组件 | 版本 | 核心用途 | 状态 |
| ------ | ---- | ---- | ---- |
| MySQL 8.0 | 8.0+ | 业务主库：坐席账号、会话记录、父块文本元数据（section/page/doc_id）、报价单、工单、产品 SKU、权限配置 | ✅ 已用 |
| Redis 7.2 | 7.2+ | query_rewrite 结果 24h 缓存、Prompt 进程内缓存 + Pub/Sub 热更新、SSE 会话缓存、对话上下文 | ✅ 已用 |
| Milvus | 2.4+（远程） | 向量数据库：存储子块 Embedding + 父块 content/doc_name/section/page（扩展 8 字段 schema）；**无 MySQL JOIN，200ms 内返回** | ✅ 已用 |
| Elasticsearch | 8.12.2（本地 Docker） | 关键词 BM25 召回：父块 bulk_index，**ik_smart 中文分词**；与 Milvus 并行召回，RRF 融合 | ✅ 已用 |
| MinIO | 最新稳定版 | 对象存储：原始知识库 PDF/Word、报价 PDF、图纸、故障截图、工单附件 | ✅ 已用 |
| RabbitMQ | 3.12+ | Celery 消息队列：异步任务分发；骨架已搭，可配置切换同步摄入 | ⚠️ 骨架 |

### 时间处理规范
- MySQL 会话时区：`SET time_zone='+08:00'`（东八区）
- ORM TimestampMixin：**Python 端生成 naive datetime**（`default=_naive_now()`），不依赖 MySQL `func.now()`（Windows MySQL 时区为 UTC）
- API 层：ORJSONResponse 自定义序列化补全 `+08:00` 偏移
- 前端：**不做任何时间格式化**，后端返回字符串直接 prop 渲染

---

## 七、性能数据（实测）

| 阶段 | 耗时 | 说明 |
|------|------|------|
| Milvus vector_search（N 路并行） | **~200ms/路** | 扩展 schema 免 MySQL JOIN |
| ES BM25（N 路并行） | **~50ms/路** | ik_smart 中文分词 |
| **pipeline.retrieve 端到端** | **0.4-2.0s** | asyncio.gather N+N 路并行 + RRF + Cross-encoder |

### 典型查询完整链路耗时

以 "欧标直流充电机有哪些款式？" 为例：

| 步骤 | 耗时 | 说明 |
|------|------|------|
| 意图路由 | 3ms | mode=knowledge_qa 直接锁定 |
| query_rewrite | 0.8s (首次) / 0ms (缓存) | DeepSeek LLM → 3 变体 + Cosine 边界过滤 |
| hybrid_retrieval | 0.5s | Milvus × 3 + ES BM25 × 3 并行 |
| RRF 融合 | <0.1ms | Σ 1/(k+rank)，加权 |
| Cross-Encoder rerank | 0.5s | prefilter top 20 → top_k=5 |
| LLM 生成 | 3-5s | temperature=0.3 · max_tokens=1024 |
| **端到端总计** | **3-5s** | — |

---

## 八、安全规范

1. **数据脱敏**：手机号、地址等隐私信息自动脱敏，日志不存储明文敏感信息
2. **Prompt 安全**：输入过滤、防提示注入校验；context 预算限制（12000 字符上限）
3. **权限隔离**：RBAC 三级权限，知识库目录权限隔离；Langfuse 观测看板 API 需认证
4. **传输安全**：后端 `_East8ORJSONResponse`，Nginx HTTPS，私有化场景增加 IP 白名单
5. **时间安全**：统一东八区 naive datetime，避免 `server_default=func.now()` 被 MySQL 会话时区坑
6. **降级安全**：ES 不可用 → MySQL 内存 BM25；Rerank API 不可用 → term_coverage；LLM 主源不可用 → 备源百炼 qwen-plus；所有降级零开销、不影响主链路
7. **限流防护**：RATE_LIMIT_PER_MINUTE=60（slowapi），多实例部署可切 RedisStorage

---

## 九、Docker Compose 服务清单

```yaml
services:
  aoneng-frontend:    # Vue3 + Element Plus + Vite
  aoneng-backend:     # FastAPI + Uvicorn + LangGraph
  mysql:8.0
  redis:7.2
  elasticsearch:8.12.2   # ik 分词插件需手动安装
  milvus:2.4             # 当前用远程 Milvus（19531），可切换本地
  minio
  rabbitmq:3.12
```

### ES 初始化（首次启动后执行）

```bash
# 安装 ik 中文分词插件（容器内执行）
docker exec aoneng-elasticsearch-1 bin/elasticsearch-plugin install https://get.infini.cloud/elasticsearch/analysis-ik/8.12.2

# 重启激活
docker restart aoneng-elasticsearch-1

# 验证
curl -s 'localhost:9200/_analyze' -H 'Content-Type: application/json' \
  -d '{"analyzer":"ik_smart","text":"地铁到公司的班次"}'
# 期望 tokens: [地铁, 到, 公司, 的, 班次]  ← 词级分词
```

### Milvus Schema 自动重建

Milvus `ensure_collection()` 检测字段数量不匹配时会**自动 drop + recreate** collection。后端启动时自动检测。

### Compose 启动

```bash
docker compose up -d
docker compose ps
```

端口映射：MySQL `3307` · Redis `6380` · RabbitMQ `5673`（管理 `15673`）· MinIO `9002`（控制台 `9003`）· Milvus `19531` · Elasticsearch `9200`（管理 `9200`）

后端宿主机运行时将 `backend/.env` 中连接地址改为对应端口。开发账号：MySQL `root/aoneng-dev`、RabbitMQ `aoneng/aoneng-dev-rabbitmq`、MinIO `aoneng/aoneng-dev-minio`。生产环境通过根目录 `.env` 设置强密码。

---

## 十、迭代路线图

### 当前版本 ✅ 已落地
- **LangGraph Agent 状态机**：intent → retrieve → rerank → groundedness → generate
- **QA 边界优先父子分块**：正则 `_QA_PATTERN` + `re.MULTILINE` 匹配问答编号，带编号文档每个问答独立 parent（SOH/DOD/PCS 品牌 bad case 根因修复）
- **N路混合召回**：Milvus 向量 × N + ES BM25 × N，RRF 加权融合（Milvus×2.0 / BM25×1.0）
- **Cross-Encoder 重排** + **阈值过滤**（RAG_RELEVANCE_THRESHOLD=0.5 + score_floor 二次过滤）
- **Groundedness 自证**：generate 后 LLM 检查回答是否基于检索内容（不阻断主链路）
- **低温度 LLM 生成**：temperature=0.3 + max_tokens=1024，确定性强、少幻觉
- **参数全收敛 Settings**：检索/重排/融合/生成 20+ 参数全部定义在 `config.py`，`POST /api/system/config` 进程内即时生效
- **RAG 配置前端面板**：RagConfigDialog 12 个可写字段 + 11 个只读架构字段
- **RAG 自动评估**：`app/eval/run_eval.py`，20 条标注集（5 类），输出 Recall@1/3/5、MRR、NDCG@5，自动标记 bad cases
- **Langfuse 全链路观测**：5 层 trace + 双后端 LLM generation + Groundedness
- **RAG 观测看板**：/rag-observability（overview + stage_latency + recent_calls + config_status）
- **LLM 主备降级**：DeepSeek 主源 + 百炼 qwen-plus 备源，主源失败自动切换
- **SSE 四事件流**：token / agent_trace / citations / done
- **前端 UI**：chat 页面隐藏 Agent 执行链路折叠区、保留引用来源 citations Tag 区、增强 `stripInlineCitationText` 清理 LLM 自发冗余前缀
- **RBAC 三级隔离**：admin(13菜单) / operator(9菜单) / agent(3菜单)
- **东八区时间统一**

### 近期迭代（1-2 个月）
- **Semantic Cache**：Redis + Milvus 缓存热 query rerank 结果（TTL 3600s），预计 15-25% 命中率 → 热 query 0ms 返回
- **Bad Case 自动归集**：Langfuse score callback → rerank top1 score < 0.6 或 groundedness < 0.5 → 自动入库 rag_bad_case
- **枚举型 query 动态 top_k**：query_rewrite 识别"有哪些/全部/所有/列出"意图 → 动态把 RERANK_TOP_K 从 5 拉到 8-10
- **doc 12 源网荷储重 ingest**：当前仅 1 个 parent 36 tok，需要检查 PDF 抽取器
- **评估集扩展**：从 20 条扩展到 100+ 条（5 类各 20 条），校准 doc_id 标注，每周 CI 自动跑

### 中期迭代（3-6 个月）
- **Prompt 模板 A/B**：版本化管理 + Langfuse 分组对比
- **ES ik_max_word 增强**：多模式索引（ik_smart 召回 + ik_max_word 精排）
- **限流切 RedisStorage**：slowapi 多实例部署
- **文档切分版本化**：kb_chunk 加 version 字段，支持回滚

### 长期展望（6-12 个月）
- **VLM 多模态能力**：故障图片识别、安装施工图解析
- **IoT 对接**：读取充电桩实时状态/故障码
- **问答评价闭环**：用户点赞/点踩 → 自动标注 good/bad case
- **RAG 质量自动监控告警**：召回率下降/groundedness 持续走低 → 触发告警
