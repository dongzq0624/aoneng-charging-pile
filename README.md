# 奥能充电桩 — 智能运维后台

> **项目定位**：充电桩 **销售 + 运维一体化** 智能客服平台
> **核心架构**：LangGraph **多 Agent DAG 协作** —— 五 Agent 通过静态条件边路由，组成三段式确定性流水线（容量评估 → 产品选型 → 报价生成）+ RAG 知识问答旁路（非 Supervisor 动态调度）
> **关键指标**：
> - RAG 端到端耗时：`pipeline.retrieve` **0.4–2.0s**，全链路（含 LLM 生成）**3–5s**
> - 确定性引擎（variant_planner / install_rules / quote_engine）**均 < 50ms，零幻觉**
> - LLM 主源失败自动熔断切备源，Redis 不可用时缓存自动降级，主流程不中断

---

## 目录

- [一、技术栈全景](#一技术栈全景)
- [二、快速开始](#二快速开始)
- [三、系统架构](#三系统架构)
- [四、核心能力详解](#四核心能力详解)
- [五、典型运行时序](#五典型运行时序)
- [六、后端目录结构](#六后端目录结构)
- [七、API 概览](#七api-概览)
- [八、测试与验证](#八测试与验证)
- [九、常见问题与排障](#九常见问题与排障)
- [十、技术栈速查](#十技术栈速查)

---

## 一、技术栈全景

### 1.1 后端（Python 3.11+ · FastAPI · LangGraph）

| 层次 | 组件 | 选型理由 |
|------|------|---------|
| **Web 框架** | FastAPI | async-first、自动 OpenAPI schema、Pydantic 校验、高性能 |
| **ASGI Server** | Uvicorn | 支持 asyncio workers、SSE 长连接、生产级稳定 |
| **ORM** | SQLAlchemy 2.x + asyncmy | async 模式原生支持、MySQL 8.0 连接池 |
| **Agent 编排** | LangGraph | 显式状态图（DAG）、静态 conditional edges 路由、checkpoint 持久化；多 Agent DAG 协作（非 Supervisor 调度）|
| **LLM SDK** | LangChain + OpenAI SDK | 多 provider 切换、ChatModel 统一接口、callback tracing |
| **RAG 检索** | Milvus + Elasticsearch | 向量 + BM25 多路 hybrid_retrieval、query_rewrite 变体、RRF 融合 |
| **Rerank** | 阿里云 Cross-Encoder | 细粒度语义匹配、阈值过滤 |
| **缓存** | Redis 7.2 | RateLimit + Semantic Cache（热 query 检索结果）|
| **向量存储依赖** | etcd + MinIO | Milvus 元数据存储 + 对象存储后端 |
| **任务队列** | Celery + RabbitMQ | 知识库异步灌库、PDF 解析、Embedding 批量计算 |
| **JWT** | PyJWT (HS256) | access_token（默认 120min，可配）|
| **可观测** | LangSmith | 全自动 LangGraph trace + LangChain callback 零侵入接入 |

### 1.2 前端（Vue 3 + Vite + TypeScript）

| 组件 | 选型理由 |
|------|---------|
| **框架** | Vue 3 (Composition API) — 生态成熟、Pinia 适合会话状态管理 |
| **构建** | Vite — HMR 极快、代理配置简洁、多环境支持（dev 端口 8090）|
| **UI 库** | Element Plus — 企业级组件丰富、表格/表单/弹窗覆盖全 |
| **状态管理** | Pinia — DevTools 友好、TypeScript 完整支持、模块化 store |
| **HTTP / SSE** | Axios + @microsoft/fetch-event-source — 拦截器统一处理 auth/error，SSE 流式接收 |
| **渲染** | markdown-it + highlight.js + dompurify — 安全渲染 Markdown 回答与代码高亮 |
| **图表** | ECharts — 仪表盘数据可视化 |

### 1.3 基础设施与端口

> 本地开发端口（Docker Compose 映射），与 `backend/.env` 保持一致：

| 服务 | 镜像 | 宿主端口 | 容器端口 | 说明 |
|------|------|---------|---------|------|
| MySQL | 8.0 | **3307** | 3306 | 主 DB（用户/会话/报价/产品/RAG 评估集/RBAC）|
| Redis | 7.2 | **6380** | 6379 | RateLimit + Semantic Cache |
| RabbitMQ | 3.12-management | **5673** / 15673 | 5672 / 15672 | Celery broker（知识库异步灌库）|
| Milvus | 2.5.3 | **19531** / 9092 | 19530 / 9091 | 向量数据库 |
| Elasticsearch | 8.12.2 | **9200** | 9200 | BM25 关键词检索 |
| etcd | 3.5.5 | 2379 | 2379 | Milvus 元数据存储 |
| MinIO | RELEASE.2024-04-18 | **9002** / 9003 | 9000 / 9001 | Milvus 对象存储后端 |
| 后端 API | — | **8000** | 8000 | FastAPI + SSE |
| 前端 SPA | — | **8090** | — | Vite dev server |

### 1.4 LLM / Embedding / Rerank Provider

> 三类模型能力**来源不同**，排障时需分别确认对应 Key：

| 能力 | 主 Provider | 模型 | 说明 |
|------|------------|------|------|
| **Chat 对话**（意图识别 / 槽位提取 / RAG 生成 / 历史压缩）| **DeepSeek** | `deepseek-chat` | 主源；失败时由 CircuitBreaker 自动熔断切备源 |
| **Chat 备源** | 阿里云百炼 | `qwen-plus` | 仅主源连续失败触发熔断后启用（`LLM_FALLBACK_ENABLED`）|
| **Embedding 向量化** | 阿里云百炼 | `qwen3.7-text-embedding-flash` | `EMBEDDING_PROVIDER=auto` 时检测到 `DASHSCOPE_API_KEY` 自动启用，**1024 维** |
| **Rerank 重排** | 阿里云百炼 | `qwen3.7-text-rerank` | `RERANKER_PROVIDER=auto` 时同上 |

> ⚠️ 因此"阿里云 Token 消耗"主要来自 **Embedding（高频）+ Reranker（每次 RAG）**，以及 DeepSeek 不可用时熔断切到的备源 Chat；正常情况下意图识别等 Chat 调用走 DeepSeek，不计入阿里云。

---

## 二、快速开始

### 2.1 环境要求

- **后端**：Python 3.11+（开发环境验证 3.14）、[uv](https://docs.astral.sh/uv/) 包管理器
- **前端**：Node.js 18+、npm / pnpm
- **基础设施**：Docker + Docker Compose（启动 MySQL / Redis / Milvus / ES / RabbitMQ / MinIO / etcd）

### 2.2 一键启动基础设施

根目录 `docker-compose.yml` 已编排全部中间件（不含前端、不含后端，后端建议本地跑以便热调试）：

```bash
docker compose up -d
# 等待健康检查通过（Milvus / ES 首次启动较慢，约 1-2 分钟）
docker compose ps
```

> 端口与默认密码见 [§1.3](#13-基础设施与端口)。MySQL 库名 `aoneng`，首次启动自动建库。

### 2.3 配置环境变量

复制并编辑后端环境变量（**勿提交真实 Key 到仓库**）：

```bash
cd backend
cp .env.example .env   # 若仓库无 .env.example，可参考下表手动创建
```

关键配置项（`backend/.env`，已脱敏）：

| 变量 | 示例值 | 说明 |
|------|--------|------|
| `APP_ENV` | `dev` | 运行环境 |
| `DATABASE_URL` | `mysql+asyncmy://root:aoneng-dev@127.0.0.1:3307/aoneng?charset=utf8mb4` | 指向 compose 映射的 3307 |
| `REDIS_URL` | `redis://localhost:6380/0` | 指向 6380 |
| `MILVUS_HOST` / `MILVUS_PORT` | `127.0.0.1` / `19531` | 向量库连接 |
| `RABBITMQ_URL` | `amqp://aoneng:***@127.0.0.1:5673//` | Celery broker |
| `DEEPSEEK_API_KEY` | `sk-...` | **Chat 主源** Key |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com/v1` | 主源 endpoint |
| `DASHSCOPE_API_KEY` | `sk-...` | **阿里云** Key（Embedding / Rerank / Chat 备源）|
| `EMBEDDING_PROVIDER` | `auto` | auto=检测到 DashScope Key 走阿里云 |
| `LANGSMITH_TRACING` | `true` | 是否上传 trace（不影响功能，仅观测）|
| `JWT_SECRET_KEY` | 自定义 ≥32 字节 | 生产环境务必修改 |
| `CORS_ORIGINS` | `["http://localhost:8090"]` | 前端地址白名单 |

> 完整可调项见 `backend/app/core/config.py`（`QUERY_REWRITE_ENABLED` / `SEMANTIC_CACHE_ENABLED` / `LLM_FALLBACK_*` / `JWT_EXPIRE_MINUTES` 等均有默认值，可按需覆盖）。

### 2.4 启动后端

```bash
cd backend
uv sync                  # 安装依赖（首次）
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
# ⚠️ Windows 下不要加 --reload（会 orphan python 进程占用 8000 端口）
```

首次启动会自动执行：DB 建表 + 种子数据（默认账号、产品 SKU、Prompt 模板、RBAC）+ RAG 健康检查。

### 2.5 启动前端

```bash
cd frontend
npm install              # 或 pnpm install
npm run dev              # 启动 Vite dev server → http://localhost:8090
```

前端通过 `frontend/.env.development` 的 `VITE_API_BASE=http://localhost:8000` 调用后端。

### 2.6 启动 Celery Worker（知识库灌库需要）

```bash
cd backend
uv run celery -A app.tasks.worker worker --loglevel=info --pool=solo
# Windows 下需 --pool=solo 或 --pool=threads（prefork 不可用）
```

### 2.7 访问

| 入口 | 地址 | 默认账号 |
|------|------|---------|
| 前端 | http://localhost:8090 | `admin` / `123456` |
| 后端 API 文档（Swagger）| http://localhost:8000/docs | — |
| 后端健康检查 | http://localhost:8000/health | — |
| RabbitMQ 管理台 | http://localhost:15673 | `aoneng` / compose 中 `RABBITMQ_DEFAULT_PASS` |
| MinIO 控制台 | http://localhost:9003 | compose 中 `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` |

---

## 三、系统架构

### 3.1 整体分层

```
┌─────────────────────────────────────────────────────────────────┐
│                     前端 SPA (Vue 3, :8090)                       │
│  Chat 流式对话 │ 报价管理 │ 产品库 │ 知识库 │ 工单 │ 系统管理 │ RAG 评测 │
└──────────────────────┬──────────────────────────────────────────┘
                       │ HTTP REST + SSE 流式（text/event-stream）
┌──────────────────────▼──────────────────────────────────────────┐
│              API Gateway (FastAPI 中间件层)                        │
│  Auth(JWT + 三级 RBAC) │ RateLimit │ CORS │ ExceptionHandler       │
│  LangSmith trace │ SSE Bridge                                      │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│       LangGraph StateGraph（五 Agent 流水线 + RAG 旁路）           │
│                                                                 │
│  planner_agent ──┬── install_agent ──┬── quote_agent ── END       │
│                  │                    ├── clarify_agent ── END    │
│                  │                    └── END（纯评估）            │
│                  ├── quote_agent ── END  （快速路径，跳过评估）    │
│                  └── knowledge_agent ── END（RAG 独立旁路）       │
│                                                                 │
│  ✔ checkpoint 持久化（SQLite WAL）│ ✔ 每节点 asyncio.wait_for 超时  │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│       Agent 内部（确定性引擎优先）                                 │
│  install_agent → variant_planner / install_rules → capacity_report │
│  quote_agent   → sku_matcher → quote_engine / quote_pdf → quote   │
│  knowledge_agent → query_rewrite → hybrid_retrieval → rerank →    │
│                    groundedness → generate（RAG 全链路）           │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│       基础设施（RAG 双路检索 + DB + 缓存 + 任务队列）              │
│  Milvus │ Elasticsearch │ MySQL │ Redis │ MinIO │ etcd │ RabbitMQ │
└─────────────────────────────────────────────────────────────────┘
```

### 3.2 LangGraph 多 Agent DAG 拓扑

```
START ──→ planner_agent ──┬── knowledge_agent ─── END   knowledge_qa（RAG 旁路，不进流水线）
                          │
                          ├── install_agent ──┬── END              install（纯容量评估）
                          │                    ├── quote_agent ── END   install_then_quote（完整三段式）
                          │                    └── clarify_agent ── END（槽位缺失追问）
                          │
                          └── quote_agent ── END         quote（快速路径：用户已知 SKU/型号，跳过评估）
```

- **planner_agent → 条件边 `_planner_next`**：意图分类后按 canonical intent 查表路由（纯只读）
- **install_agent → 条件边 `_install_next`**：`missing_slots` → clarify；`variant_planner` 模式 → END（只展示多方案，不自动报价）；否则 → quote_agent
- **quote_agent / clarify_agent / knowledge_agent → 固定边 END**

> **架构定性：多 Agent DAG 协作，而非 Supervisor 调度。** 节点间路由由写死在 `graph.py` 中的纯函数（`_planner_next` / `_install_next`）按状态查表决定，构成一张**静态有向无环图（DAG）**；不存在中心 Supervisor Agent 用 LLM 动态选下一跳。`planner_agent` 只负责识别意图，不参与调度。

**DAG vs Supervisor 对比**：

| 维度 | Supervisor 模式 | 本项目（多 Agent DAG）|
|------|----------------|----------------------|
| 调度者 | 中心 Supervisor Agent（LLM）动态决策下一跳 | 静态条件边，路由写死在纯函数 |
| 路由实现 | Supervisor 输出 `next=xxx` 转移 | `_planner_next` / `_install_next` 查表 + 状态判断 |
| 可控性 | LLM 可能调度偏离预期，难穷举测试 | 确定的有限状态机，路径可穷举、可单测 |
| planner 职责 | 调度中心（LLM 选专家）| 只识别意图，不选下一跳 |
| 适用场景 | Agent 多、需 LLM 临场理解选专家 | 意图→路径映射确定且有限 |

**边类型：normal edge（固定边）vs conditional edge（条件边）**：

| 维度 | normal edge（固定边）| conditional edge（条件边）|
|------|---------------------|--------------------------|
| 下一跳 | 编译时确定，A 执行完必去 B | 运行时读 state，路由函数动态返回 |
| 决策点 | 无（图结构决定）| 路由函数（纯只读，不写 state）|
| 本项目用途 | `quote` / `clarify` / `knowledge` → END | `planner_agent`→`_planner_next`、`install_agent`→`_install_next` |

> 选择 DAG 而非 Supervisor 的原因：本项目 4 种 canonical intent 到执行路径的映射是**确定且有限**的，不存在需要 LLM 临场判断"该调哪个专家"的场景。DAG 换来路由零幻觉、可逐节点加超时隔离、可配合 LangSmith 穷举 trace。仅当未来 Agent 数量增多且调度依赖上下文动态理解时，才考虑演进到 Supervisor。

### 3.3 意图路由（4 种 canonical intent）

`planner_agent` 先做意图识别（LLM 首选 + 规则兜底），归一化后查表路由：

| canonical intent | 首个 Agent | 后续路径 | 说明 |
|------------------|-----------|----------|------|
| `knowledge_qa` | `knowledge_agent` | END | 独立 RAG 旁路 |
| `install` | `install_agent` | → END | 纯容量评估，不进报价 |
| `quote` | `quote_agent` | → END | 快速路径：用户已知 SKU/型号，跳过评估 |
| `install_then_quote` | `install_agent` | → quote_agent → END | 完整三段式：评估 → 选型 → 报价 |

`normalize_intent` 覆盖的细粒度 intent：
- `knowledge_qa`：knowledge_qa / unknown
- `install`：install / install_eval / device_status
- `quote`：quote / quote_recommend / generate_quote / quote_history / modify_quote / batch_quote / recommend_product
- `install_then_quote`：install_then_quote / quote_with_install / variant_plans / variant_plans_then_quote

### 3.4 后端模块结构（`backend/app/`）

| 目录 | 职责 |
|------|------|
| **agent/** | LangGraph 编排核心：graph（拓扑编译 + SSE Bridge）+ state + agents（5 个 Agent）+ nodes（RAG 节点）+ services |
| **agent/agents/** | `planner_agent`（意图识别+预提取槽位）/ `install_agent` / `quote_agent` / `clarify_agent` / `knowledge_agent` |
| **agent/nodes/** | RAG 节点：retrieve / rerank / groundedness / generate |
| **agent/services/** | slot_parser / sku_matcher / milvus_retriever / context_compact / standard_detector |
| **api/v1/** | 12 个 APIRouter：chat(SSE) / auth / quote / knowledge / product / rbac / rag_eval / rag_observability / prompts / dashboard / system / ticket |
| **core/** | config / database / security / rate_limit / sse / logging / rbac_service / redis / es / milvus / seed |
| **llm/** | langchain_llm（provider 工厂 + 主备熔断）/ embedding / prompt_manager |
| **rag/** | RAG pipeline：ingest / chunking / pipeline / fusion / query_rewrite / reranker / semantic_cache / health + retrievers（vector / bm25）|
| **services/** | 确定性引擎：variant_planner / install_rules / quote_engine / quote_pdf / capacity_detail / iot_client |
| **models/db/** | SQLAlchemy ORM（14 张表）|
| **models/schemas/** | Pydantic 请求/响应 schema |
| **eval/** | RAG 评测（gen_eval 生成评测集 / run_eval 跑评 / metrics）|
| **tasks/** | Celery 任务：worker（入口）/ knowledge（异步灌库）|

---

## 四、核心能力详解

### 4.1 三段式确定性流水线

`install_then_quote` 走完整三段，全程优先确定性引擎，不依赖 LLM 生成关键数值：

| 阶段 | Agent | 核心动作 | 产出 artifact |
|------|-------|---------|--------------|
| Stage 1 容量评估 | `install_agent` | 槽位校验 → `install_rules.evaluate_capacity`（单设备）或 `variant_planner.generate_variant_plans`（多方案）→ 构建计算明细 | `capacity_report` |
| Stage 2 产品选型 | `quote_agent` | 按容量报告的功率档位 → `sku_matcher` 匹配 DB SKU | `product_list` |
| Stage 3 报价生成 | `quote_agent` | `quote_engine.calc_quote`（金额+服务费+税）→ `quote_pdf` 生成 PDF | `quote_card` |

- `install` 意图只跑 Stage 1 后直接 END；`quote` 意图跳过 Stage 1 直接报价。
- 每阶段 `asyncio.wait_for` 超时保护（install/quote 30s，clarify 15s）。

### 4.2 安装容量评估（variant_planner / install_rules）

**容量上限公式**（所有方案的唯一事实来源）：

```
P_limit = S × 0.75 × 0.95 − Pother
N_max   = floor( P_limit / (P单桩 × Kx) )
```

- `S`：变压器容量（kVA）；`0.75`：长期负载率上限；`0.95`：功率因数 cosφ；`Pother`：固定负荷（kW）
- `Kx`：同时系数，按场景（住宅/商业/公共等）与桩型（快充/慢充）查表取值

**两种计算模式**：

| 模式 | 触发 | 行为 |
|------|------|------|
| 单设备评估 | 用户只指定单一型号 / 无车位 | 直接算 `N_max`，输出该型号最大可装台数 + 完整计算过程 |
| 多方案规划 | `parking_spots > 1` **或** 用户显式指定 ≥2 种型号 | 生成多套方案覆盖不同利用率段，含推荐打分 |

**多型号混合方案（用户指定 ≥2 型号时）**：

> 严格遵循用户要求——只输出**同时包含全部指定型号**的混合方案，不输出任何单型号方案，并按变压器容量利用率分三档：

| 档位 | 利用率目标 | 分配策略 | 适用场景 |
|------|-----------|---------|---------|
| 激进·高利用率 | ~92% | 优先高功率档，用满变压器容量 | 快充体验优先、负载率高 |
| 均衡·中利用率 | ~76% | 容量与台数均衡，预留裕量 | 通用场景 |
| 保守·高覆盖 | ~58% | 优先低功率档，装更多台数 | 低负载率、预留扩容裕量 |

所有方案均满足 `Σ(Nᵢ × Pᵢ × Kxᵢ) ≤ P_limit`，指标由同一公式推导，可追溯、零幻觉。

### 4.3 RAG 知识问答 Pipeline

`knowledge_agent` 独立旁路，不消费流水线字段：

```
query
  → Semantic Cache 命中检查（Redis，TTL 3600s，SEMANTIC_CACHE_ENABLED 可关）
  → query_rewrite（生成 2-3 个变体，QUERY_REWRITE_ENABLED 可关）
  → 变体语义过滤（Embedding 余弦去冗余）+ [Milvus top-K × N, ES BM25 top-K × N] 并行检索
  → RRF 融合(k=60) → 阿里云 Reranker 精排(top-5) → 阈值过滤
  → Groundedness 事实自证（LLM 校验回答与上下文一致性，失败降级 Embedding 相似度）
  → Semantic Cache 写入 → LLM generate → answer + citations
```

- Embedding / Rerank 走阿里云（见 [§1.4](#14-llm--embedding--rerank-provider)）
- 检索到的父块完整文本会拼入生成 prompt，是 Chat token 的主要消耗来源

### 4.4 SSE 流式协议

`POST /api/chat/stream` 返回 `text/event-stream`，`LangGraph.astream(stream_mode="updates")` 每个节点增量映射为事件：

| event | 触发 | 载荷 |
|-------|------|------|
| `intent` | planner_agent 完成 | intent / confidence / source |
| `artifact` | 各阶段结构化产物 | `type` 区分：`capacity_report` / `product_list` / `quote_card` / `clarify` |
| `token` | answer 生成 | 流式文本分块 |
| `agent_trace` | 所有节点 | node / detail / ts |
| `citations` | knowledge_agent | 引用来源（仅 RAG）|
| `done` | 全链路结束 | 完整 trace |

前端通过 `@microsoft/fetch-event-source` 接收并按 event 类型渲染。

### 4.5 可靠性保障

| 机制 | 实现 | 位置 |
|------|------|------|
| **Checkpoint 持久化** | AsyncSqliteSaver + WAL，多轮对话状态恢复 | main.py lifespan + graph.py |
| **per-node 超时** | `asyncio.wait_for` 包每个 Agent 节点 | graph.py（30s / 15s）|
| **CircuitBreaker（LLM）** | 主源连续失败达阈值 → 熔断冷却，冷却期内直接走备源 | langchain_llm.py |
| **主备源降级** | `LLM_FALLBACK_ENABLED`，备源 `qwen-plus` | config.py / langchain_llm.py |
| **Semantic Cache 降级** | Redis 不可用时自动禁用缓存，RAG 仍正常返回 | pipeline.py / semantic_cache.py |
| **历史压缩** | ≥8 轮对话自动压缩旧段；压缩调用失败时静默降级为不压缩，不阻塞主流程 | context_compact.py |
| **RateLimit 重连** | 启动 ping + 周期重连检测，Redis 恢复自动切回分布式模式 | rate_limit.py |
| **RAG 健康巡检** | 每小时跑一次完整检索链路，embedding/rerank/bm25 可用性监控 | rag/health.py |

### 4.6 数据模型（MySQL 8.0）

| 表 | 核心字段 | 说明 |
|----|---------|------|
| sys_user | id, username, password_hash, role | JWT Auth + RBAC |
| chat_session | id, session_id, user_id, title | LangGraph checkpoint thread_id 对应 |
| chat_message | id, session_id, role, content, created_at | 历史消息持久化 |
| product | id, sku, name, price, power_kw, category, brand, standard | SKU 匹配数据源（含执行标准）|
| quote | id, quote_no(Q开头), customer_name, total_amount, config(JSON), pdf_url, status | 报价单 |
| quote_audit | — | 报价审计日志 |
| install_item | — | 安装评估记录 |
| knowledge_doc / category | doc_name, content, version, doc_id | 知识库文档 |
| rag_eval_sample | query, ground_truth_context, answer_key_facts | RAG 评测集 |
| ticket | — | 工单 |
| checkpoint（SQLite） | thread_id, run_id, state_json | LangGraph AsyncSqliteSaver WAL |

---

## 五、典型运行时序

### 场景 A：完整三段式（install_then_quote — 规划方案 + 报价）

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户
    participant S as LangGraph
    participant P as planner_agent
    participant I as install_agent
    participant VP as variant_planner
    participant Q as quote_agent
    U->>S: 小区规划 20 车位，1500kVA，选方案再报价
    S->>P: planner_agent(query, history)
    P-->>S: intent=install_then_quote, slots={kVA:1500, spots:20}
    S->>I: install_agent
    I->>VP: generate_variant_plans(kVA=1500, spots=20)
    VP-->>I: variants=[A..D] + summary
    I-->>S: artifact=capacity_report (mode=variant_planner → END)
    S-->>U: SSE 推送多方案（用户选方案）
    U->>S: （Round 2）按方案 A 给我报价
    S->>P: planner_agent（checkpoint 恢复 capacity_report）
    P-->>S: intent=install_then_quote
    S->>I: install_agent（检测到已选方案 → 进入 quote）
    S->>Q: quote_agent
    Q->>Q: sku_matcher 匹配 + quote_engine 计算 + quote_pdf
    Q-->>S: artifact=quote_card + pdf_url
    S-->>U: SSE 流式报价单
```

### 场景 B：纯容量评估（install — 仅算不报价）

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户
    participant S as LangGraph
    participant P as planner_agent
    participant I as install_agent
    U->>S: 园区 30 车位，变压器 2000kVA，能装多少 7kW 交流桩
    S->>P: planner_agent
    P-->>S: intent=install, slots={kVA:2000, spots:30, device_power_kw:7}
    S->>I: install_agent
    I->>I: install_rules.evaluate_capacity → N_max=24
    I-->>S: artifact=capacity_report + answer
    Note over S: install_agent 检测 intent=install → END（不进 quote）
    S-->>U: SSE 流式容量评估结果
```

### 场景 C：多型号混合评估（用户指定 120kW + 480kW）

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户
    participant S as LangGraph
    participant P as planner_agent
    participant I as install_agent
    participant VP as variant_planner
    U->>S: 10000kVA 变压器，固定负荷 5000kW，同时装多少台 120kW 和 480kW
    S->>P: planner_agent
    P-->>S: intent=install, slots={kVA:10000, Pother:5000, devices:[120,480]}
    Note over I: 检测到 ≥2 型号 → 强制走多方案规划（即使无车位）
    S->>I: install_agent
    I->>VP: generate_variant_plans(multi_model=[120,480], P_limit=2125)
    VP-->>I: 3 套混合方案（激进 92% / 均衡 76% / 保守 58%），均含 120+480
    I-->>S: artifact=capacity_report（无单型号方案）
    S-->>U: SSE 推送 3 套混合方案 + 计算过程
```

### 场景 D：快速报价（quote — 用户已知 SKU）

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户
    participant S as LangGraph
    participant P as planner_agent
    participant Q as quote_agent
    U->>S: DC-30KW-STD × 3, DC-60KW-PRO × 2 报价
    S->>P: planner_agent
    P-->>S: intent=quote
    Note over S: 路由 → quote_agent（跳过 install_agent）
    S->>Q: quote_agent
    Q->>Q: 正则提取显式 SKU → quote_engine 计算 → quote_pdf
    Q-->>S: artifact=quote_card + pdf_url
    S-->>U: SSE 流式报价单
```

### 场景 E：槽位缺失追问（clarify_agent）

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户
    participant S as LangGraph
    participant P as planner_agent
    participant I as install_agent
    participant C as clarify_agent
    U->>S: 我想装充电桩，报个价
    S->>P: planner_agent
    P-->>S: 槽位缺失
    S->>I: install_agent（校验 missing_slots）
    I-->>S: 需要补充变压器容量等
    S->>C: clarify_agent
    C-->>S: artifact=clarify → 追问文案
    S-->>U: SSE 追问，用户补齐
    U->>S: （Round 2）变压器 2000kVA，30kW 直流桩
    S->>P: planner_agent（checkpoint 恢复 + slots 合并）
    →→→ 正常走流水线 →→→
```

---

## 六、后端目录结构

```
backend/
├── pyproject.toml          依赖清单（FastAPI · LangGraph · Pydantic · Milvus · ES · Celery · PyJWT）
├── .env                    环境变量（不入库，含 API Key）
├── Dockerfile
├── alembic/                数据库迁移
├── tests/                  单元测试（确定性引擎）+ LangGraph 端到端测试
└── app/
    ├── main.py             lifespan 启动（checkpoint + 预编译 graph + 健康巡检）
    ├── core/               config · database · security · rate_limit · sse · logging
    │                         rbac_service · redis · es · milvus · seed · exceptions · response
    ├── models/
    │   ├── db/             user · product · quote · knowledge · ticket · session · rbac
    │   │                     api_log · dashboard · prompt · install_item · quote_audit · rag_eval
    │   └── schemas/        auth · chat · quote · knowledge · ticket · system · common
    ├── api/v1/             12 个 APIRouter（prefix="/api"，详见 §七）
    ├── agent/
    │   ├── graph.py            LangGraph 多 Agent DAG 拓扑编译 + SSE Bridge + astream
    │   ├── state.py            AgentState TypedDict（含 LangGraph reducer 规则）
    │   ├── agents/             ⭐ 5 个 Agent
    │   │   ├── planner_agent.py    意图识别（LLM 首选 + 规则兜底）+ 槽位预提取
    │   │   ├── install_agent.py    Stage 1：槽位校验 + 容量评估 + 多型号混合方案
    │   │   ├── quote_agent.py      Stage 2/3：SKU 匹配 + 报价计算 + PDF
    │   │   ├── clarify_agent.py    槽位缺失追问
    │   │   └── knowledge_agent.py  RAG 旁路（独立运行）
    │   ├── nodes/              RAG 节点：retrieve · rerank · groundedness · generate
    │   └── services/           slot_parser · sku_matcher · milvus_retriever
    │                             context_compact · standard_detector
    ├── services/               确定性引擎
    │   ├── variant_planner.py      多方案生成（含多型号混合 + 利用率分档）
    │   ├── install_rules.py        单设备 N_max 计算 + P_limit 公式 + Kx 表
    │   ├── capacity_detail.py      计算明细公共格式化
    │   ├── quote_engine.py         SKU 匹配 + 整数分金额 + 服务费 + 税
    │   ├── quote_pdf.py            报价单 PDF 导出
    │   └── iot_client.py           充电桩状态查询
    ├── rag/                      RAG 管线（详见 §4.3）
    │   ├── chunking.py               父子分块
    │   ├── query_rewrite.py          查询改写 + 缓存
    │   ├── pipeline.py               统一 retrieve 入口（Semantic Cache 接入）
    │   ├── semantic_cache.py         热 query 缓存（Redis，TTL 3600s）
    │   ├── retrievers/vector.py      Milvus 向量检索
    │   ├── retrievers/bm25.py        ES BM25 检索
    │   ├── fusion.py                 RRF 融合（k=60）
    │   ├── reranker.py               阿里云 Rerank
    │   ├── ingest.py                 文档上传三库并行写入
    │   ├── mineru_parser.py          PDF/DOCX/XLSX 解析
    │   ├── health.py                 RAG 健康巡检
    │   └── seed_knowledge.py         种子知识库
    ├── llm/                      LLM 适配层
    │   ├── langchain_llm.py          provider 工厂 + 主备降级 + CircuitBreaker
    │   ├── embedding.py              Embedding（auto → 阿里云，1024 维）
    │   ├── prompt_manager.py         prompt 模板路由（DB 可配置）
    │   └── prompts/default.py        默认模板集
    ├── eval/                     RAG 评测：gen_eval / run_eval / metrics
    └── tasks/                    Celery：worker（入口）/ knowledge（异步灌库）
```

---

## 七、API 概览

所有路由前缀 `/api`，Swagger 文档：`http://localhost:8000/docs`。

| 模块 | 方法 | 路径 | 说明 |
|------|------|------|------|
| **Auth** | POST | `/auth/login` | 登录获取 JWT |
| **Chat** | POST | `/chat/stream` | **SSE 流式对话**（核心入口）|
| | GET/POST/DELETE | `/chat/sessions` | 会话 CRUD |
| | POST | `/chat/feedback` | 回答反馈 |
| **Quote** | POST | `/quote/generate` | 生成报价 |
| | GET | `/quote/list` · `/quote/{id}` | 报价列表/详情 |
| | GET | `/quote/{id}/export` | 导出 PDF |
| **Product** | GET | `/product/list` · `/product/{sku}` | 产品查询 |
| | POST/PUT/DELETE | `/product` | 产品管理 |
| | GET | `/product/install/list` | 可安装产品列表 |
| **Knowledge** | — | `/knowledge/categories` | 分类 CRUD |
| | POST | `/knowledge/docs/upload` | 文档上传（异步灌库）|
| | DELETE | `/knowledge/docs/batch-delete` | 批量删除 |
| **Ticket** | — | `/ticket` | 工单 CRUD / 分配 / 状态 / 评论 |
| **Dashboard** | GET | `/dashboard/stats` | 运营统计 |
| **RAG 观测** | GET | `/rag-observability/overview` · `/stage-latency` · `/config-status` · `/health` | RAG 链路监控 |
| **System** | GET | `/system/config` · `/system/prompts` · `/system/users` · `/system/logs` | 系统配置 |
| **Prompts** | GET/POST | `/prompts` | Prompt 模板管理 + 版本切换 |
| **RBAC** | GET | `/rbac/me/{roles\|menus\|kb_perms}` | 当前用户权限 |
| **RAG 评测** | POST | `/rag-eval/run` · `/history` · `/compare` | 离线评测 |

---

## 八、测试与验证

### 确定性引擎单元测试

```bash
cd backend
uv run pytest tests/test_deterministic_engines.py -q --tb=short
```

覆盖：variant_planner 方案数 / 不超容 / 不超车位 / 数量公式正确性 / 高利用率方案存在 / 多型号混合方案（仅输出含全部指定型号的混合方案、覆盖不同利用率段）。

### LangGraph 端到端冒烟

```bash
cd backend
uv run python -c "
from app.agent.graph import build_compiled_graph
g = build_compiled_graph(use_checkpoint=False)
print('Nodes:', list(g.nodes))
"
```

预期节点包含：`planner_agent` / `install_agent` / `quote_agent` / `clarify_agent` / `knowledge_agent`。

### 健康检查

```bash
curl http://localhost:8000/health
```

返回各中间件（MySQL / Redis / Milvus / ES / RabbitMQ）与 LLM provider 的连通状态。

---

## 九、常见问题与排障

| 现象 | 可能原因 | 处理 |
|------|---------|------|
| 后端启动报 8000 端口占用 | Windows 下旧 `--reload` 遗留 orphan 进程 | `netstat -ano \| findstr :8000` 找 PID，`Stop-Process -Id <PID>`，且勿用 `--reload` |
| RAG 回答无来源 / 检索为空 | Milvus 或 ES 未就绪 / 知识库未灌库 | 查 `/health` 与 `/rag-observability/health`；确认已上传文档并等待 Celery 灌库完成 |
| 阿里云 Token 消耗快 | Embedding（每次检索多次调用）+ Reranker（每次 RAG）+ DeepSeek 熔断时的备源 Chat | 可关 `QUERY_REWRITE_ENABLED` 减少变体数；确认 DeepSeek 主源稳定（查日志 `[LLM Circuit]` 是否频繁熔断）|
| "我填的 Key 不生效" | 环境变量优先级高于 config 默认值；或填错了 provider 对应的 Key | Chat 主源看 `DEEPSEEK_API_KEY`；Embedding/Rerank/备源看 `DASHSCOPE_API_KEY`；`/health` 的 config-status 可观测实际生效来源 |
| Semantic Cache 不命中 | Redis 未连上（日志会出现 `cache disabled`）| 确认 `REDIS_URL=redis://localhost:6380/0` 可达；缓存禁用时 RAG 仍可用，仅无加速 |
| 长对话越来越慢 / token 涨 | 历史压缩未生效（压缩调用失败静默降级）| 检查 `context_compact` 是否能正常调用 LLM；确认主源可用 |
| 多型号需求只出了单型号方案 | 旧版本行为 | 确认运行的是最新代码（重启后端，勿用 `--reload`）|
| LangSmith 429 / trace 上传失败 | `LANGSMITH_TRACING=true` 触发月配额超限 | 不影响功能，可在 `.env` 设 `LANGSMITH_TRACING=false` 关闭 |
| Celery 在 Windows 启动失败 | prefork 池不兼容 Windows | 加 `--pool=solo` 或 `--pool=threads` |

---

## 十、技术栈速查

| 类别 | 技术 | 版本 |
|------|------|------|
| Web 框架 | FastAPI | ≥ 0.115 |
| ASGI | Uvicorn[standard] | ≥ 0.34 |
| 数据校验 | Pydantic + pydantic-settings | ≥ 2.10 / ≥ 2.7 |
| Agent 编排 | LangGraph（多 Agent DAG 协作）| ≥ 0.2 |
| LLM 编排 | LangChain + langchain-community | ≥ 0.3 |
| Chat 主源 | DeepSeek（deepseek-chat）| — |
| Chat 备源 / Embedding / Rerank | 阿里云百炼 | qwen-plus / qwen3.7-text-embedding-flash / qwen3.7-text-rerank |
| 向量库 | PyMilvus | ≥ 2.5 |
| 全文检索 | Elasticsearch | 8.12.x |
| 缓存 | Redis | ≥ 5 |
| 异步队列 | Celery + RabbitMQ | ≥ 5.4 |
| 数据库 | MySQL 8.0 | — |
| 对象存储 | MinIO | — |
| 认证 | PyJWT（HS256）| ≥ 2.9 |
| 观测 | LangSmith（全自动 trace）| — |
| 前端 | Vue 3 + Vite + TypeScript + Element Plus | Vue ≥ 3.5 / Vite ≥ 5.4 |
