# 奥能充电桩 — 智能运维后台

> **项目定位**：充电桩 **销售 + 运维一体化** 智能客服平台
> **核心架构**：LangGraph **多 Agent DAG 协作** —— 五节点通过静态条件边路由，组成三段式确定性流水线（容量评估 → 产品选型 → 报价生成）+ RAG 知识问答旁路（非 Supervisor 动态调度）
> **文档同步日期**：2026-12-15（按当前代码复核；已知限制会显式标注，不把"设计意图"当作"已生效能力"）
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
| **ASGI Server** | Uvicorn | 支持 asyncio、SSE 长连接；当前容器为**单进程**（未设 --workers）|
| **ORM** | SQLAlchemy 2.x + asyncmy | async 模式原生支持、MySQL 8.0 连接池（pool_size=20，pre_ping）|
| **Agent 编排** | LangGraph | 显式状态图（DAG）、静态 conditional edges 路由；checkpoint 设计为 SQLite 持久化，**当前运行时实际回退进程内存**（见 §4.5）|
| **LLM SDK** | LangChain + OpenAI SDK | 多 provider 切换、ChatModel 统一接口、callback tracing |
| **RAG 检索** | Milvus + Elasticsearch | 向量 + BM25 多路 hybrid retrieval、QueryPlanner + query_rewrite、动态权重 RRF 融合 |
| **Rerank** | 阿里云百炼 Cross-Encoder（主）+ 本地 bge-reranker-large（兜底）| 细粒度语义匹配、阈值过滤、自适应早停；双后端均不可用时降级原召回序 |
| **缓存** | Redis 7.2 | Semantic Cache（热 query 检索结果）+ 限流计数器；**限流中间件已实现但当前未注册**（见 §4.5）|
| **向量存储依赖** | etcd + MinIO | Milvus 元数据存储 + 对象存储后端 |
| **异步任务** | **进程内 asyncio worker**（默认）+ Celery 可选骨架 | 知识库异步灌库、PDF 解析、Embedding 批量计算；任务落 DB 表，`FOR UPDATE SKIP LOCKED` 领取。Celery 在 `ai` 可选依赖中，RabbitMQ 已编排但当前无消费者 |
| **JWT** | PyJWT (HS256) | access_token（默认 120min，可配）|
| **可观测** | LangSmith / Langfuse（均默认关闭）| 全自动 LangGraph trace，按需显式开启；业务质量观测见自建 `rag-observability` 模块 |

### 1.2 前端（Vue 3 + Vite + TypeScript）

| 组件 | 选型理由 |
|------|---------|
| **框架** | Vue 3 (Composition API) — 生态成熟、Pinia 适合会话状态管理 |
| **构建** | Vite — HMR 极快、代理配置简洁、多环境支持（dev 端口 8090）、路由懒加载 + manualChunks 分包 |
| **UI 库** | Element Plus — 企业级组件丰富、表格/表单/弹窗覆盖全 |
| **状态管理** | Pinia — DevTools 友好、TypeScript 完整支持、模块化 store |
| **HTTP / SSE** | Axios + @microsoft/fetch-event-source — 拦截器统一处理 auth/error，SSE 流式接收 |
| **渲染** | markdown-it + highlight.js + dompurify — 安全渲染 Markdown 回答与代码高亮（v-html 仅用于消毒后内容）|
| **图表** | ECharts — 仪表盘与可观测性数据可视化 |

### 1.3 基础设施与端口

> 本地开发端口（Docker Compose 映射），与 `backend/.env` 保持一致：

| 服务 | 镜像 | 宿主端口 | 容器端口 | 说明 |
|------|------|---------|---------|------|
| MySQL | 8.0 | **3307** | 3306 | 主 DB（用户/会话/报价/产品/RAG 评估集/RBAC，共 28 张表）|
| Redis | 7.2 | **6380** | 6379 | Semantic Cache + 限流计数器（当前无密码，仅限本地开发）|
| RabbitMQ | 3.12-management | **5673** / 15673 | 5672 / 15672 | 已编排，**当前无消费者**（Celery 可选方案的预留 broker）|
| Milvus | 2.5.3 standalone | **19531** / 9092 | 19530 / 9091 | 向量数据库（单节点；Lite 文件模式默认禁用）|
| Elasticsearch | 8.12.2 | **9200** | 9200 | BM25 关键词检索（compose 含两个 ES 节点）|
| etcd | 3.5.5 | 2379 | 2379 | Milvus 元数据存储 |
| MinIO | RELEASE.2024-04-18 | **9002** / 9003 | 9000 / 9001 | Milvus 对象存储后端；业务附件尚未接入（仍落本地盘）|
| 后端 API | 本仓库 Dockerfile | **8000** | 8000 | FastAPI + SSE，compose 已编排 backend 服务（含健康检查）|
| 前端 SPA | — | **8090** | — | Vite dev server |

> compose 中全部服务均配置 `restart: unless-stopped` 与 healthcheck，backend 等待依赖健康后再启动。

### 1.4 LLM / Embedding / Rerank Provider

> 三类模型能力**来源不同**，排障时需分别确认对应 Key；`auto` 模式下检测到 DashScope Key 走云端，否则走本地模型。

| 能力 | 主 Provider | 模型 | 说明 |
|------|------------|------|------|
| **Chat 对话**（意图识别 / 槽位提取 / RAG 生成 / 历史压缩）| **DeepSeek** | `deepseek-chat` | 主源；30s 超时、重试 2 次，连续失败 5 次熔断 60s 后切备源 |
| **Chat 备源** | 阿里云百炼 | `qwen-plus` | 仅主源熔断后启用（`LLM_FALLBACK_ENABLED`，默认开）|
| **QueryPlanner** | 阿里云百炼 | `qwen3.7-text-mini` | 轻量模型做检索计划（query_type 分类 + 子问题权重），temperature=0.1 |
| **Embedding 向量化（本地默认）** | 本地 FlagEmbedding | `BAAI/bge-m3`（1024 维）| 2026-12-11 由 bge-large-zh-v1.5 升级，并发信号量上限 8 |
| **Embedding 向量化（云端可选）** | 阿里云百炼 | `qwen3.7-text-embedding-flash` | `EMBEDDING_PROVIDER=auto` 且配置 `DASHSCOPE_API_KEY` 时启用，**1024 维** |
| **Rerank 重排（云端主）** | 阿里云百炼 | `qwen3.7-text-rerank` | `RERANKER_PROVIDER=auto` 时优先 |
| **Rerank 重排（本地兜底）** | 本地 FlagReranker | `bge-reranker-large` | 云端失败时自动切换，支持分批 + 自适应早停 |

> ⚠️ 因此"阿里云 Token 消耗"主要来自 **Embedding（高频）+ Reranker（每次 RAG）+ QueryPlanner**，以及 DeepSeek 不可用时熔断切到的备源 Chat；纯本地模型模式下阿里云消耗为零，但受 CPU/GIL 限制并发不线性。

---

## 二、快速开始

### 2.1 环境要求

- **后端**：Python 3.11+（开发环境验证 3.14）、[uv](https://docs.astral.sh/uv/) 包管理器
- **前端**：Node.js 18+、npm / pnpm
- **基础设施**：Docker + Docker Compose（启动 MySQL / Redis / Milvus / ES / RabbitMQ / MinIO / etcd / backend）

### 2.2 一键启动

根目录 `docker-compose.yml` 已编排全部中间件 **并包含 backend 服务**；前端与本地热调试后端仍建议手动启动：

```bash
docker compose up -d
# 等待健康检查通过（Milvus / ES 首次启动较慢，约 1-2 分钟）
docker compose ps
```

> 端口与默认密码见 [§1.3](#13-基础设施与端口)。MySQL 库名 `aoneng`，首次启动自动建库。

### 2.3 配置环境变量

复制并编辑后端环境变量（**勿提交真实 Key 到仓库**，`.env` 已在 `.gitignore` 中）：

```bash
cd backend
cp .env.example .env
```

关键配置项（`backend/.env`，已脱敏）：

| 变量 | 示例值 | 说明 |
|------|--------|------|
| `APP_ENV` | `dev` | 运行环境（dev / test / prod）|
| `DATABASE_URL` | `mysql+asyncmy://root:aoneng-dev@127.0.0.1:3307/aoneng?charset=utf8mb4` | 指向 compose 映射的 3307 |
| `REDIS_URL` | `redis://localhost:6380/0` | 指向 6380 |
| `MILVUS_HOST` / `MILVUS_PORT` | `127.0.0.1` / `19531` | 向量库连接 |
| `RABBITMQ_URL` | `amqp://aoneng:***@127.0.0.1:5673//` | 预留 broker（默认任务模式不消费）|
| `DEEPSEEK_API_KEY` | `sk-...` | **Chat 主源** Key |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com/v1` | 主源 endpoint |
| `DASHSCOPE_API_KEY` | `sk-...` | **阿里云** Key（Embedding / Rerank / QueryPlanner / Chat 备源）；不配置则全走本地模型 |
| `EMBEDDING_PROVIDER` / `RERANKER_PROVIDER` | `auto` | auto=检测到 DashScope Key 走云端，否则本地 |
| `LANGSMITH_TRACING` | `false` | 是否上传 trace（**默认关闭**，需要观测时显式打开）|
| `JWT_SECRET_KEY` | 自定义 ≥32 字节 | 生产环境务必修改（默认值 `dev-secret-change-me` 仅限本地）|
| `CORS_ORIGINS` | `["http://localhost:8090"]` | 前端地址白名单（config 内置默认值为 5173，.env 按实际端口覆盖）|

> 完整可调项见 `backend/app/core/config.py`（`QUERY_PLANNER_ENABLED` / `QUERY_REWRITE_ENABLED` / `SEMANTIC_CACHE_ENABLED` / `LLM_FALLBACK_*` / `JWT_EXPIRE_MINUTES` 等均有默认值，可按需覆盖）。

### 2.4 启动后端

```bash
cd backend
uv sync                  # 安装依赖（首次）；需要 Celery 骨架时用 uv sync --extra ai
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
# ⚠️ Windows 下不要加 --reload（会 orphan python 进程占用 8000 端口）
```

首次启动 lifespan 自动执行：DB 建表 + 种子数据（默认账号、产品 SKU、Prompt 模板、RBAC）+ Milvus/Embedding/Reranker 预热 + **启动进程内知识库 worker**。注意：启动时不跑 RAG 健康巡检，巡检仅在观测接口被调用时按需触发。

### 2.5 启动前端

```bash
cd frontend
npm install              # 或 pnpm install
npm run dev              # 启动 Vite dev server → http://localhost:8090
```

前端通过 `frontend/.env.development` 的 `VITE_API_BASE=http://localhost:8000` 调用后端。

### 2.6 知识库异步灌库的运行方式（重要）

当前默认模式**不需要单独启动 worker 进程**：`main.py` lifespan 会在后端进程内启动一个 asyncio 轮询协程（每 2 秒扫描一次任务表），任务领取使用 `SELECT ... FOR UPDATE SKIP LOCKED`，并带 30s 心跳与 10 分钟僵死任务回收（最多重试 3 次）。多实例部署时同一任务不会被重复领取。

`app/tasks/worker.py` 中保留了 Celery 入口骨架（仅在安装 `ai` 可选依赖后可用），但当前没有任何进程以 Celery worker 方式运行，compose 中的 RabbitMQ 也无消费者。如需切换为独立 worker 部署，再执行：

```bash
cd backend
uv sync --extra ai
uv run celery -A app.tasks.worker worker --loglevel=info --pool=solo
# Windows 下需 --pool=solo 或 --pool=threads（prefork 不可用）
```

### 2.7 访问

| 入口 | 地址 | 默认账号 |
|------|------|---------|
| 前端 | http://localhost:8090 | `admin` / `123456`（种子账号，上线前必须改密）|
| 后端 API 文档（Swagger）| http://localhost:8000/docs | — |
| 后端健康检查 | http://localhost:8000/health | 静态返回，不探测依赖 |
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
│  Auth(JWT + 三级 RBAC) │ CORS │ ApiLog 审计 │ ExceptionHandler     │
│  （RateLimit 代码已实现但未注册，当前不生效）│ SSE Bridge            │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│       LangGraph StateGraph（五节点流水线 + RAG 旁路）              │
│                                                                 │
│  planner_agent ──┬── install_agent ──┬── quote_agent ── END       │
│                  │                    ├── clarify_agent ── END    │
│                  │                    └── END（纯评估）            │
│                  ├── quote_agent ── END  （快速路径，跳过评估）    │
│                  └── knowledge_agent ── END（RAG 独立旁路）       │
│                                                                 │
│  △ checkpoint 设计为 SQLite 持久化，运行中事件循环内初始化失败     │
│    会静默回退 InMemorySaver（重启丢状态，见 §4.5）                 │
│  ✔ 每节点 asyncio.wait_for 超时（30s / 45s / 15s）                │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│       Agent 内部（确定性引擎优先）                                 │
│  install_agent → variant_planner / install_rules → capacity_report │
│  quote_agent   → sku_matcher → quote_engine / quote_pdf → quote   │
│  knowledge_agent → retrieve(query_planner→rewrite→hybrid→RRF) →   │
│                    rerank(门控/早停) → generate（引用有效性校验）  │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│       基础设施（RAG 双路检索 + DB + 缓存 + 预留消息队列）           │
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
- 全图 `recursion_limit=25`，防止异常循环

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

> 选择 DAG 而非 Supervisor 的原因：本项目 4 种 canonical intent 到执行路径的映射是**确定且有限**的，不存在需要 LLM 临场判断"该调哪个专家"的场景。DAG 换来路由零幻觉、可逐节点加超时隔离、可配合 trace 穷举路径。仅当未来 Agent 数量增多且调度依赖上下文动态理解时，才考虑演进到 Supervisor。

### 3.3 意图路由（4 种 canonical intent）

`planner_agent` 先做意图识别（LLM 首选 + 规则兜底，置信度阈值 0.7；仅 `confidence < 0.7` 时规则复检），归一化后查表路由：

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
| **agent/nodes/** | RAG 节点：retrieve / rerank / generate（**无独立 groundedness 节点**，门控逻辑内置于 pipeline 与 generate）|
| **agent/services/** | slot_parser / sku_matcher / milvus_retriever / context_compact / standard_detector |
| **api/v1/** | 12 个 APIRouter、104 条路由：chat(SSE) / auth / quote / knowledge / product / rbac / rag_eval / rag_observability / prompts / dashboard / system / ticket |
| **core/** | config / database / security / rate_limit / sse / logging / rbac_service / redis / es / milvus / seed |
| **llm/** | langchain_llm（provider 工厂 + 主备熔断）/ embedding / prompt_manager |
| **rag/** | RAG pipeline：ingest / chunking / pipeline / fusion / **query_planner** / query_rewrite / reranker / semantic_cache / health + retrievers（vector / bm25）|
| **services/** | 确定性引擎：variant_planner / install_rules / quote_engine / quote_pdf / capacity_detail / iot_client（**当前为 mock 占位**）|
| **models/db/** | SQLAlchemy ORM（13 个模型文件，**28 张表**）|
| **models/schemas/** | Pydantic 请求/响应 schema |
| **eval/** | RAG/Agent 评测（gen_eval 生成评测集 / run_eval 跑评 / agent_eval / metrics）|
| **tasks/** | 异步灌库：worker（Celery 可选骨架）/ knowledge（进程内 worker 实际执行体）|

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
- 每阶段 `asyncio.wait_for` 超时保护（install/quote 30–45s，clarify 15s）。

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

所有方案均满足 `Σ(Nᵢ × Pᵢ × Kxᵢ) ≤ P_limit`，指标由同一公式推导，可追溯、零幻觉。方案内设备按 `(speed_priority, power_kw)` 排序：同 speed 组内功率升序，组间 fast → mixed → slow。

### 4.3 RAG 知识问答 Pipeline

`knowledge_agent` 独立旁路（retrieve → rerank → generate 三节点），不消费流水线字段。当前链路：

```
query
  → Semantic Cache 命中检查（Redis，精确 hash 匹配，TTL 3600s，SEMANTIC_CACHE_ENABLED 可关）
  → QueryPlanner（qwen3.7-text-mini：规则先提取 hard_tokens，LLM 判 query_type 并生成子问题/权重）
  → query_rewrite（生成 2-3 个变体，QUERY_REWRITE_ENABLED 可关；召回质量不达标时触发第二波扩检）
  → 并行检索：Milvus 向量 top-20 + ES BM25 top-20
  → 自适应去冗余：RRF 后按 parent 级 cosine > 0.8 去重，只留最高分块
  → 动态权重 RRF 融合（k=60；基础 向量0.6/BM25 0.4，
       precision_query 切 0.4/0.6，coverage_query 切 0.7/0.3）
  → pre-rerank 裁剪到 top-12
  → Rerank 精排（云端主/本地兜底/原序三级降级；hard_tokens 查询旁路 cross-encoder；
       top3 均 > 0.75 且满 6 对触发自适应早停；top1 < 0.25 门控拒答）
  → 保留 top-5 → 父块上下文展开（CONTEXT_MAX_CHARS=4000）
  → LLM generate（引用按文档聚合，最多 3 条；_validate_citation_effectiveness 校验引用有效性）
  → Semantic Cache 写入 → answer + citations
```

- **父子分块参数**：父块 800 token（存 MySQL，供上下文展开），子块 200 token、重叠率 0.2（向量化存 Milvus）；旧单层接口默认 500/50 仅作兼容。
- **拒答与降级**：实际生效的拒答门控是 cross-encoder top1 低于 `MIN_TOP1_SCORE=0.25`；向量检索异常时整体降级 BM25 兜底；模糊降级结果不强制拒答。注意 `RAG_RELEVANCE_THRESHOLD=0.5` 仍保留在 config 并经 `system.py` 配置接口暴露，但当前 RAG 链路已无引用、不参与实际判定（遗留配置，清理前勿当作生效阈值）。
- **Groundedness 说明**：早期版本曾有独立 groundedness 节点做 LLM 事实自证，当前线上链路已移除该节点，质量门控改为 pipeline 内 cross-encoder 门控 + generate 内引用有效性校验（硬数字引用校验只记录 trace，不拦截输出）。
- 检索到的父块完整文本会拼入生成 prompt，是 Chat token 的主要消耗来源。

### 4.4 SSE 流式协议

`POST /api/chat/stream` 返回 `text/event-stream`，`LangGraph.astream(stream_mode="updates")` 每个节点增量映射为事件，15 秒心跳保活：

| event | 触发 | 载荷 |
|-------|------|------|
| `start` | 流建立 | 会话与请求元信息 |
| `intent` | planner_agent 完成 | intent / confidence / source |
| `agent_trace` | 所有节点 | node / detail（含 duration_ms、status、error）/ ts |
| `artifact` | 各阶段结构化产物 | `type` 区分：`capacity_report` / `product_list` / `quote_card` / `clarify` |
| `token` | answer 生成 | 流式文本分块（当前为节点内切块模拟，非 LLM 真流式）|
| `retrieval_evidence` | 知识检索完成 | 召回/重排证据（仅 RAG）|
| `citations` | knowledge_agent | 引用来源（仅 RAG，最多 3 条）|
| `done` | 全链路结束 | 完整 trace；出错时发 `error` 事件并保留已生成内容 |

前端通过 `@microsoft/fetch-event-source` 接收并按 event 类型渲染。当前前端无断线自动重连，后端也不处理 `Last-Event-ID` 续推。

### 4.5 可靠性保障（含当前限制）

| 机制 | 实现现状 | 位置 |
|------|---------|------|
| **per-node 超时** | `asyncio.wait_for` 包每个 Agent 节点（30s / 45s / 15s），全图 recursion_limit=25 | graph.py |
| **CircuitBreaker（LLM）** | 主源连续失败 5 次 → 熔断冷却 60s，冷却期内直接走备源；30s 超时、重试 2 次 | langchain_llm.py |
| **主备源降级** | `LLM_FALLBACK_ENABLED`（默认开），备源 `qwen-plus` | config.py / langchain_llm.py |
| **Rerank 三级降级** | 阿里云 → 本地 bge-reranker-large → 原召回序 | reranker.py |
| **检索兜底** | 向量路异常时降级 BM25 单独召回 | pipeline.py |
| **Semantic Cache 降级** | Redis 不可用时自动禁用缓存，RAG 仍正常返回 | semantic_cache.py |
| **历史压缩** | ≥8 轮对话自动 LLM 摘要压缩（5s 超时，失败 warning 日志并降级为不压缩，不阻塞主流程）| context_compact.py |
| **限流** | ⚠️ `RateLimitMiddleware`（Redis 固定窗口 60 次/分 + 进程内滑动窗口降级）**已实现但未在 main.py 注册，当前不生效**；登录接口亦无限流 | rate_limit.py / main.py |
| **Checkpoint** | ⚠️ 设计为 AsyncSqliteSaver + WAL；但 graph 在请求的运行中事件循环内初始化，`run_until_complete` 失败后静默回退 `InMemorySaver`，**重启后流程状态丢失**，多轮上下文实际依赖 MySQL 最近 12 条消息 | graph.py |
| **健康检查** | ⚠️ `/health` 静态返回 ok 不探测依赖；`rag/health.py` 的定时循环 `loop()` 当前无调用方，仅观测接口按需触发 `run_and_cache()` | main.py / rag/health.py |
| **容器自愈** | compose 全服务 healthcheck + `restart: unless-stopped`，但探针指向静态 /health，无法识别依赖故障 | docker-compose.yml |

### 4.6 数据模型（MySQL 8.0，28 张表）

| 表（按域分组） | 说明 |
|----|------|
| sys_user / sys_role / sys_dept / sys_menu / sys_user_role / sys_role_menu 等 | JWT Auth + 三级 RBAC（`data_scope` 字段已定义但查询暂未使用）|
| chat_session / chat_message | 会话与历史消息（`agent_trace` JSON 存节点轨迹；消息保留 30 天、空会话 7 天，被动清理）|
| product / product_spec / install_item | SKU 数据源（含执行标准）与安装评估记录 |
| quote / quote_audit | 报价单（quote_no Q 开头，config JSON、pdf_url）与报价审计快照 |
| knowledge_doc / knowledge_category / knowledge_chunk 等 | 知识库文档、目录与父子分块 |
| rag_eval_sample / rag_eval_result / agent_eval_* | RAG 与 Agent 离线评测集、结果 |
| sys_api_log / dashboard_* | 接口审计日志（按键名脱敏）与运营统计 |
| sys_prompt | Prompt 版本管理（含未启用的 `gray_percent` 灰度字段）|
| ticket / ticket_comment 等 | 工单与评论 |
| ~~checkpoint（SQLite）~~ | 设计中的 LangGraph checkpoint 表，**当前运行时回退内存 saver，磁盘无库文件** |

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
    S->>P: planner_agent（槽位跨轮合并）
    P-->>S: intent=install_then_quote
    S->>I: install_agent（检测到已选方案 → 进入 quote）
    S->>Q: quote_agent
    Q->>Q: sku_matcher 匹配 + quote_engine 计算 + quote_pdf
    Q-->>S: artifact=quote_card + pdf_url
    S-->>U: SSE 流式报价单
```

> 注：上图中第二轮的状态延续当前依赖 MySQL 历史消息与槽位合并，而非 checkpoint 持久化（见 §4.5）。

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
    S->>P: planner_agent（历史消息重建 + slots 合并）
    →→→ 正常走流水线 →→→
```

---

## 六、后端目录结构

```
backend/
├── pyproject.toml          依赖清单（FastAPI · LangGraph · Pydantic · Milvus · ES · PyJWT；celery 在可选 ai 组）
├── .env                    环境变量（不入库，含 API Key）
├── Dockerfile              单 uvicorn 进程镜像
├── alembic/                数据库迁移（versions/ 当前为空，建表走 lifespan init_db）
├── tests/                  11 个测试文件、81 个用例（SQLite 隔离库）+ 前端 2 个 Vitest 文件
└── app/
    ├── main.py             lifespan（建表/种子/预热/启动进程内 worker）+ 静态 /health
    ├── core/               config · database · security · rate_limit · sse · logging
    │                         rbac_service · redis · es · milvus · seed · exceptions · response
    ├── models/
    │   ├── db/             13 个模型文件 / 28 张表：user · product · quote · knowledge · ticket
    │   │                     session · rbac · api_log · dashboard · prompt · install_item
    │   │                     quote_audit · rag_eval
    │   └── schemas/        auth · chat · quote · knowledge · ticket · system · common
    ├── api/v1/             12 个 APIRouter（prefix="/api"，104 条路由，详见 §七）
    ├── agent/
    │   ├── graph.py            LangGraph 多 Agent DAG 拓扑编译 + SSE Bridge + astream
    │   ├── state.py            AgentState TypedDict（含 LangGraph reducer 规则）
    │   ├── agents/             ⭐ 5 个 Agent
    │   │   ├── planner_agent.py    意图识别（LLM 首选 + 规则兜底）+ 槽位预提取
    │   │   ├── install_agent.py    Stage 1：槽位校验 + 容量评估 + 多型号混合方案
    │   │   ├── quote_agent.py      Stage 2/3：SKU 匹配 + 报价计算 + PDF
    │   │   ├── clarify_agent.py    槽位缺失追问
    │   │   └── knowledge_agent.py  RAG 旁路（retrieve → rerank → generate）
    │   ├── nodes/              RAG 节点：retrieve · rerank · generate
    │   └── services/           slot_parser · sku_matcher · milvus_retriever
    │                             context_compact · standard_detector
    ├── services/               确定性引擎
    │   ├── variant_planner.py      多方案生成（含多型号混合 + 利用率分档）
    │   ├── install_rules.py        单设备 N_max 计算 + P_limit 公式 + Kx 表
    │   ├── capacity_detail.py      计算明细公共格式化
    │   ├── quote_engine.py         SKU 匹配 + 整数分金额 + 服务费 + 税
    │   ├── quote_pdf.py            报价单 PDF 导出（落本地盘）
    │   └── iot_client.py           充电桩状态查询（mock 占位）
    ├── rag/                      RAG 管线（详见 §4.3）
    │   ├── chunking.py               父子分块（父 800 / 子 200 / 重叠 0.2）
    │   ├── query_planner.py          ⭐ 查询规划（query_type + 子问题权重）
    │   ├── query_rewrite.py          查询改写 + 扩检
    │   ├── pipeline.py               统一 retrieve 入口（动态 RRF / 去重 / 门控）
    │   ├── semantic_cache.py         热 query 缓存（Redis，当前为精确 hash，TTL 3600s）
    │   ├── retrievers/vector.py      Milvus 向量检索（top-20）
    │   ├── retrievers/bm25.py        ES BM25 检索（top-20）
    │   ├── fusion.py                 RRF 融合（k=60，权重按 query_type 动态切换）
    │   ├── reranker.py               云端 + 本地双后端 Rerank（早停/门控/降级）
    │   ├── ingest.py                 文档上传三库并行写入
    │   ├── mineru_parser.py          PDF/DOCX/XLSX 深度解析（默认关闭，降级 pypdf）
    │   ├── health.py                 RAG 健康巡检（按需触发）
    │   └── seed_knowledge.py         种子知识库
    ├── llm/                      LLM 适配层
    │   ├── langchain_llm.py          provider 工厂 + 主备降级 + CircuitBreaker
    │   ├── embedding.py              Embedding（本地 bge-m3 默认 / 云端百炼可选，1024 维）
    │   ├── prompt_manager.py         prompt 模板路由（DB 可配置、版本回滚）
    │   └── prompts/default.py        默认模板集
    ├── eval/                     RAG/Agent 评测：gen_eval / run_eval / agent_eval / metrics
    └── tasks/                    knowledge（进程内 worker 执行体）/ worker（Celery 可选骨架）
```

---

## 七、API 概览

所有路由前缀 `/api`（无独立版本号段），Swagger 文档：`http://localhost:8000/docs`（生产环境建议关闭）。104 条路由中 99 条携带登录鉴权依赖。

| 模块 | 方法 | 路径 | 说明 |
|------|------|------|------|
| **Auth** | POST | `/auth/login` | 登录获取 JWT（当前无失败锁定/限流）|
| **Chat** | POST | `/chat/stream` | **SSE 流式对话**（核心入口）|
| | GET/POST/DELETE | `/chat/sessions` | 会话 CRUD（按 user_id 隔离）|
| | POST | `/chat/feedback` | 回答反馈（点赞点踩，落消息字段）|
| **Quote** | POST | `/quote/generate` | 生成报价 |
| | GET | `/quote/list` · `/quote/{id}` | 报价列表/详情 |
| | GET | `/quote/{id}/export` | 导出 PDF |
| **Product** | GET | `/product/list` · `/product/{sku}` | 产品查询 |
| | POST/PUT/DELETE | `/product` | 产品管理 |
| | GET | `/product/install/list` | 可安装产品列表 |
| **Knowledge** | — | `/knowledge/categories` | 分类 CRUD |
| | POST | `/knowledge/docs/upload` | 文档上传（异步灌库，白名单 + 文件头校验，≤100MB）|
| | DELETE | `/knowledge/docs/batch-delete` | 批量删除 |
| **Ticket** | — | `/ticket` | 工单 CRUD / 分配 / 状态 / 评论（状态机 pending→processing→resolved→closed）|
| **Dashboard** | GET | `/dashboard/stats` | 运营统计 |
| **RAG 观测** | GET | `/rag-observability/overview` · `/stage-latency` · `/config-status` · `/health` 等 6 个接口 | RAG 链路质量监控（成功率/引用率/意图分布/p50-p95 阶段耗时/异常调用）|
| **System** | GET/PUT | `/system/config` · `/system/prompts` · `/system/users` · `/system/logs` | 系统配置（RAG 运行参数当前仅进程内生效，重启丢失）|
| **Prompts** | GET/POST | `/prompts` | Prompt 模板管理 + 版本切换/回滚 |
| **RBAC** | GET | `/rbac/me/{roles\|menus\|kb_perms}` 等 26 条 | 用户/角色/部门/菜单在线管理 |
| **RAG 评测** | POST | `/rag-eval/run` · `/history` · `/compare` 等 6 条 | RAG 与 Agent 离线评测（含 3 条免登录触发接口）|

---

## 八、测试与验证

### 确定性引擎单元测试

```bash
cd backend
uv run --group dev pytest tests/test_deterministic_engines.py -q --tb=short
```

覆盖：variant_planner 方案数 / 不超容 / 不超车位 / 数量公式正确性 / 高利用率方案存在 / 多型号混合方案（仅输出含全部指定型号的混合方案、覆盖不同利用率段）。后端共 11 个测试文件、81 个用例；2026-12-15 本地实跑确定性引擎 + 上下文压缩共 28 项全部通过。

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

### 前端单测

```bash
cd frontend
npm run test
```

当前包含 2 个 Vitest 文件：`markdown.test.ts`（消毒渲染）与 `chatCitations.test.ts`（引用解析）。

### 健康检查

```bash
curl http://localhost:8000/health
```

> ⚠️ 当前固定返回 `{"status":"ok"}`，**不探测** MySQL/Redis/Milvus/ES 的连通状态。依赖级巡检请调用 `/api/rag-observability/health`（需登录，按需触发 `rag/health.py` 的完整链路检查）。

---

## 九、常见问题与排障

| 现象 | 可能原因 | 处理 |
|------|---------|------|
| 后端启动报 8000 端口占用 | Windows 下旧 `--reload` 遗留 orphan 进程 | `netstat -ano \| findstr :8000` 找 PID，`Stop-Process -Id <PID>`，且勿用 `--reload` |
| RAG 回答无来源 / 检索为空 | Milvus 或 ES 未就绪 / 知识库未灌库 | 调 `/rag-observability/health` 看按需巡检结果；确认已上传文档并等待进程内 worker 灌库完成（任务表状态）|
| 阿里云 Token 消耗快 | Embedding（每次检索多次调用）+ Reranker（每次 RAG）+ QueryPlanner + DeepSeek 熔断时的备源 Chat | 不配置 `DASHSCOPE_API_KEY` 全走本地 bge-m3；可关 `QUERY_REWRITE_ENABLED` 减少变体数；查日志 `[LLM Circuit]` 是否频繁熔断 |
| "我填的 Key 不生效" | 环境变量优先级高于 config 默认值；或填错了 provider 对应的 Key | Chat 主源看 `DEEPSEEK_API_KEY`；Embedding/Rerank/备源看 `DASHSCOPE_API_KEY`；`/rag-observability/config-status` 可观测实际生效来源 |
| Semantic Cache 不命中 | 该缓存当前是**精确 hash 匹配**，换个问法不会命中；Redis 未连上时会自动禁用（日志 `cache disabled`）| 确认 `REDIS_URL=redis://localhost:6380/0` 可达；缓存禁用时 RAG 仍可用，仅无加速 |
| 长对话越来越慢 / token 涨 | 压缩调用失败会 warning 并降级为不压缩 | 查日志中 context_compact 的 warning；确认主源 LLM 可用（压缩功能 2026-12-15 复验正常）|
| 重启后端后多轮流程状态丢失 | checkpoint 在运行中事件循环内初始化失败，回退了 InMemorySaver（已知限制）| 多轮上下文仍可从 MySQL 最近 12 条消息恢复；彻底修复需将 saver 外置（见 PROJECT_REVIEW P2/M3）|
| 限流配置不生效 | `RateLimitMiddleware` 当前未在 main.py 注册（已知限制）| 需要防护时在 main.py 注册中间件，并将限流维度改为用户 ID + IP |
| 多型号需求只出了单型号方案 | 旧版本行为 | 确认运行的是最新代码（重启后端，勿用 `--reload`）|
| LangSmith 429 / trace 上传失败 | 手动开启 `LANGSMITH_TRACING=true` 后命中月配额 | 不影响功能；默认已是 `false`，不显式打开即可 |
| Celery 命令不可用 | Celery 在可选依赖组 `ai` 中，默认未安装 | `uv sync --extra ai` 后再执行；默认进程内 worker 模式不需要 Celery |

---

## 十、技术栈速查

| 类别 | 技术 | 版本 / 模型 |
|------|------|------|
| Web 框架 | FastAPI | ≥ 0.115（当前锁定 0.165.x）|
| ASGI | Uvicorn[standard] | ≥ 0.34 |
| 数据校验 | Pydantic + pydantic-settings | ≥ 2.10 / ≥ 2.7 |
| Agent 编排 | LangGraph（多 Agent DAG 协作）| 1.x |
| LLM 编排 | LangChain + langchain-community | 1.x |
| Chat 主源 / 备源 | DeepSeek / 阿里云百炼 | deepseek-chat / qwen-plus |
| Embedding | 本地 bge-m3（默认）/ 云端 qwen3.7-text-embedding-flash | 均为 1024 维 |
| Rerank | 云端 qwen3.7-text-rerank / 本地 bge-reranker-large | 双后端降级 |
| 查询规划 | 阿里云百炼轻量模型 | qwen3.7-text-mini |
| 向量库 | PyMilvus（standalone 2.5.3）| ≥ 2.5 |
| 全文检索 | Elasticsearch | 8.12.x |
| 缓存 | Redis | 7.2 |
| 异步任务 | 进程内 asyncio worker（默认）/ Celery + RabbitMQ（可选骨架）| — |
| 数据库 | MySQL 8.0（asyncmy）| — |
| 对象存储 | MinIO（Milvus 后端；业务附件待接入）| — |
| 认证 | PyJWT（HS256，120min）| ≥ 2.9，bcrypt 密码哈希 |
| 观测 | 自建 rag-observability 看板；LangSmith/Langfuse 默认关闭 | — |
| 前端 | Vue 3 + Vite + TypeScript + Element Plus + ECharts | Vue 3.5.x / Vite 5.4.x |
| 前端安全 | DOMPurify 白名单消毒 | — |
