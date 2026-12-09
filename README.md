# 奥能充电桩 — 智能运维后台

> 项目定位：**充电桩销售 + 运维一体化平台**
> Agent 架构：**三段式确定性流水线**（容量评估 → 产品选型 → 报价生成）+ RAG 知识问答旁路
> RAG 端到端耗时：`pipeline.retrieve` **0.4–2.0s**，全链路（含 LLM 生成）**3–5s**
> 确定性引擎耗时：variant_planner / install_rules / quote_engine **均 < 50ms**，零幻觉

---

## 一、技术栈全景

### 1.1 后端（Python 3.11 + FastAPI + LangGraph）

| 层次 | 组件 | 选型理由 |
|------|------|---------|
| **Web 框架** | FastAPI | async-first、自动 OpenAPI schema、Pydantic 校验、高性能 |
| **ASGI Server** | Uvicorn | 支持 asyncio workers、SSE 长连接、生产级稳定 |
| **ORM** | SQLAlchemy 2.x + asyncmy | async 模式原生支持、MySQL 8.0 连接池 |
| **Agent 编排** | LangGraph | 显式状态图、conditional edges、checkpoint 持久化；三段式流水线用 6 节点 + 3 条件边实现 |
| **LLM SDK** | LangChain + OpenAI SDK | 多 provider 切换、ChatModel 统一接口、callback tracing |
| **RAG 检索** | Milvus + Elasticsearch | 向量 + BM25 6 路 hybrid_retrieval、query_rewrite 3 变体、RRF 融合 |
| **Rerank** | 阿里云 Cross-Encoder | 细粒度语义匹配、三层阈值体系 |
| **缓存** | Redis 7.2 | LLM 意图分类缓存（30s）、RateLimit、Semantic Cache（热 query rerank 结果）|
| **向量存储依赖** | etcd + MinIO | Milvus 元数据存储 + 对象存储后端 |
| **任务队列** | Celery + RabbitMQ | 知识库异步灌库、PDF 解析、Embedding 计算 |
| **JWT** | PyJWT | access_token（30min）+ refresh_token（7d）、RSA 签名 |
| **可观测** | LangSmith | 全自动 LangGraph trace + LangChain callback 零侵入接入 |

### 1.2 前端（Vue 3 + Vite + TypeScript）

| 组件 | 选型理由 |
|------|---------|
| **框架** | Vue 3 (Composition API) — 生态成熟、Pinia store 适合会话状态管理 |
| **构建** | Vite — HMR 极快、代理配置简洁、多环境支持 |
| **UI 库** | Element Plus — 企业级组件丰富、表格/表单/弹窗等场景覆盖全 |
| **状态管理** | Pinia — DevTools 友好、TypeScript 完整支持、模块化 store |
| **HTTP** | Axios — 拦截器统一处理 auth/error/token-refresh |

### 1.3 基础设施

| 服务 | 端口 | 说明 |
|------|------|------|
| MySQL 8.0 | 3307 | 主 DB（用户/会话/报价/产品/RAG 评估集/RBAC） |
| Redis 7.2 | 6380 | 意图分类缓存 + RateLimit + Semantic Cache |
| RabbitMQ 3.12 | 5673 | Celery broker（知识库异步灌库） |
| Milvus 2.5.3 | 19531 | 向量数据库（knowledge chunk embedding 存储与检索） |
| Elasticsearch 8.12.2 | 9200 | BM25 关键词检索 |
| etcd 3.5.5 | 2379 | Milvus 元数据存储 |
| MinIO | 9002 | Milvus 对象存储后端 |

### 1.4 LLM Provider

| 角色 | Provider | Model | 用途 |
|------|----------|-------|------|
| 主 LLM | 阿里云百炼 | qwen-plus | 意图分类、槽位提取、RAG answer、prompt 模板 |
| 备 LLM | DeepSeek | deepseek-chat | 主源 RateLimit/Timeout/AuthError 自动切换（详见 3.7 CircuitBreaker）|
| Embedding | 阿里云百炼 | bge-large-zh-v1.5 | 知识库 chunk 向量化、query rewrite、本地 fallback |
| Rerank | 阿里云 | qwen3.7-text-rerank | Top-K 粗排后精细排序 |

---

## 二、分层架构设计

### 2.1 整体分层

```
┌─────────────────────────────────────────────────────────────────┐
│                     前端 SPA (Vue 3)                            │
│  Chat 页 │ Quote 管理 │ 产品 │ 知识库 │ 系统管理 │ RAG 评测      │
└──────────────────────┬──────────────────────────────────────────┘
                       │ HTTP REST + SSE 流式
┌──────────────────────▼──────────────────────────────────────────┐
│              API Gateway (FastAPI + 中间件层)                     │
│  Auth(JWT 三级 RBAC) │ RateLimit │ Cors │ ExceptionHandler       │
│  LangSmith trace │ SSE Bridge                                    │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│       LangGraph StateGraph（三段式流水线 + RAG 旁路）              │
│                                                                 │
│  resolve_intent ──┬── agent_knowledge ── END                    │
│                   │                    ↑ knowledge_qa           │
│                   ├── capacity_node ──┬── END   ← install      │
│                   │                   │                          │
│                   │                   └── sku_node ──┬── quote_node ── END
│                   │                                  │              ↑ install_then_quote
│                   │                                  └── clarify_node / END
│                   │
│                   └── sku_node ──┬── quote_node ── END  ← quote（快速路径，跳 capacity）
│                                  └── END                        │
│                                                                 │
│  ✔ checkpoint 持久化 │ ✔ 每节点 asyncio.wait_for 超时保护           │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│       Stage 节点 + 服务层（确定性引擎优先 · 三段式流水线）            │
│                                                                 │
│  Stage 1 capacity_node    → variant_planner / install_rules     │
│                              · evaluate_capacity                │
│                              · generate_variant_plans           │
│                              → capacity_report artifact         │
│                                                                 │
│  Stage 2 sku_node          → sku_matcher                        │
│                              · 按功率分档匹配 DB SKU             │
│                              → product_list artifact            │
│                                                                 │
│  Stage 3 quote_node        → quote_engine / quote_pdf           │
│                              · calc_quote                       │
│                              · generate_quote_pdf               │
│                              → quote_card artifact              │
│                                                                 │
│  clarify_node              → 槽位缺失追问（missing_slots）        │
│  KnowledgeAgent            → RAG 旁路独立运行                    │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│       基础设施（RAG 双路检索 + DB + 缓存 + 任务队列）                │
│  Milvus │ Elasticsearch │ MySQL │ Redis │ MinIO │ etcd │ RMQ     │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 后端模块结构（`backend/app/`）

| 目录 | 文件数 | 职责 |
|------|--------|------|
| **agent/** | ~18 | LangGraph 编排核心：graph + state + nodes（Stage 节点）+ agents（KnowledgeAgent）+ services + tools |
| **agent/nodes/** | 8 | LangGraph 节点：resolve_intent / supervisor（纯路由）/ sub_agents（agent_knowledge_node）/ stage_capacity / stage_sku / stage_quote / stage_clarify + RAG retrieve / rerank / groundedness / generate |
| **agent/agents/** | 1 | KnowledgeAgent |
| **agent/services/** | 4 | slot_parser（normalize_intent）/ sku_matcher / milvus_retriever / context_compact |
| **agent/tools/** | 4 | quote / install / product / device |
| **api/v1/** | 12 | REST API 路由：chat(SSE) / auth / quote / knowledge / product / rbac / rag_eval / rag_observability / prompts / dashboard / system / ticket |
| **core/** | 18 | config（含 QUERY_REWRITE_ENABLED / SEMANTIC_CACHE_ENABLED）/ database / security / rate_limit / sse / logging / rbac_service |
| **llm/** | 3 + prompts | langchain_llm（provider 工厂 + CircuitBreaker 熔断）/ embedding / prompt_manager |
| **rag/** | 10 + retrievers | RAG pipeline：ingest / chunking / pipeline（Semantic Cache 接入）/ fusion / query_rewrite / reranker / health / semantic_cache |
| **models/db/** | 14 | SQLAlchemy ORM |
| **models/schemas/** | 7 | Pydantic schema |
| **services/** | 6 | 确定性引擎：variant_planner / install_rules / quote_engine / quote_pdf / capacity_detail / iot_client |
| **eval/** | 3 | RAG 评测 |
| **tasks/** | 2 | Celery 任务 |

---

## 三、核心架构要素详解

### 3.1 LangGraph 拓扑（三段式流水线）

```
START ──→ resolve_intent_node ──┬── agent_knowledge ──── END   knowledge_qa（独立旁路）
                                │
                                ├── capacity_node ──┬── END   install（纯评估，不进 sku/quote）
                                │                   │
                                │                   └── sku_node ──┬── quote_node ── END
                                │                                  │   install_then_quote（完整三段式）
                                │                                  ├── clarify_node → END
                                │                                  └── END
                                │
                                └── sku_node ──┬── quote_node ── END   quote（快速路径，跳过 capacity）
                                                └── END
```

- **resolve_intent → 条件边 route_to_agent**：4 种 canonical intent 查表返回，supervisor.py 纯只读
- **capacity_node → 条件边 _capacity_next**：missing_slots→clarify、intent=install→END、intent=install_then_quote→sku_node
- **sku_node → 条件边 _sku_next**：selected_skus 存在→quote_node，否则 END（等 Round 2 用户选）
- **quote_node / agent_knowledge / clarify_node → 固定边 END**

### 3.2 意图路由（4 种 canonical intent）

#### Layer 1：resolve_intent_node — 意图识别链

| 级 | 来源 | 触发条件 | 产出 canonical intent |
|----|------|---------|----------------------|
| **1. LLM 首选** | `llm_intent_classify_with_history()` | 所有请求（百炼 qwen-plus，30s Redis 缓存，fallback DeepSeek）→ `normalize_intent` 归一化 | 4 种 canonical 之一 |
| **2. rule intent 兜底** | `_light_fast_rule(query)` | LLM confidence < 0.7 或 intent==unknown → 也走 `normalize_intent` 归一化 | 4 种 canonical 之一 |

#### Layer 2：route_to_agent — 纯只读条件边

supervisor.py `_ROUTING` 表：

| canonical intent | LangGraph 首个节点 | 后续路径 | 说明 |
|------------------|-------------------|----------|------|
| `knowledge_qa` | `agent_knowledge` | END | 独立 RAG 旁路，不进三段式 |
| `install` | `capacity_node` | capacity_node → **END** | 纯容量评估，不进 sku/quote |
| `quote` | `sku_node` | sku_node → quote_node | 快速路径：用户已知 SKU/型号，跳过 Stage 1 |
| `install_then_quote` | `capacity_node` | capacity_node → sku_node → quote_node | 完整三段式：容量评估 → 选型号 → 报价 |

#### normalize_intent 映射（`_NORMALIZE_MAP` dict lookup）

| canonical | 覆盖的细粒度 intent |
|-----------|--------------------|
| `knowledge_qa` | knowledge_qa / unknown |
| `install` | install / install_eval / device_status |
| `quote` | quote / quote_recommend / generate_quote / quote_history / modify_quote / batch_quote / recommend_product |
| `install_then_quote` | install_then_quote / quote_with_install / variant_plans / variant_plans_then_quote |

### 3.3 Agent 内部实现

#### Stage 1：capacity_node（三段式流水线 · 容量评估）

| 能力 | 说明 |
|------|------|
| 槽位校验 | 必需槽位 transformer_kva / parking_spots / Pother 等缺失 → state.missing_slots 写入 → LangGraph 条件边路由 clarify_node |
| 确定性计算 | `install_rules.evaluate_capacity`（单设备）+ `variant_planner.generate_variant_plans`（多方案） |
| 报告构建 | `capacity_detail.build_p_limit_lines` / `build_capacity_detail_lines` |
| 产出 | `state.capacity_report`（标准化 dict）+ `artifact(type=capacity_report)` + 自然语言 answer |
| 超时 | `asyncio.wait_for(timeout=20)` 包 variant_planner，`timeout=10` 包 install_rules |

#### Stage 2：sku_node（三段式流水线 · 产品选型）

| 能力 | 说明 |
|------|------|
| 显式 SKU 快速路径 | query 含 `SKU-XXX × N` 格式 → `_extract_explicit_skus` 正则提取 → state.selected_skus 直接写 → 跳过 capacity |
| 功率分档匹配 | 从 capacity_report.n_max_by_category 读数量 → 按 AC/DC 分档 → sku_matcher.match_products_with_recommend |
| 产出 | `state.sku_list`（按品类分组）+ `artifact(type=product_list)` |
| 匹配兜底 | 0 款时给推荐建议；SKU 配置错误时降级 |

#### Stage 3：quote_node（三段式流水线 · 报价生成）

| 能力 | 说明 |
|------|------|
| selected_skus 读取 | Round 2 用户确认的 SKU + qty；无显式 SKU 时从 sku_list 默认取第一档第一种 |
| 报价计算 | `quote_engine.calc_quote`（SKU 三级匹配 + 整数分金额 + 服务费 + 税） |
| PDF 生成 | `quote_pdf.generate_quote_pdf` → 存到 `./storage/quotes/` |
| 产出 | `artifact(type=quote_card)` + 自然语言 answer（含报价单号 + 金额 + PDF 路径） |

#### clarify_node · 槽位缺失追问

把 capacity_node 产出的 missing_slots 转成自然语言追问，emit `artifact(type=clarify)` 让前端渲染追问框。

#### KnowledgeAgent（独立 RAG 旁路）

- query_rewrite → hybrid_retrieval → rerank → groundedness → generate
- 完全不进入三段式流水线，不消费 capacity_report / sku_list / selected_skus 字段

### 3.4 状态流转（AgentState）

**LangGraph reducer 规则**：
- 默认覆盖更新（`operator.setitem`）：intent / slots / capacity_report / sku_list / selected_skus 等
- 累加更新（`operator.add`）：trace / history（Annotated reducer 自动追加）

| 分组 | 字段 | 写入者 |
|------|------|--------|
| 输入 | query / session_id / user_id | LangGraph initial |
| 意图识别 | intent / intent_confidence / intent_detail | **resolve_intent_node（全部通过返回 dict 写入）** |
| 槽位 | slots / missing_slots | resolve_intent_node（预提取） + capacity_node（校验后补齐） |
| Stage 1 输出 | capacity_report | capacity_node（确定性计算结果） |
| Stage 2 输出 | sku_list | sku_node（DB SKU 匹配结果） |
| Stage 3 输入 | selected_skus | sku_node（显式 SKU 快速路径）/ 前端 Round 2 用户确认后回填 |
| 结构化产物 | artifact | 各 Stage emit（capacity_report / product_list / quote_card / clarify） |
| 生成 | answer / citations | 各 Stage generate；citations 仅 KnowledgeAgent 有 |
| 执行链路 | trace | LangGraph reducer 自动累加 |

### 3.5 SSE 桥接（LangGraph → 前端）

LangGraph `astream(state, stream_mode="updates")` → 每个 dict 是单节点 state 增量 → `_format_sse` 映射成 6 种 event：
- `intent`（resolve_intent 产出：intent / confidence / source）
- `artifact`（结构化产物，type 字段区分：**capacity_report / product_list / quote_card / clarify**）
- `token`（answer 流式分块，4 字符一块 yield）
- `agent_trace`（所有节点：node / detail / ts）
- `citations`（仅 KnowledgeAgent 有）
- `done`（完成标记 + 完整 trace）

### 3.6 RAG Pipeline（双路 hybrid_retrieval）

```
query
  → Semantic Cache 命中检查（Redis，TTL 3600s，settings.SEMANTIC_CACHE_ENABLED 可关）
  → query_rewrite（3 变体，settings.QUERY_REWRITE_ENABLED 可关）
  → [Milvus top-20 × 3, ES BM25 top-20 × 3] 并行(asyncio.gather)
  → RRF 融合(k=60) → Cross-Encoder rerank(top-5) → 三层阈值过滤
  → Groundedness 自证
  → Semantic Cache 写入（top-5 chunks）
  → LLM generate → answer + citations
```

### 3.7 确定性引擎

三个场景跳过 LLM，纯 Python 数学引擎（<50ms、零幻觉）：

| 引擎 | 核心数学 | 产出 |
|------|---------|------|
| variant_planner | `P_limit = S×0.75×0.95-Pother` → `N_max=floor(P_limit/(P×Kx))` → `quantity=min(N_max, parking_spots)` | 多方案 A-F + 推荐打分 + 完整计算过程 |
| install_rules | 同上（单场景单功率） | N_max 数字 + 完整计算过程 |
| quote_engine | SKU 三级匹配 + 整数分金额 + 服务费 + 税 | 报价单 artifact + PDF |

### 3.8 LangGraph 可靠性保障

| 机制 | 实现 | 位置 |
|------|------|------|
| **Checkpoint 持久化** | AsyncSqliteSaver + WAL + synchronous=NORMAL | main.py lifespan 初始化 + graph.py fallback |
| **per-node 超时** | `asyncio.wait_for(timeout=20/15/10)` 包 Stage 节点；agent_knowledge 也做 30s wait_for | stage_*.py + sub_agents.py |
| **history 自动累加** | resolve_intent 追加 user message，Stage 节点追加 assistant message → LangGraph Annotated reducer `operator.add` | LangGraph reducer 自动合并 |
| **CircuitBreaker（LLM）** | 主源连续 5 次失败 → 熔断 60s，冷却期内跳过主源直接走备源 | langchain_llm.py |
| **RateLimit 周期性重连** | 启动 ping + 每 60s 重连检测，Redis 恢复自动切回分布式模式 | rate_limit.py |
| **Context Window Compaction** | ≥8 轮对话自动压缩旧段成 200 字摘要（LLM + 5s timeout 静默降级）| context_compact.py → resolve_intent 接入 |
| **Semantic Cache（RAG）** | Redis 热 query rerank 结果缓存，TTL 3600s，命中率 15-25%，命中时 0ms 返回 | pipeline.retrieve try_get/try_put |

### 3.9 数据模型（MySQL 8.0）

| 表 | 核心字段 | 说明 |
|----|---------|------|
| sys_user | id, username, password_hash, role | JWT Auth |
| chat_session | id, session_id, user_id, title | LangGraph checkpoint thread_id 对应 |
| chat_message | id, session_id, role, content, created_at | 历史消息持久化 |
| product | id, sku, name, price, power_kw, category, brand | SKU 三级匹配数据源 |
| quote | id, quote_no(Q开头), customer_name, total_amount, config(JSON), pdf_url, status | 报价单 |
| knowledge_doc | id, doc_name, content, version, doc_id(UUID) | 知识库文档 |
| rag_eval_sample | id, query, ground_truth_context, answer_key_facts | 50 条 RAG 评测集 |
| checkpoint（SQLite） | thread_id, run_id, state_json | LangGraph AsyncSqliteSaver WAL |

---

## 四、典型运行时序

### 场景 A：完整三段式（install_then_quote — 小区规划方案 + 报价）

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户
    participant S as LangGraph
    participant RI as resolve_intent
    participant C as capacity_node
    participant VP as variant_planner
    participant SK as sku_node
    participant Q as quote_node
    U->>S: 小区规划 20 车位，1500kVA，选方案再报价
    S->>RI: resolve_intent_node(query, history)
    RI-->>S: intent=install_then_quote<br/>slots={kVA:1500, spots:20}
    S->>C: capacity_node
    C->>VP: generate_variant_plans(kVA=1500, spots=20, ...)
    VP-->>C: variants=[A..D 4套方案] + summary
    C-->>S: artifact=capacity_report<br/>n_max_by_category={AC:20}
    S->>SK: sku_node
    SK->>SKU: match_products_with_recommend(按 AC 档匹配)
    SKU-->>SK: [{sku:"AN-ACE1-H7K-W", qty:20}, ...]
    SK-->>S: artifact=product_list → 前端渲染让用户选
    U->>S: （Round 2）按方案 A 给我报价
    S->>RI: resolve_intent_node（checkpoint 恢复 capacity_report）
    RI-->>S: intent=install_then_quote
    S->>SK: sku_node（检测到 selected_skus 或默认方案 A）
    S->>Q: quote_node
    Q->>QE: calc_quote(selected_skus + kVA + slots)
    QE-->>Q: amount=¥299,400
    Q->>QP: generate_quote_pdf(view)
    Q-->>S: artifact=quote_card + pdf_url
    S-->>U: SSE 流式报价单
```

### 场景 B：纯容量评估（install — 仅算，不报价）

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户
    participant S as LangGraph
    participant RI as resolve_intent
    participant C as capacity_node
    U->>S: 园区 30 车位，变压器 2000kVA，能装多少 7kW 交流桩
    S->>RI: resolve_intent_node
    RI-->>S: intent=install<br/>slots={kVA:2000, spots:30, device_power_kw:7}
    S->>C: capacity_node
    C->>IR: evaluate_capacity(params)
    IR-->>C: N_max=24台 + 完整计算过程
    C-->>S: artifact=capacity_report + answer
    Note over S: _capacity_next 检测 intent=install → 直接 END
    S-->>U: SSE 流式容量评估结果
```

### 场景 C：快速报价（quote — 用户已知 SKU/型号）

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户
    participant S as LangGraph
    participant RI as resolve_intent
    participant SK as sku_node
    participant Q as quote_node
    U->>S: DC-30KW-STD × 3, DC-60KW-PRO × 2 报价
    S->>RI: resolve_intent_node
    RI-->>S: intent=quote
    Note over S: route_to_agent → sku_node（跳过 capacity_node）
    S->>SK: sku_node
    SK->>SK: _extract_explicit_skus → [{sku:"DC-30KW-STD",qty:3},{sku:"DC-60KW-PRO",qty:2}]
    SK-->>S: selected_skus=[...] → 自动进 quote_node
    S->>Q: quote_node
    Q->>QE: calc_quote(selected_skus)
    QE-->>Q: amount=¥xx,xxx
    Q->>QP: generate_quote_pdf(view)
    Q-->>S: artifact=quote_card + pdf_url
    S-->>U: SSE 流式报价单
```

### 场景 D：槽位缺失追问（clarify_node）

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户
    participant S as LangGraph
    participant RI as resolve_intent
    participant C as capacity_node
    participant CL as clarify_node
    U->>S: 我想装充电桩，报个价
    S->>RI: resolve_intent_node
    RI-->>S: intent=quote<br/>slots={}
    Note over S: quote 快速路径 → sku_node → 无 SKU/容量 → missing_slots
    S->>CL: clarify_node
    CL-->>S: artifact=clarify<br/>question="还需要补充：变压器容量（kVA）、桩功率（kW）"
    S-->>U: SSE 追问 + 用户补齐
    U->>S: （Round 2）变压器 2000kVA，30kW 直流桩
    S->>RI: resolve_intent_node（checkpoint 恢复 + slots 合并）
    →→→ 正常走三段式流水线 →→→
```

---

## 五、后端目录结构

```
backend/
├── pyproject.toml          FastAPI 0.115 · LangGraph 0.2+ · Pydantic 2.10+ · Milvus 2.5+ · ES 8.12 · Redis 5+ · Celery 5.4+ · PyJWT 2.9+
├── alembic/                数据库迁移
├── tests/                  test_deterministic_engines.py 25 passed + LangGraph 端到端测试
└── app/
    ├── main.py             lifespan 启动（SQLiteSaver checkpoint + 预编译 graph）
    ├── core/               config · database · security · rate_limit · sse · logging · rbac_service · redis · es · milvus · exceptions · response
    ├── models/
    │   ├── db/             user · product · quote · knowledge · ticket · session · rbac · api_log · dashboard · prompt · install_item · quote_audit · rag_eval
    │   └── schemas/        auth · chat · quote · knowledge · ticket · system · common
    ├── api/v1/             12 个 APIRouter（prefix="/api"）
    │   ├── chat.py            POST /chat/stream（SSE LangGraph）· /sessions CRUD · feedback
    │   ├── quote.py           POST /quote/generate · POST /quote/agent-save · GET /quote/list · /quote/{id} · /quote/{id}/export PDF
    │   ├── product.py         GET /product/list · /product/{sku} · /product/install/list · POST/PUT/DELETE · /product/export/all · /product/import
    │   ├── knowledge.py       /knowledge/categories CRUD · /docs/upload · /docs/{id}/chunk · /docs/batch-delete
    │   ├── ticket.py          工单 CRUD · 分配 · 状态变更 · 评论 · 附件
    │   ├── dashboard.py       GET /dashboard/stats
    │   ├── rag_observability  GET /rag-observability/overview · stage-latency · config-status · health · knowledge-jobs
    │   ├── system.py          GET /system/config · prompts · /users · /logs
    │   ├── prompts.py         GET /prompts · 版本管理 · activate
    │   ├── rbac.py            GET /rbac/me/{roles|menus|kb_perms}
    │   └── rag_eval.py        POST /rag-eval/run · /history · /compare
    ├── agent/
    │   ├── graph.py              LangGraph 三段式流水线编译 + SSE Bridge + ASTream
    │   ├── state.py              AgentState TypedDict（含 LangGraph reducer）
    │   ├── nodes/                LangGraph 节点
    │   │   ├── resolve_intent.py      意图识别：LLM 首选 + rule 兜底 + 预提取槽位
    │   │   ├── supervisor.py          route_to_agent 纯查表
    │   │   ├── stage_capacity.py      ⭐ Stage 1：槽位校验 + 确定性容量计算 + capacity_report artifact
    │   │   ├── stage_sku.py           ⭐ Stage 2：SKU 按功率分档匹配 + 显式 SKU 快速路径
    │   │   ├── stage_quote.py         ⭐ Stage 3：报价计算 + PDF 生成 + quote_card artifact
    │   │   ├── stage_clarify.py       ⭐ 槽位缺失追问节点
    │   │   ├── sub_agents.py          agent_knowledge_node + 30s wait_for
    │   │   ├── retrieve.py · rerank.py · groundedness.py · generate.py  RAG 节点
    │   │   └── __init__.py
    │   ├── agents/
    │   │   └── knowledge_agent.py     RAG 旁路独立运行
    │   ├── services/
    │   │   ├── slot_parser.py         槽位解析 regex + normalize_intent
    │   │   ├── sku_matcher.py         SKU 类别名翻译 + 功率 regex
    │   │   ├── milvus_retriever.py    Agent 层 Milvus 检索
    │   │   └── context_compact.py     长对话自动压缩（≥8 轮触发）
    │   └── tools/                     @_register 装饰器注册
    │       ├── product.py             query_product
    │       ├── device.py              query_device_status（mock）
    │       ├── install.py             install_evaluate
    │       ├── quote.py               generate_quote / modify_quote / query_quote_history / generate_batch_quotes
    │       └── __init__.py            _REGISTRY + dispatch() 白名单调度
    ├── services/                      业务 Service 层（确定性引擎）
    │   ├── variant_planner.py          多方案 A-F + 推荐打分 + 完整计算过程
    │   ├── install_rules.py            N_max 单场景计算 + P_limit 公式
    │   ├── capacity_detail.py          公共格式化（build_p_limit_lines / build_capacity_detail_lines / build_variant_plans_lines）
    │   ├── quote_engine.py             SKU 匹配 + 整数分金额 + 服务费 + 税
    │   ├── quote_pdf.py                PDF 导出
    │   ├── iot_client.py               充电桩状态查询
    │   └── __init__.py
    ├── rag/                           RAG 管线（详见 §3.6）
    │   ├── chunking.py                 父子分块（QA 编号边界优先）
    │   ├── query_rewrite.py            DeepSeek → 3 变体 + Redis 缓存
    │   ├── pipeline.py                 统一入口 retrieve()
    │   ├── semantic_cache.py           热 query rerank 结果缓存（Redis，TTL 3600s）
    │   ├── retrievers/
    │   │   ├── vector.py               Milvus COSINE top-20
    │   │   └── bm25.py                 ES BM25 top-20
    │   ├── fusion.py                   RRF 融合（k=60）
    │   ├── reranker.py                 Cross-Encoder → top-5
    │   ├── ingest.py                   文档上传三库并行写入
    │   ├── mineru_parser.py            PDF/DOCX/XLSX 解析
    │   ├── health.py                   RAG 健康检查
    │   └── seed_knowledge.py            种子知识库
    ├── llm/                            LLM 适配层
    │   ├── langchain_llm.py            provider 工厂 + 主备降级 + CircuitBreaker
    │   ├── embedding.py                 bge-large-zh-v1.5 1024 维
    │   ├── prompt_manager.py           prompt 模板路由
    │   └── prompts/default.py          默认模板集
    ├── eval/                           RAG 评测（run_eval / gen_eval / metrics）
    └── tasks/                          Celery 任务（worker / knowledge）
```

---

## 六、运行与部署

### 本地开发

```bash
# 后端
cd backend
uv sync
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
# ⚠️ Windows 不要用 --reload（会 orphan python 进程占用 8000）

# 测试
uv run pytest tests/test_deterministic_engines.py -q --tb=no
```

### LangGraph 端到端验证

```bash
cd backend
uv run python -c "
from app.agent.graph import build_compiled_graph
g = build_compiled_graph(use_checkpoint=False)
print('Nodes:', list(g.nodes))
# 跑 4 种 intent 全链路
tests = [
  ('knowledge',         '充电桩有哪些保护功能'),
  ('install',            '园区 30 车位，变压器 2000kVA，能装多少 7kW'),
  ('quote',              'DC-30KW-STD × 3 报价'),
  ('install_then_quote', '小区规划 20 车位，1500kVA，选方案再报价'),
]
"
```

### Docker Compose

启动 Milvus / Elasticsearch / Redis / RabbitMQ / MinIO + 后端服务（参考根目录 compose.yaml）。ES 首次启动后执行初始化。

---

## 七、技术栈速查

| 类别 | 技术 | 版本 |
|------|------|------|
| Web 框架 | FastAPI | ≥ 0.115 |
| ASGI | Uvicorn[standard] | ≥ 0.34 |
| 数据校验 | Pydantic + pydantic-settings | ≥ 2.10 / ≥ 2.7 |
| Agent | LangGraph（三段式流水线） | ≥ 0.2 |
| LLM 编排 | LangChain + langchain-community | ≥ 0.3 |
| 向量库 | PyMilvus | ≥ 2.5 |
| 全文检索 | Elasticsearch | 8.12.x |
| 缓存 | Redis | ≥ 5 |
| 异步队列 | Celery + RabbitMQ | ≥ 5.4 |
| 数据库 | MySQL 8.0 | — |
| 对象存储 | MinIO | — |
| 认证 | PyJWT | ≥ 2.9 |
| 观测 | LangSmith（全自动 trace）| — |
| 代码质量 | pyflakes（零告警）| — |
