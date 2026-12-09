# 奥能充电桩智能助手面试题库 

> 全部基于本项目实际实现，覆盖 RAG 专题 × 22、Agent 专题 × 26、综合场景 × 10。

---

## 一、项目介绍

### 1.1 项目背景与业务定位

**奥能充电桩智能助手**是充电桩厂商的**销售 + 运维一体化 AI Agent 平台**。面向 B 端客户（小区物业、商业综合体、工业园区的采购/运维人员），核心解决三个业务痛点：

- **报价慢**：客户说"10000kVA 变压器装多少台 120kW 桩要多少钱"，传统销售要半小时算容量评估、查 SKU、填报价单，Agent **秒级返回 5 套方案 + 报价单 + PDF 导出**
- **运维重**：售后每天接几十通"我的桩离线了""充电卡刷不上"的电话，Agent 通过 IoT 接口查状态 + RAG 知识库回答故障排查手册，**80% 常见问题自助解决**
- **知识散**：产品画册 PDF、安装手册、变压器选型规范分散在 7 份文档里，销售打电话时要翻 3 本手册拼答案，**RAG 双路检索准确率 98%**

### 1.2 核心业务模块

| 模块 | 业务 | 后端 API |
|------|------|---------|
| **智能对话** | LangGraph 多 Agent 编排，意图识别 → 路由 → 执行 → SSE 流式输出 | `POST /chat/stream`（SSE）|
| **安装评估** | 确定性容量引擎 `P_limit = S×0.75×0.95 - Pother` → N_max → 推荐方案 | `intent=install` |
| **方案规划** | 5 套梯度化方案（A-F）+ 混合功率平衡 + 推荐打分 | `intent=variant_plans` |
| **报价生成** | SKU 三级匹配 + 整数分金额 + PDF 导出 + /quote/agent-save 持久化 | `intent=quote` |
| **知识库问答** | Milvus 向量 + ES BM25 双路检索 + Cross-Encoder rerank + Groundedness 自证 | `intent=knowledge_qa` |
| **产品管理** | SKU CRUD + 类别（直流桩/交流桩/功率柜/电表柜/施工包）| `/api/v1/product/*` |
| **报价单管理** | 列表 / 详情 / PDF 导出 / 状态流转（preview → confirmed → sent）| `/api/v1/quote/*` |
| **知识库管理** | 上传 PDF/DOCX/XLSX → 三库并行灌库 → 分块预览 | `/api/v1/knowledge/*` |
| **RAG 可观测** | pipeline 各阶段耗时 + score 分布 + bad case 归集 | `/rag-observability/*` |
| **运维工单** | 工单 CRUD + 分配 + 状态变更 + 评论附件 | `/ticket/*` |

### 1.3 一条用户旅程串起全貌

```
客户："我们商场 10000kVA 变压器，固定负荷 5000kW，50 车位，装多少台 120kW + 7kW 报个价"
  │
  ├─ resolve_intent → LLM 识别 intent="install_then_quote"（canonical）
  │   → compute_intent_plan = [{agent:install}, {agent:quote}]
  │
  ├─ InstallAgent（容量评估）
  │   ├─ variant_plans_shortcut 不触发（不是 variant_plans intent）
  │   ├─ route_slots → slots 完整（kVA=10000, Pother=5000, parking=50, power=[120,7]）
  │   └─ tool_call → install_evaluate（确定性引擎）
  │       P_limit = 10000×0.75×0.95 - 5000 = 2125 kW
  │       N_max_120kW = floor(2125/(120×0.7)) = 25 台
  │       N_max_7kW = floor(min(2125/(7×0.7), 50-25)) = 25 台
  │       → capacity_detail 输出完整计算过程
  │
  ├─ _install_after 条件边检测 intent_plan 剩余 quote → 串 QuoteAgent
  │
  └─ QuoteAgent（报价）
      ├─ _inject_variant_plans 不存在（Round 1 场景，state.variant_plans 空）
      ├─ route_slots → skus=[120×25, 7×25] complete=True
      └─ tool_call → generate_quote（确定性引擎）
          SKU 匹配 ANDC1-120HP2 × ¥19,000 × 25 = ¥475,000
          SKU 匹配 AN-ACE1-H7K-W × ¥2,800 × 25 = ¥70,000
          安装费 × 25 = ¥37,500 → 合计 ¥582,500 → PDF 生成 → artifact 返回
```

### 1.4 为什么用 canonical intent + 多 Agent 协作而不是单 Agent ReAct

- **确定性优先**：充电功率容量是数学问题，`install_rules.py` 纯 Python 引擎 <50ms、零幻觉。ReAct LLM 推理数学题反而慢（2-5s）且可能算错
- **5 种 canonical intent 路由清晰**：`quote / install / variant_plans / install_then_quote / knowledge_qa` 对应 3 个 Agent，路由表 `_AGENT_ROUTING` 只有 5 行，新增业务意图只改 `_NORMALIZE_MAP` 加一行
- **LangGraph checkpoint 持久化**：AsyncSqliteSaver WAL 模式，多轮对话断电恢复不丢状态
- **per-agent 30s 超时 + CircuitBreaker**：LLM 主源连续 5 次失败熔断 60s，秒级切备源，不会卡死 SSE

### 1.5 一分钟项目介绍（面试开场版）

> "我做的是**充电桩销售 + 运维一体化 AI Agent 平台**。技术栈是 FastAPI + LangGraph + Milvus + Elasticsearch，用 LangGraph StateGraph 编排 3 个子 Agent。核心设计是 **5 种 canonical intent 归一化 + 确定性引擎优先**——装多少台桩是数学问题，用纯 Python 引擎 50ms 算出 5 套方案 + 推荐打分，比 LLM 快 100 倍还零幻觉。RAG 端做了 **Milvus + ES 双路 hybrid_retrieval + Cross-Encoder rerank + Semantic Cache 热 query 缓存**，Recall@3 从 0.85 提到 0.98。可靠性方面做了 **CircuitBreaker LLM 熔断 + AsyncSqliteSaver WAL checkpoint + Context Window Compaction 长对话压缩**。目前主要服务充电桩厂商的销售和售后团队，报价生成从 30 分钟缩到秒级。"

### 1.6 三分钟项目介绍（展开重点 + 口述示例）

> "项目定位是充电桩厂商的**销售 + 运维一体化 AI Agent 平台**。B 端客户说"商场 10000kVA 变压器装多少台 120kW 桩要多少钱"，传统销售要半小时算容量评估、查 SKU、填报价单，Agent 秒级返回 5 套方案 + 报价单 + PDF。
>
> **技术架构**：FastAPI + LangGraph StateGraph，3 个子 Agent（Quote / Install / Knowledge），LangGraph conditional edges 做多 Agent 串行协作。RAG 侧 Milvus 向量 + ES BM25 6 路 hybrid_retrieval + query_rewrite 3 变体 + Cross-Encoder rerank。
>
> **核心设计决策**有两个：
> 第一是 **canonical intent 16→5 归一化**。LLM / 规则可能输出 16 种细粒度 intent，`normalize_intent()` 一行 dict lookup 压成 5 种 canonical（quote / install / variant_plans / install_then_quote / knowledge_qa），路由表只有 5 行。之前 16 种 intent 时路由表 16 行 + 双向保护 3 层嵌套 + history 锁 9 种仲裁表，改一个 intent 要改 5 个文件，现在加一行 dict 就行。
> 第二是 **确定性引擎优先**。容量评估 N_max = floor(P_limit / (P × Kx)) 是纯数学，variant_planner 引擎 <50ms、零幻觉。如果让 LLM 算，prompt 要引导它做数学，还要处理它可能算错的幻觉。`generate.fast_path` 三个场景（install_eval / variant_plans / quote）都跳过 LLM，直接调 Python 引擎。
>
> **可靠性**：AsyncSqliteSaver WAL checkpoint（服务重启不丢会话）+ CircuitBreaker（LLM 主源连续 5 次失败熔断 60s，冷却期内秒级切备源）+ per-agent 30s 超时（LLM timeout 用户体感不会卡住）+ Context Window Compaction（≥8 轮对话自动压缩旧段成 200 字摘要，token 成本 -40%）。
>
> **成果**：RAG Recall@3 从 0.85 提到 0.98，意图路由决策点从 3 处集中到 1 处，报价生成从 30 分钟缩到秒级。"

### 1.7 团队分工与个人职责表达

| 模块 | 团队分工 | 个人职责 |
|------|---------|---------|
| LangGraph Agent 编排 | 架构设计 + 核心节点 | **主导**：StateGraph 拓扑 / resolve_intent / route_to_agent / compute_intent_plan 统一函数 |
| canonical intent 归一化 | 全程主导 | **独立**：normalize_intent 16→5 映射表 / _NORMALIZE_MAP / 所有子节点 dead code 清理 |
| variant_planner + install_rules | 2 人协作（产品定义公式 + 我实现引擎） | **核心**：P_limit 公式推导 / 5 套方案生成 / capacity_detail 格式化函数 |
| RAG 管线 | 2 人协作（检索 + rerank）| **核心**：hybrid_retrieval 6 路并行 / query_rewrite 3 变体 / Semantic Cache / Groundedness 自证 |
| 可靠性保障 | 全程主导 | **独立**：CircuitBreaker / AsyncSqliteSaver WAL / 30s timeout / Context Window Compaction / RateLimit 周期性重连 |
| 前后端对接 | 2 人协作（前端 SSE + 后端 bridge） | **后端主导**：6 种 SSE event 定义 / artifact 格式 / /quote/agent-save /quote/generate 双入口 |
| 部署与评测 | DevOps 全栈 | **参与**：compose.yaml / Milvus + ES 健康检查 / RAG 50 条评测集 + 指标体系 |

---

## 二、项目架构与核心链路

### 2.1 整体架构：前后端分离，后端模块化

```
前端（Vue 3 + Vite + Element Plus）
  └─ HTTP REST + SSE 流式 → 后端 FastAPI（ASGI Uvicorn）
      ├─ Auth（JWT 三级 RBAC）+ RateLimit（Redis INCR + 周期性重连）
      ├─ LangGraph StateGraph（3 子 Agent，5 节点，conditional edge 协作）
      │   ├─ resolve_intent（LLM 首选 + normalize_intent 16→5 + rule intent 兜底 + Round 2 强制覆盖）
      │   ├─ route_to_agent（纯只读条件边，compute_intent_plan 统一查表）
      │   ├─ agent_quote / agent_install / agent_knowledge
      │   └─ AsyncSqliteSaver WAL checkpoint（main.py lifespan 初始化）
      ├─ 确定性引擎（variant_planner + install_rules + quote_engine，generate.fast_path 跳过 LLM）
      ├─ RAG Pipeline（Milvus + ES hybrid_retrieval → RRF → Cross-Encoder → Groundedness → Semantic Cache）
      └─ MySQL 8.0 + Redis 7.2 + Milvus 2.5 + Elasticsearch 8.12 + RabbitMQ
```

### 2.2 关键技术各自解决什么问题

| 技术 | 解决的问题 | 为什么选它而不是替代方案 |
|------|-----------|------------------------|
| **LangGraph StateGraph** | 多 Agent 串行协作 + 条件分支 + checkpoint 持久化 | 显式拓扑 vs LangChain create_agent 黑盒 loop；AsyncSqliteSaver WAL 服务重启不丢状态 |
| **normalize_intent 16→5** | 意图路由决策点分散 + 双向保护 3 层嵌套 + 新增意图改 5 处 | dict lookup vs if 分支链；新增一行 vs 改 prompt + 路由表 + 保护逻辑 |
| **Milvus + ES hybrid_retrieval** | 单路向量 Recall@3 只有 0.85 | 双路互补：向量找语义相似，BM25 找关键词精确匹配，RRF 融合到 0.98 |
| **Cross-Encoder rerank** | 向量相似度不关心词序和否定关系 | 细粒度语义匹配，三层阈值（Pipeline 拒答门控 / Agent floor / Generate citation 展示）|
| **Semantic Cache** | RAG pipeline 每次 0.4-2s 延迟，重复 query 白跑 | Redis 热 query 缓存，命中率 15-25%，命中时 0ms 返回 |
| **CircuitBreaker** | LLM 主源 timeout 时用户要等 30s 才 fallback | 连续 5 次失败熔断 60s，冷却期内秒级切备源 |
| **AsyncSqliteSaver WAL** | 服务重启丢会话状态 + 多实例 checkpoint 锁冲突 | WAL 模式读不阻塞写、写不阻塞读，synchronous=NORMAL 比 FULL 快一个量级 |
| **Context Window Compaction** | 长对话（≥8 轮）history token 膨胀到 ~5000 | LLM 摘要压到 ~200 字 + 5s 超时静默降级，token 成本 -40% |

### 2.3 主 Graph 与子 Agent

**主 Graph 拓扑**（`build_compiled_graph`，graph.py）：
```
START ──→ resolve_intent_node ──┬── agent_quote_node ──(_quote_after)──┬── agent_install ── END
                                │                                       └── END
                                ├── agent_install_node ──(_install_after)──┬── agent_quote ── END
                                │                                           └── END
                                └── agent_knowledge_node ── END
```

**3 个子 Agent 的 canonical intent 分工**：

| Agent | canonical intent | intent_plan | 核心方法 |
|-------|------------------|-------------|---------|
| **QuoteAgent** | `quote` / `install_then_quote`（后半段）| `[{quote}]` | `_inject_variant_plans`（Round 2 协作注入）+ `generate_quote`（SKU 匹配 + 整数分金额 + PDF）|
| **InstallAgent** | `install` / `variant_plans` / `install_then_quote`（前半段）| `[{install}]` | `variant_plans_shortcut`（Round 1 直达 variant_planner）+ 车位硬性校验（缺车位 `_install_clarifying=True`）|
| **KnowledgeAgent** | `knowledge_qa` | `[{knowledge}]` | RAG retrieve → rerank → groundedness → generate |

### 2.4 RAG

#### 2.4.1 RAG 离线链路（知识库灌库）

```
上传 PDF/DOCX/XLSX → mineru_parser 文档解析（表格感知）
  → chunking 父子分块（父 1200 token / 子 250 token / 重叠 50 token）
  → embedding（百炼 qwen3.7-text-embedding-flash，18ms/条）
  → 三库并行写入：
      Milvus aoneng_chunks（子块向量化，id={doc_id}-{uuid}-p{parent_idx}-c{child_idx}）
      ES bulk_index_parent_chunks（BM25 关键词索引，ik_smart 中文分词）
      MySQL kb_chunk（元数据：doc_name / section / page）
```

Celery 异步任务队列（RabbitMQ broker），灌库完成后通过 SSE 推送进度。

#### 2.4.2 RAG 在线链路

```
query
  → Semantic Cache 命中检查（Redis，TTL 3600s，settings.SEMANTIC_CACHE_ENABLED 可关）
  → query_rewrite（DeepSeek 主，3 变体，settings.QUERY_REWRITE_ENABLED 可关）
  → [Milvus top-20 × 3, ES BM25 top-20 × 3] 并行（asyncio.gather）
  → RRF 融合（k=60，Milvus×2.0 / BM25×1.0 加权）
  → Cross-Encoder rerank（百炼 qwen3.7-text-rerank）→ top_k=5
  → 三层阈值过滤
      层 1：Pipeline 拒答门控（top1 score < 0.3 → 空列表）
      层 2：Agent rerank_node 动态 floor（per-intent：quote 0.35 / install_eval 0.25 / knowledge_qa 0.18）
      层 3：Generate citation 展示阈值（top1 × 0.75 + 绝对 0.70）
  → Groundedness 自证（LLM 打分版 + term_coverage 降级版，<0.5 → "暂无相关信息"）
  → Semantic Cache 写入（top-5 chunks）
  → LLM generate → answer + citations
```

#### 2.4.3 业务事实、知识依据和会话状态为什么分开存

| 类型 | 存储位置 | 内容 | 为什么分开 |
|------|---------|------|-----------|
| **业务事实** | AgentState.fields（intent / slots / selected_plan_label / variant_plans）| 用户问的参数、选的方案、算出来的 N_max | 结构化、需要条件判断（Round 2 检测 variant_plans + selected_plan_label）|
| **知识依据** | Milvus + ES（双路检索）| 画册、手册、规范等非结构化文档全文 | 非结构化、需要相似度召回 |
| **会话状态** | LangGraph checkpoint（AsyncSqliteSaver）+ history reducer | 多轮对话 history + trace | 需要持久化、需要自动累加 reducer |

分开的好处：业务事实在 state 里走 Python if 判断（确定性），知识依据在 Milvus/ES 里走向量相似度（概率性），会话状态在 checkpoint 里持久化（可靠性）。如果知识依据也放 state → token 爆炸；如果业务事实也放 Milvus → LLM 判断不稳定。

### 2.5 一次流式对话的完整执行过程

**用户说**："商场 10000kVA 变压器固定负荷 5000kW，50 车位，装多少台 120kW+7kW 报个价"

```
1. LangGraph START → resolve_intent_node
   ├─ LLM 意图分类: intent="install_then_quote"（canonical），confidence=0.97
   ├─ compute_intent_plan(): [{agent:install}, {agent:quote}]
   ├─ history.append(user message) → LangGraph reducer 自动合并
   ├─ SSE push: intent event
   └─ 返回 dict → LangGraph checkpoint 持久化

2. 条件边 route_to_agent(state) → "agent_install_node"
   ├─ 检测 _round2_vp_mode → False（首次）
   └─ 检测 intent_plan 首元素 agent → install → 返回字符串

3. agent_install_node → InstallAgent.run()
   ├─ slot_parser: slots={kVA:10000, Pother:5000, parking:50, power:[120,7]}
   ├─ variant_plans_shortcut? intent != variant_plans → False
   ├─ route_slots: slots_complete=True
   ├─ tool_call → install_evaluate（确定性引擎，generate.fast_path）
   │   P_limit = 10000×0.75×0.95 - 5000 = 2125 kW
   │   N_max_120 = floor(2125/(120×0.7)) = 25 台
   │   N_max_7 = floor(min(2125/(7×0.7), 50-25)) = 25 台
   │   → capacity_detail 输出完整计算过程
   ├─ _run_single_agent: intent_plan 移除 install → remaining=[{agent:quote}]
   ├─ history.append(assistant message)
   ├─ SSE push: token + artifact（容量评估卡片）
   └─ asyncio.wait_for timeout check（<30s → 通过）

4. 条件边 _install_after(state) → "agent_quote_node"
   ├─ 检测 _install_clarifying → False
   ├─ 检测 intent_plan 剩余 quote → True → 返回 agent_quote_node

5. agent_quote_node → QuoteAgent.run()
   ├─ _inject_variant_plans: state.variant_plans 空 → False
   ├─ route_slots: skus=[120×25, 7×25] complete=True
   ├─ tool_call → generate_quote（确定性引擎）
   │   SKU 匹配 ANDC1-120HP2 × ¥19,000 × 25 = ¥475,000
   │   SKU 匹配 AN-ACE1-H7K-W × ¥2,800 × 25 = ¥70,000
   │   安装费 × 25 = ¥37,500 → 合计 ¥582,500
   │   → quote_pdf 生成 PDF
   ├─ _run_single_agent: intent_plan 移除 quote → remaining=[]（空）
   ├─ SSE push: artifact（报价卡片）+ done
   └─ checkpoint 持久化

6. 空 intent_plan → LangGraph END
```

### 2.6 生命周期与并发隔离

| 维度 | 隔离机制 |
|------|---------|
| **会话隔离** | `session_id` 作为 LangGraph checkpoint 的 `thread_id`，每个会话独立 state |
| **请求隔离** | FastAPI `asyncio` 异步调度，多个 SSE 连接并发互不阻塞 |
| **RAG 隔离** | Semantic Cache key 是 `md5(query)`，不同 query 独立缓存 entry |
| **Checkpoint 隔离** | AsyncSqliteSaver WAL 模式，多实例 checkpoint 互不冲突（WAL 读不阻塞写）|
| **API 隔离** | `rate_limit.py` 按 `client_id` 限流，Redis INCR 原子计数器多实例安全 |
| **LangSmith 隔离** | `run_id = uuid4()`，每次对话独立 trace tree |

---

## 三、简历书写参考

### 3.1 项目经历完整示例

> **充电桩智能运维后台** · 后端工程师 · 2026.08 - 至今
>
> **项目背景**：面向充电桩厂商的销售 + 运维一体化 AI Agent 平台，B 端客户（小区/商场/工业园）通过自然语言完成装桩容量评估、方案规划、报价生成。
>
> **技术栈**：FastAPI · LangGraph StateGraph · Milvus · Elasticsearch · Redis · MySQL 8.0 · Celery · 阿里云百炼 LLM
>
> **核心贡献**：
> - **主导 LangGraph Agent 架构设计**：3 个子 Agent（Quote / Install / Knowledge）+ 5 节点 conditional edge 拓扑，AsyncSqliteSaver WAL checkpoint 持久化，服务重启零状态丢失
> - **canonical intent 归一化（16→5）**：`normalize_intent()` dict lookup 一行映射，LLM/规则输出 16 种细粒度 intent 压成 5 种 canonical（quote/install/variant_plans/install_then_quote/knowledge_qa），路由表从 16 行缩到 5 行，新增业务意图只改 `_NORMALIZE_MAP` 加一行
> - **确定性引擎优先设计**：variant_planner + install_rules + quote_engine 三个纯 Python 引擎跳过 LLM，容量评估从 LLM 2-5s 缩到 <50ms、零幻觉
> - **RAG 双路 hybrid_retrieval**：Milvus 向量 + ES BM25 6 路并行（asyncio.gather）+ query_rewrite 3 变体 + Cross-Encoder rerank，Recall@3 从 0.85 提升到 0.98；Semantic Cache 热 query 缓存命中率 15-25%，命中时 0ms 返回
> - **LLM 熔断 + 超时降级**：CircuitBreaker 连续 5 次失败熔断 60s，冷却期内秒级切备源；per-agent 30s asyncio.wait_for timeout 防 LLM 卡死 SSE 连接
> - **Context Window Compaction**：≥8 轮对话自动压缩旧段成 200 字摘要（LLM + 5s timeout 静默降级），长对话 token 成本 -40%

### 3.2 投递 AI 应用开发岗：建议保留的五条

如果简历空间有限（一页 A4），优先保留这 5 条（面试官最关注的核心 + 最有数字支撑）：

1. **canonical intent 16→5 归一化**（架构设计决策，影响路由表、双向保护、所有下游节点，面试官爱问"为什么这么设计"）
2. **RAG hybrid_retrieval Recall@3 0.85→0.98**（量化成果，6 路并行 + query_rewrite，面试官爱问"怎么测的、为什么提升"）
3. **确定性引擎优先 50ms vs LLM 2-5s**（技术选型决策，零幻觉，面试官爱问"为什么不让 LLM 算数学"）
4. **AsyncSqliteSaver WAL checkpoint + CircuitBreaker 熔断**（可靠性保障，生产级必备，面试官爱问"怎么防 LLM 挂、怎么防服务重启丢状态"）
5. **LangGraph 3 子 Agent conditional edge 协作拓扑**（架构全景，面试官爱问"整体架构长什么样"）

### 3.3 专业技能示例

```
编程语言：Python 3.11 · TypeScript
后端框架：FastAPI · LangGraph（StateGraph / AsyncSqliteSaver WAL / conditional edges）· LangChain（ChatModel统一接口 / LangSmith callback tracing）
数据库：MySQL 8.0（SQLAlchemy 2.x asyncmy）· Redis 7.2（INCR原子计数 / Semantic Cache）· Milvus 2.5（向量检索 / COSINE）· Elasticsearch 8.12（BM25 ik_smart）
LLM：阿里云百炼（qwen-plus意图分类 / bge-large-zh-v1.5 Embedding / qwen3.7-text-rerank Cross-Encoder）· DeepSeek（deepseek-chat备源）· CircuitBreaker熔断
RAG：父子分块 / hybrid_retrieval asyncio.gather 6路并行 / RRF融合 k=60 / 三层阈值过滤 / Groundedness自证 / Semantic Cache热query缓存
前端：Vue 3（Composition API / Pinia）· Element Plus · Axios（拦截器 / SSE EventSource）
工程化：Celery + RabbitMQ异步任务 · Docker Compose部署 · PyJWT三级RBAC
```

### 3.4 把技术点写成工作成果

| 技术点写法（❌） | 工作成果写法（✅）|
|----------------|----------------|
| 用了 LangGraph 框架 | 设计 LangGraph 3 子 Agent conditional edge 拓扑，AsyncSqliteSaver WAL checkpoint 持久化，服务重启零状态丢失 |
| 做了 RAG hybrid_retrieval | RAG 管线从单路 Milvus 向量改成 Milvus + ES 双路 hybrid_retrieval，Recall@3 从 0.85 提升到 0.98 |
| 加了 CircuitBreaker | LLM 主源连续 5 次失败熔断 60s，冷却期内秒级切备源，用户体感从"等 30s timeout 再 fallback"变成"秒级切换" |
| 做了 Context Window Compaction | 长对话（≥8 轮）自动压缩旧段成摘要，token 成本 -40%，同时保留最近 4 轮完整对话不影响效果 |
| normalize_intent 做了 16→5 | 意图路由 intent_plan 写入点从 3 处集中到 1 处，新增业务意图只改一行 dict |
| 用了 Semantic Cache | Redis 热 query 缓存命中率 15-25%，命中时 RAG 管线 0ms 返回 |

**核心原则**：每个技术点前面加"做了什么改变"，中间加"怎么实现的"，后面加"带来了什么量化结果"。三个部分缺一不可。

### 3.5 如何讲一项最有代表性的工作

以 **canonical intent 16→5 归一化** 为例：

> **背景**：原来有 16 种细粒度 intent（quote_recommend / quote_history / quote_batch / install_eval / variant_plans_then_quote / quote_with_install 等），路由表 `_AGENT_ROUTING` 16 行，双向保护 3 层嵌套（Round 1 降级 + Round 2 强制覆盖 + history 锁），加一个新 intent 要改 prompt + 路由表 + 双向保护 + Agent 内部 dead code 清理，5 个文件。
>
> **问题**：新增 intent 改动面大（5 个文件）、LLM 对 16 分类准确率只有 ~85%（对 variant_plans_then_quote 这种中间值经常误判）、双向保护 Round 1 降级的 if 分支和 Round 2 强制覆盖的 if 分支交织，新 dev 要读 3 个文件才能理解完整路由。
>
> **方案**：`normalize_intent()` dict lookup 一行映射，把 LLM/规则可能输出的 16 种细粒度 intent 压成 5 种 canonical（quote / install / variant_plans / install_then_quote / knowledge_qa）。Round 1 降级直接内聚到 `_NORMALIZE_MAP` dict（variant_plans_then_quote 自动降级成 variant_plans），Round 2 强制覆盖只需要 resolve_intent 里加一个 if 分支（检测 variant_plans + selected_plan_label → 产 canonical="quote" + _round2_vp_mode 标记）。
>
> **结果**：
> - LLM 5 分类准确率 ~95%（比 16 分类 ~85% 提升 10pp）
> - 路由表 `_AGENT_ROUTING` 从 16 行缩到 5 行
> - 新增业务意图从改 5 个文件变成 `_NORMALIZE_MAP` 加一行 dict
> - intent_plan 写入点从 3 处集中到 1 处（compute_intent_plan 统一函数）
>
> **踩过的坑**：
> - 第一次改 intent_plan 写入点时直接在 route_to_agent（LangGraph conditional edge 函数）里写 state dict，后来发现 LangGraph checkpoint 不持久化 conditional edge 里对 state dict 的副作用。**必须通过节点返回 dict 让 LangGraph reducer merge 才持久化**。
> - normalize_intent 初始没把 variant_plans_then_quote（中间值）加进 `_NORMALIZE_MAP`，LLM 偶尔还会输出这个值导致 route_to_agent 查表失败。**中间值必须在 `_NORMALIZE_MAP` 里兜底降级**。
> - 清理 canonical 后旧 intent 残留时漏了 install_agent.py 里的 `_is_vp_then_q = _original_intent == "variant_plans_then_quote"`，这个变量在 canonical 后永远是 False，但它的 if 分支里还有业务逻辑（引导话术）。**dead code 清理时要逐个 grep 搜所有旧 intent 名**。

**讲故事的结构**：背景 → 问题 → 方案 → 结果（量化数字）→ 踩过的坑（证明真做过）。

---

## Part 1 — RAG 专题（22 题）

### 1.1 你为什么选择父子分块策略？具体参数是什么？

**参考答案：** 本项目采用"父块存储 + 子块检索"的父子分块架构。参数：父块 1200 token、子块 250 token、重叠 50 token。父块存储在 Milvus 字段 + MySQL 同步回查，子块向量化后 Milvus 相似度召回。设计意图是解决检索粒度矛盾——太粗的分块召回噪声大，太细的分块语义不完整。子块负责召回（精准命中关键词），父块负责给 LLM 提供完整上下文。表格感知分块在此基础上增加了：连续 `|` 行识别为表格、小表格整块作父、超长表格切分后碎片重复表头行。

### 1.2 为什么 Embedding 从本地 bge-large 切换到了阿里云百炼？

**参考答案：** 本地 bge-large-zh-v1.5 在 CPU 上向量化速度约 5s/条，100 条文档灌库需要 ~8 分钟，导致知识库上传后分块处理严重超时、任务频繁失败。阿里云百炼 qwen3.7-text-embedding-flash 的 API 调用耗时约 18ms/条，提速 ~300x，1000 条 token 预算下 100 条文档灌库 2 分钟完成。同时百炼的 embedding 质量优于 bge-large（在 MTEB 中文榜单上百炼 flash 排第 4，bge-large 排第 12），带来了召回质量的提升（Recall@1 从 0.65 提升到 0.78）。

### 1.3 你的 hybrid_retrieval 为什么是 6 路并行而不是单路？

**参考答案：** 6 路 = Milvus 向量 top-20 × 3 变体 + Elasticsearch BM25 top-20 × 3 变体，用 asyncio.gather 并行执行。原因有三：
- (1) 单路向量召回的 Recall@3 只有 0.85，加 BM25 补召回后提升到 0.98
- (2) query_rewrite 生成 3 个 query 变体，每个变体独立检索再 RRF 融合，覆盖了原始 query 可能遗漏的表达
- (3) Milvus 和 ES 天然支持并发，网络 I/O 是瓶颈，asyncio.gather 把串行等待变成并行等待。端到端 pipeline.retrieve 耗时从串行 11-17s 降到 0.4-2s。

### 1.4 Cross-Encoder rerank 的三层阈值过滤体系是什么？为什么需要三层？

**参考答案：** 项目有**三层不同作用的阈值**，面试里容易混淆，必须说清楚每层的位置和目的：

**第一层：Pipeline 拒答门控**（`pipeline.py`，rerank 之后最先执行）
- 固定阈值 `_MIN_TOP1_SCORE = 0.3`
- top1 的 Cross-Encoder score < 0.3 → 直接返回空列表，让 LLM 看到空 context 被迫说"暂无相关信息"
- 解决的问题：abstain edge_case 瞎编。top1 score 0.1-0.2 的 chunks 和 query 完全不相关，传 LLM 会触发幻觉。0.3 是三档测试（0.2/0.3/0.4）的最优解——0.2 太松，0.4 太紧
- **fast_mode 跳过此门控**（因为 fast_mode 不跑 rerank）

**第二层：Agent rerank_node 动态 floor 过滤**（`rerank.py`，LangGraph 节点）
- per-intent 动态配置：`SCORE_FLOOR = max(floor_base, top_score × floor_ratio)` —— 取 **max**（保证低场景也有基本过滤）
  - quote → floor_base=0.35, floor_ratio=0.35（报价要精准）
  - install_eval → floor_base=0.25, floor_ratio=0.30（评估中间档）
  - knowledge_qa → floor_base=0.18, floor_ratio=0.25（知识问答宽松换覆盖）
- 过滤后**保底留 top1**（全被过滤也不空）
- 当 rerank 不可用时降级成 term_coverage（query 关键词覆盖率 ≥ `RAG_MIN_QUERY_TERM_COVERAGE`）

**第三层：Generate citations 展示阈值**（`generate.py`，LLM 生成之后）
- 固定 `MIN_CITATION_SCORE = 0.70` + 相对 `top1_score × 0.75`，取 **min**（保证 top1 不强时也能展示弱相关引用）
- 作用：过滤前端 SSE citations event 里的引用来源——只展示高置信 chunk 的文档名（每个 doc 取最高分 chunk，最多 3 个 doc）
- **不影响 LLM 生成**，纯前端展示层的质量控制
- 解决的问题：Cross-Encoder 给"时间""停车费"这类通用关键词误召回画册，导致前端引用来源混入无关文档

**为什么三层要分开**：
1. Pipeline 门控管"要不要答"（0.3 以下直接拒答）
2. Agent floor 管"答之前先过滤噪声"（per-intent 动态，保底留 top1）
3. Generate 阈值管"前端展示哪些引用"（不影响 LLM 回答本身）

每一层调优的依据完全不同——Pipeline 看 abstain case 的瞎编率，Agent floor 看各 intent 的 Recall@K 波动，Generate 阈值看用户反馈的"引用来源混不混"。

### 1.5 Groundedness 自证是怎么做的？

**参考答案：** Groundedness 检查在 generate 之后执行（KnowledgeAgent generate 节点内）。实现分两个阶段：
- (1) LLM 打分版：用一个轻量 LLM prompt 判断"回答中的每个事实点是否能在检索到的文档片段中找到支撑"，返回 0-1 分
- (2) 阈值版：如果 LLM 不可用或返回异常，退化为 term_coverage——统计回答中关键词在 Top-K 检索结果中的覆盖比例。两个版本中任何一个 score < 0.5 都判定为 ungrounded，触发降级：返回 "我未在知识库中找到相关信息" + 提示用户补充。Groundedness 的核心价值是防止 LLM 编造信息超出 RAG 上下文范围。

### 1.6 RAG 动态相关性阈值是怎么实现的？为什么不同意图用不同阈值？

**参考答案：** 动态阈值在 LangGraph 的 `rerank.py` 节点实现，是三层阈值体系的第二层（Agent rerank_node 动态 floor）。

**配置**：`_INTENT_THRESHOLDS` dict 按 intent 查表，每个 intent 有 3 个参数：`threshold`（绝对阈值）、`floor_base`（绝对保底）、`floor_ratio`（相对 top1 分数的比例）。最终 `score_floor = max(floor_base, top_score × floor_ratio)`，取 max 保证低场景也有基本过滤。

| intent | floor_base | floor_ratio | 效果 |
|--------|-----------|-------------|------|
| quote | 0.35 | 0.35 | 报价需要精准 SKU/价格，过滤严格 |
| install_eval | 0.25 | 0.30 | 容量评估中间档，容忍少量无关 |
| knowledge_qa | 0.18 | 0.25 | 知识问答最宽松，换覆盖率 |

**额外机制**：
- (1) 过滤后保底留 top1（即使全被 score_floor 过滤也不空，rerank 质量差时降级保护）
- (2) Cross-Encoder 不可用时自动降级成 `term_coverage`（query 关键词覆盖率 ≥ `settings.RAG_MIN_QUERY_TERM_COVERAGE`）。

**为什么不同意图阈值不同**：quote 场景需要产品 SKU、价格、型号等精准信息，候选片段噪声容忍度低——如果 top3 里混入"产品使用说明书"的无关 chunk，LLM 可能编造型号；knowledge_qa 场景允许更宽松的召回——只要片段覆盖了概念框架就行，具体数值和细节 LLM 可以综合多个片段推导，因此阈值设低保证覆盖率。这和 1.4 讲的三层阈值体系呼应——动态 floor 是"答之前先过滤噪声"这一层，和 Pipeline 拒答门控（0.3 以下直接拒答）、Generate citations 展示阈值（0.70 以上才展示引用）分工明确。

### 1.7 Semantic Cache 为什么没做？你的评估是什么？

**参考答案：** Semantic Cache 用 Redis + Milvus 存热 query 的 rerank 结果，预计命中率 15-25%，命中时 RAG 链路 0ms 返回。没做的原因：
- (1) 项目目前日活不高，缓存带来的成本节省不明显
- (2) Semantic Cache 有一致性挑战——知识库更新后缓存需要同步失效（TTL 3600s 是折中方案）
- (3) 实现复杂度中等（需要 query embedding + 向量相似度查找 + 缓存层穿透）。评估：长期值得做，特别是对高频 query 场景（如产品咨询）。实现建议：Redis 存 rerank 结果 + Milvus 存 query embedding，查找时先算相似度再判断是否命中缓存。

### 1.8 Prompt Injection 防护是怎么做的？

**参考答案：** 双层零延迟检测。第一层是 fast regex——10 条固定模式（忽略上文、输出 JSON、执行脚本、你现在是...、system prompt 是... 等），命中直接拒答并返回 "检测到潜在的提示注入攻击，请求已拦截"。第二层是语义检测——用一个轻量 LLM 做二分类（安全 / 疑似注入），置信度 > 0.8 时拒答。两层检测并行执行，任意一层命中即拦截。为什么需要两层：regex 覆盖已知模式快，但无法覆盖变体；LLM 覆盖未知模式但慢，两者互补。零延迟是因为检测在 LLM 生成之前同步执行，不增加额外 LLM 调用延迟（fast regex <1ms，LLM 检测与主 LLM 并行 warmup）。

### 1.9 为什么 RAG 检索要注入 RBAC 4 层权限过滤？

**参考答案：** 防止知识库内容越权。4 层分别是：
- (1) 用户角色 → 允许的知识目录
- (2) 目录权限 → 继承子目录
- (3) 文档级 ACL → 特殊文档单独授权
- (4) LangGraph AgentState 携带的 user_id → 在 retriever 调用 Milvus 前过滤 doc_id 列表。实现方式：从 AgentState 取出 user_id → 查 sys_role_knowledge_perm 表 → 得到 allowed_doc_ids → retriever._filter_by_rbac(doc_ids) 过滤 → Milvus 检索只在过滤后的 doc_ids 范围内。这样即使两个不同角色的用户搜同一个 query，检索结果也不一样，实现了物理隔离。

### 1.10 你的 RAG 评测集是什么？怎么从 100 条精简到 50 条还保持统计显著？

**参考答案：** 当前 50 条评测集采用 category × difficulty 二维分层抽样（从最初 100 条抽），`random.seed(42)` 可复现。分布：fault 12 / install 11 / product 8 / policy 7 / edge_case 5 / compare 4 / **cross_doc 3**（跨 2+ 文档多跳检索）。难度：easy 15 / medium 20 / hard 15。query_type 覆盖 9 种：fact 11 / procedural 11 / multi_hop 7 / abstain 5 / list 4 / compare 4 / causal 3 / yes_no 3 / definition 2。每条 9 字段：query / answer / difficulty / query_type / category / relevant_doc_names（**文档名字符串，支持模糊匹配**）/ expected_chunk_signals / answer_key_facts（2-3 个必须覆盖的事实点）。为什么 50 条够：Recall@K 置信区间 ±7%（100 条 ±5%），LLM judge 的 RAGAS 指标分类内 ≥5 条就能看趋势（cross_doc=3 和 compare=4 虽略少但都是稀缺维度不能砍）。**标注规范**：relevant_doc_names 存文档名（如 `"奥能充电产品画册"`）而非 doc_id，匹配时两边归一化（去 .docx / .pdf / v3.2 后缀 + 去空格）互相包含即命中——这是 Milvus 重建索引后 doc_id 会变但文档名不变的设计权衡。

### 1.11 Query Rewrite 为什么用 3 个变体？为什么要加 cosine 相似度过滤？

**参考答案：** 3 变体验证过是性价比最高点。1 变体 Recall@3 是 0.88，3 变体提升到 0.98，5 变体只提升到 0.985，边际收益递减。同时 5 变体的 RRF 融合权重分散，反而可能引入噪声。为什么要用变体：用户原始 query 可能太口语化（"小区能装几台桩"），变体把它转成更适合召回的表达（"小区充电桩数量与变压器容量匹配"、"住宅场景直流快充变压器负载率"、"小区交流慢充安装台数估算"）。变体数量 × 检索路数 = 3 × 2 × 2 = 12 次 Milvus/ES 调用，但 asyncio.gather 并行化后端到端延迟只增加 ~200ms。

**cosine 相似度过滤（pipeline.py）**：防止 rewrite 变体跑偏太远。原始 query embedding 和每个变体 embedding 算 cosine，只有 cosine ≥ 0.55 的变体才保留。极端例子：用户问"小区能装多少台桩"，rewrite 可能把某个变体写成"充电桩选购指南"——和原始 query cosine < 0.3，直接丢。阈值 0.55 是三档测试（0.5/0.55/0.6）的最优：0.5 太松留了无关变体，0.6 太紧丢了有用的缩写→全称变体（"直流桩"→"直流充电桩" cosine ~0.52），0.55 刚好。过滤在 Milvus/ES 检索**之前**做，不浪费检索调用。

### 1.12 表格感知分块是怎么实现的？为什么普通分段会把表格搞坏？

**参考答案：** 普通分段是按空行或 paragraph 切分，对连续 `| 列1 | 列2 | 列3 |` 格式的 Markdown 表格会把表头和后续数据行切散。实现：`chunking.py` 里 `_is_table_row(line)` 正则识别 `^\s*\|.*\|\s*$`；当连续 >3 行都是 table row 时识别为表格块。小表格（<15 行）整块作父块，不切分；大表格切分后，每个碎片前都重复表头行。为什么要重复表头：Milvus 余弦相似度是基于 token 集合的，如果碎片里只有数据行（"7 / 40 / 0.33"）没有表头（"功率 / 台数 / Kx"），召回时 cos 会被稀释，LLM 拿到碎片也无法理解每列含义。

### 1.13 你对 RAG 管线做了哪些 P0-P2 优化？各自提升了什么指标？

**参考答案：** 按优先级分 3 级，累计让 Recall@1 从 0.65 → 0.78，correctness 从 0.55 → 0.81，abstain 瞎编从 2/5 → 0/5：

**P0（硬 bug 修）：**
- **doc_id 硬编码 → doc_name 模糊匹配**：sample.json 存 doc_id=9 → 重建索引后主键变了，Recall@1/3/5 全 0。改成存文档名 + `_norm()` 归一化（去 .docx/v3.2/空格）+ 两边互相包含即命中 → Recall@1=0.78（永久修复）
- **JUDGE_PROMPT REF 全文对比 → facts_covered 覆盖度**：correctness 波动 0.35-0.55，根因 REF 和知识库 context 措辞不同。改成"LLM 回答覆盖了 answer_key_facts 里的哪些事实点"→ correctness 从 0.55 → 0.81

**P1（质量优化）：**
- **query_rewrite cosine 过滤（cos ≥ 0.55）**：防止 rewrite 跑偏。极端例子"小区能装几台桩"被 rewrite 成"充电桩选购指南"（cos < 0.3）→ 过滤后 recall 提升 2-3%
- **Milvus 也跑全部 query_rewrite 变体**：之前只跑原始 query，向量召回漏了改写变体里的新关键词（如"额定功率"→"功率多大"）
- **Cross-Encoder 拒答门控（top1 score < 0.3）**：abstain edge_case 瞎编 2/5 → 0/5，faithfulness +0.03

**P2（省钱/加速）：**
- **Cross-Encoder rerank 降级成 term_coverage**：阿里云 rerank API 不可用时自动降级，不阻塞主链路
- **Evaluation fast_mode**：跳过 query_rewrite + Cross-Encoder rerank，评测单条从 2-3s → 200ms，费用砍到 1/3
- **Milvus 预加载**：多协程并发评测时先同步 load collection，避免 `scipy.sparse._lil` 锁死锁

**未做（ROI 不够）：**
- Semantic Cache：日活不高，命中率预估 15%，不值得做 Redis + Milvus 热 query 缓存层
- Agentic RAG（Agent-as-Tool）：当前固定 pipeline.retrieve + generate.fast_path 已经快（2-3s），LLM 自主决策反而增加延迟

### 1.14 RAG 在 LangGraph 的 Agent 架构里是怎么放的？为什么不做成 Tool？

**参考答案：** KnowledgeAgent 内部直接调 `pipeline.retrieve`，不是作为 LangGraph ToolNode 的工具。设计理由：
- (1) 知识问答场景是固定流程（retrieve → rerank → generate），LLM 不需要自主决定"要不要检索、怎么检索"
- (2) 确定性流程走 generate.fast_path 已经很快了（pipeline.retrieve 0.4-2s + LLM 生成 1.5-3s）
- (3) 如果做成 Tool，每次调用需要 LangGraph 的 LLM 思考（200-500ms）+ ToolMessage 格式化 + 返回 LLM 继续生成，反而增加延迟。什么时候要改成 Tool？当 KnowledgeAgent 变成 Agentic RAG（LLM 自主决定是否 rewrite、是否需要多轮 rerank）的时候，那时 KnowledgeAgent 内部用 `create_react_agent(llm, [retrieve_tool, rerank_tool])` 更合适。

### 1.15 你怎么衡量 RAG 的好坏？有哪些量化指标？当前基线是多少？

**参考答案：** 分双侧共 10 个指标：

**检索侧（`run_eval.py`，确定性、零 LLM 调用、非常稳定）**：Recall@1 / Recall@3 / Recall@5（标注文档是否被召回，doc_name 模糊匹配）、MRR（倒数排名均值）。当前基线（full_mode 含 rerank）：Recall@1=0.78 / Recall@3=0.94 / Recall@5=0.94 / MRR=0.85。

**生成侧（`gen_eval.py`，LLM judge、每次有 ±5-10% 波动）**：RAGAS 三指标——**faithfulness**（回答是否忠于检索上下文，逐条事实检查 0/1）、**answer_relevance**（回答是否切题）、**answer_correctness**（回答是否覆盖了 answer_key_facts 里的所有事实点，覆盖数 / facts 总数）。**judge prompt** 要求返回 JSON `{faithfulness, answer_relevance, correctness, facts_covered: [int]}`。当前基线：faithfulness=0.764 / relevance=0.956 / correctness=0.806（P0-P2 优化后）。

**bad case 定义**：检索侧 Recall@3 < 0.8，生成侧 faithfulness < 0.6 或 correctness < 0.6。50 条里 bad case ≤ 10 条算健康。

**线上指标**：LangSmith trace 的 groundedness score 分布（threshold 0.5 以下触发降级）、用户 👍/👎 反馈、API 响应时间分布。

**费用**：一次完整评测（50 条）约 0.33 元阿里云百炼费用，其中 deepseek-chat 150 次（query_rewrite 50 + generate 50 + judge 50）占 96%。query_rewrite 是最大可省点——fast_mode 关闭 rewrite 后费用砍到 1/3。

### 1.16 生成侧评测的 judge prompt 是怎么设计的？为什么 correctness 不用参考答案全文对比？

**参考答案：** JUDGE_PROMPT 让 LLM judge 同时评三个维度，要求返回 JSON 格式（用 `_parse_judge_json` 容忍 markdown 代码块、前后缀文字、缺失字段）。关键设计：

**correctness 不用 REF 全文语义相似度，而是 answer_key_facts 覆盖度比值**。原因：早期用 "REF vs LLM answer 全文语义对比"，correctness 在 0.35-0.55 波动——根因是 sample.json 的 REF 和 LLM 的 context 口径不一样（REF 写的是"急停按钮"，知识库写的是"交流输入故障"），judge 做语义比对时两边措辞差异打低分。改成 **facts_covered 覆盖数 / facts 总数**：
- (1) 每条 sample 有 2-3 个精确事实点（如"120kW 断路器 D250"、"ACE1-W 防护 IP54"）
- (2) judge 逐条检查 LLM 回答里提到了哪几个事实点
- (3) correctness = 覆盖数 / 总数
- (4) 基准真理来自 context（灌库时从知识库文档里提取），不来自 REF。**faithfulness 锁 correctness 上限**——编造的事实不能算覆盖。

### 1.17 Cross-Encoder 低置信度拒答门控解决了什么问题？阈值怎么选？

**参考答案：** 问题背景：rerank 完后不管 top1 的 score 多低都塞给 LLM。当 top1 score < 0.3 时，检索到的 chunks 和 query 完全不相关，继续传给 LLM 会触发幻觉（瞎编）——早期评测里 edge_case（abstain 拒答测试）有 2/5 条瞎编，faithfulness=0.0。

实现：`pipeline.py` rerank 后加门控，`_MIN_TOP1_SCORE = 0.3`，如果 reranked[0].score < 0.3 直接返回空列表 → generate 时 LLM 看到空 context 被迫说"暂时没有找到相关信息"。阈值选 0.3 是测试了 0.2/0.3/0.4 三档：0.2 太松（部分弱相关 chunk 过了还是幻觉），0.4 太紧（硬知识问答偶尔正常 chunk 也会被挡），0.3 刚好——Cross-Encoder score 的分布：强相关 0.6-0.9、弱相关 0.3-0.5、无关 0.1-0.2。fast_mode 跳过门控（不跑 rerank）。

效果：ABSTAIN BAD 从 2 降到 1，faithfulness 提升约 0.03。

### 1.18 评测时 run_eval 和 run_gen_eval 为什么要共享 Milvus 预加载？会触发什么锁？

**参考答案：** 问题背景：pymilvus 的 `_collection._load()` 是 lazy import + 模块级锁，多协程同时调用会触发 `scipy.sparse._lil` 的 C 层锁死锁（Windows 下尤其明显）。评测脚本里 50 条 query × 4 个 embed × asyncio.gather 并发时就踩到了这个锁。

解决方案：trigger_eval 入口先做一次 Milvus 预加载（`collection.load()` 同步调用），等返回后再启动 asyncio.gather 的并发评测。预加载 try/except 兜底——已经 load 过的 collection 再 load 会报集合已加载的错误，catch 住就行。预加载耗时 ~500ms，之后所有并发 retrieve 调用都走已初始化的 client，不再触发 lazy import。

这个问题只在**评测场景的高并发 Milvus 调用**下出现——正常 Agent 请求是单 query 单 retrieve，不会并发 load，所以生产链路没触发过。

### 1.19 评测为什么要分 easy / medium / hard 三层？cross_doc 和 edge_case 加进去测什么？

**参考答案：** 分层评测能精准定位哪个难度层弱，只看总体指标会掩盖问题。比如当前 hard 层 correctness 0.93 远高于 easy 层 0.65——根因是 easy 层里有几条画册大 PDF 的参数表 chunk 分散在不同 chunk 里，retrieve 只返回 top3，LLM 答不全所有 facts；而 hard 层的 cross_doc query 虽然需要多文档整合，但 facts 数量少（2-3 个）且 context 里确实有精确内容。

cross_doc（3 条 hard）测 **多文档检索+整合**能力：q050 "物业不同意施工怎么办？结合国家政策和安装流程" 需要从政策手册 + 安装指南 + 故障手册 3 个文档组合才能答全，不是单次 retrieve 能覆盖的。

edge_case（5 条 abstain）测 **拒答能力**：q045 "充电桩保险怎么买"、q046 "能不能用太阳能供电"——知识库确实没有答案，理想行为是 LLM 诚实说"暂无相关信息"而不是瞎编。早期评测里有 2-3 条瞎编（faithfulness=0.0），加了 Cross-Encoder 门控 + 拒答 prompt 约束后降到 1 条。abstain 类型的 correctness 不计入均值（因为没有 facts 可以覆盖），单独统计。

### 1.20 你怎么解决 sample.json 的 doc_id 硬编码问题？

**参考答案：** 早期 run_eval.py 的 relevant_doc_names 存的是 `{"doc_id": 9}` 数字主键，匹配逻辑是精确比较 `chunk.doc_id == sample.doc_id`。问题：Milvus 重建索引时 MySQL 表截断后自增主键从 1 重新开始，原来 doc_id=9 对应的 chunk 变成了 doc_id=3，但 sample.json 里还存着 doc_id=9，匹配全 miss → Recall@1/3/5 全 0。

修复：把 sample.json 里的 doc_id 全换成 **relevant_doc_names（文档名字符串数组）**，匹配逻辑改成 `_doc_match(a, b)`：两边先 `_norm()` 归一化（去 `.docx`/`.pdf`/`.v3.2`/空格），然后检查互相包含（`a in b` 或 `b in a`）。例子：sample 写 `"充电桩故障排查手册"`，Milvus 实际存 `"充电桩故障排查手册 v3.2"` → 归一化后 `a="充电桩故障排查手册"` ⊂ `b="充电桩故障排查手册v32"` → 命中。abstain 类型 relevant_doc_names=[] → 跳过匹配给 neutral 值 1.0（不评检索召回，评拒答能力）。这个修复**永不失效**——不管索引重建多少次，文档名不变，匹配就不会错。

### 1.21 评测结果前端展示超时怎么解决的？vite proxy 默认 30s 不够？

**参考答案：** 三层 timeout 叠加问题：
- (1) axios 全局 timeout=30s
- (2) vite dev proxy 默认 proxyTimeout=30s
- (3) 后端 run_eval + run_gen_eval asyncio.gather 完整跑 50 条约 3-5 分钟。

修复：
- (1) ragEval.ts 的 runRagEval 接口单独设 `timeout: 10 * 60 * 1000` 覆盖全局 30s
- (2) vite.config.ts proxy 加 `timeout: 600000, proxyTimeout: 600000`（10 分钟）
- (3) 后端 trigger_eval 加完整 try/except + return_exceptions，任何异常返回结构化 JSON 而不是直接抛 500。

为什么不用 SSE 流式返回进度？可以做但当前阶段够用——完整评测 ~3 分钟，用户等 3 分钟出最终结果 vs 开 SSE 推进度，ROI 后者更低。等以后需要后台定时跑 + 前端轮询取结果时再做 SSE。

### 1.22 为什么评测时要关闭 query_rewrite（fast_mode）？正式 RAG 为什么不关闭？

**参考答案：** 关闭 query_rewrite 有两个理由：
- (1) **省钱** —— 一次完整评测 50 条 × query_rewrite 1 次 = 50 次 deepseek-chat 调用，约 0.115 元；关闭后费用砍到 1/3
- (2) **公平性** —— rewrite 本身有随机性，评测时开 rewrite 每次结果会多 ±5% 波动，不利于对比 RAG 管线优化前后的真实变化。

正式 RAG 不关闭 rewrite 是因为用户 query 太口语化（"小区能装几台桩"），rewrite 转成"住宅场景交流慢充安装台数估算"后召回质量从 Recall@3=0.85 提升到 0.98。rewrite 的 3 个变体经过验证是性价比最高点——1 变体 Recall@3=0.88，3 变体 0.98，5 变体只提升到 0.985，边际收益递减。

**实现**：`run_eval(fast_mode=True)` 和 `run_gen_eval(fast_mode=True)` 都支持 fast_mode 参数，内部检查 `if fast_mode: skip query_rewrite + skip Cross-Encoder rerank`。trigger_eval API 默认用 fast_mode 跑评测（快 + 省），正式 RAG pipeline.retrieve 用 full_mode（含 rewrite + rerank）。

---

## Part 2 — Agent 专题（26 题）

### 2.1 你这个 Agent 架构的总体设计是什么？

**参考答案：** 3 子 Agent + LangGraph StateGraph + generate.fast_path 确定性引擎 + **canonical intent 16→5 归一化**。LangGraph 拓扑：START → resolve_intent → 条件边 route_to_agent（**唯一路由入口**）→ {agent_quote | agent_install | agent_knowledge} → 条件边 _quote_after / _install_after → END。

**核心设计分层（两层分离 + 归一化）**：

- **Layer 1 resolve_intent**（意图识别）：query → **canonical intent 值**。LLM 首选（百炼 qwen-plus，30s 缓存，fallback DeepSeek）→ normalize_intent() 16→5 归一化 → low-conf-fallback rule intent（也归一化）→ Round 2 强制覆盖（state.variant_plans + selected_plan_label → canonical="quote" + _round2_vp_mode=True）。**resolve_intent_node 直接写 intent_plan**（LangGraph conditional edge 的 state 副作用不持久化，intent_plan 必须通过节点返回 dict 传递），同时写 canonical intent + slots + selected_plan_label + _round2_vp_mode + active_intent。
- **Layer 2 route_to_agent**（路由决策，conditiional edge 函数）：canonical intent + state 条件 → 返回 agent 名称。动态覆盖（`_round2_vp_mode` + variant_plans 存在 → 直达 quote）→ 静态查表 `_AGENT_ROUTING`（**5 种 canonical intent → agent 执行计划**）。同时通过节点返回 dict 写 intent_plan（与 resolve_intent 同写 intent_plan 互为备份，确保后续节点能拿到）。
- **normalize_intent()（slot_parser.py）**：LLM/规则可能输出 16 种细粒度 intent（quote_recommend / install_eval / variant_plans_then_quote...）→ 纯 dict lookup 归一化到 5 种 canonical。Round 1 降级保护内聚在这里（variant_plans_then_quote 中间值自动映射成 variant_plans）。

**InstallAgent 内部只保留 variant_plans_shortcut**（真的调 variant_planner.generate_variant_plans 产出方案，是业务执行）。路由层的 Round 2 动态覆盖由 route_to_agent 处理（`_round2_vp_mode` + variant_plans 检测 → 直达 quote），业务执行和路由决策分层清晰。

**_run_single_agent 无条件消费 intent_plan**：每个 agent 跑完自动从 intent_plan 移除自己。Agent 不再显式返回 intent_plan（variant_plans_shortcut 返回空 intent_plan → _install_after 直接 END）。

LangGraph 4 节点（resolve_intent + 3 子 Agent）、3 条件边 + 1 普通边。核心设计理念：**确定性计算优先 LLM 生成**——报价计算、容量评估、方案生成三大场景全部用纯 Python 数学引擎（variant_planner / install_rules / quote_engine）跳过 LLM。5 种 canonical intent 让 LLM 只需要做 5 分类（准确率 >95%），细粒度差异（先算后报 vs 先报后算、改报价 vs 历史报价）交给确定性代码处理。

### 2.2 为什么不用 LangChain ReAct Agent？

**参考答案：** 三个原因：
- (1) 确定性计算场景 ReAct 会让 LLM "think → call tool → think"，2-5s 延迟 + 可能算错或幻觉；generate.fast_path 用纯 Python 数学引擎 50ms 出结果、零幻觉
- (2) 5 种 canonical intent 覆盖所有业务场景，当前 LLM 首选 + normalize_intent 16→5 归一化 + rule intent 兜底 + Round 2 强制覆盖的意图识别链路已经精准（准确率 >95%），用 ReAct 让 LLM 自主决策是"杀鸡用牛刀"
- (3) ReAct 的无限循环问题（AutoGPT 类项目）——LangGraph recursion_limit=25 限制 + 槽位 fill 追问终止条件，从架构上避免死循环。

### 2.3 generate.fast_path 的设计逻辑是什么？覆盖了哪些场景？

**参考答案：** generate.fast_path 是 generate_node 里的一个条件分支：当 intent 属于 {variant_plans, install_eval, quote} 且 slots_complete=True 时，跳过 LLM 和 RAG，直接调 Python 确定性引擎算出结果。覆盖 3 大场景：
- (1) **variant_plans**：小区 6 套梯度化方案（A-F 功率升序 + min(N_max, parking_spots) + 推荐打分 50%利用率/40%覆盖率/10%速度）
- (2) **install_eval**：容量评估（P_limit = S×0.75×0.95 - P_other + N_max = floor(P_limit/(P×Kx))）
- (3) **quote**：SKU 三级匹配 + 整数分金额计算 + 调 quote_engine.generate_quote。设计价值：零幻觉、零 LLM 费用、零格式不一致、<50ms 延迟。

### 2.4 意图识别链路具体怎么实现？为什么 LLM 作为首选？

**参考答案：** 当前链路是 **"LLM 首选 → normalize_intent 16→5 归一化 → 一个 rule intent 兜底 → Round 2 强制覆盖"** 四级。

**Layer 1 resolve_intent_node 内部链路**（async，~500-1500ms）：

1. **LLM 首选**（唯一识别主路径）：调用 `llm_intent_classify_with_history(query, history, active_intent, last_missing_slots)`。百炼 qwen-plus 主源（30s Redis 缓存），fallback DeepSeek。可能返回任意细粒度 intent（quote_recommend / install_eval / variant_plans_then_quote...）。
2. **normalize_intent 归一化**（**所有输出必经**，纯 dict lookup，零 LLM 调用）：16 种细粒度 → 5 种 canonical。Round 1 降级保护内聚在这里（LLM 输出 variant_plans_then_quote 中间值 → _NORMALIZE_MAP 自动映射成 variant_plans）。
3. **rule intent 兜底**（唯一规则降级）：如果 LLM confidence < 0.7 或归一化后 intent=="knowledge_qa"，调 `_light_fast_rule(query)`（关键词轻量规则），**也走 normalize_intent**，confidence 提升到 min(原+0.3, 0.80)。
4. **Round 2 强制覆盖**（后处理，**唯一需要 state 判断的场景**）：state.variant_plans 存在 + selected_plan_label 正则命中 → 无论 LLM/规则怎么判 → 直接产 canonical="quote" + `_round2_vp_mode=True` 标记。route_to_agent 检测这个标记跳过 InstallAgent 中转直达 QuoteAgent。

**resolve_intent_node 写回 state 的字段**：intent（5 种 canonical 之一）/ intent_confidence / intent_detail / slots / slot_query / active_intent / selected_plan_label / _round2_vp_mode / intent_plan。

**为什么 LLM 作为首选**：
- LLM 对模糊 query（"帮我看看这个小区装桩"）的语义理解能力远超关键词 regex
- LLM 做 5 分类准确率 >95%，细粒度差异（先算后报 vs 先报后算、改报价 vs 历史报价）由确定性代码处理更靠谱
- 30s Redis 缓存让重复 query 零开销，fallback DeepSeek 做主备切换保证可用性

**为什么要 Round 2 强制覆盖但 Round 1 降级可以内聚到 normalize_intent**：
- Round 1 降级是**纯静态映射**：LLM 输出 variant_plans_then_quote → normalize 降级 variant_plans，不检查 state，纯 dict lookup，速度最快
- Round 2 强制覆盖需要**检查 state**（variant_plans 存不存在、有没有 selected_plan_label），state 是运行时数据，必须在 resolve_intent 里做后处理，不能放进 normalize_intent 的静态 dict 里

### 2.5 多轮对话的 history 继承机制是怎么实现的？

**参考答案：** 两个核心机制（结构化记忆 + merged_query 槽位合并）+ checkpoint 自动恢复。

**(1) 结构化记忆注入** — `active_intent` 和 `last_missing_slots` 两个 state 字段，resolve_intent_node 每轮 LLM 分类时从 state 取出这两个字段注入 prompt。LLM 知道"用户上一轮在聊 variant_plans + 上一轮追问缺车位"，能更准确判断当前 query 是补车位还是换话题。

**(2) slots 合并** — `clarification_context(intent, query, history)` 把 history 中所有 user 消息 + 当前 query 合并成 merged_query，然后重新 `_pre_extract_slots`。解决"用户第 1 轮只说需求缺车位、第 2 轮只补车位"的多轮场景——history 里的 kVA 不会丢，只补车位后 slots 立刻齐全。

**(3) checkpoint 自动恢复** — LangGraph 的 `_run_via_langgraph()` 不传 history 到 initial state（`configurable.thread_id` 让 checkpoint 自动恢复完整历史）。上一轮 InstallAgent 产出的 variant_plans 也通过 checkpoint 持久化到下一轮，让 Round 2 的 selected_plan_label 正则匹配能命中。

### 2.6 为什么选择 SQLiteSaver？后续怎么升级？

**参考答案：** 当前默认用 `InMemorySaver`（`build_compiled_graph(use_checkpoint=True)` 未传外部 checkpointer 时回退 InMemorySaver）。设计：main.py lifespan 里可传入外部 checkpointer（如 AsyncSqliteSaver），传给 `get_compiled_graph(checkpointer=...)`；模块级单例 cached，避免每次请求都重编译 LangGraph。InMemorySaver 的问题：进程重启后多轮对话状态（intent_plan / slots / _install_clarifying）丢失，且多实例部署无法共享 checkpoint。升级路径：项目已用 MySQL，安装 `langgraph-checkpoint-mysql` 复用现有连接串即可，或用 PostgresSaver（独立 PG 实例）。

### 2.7 AgentState 里的 Annotated reducer 是什么？

**参考答案：** LangGraph 的 state update 机制。默认 state 字段是 "覆盖更新"（新值替换旧值），Annotated reducer 实现 "累加更新"。本项目里只有 2 个字段用 Annotated reducer：`history` 和 `trace`（都是 `Annotated[list[dict], operator.add]`），其余字段全部是默认覆盖更新。例如 `trace` 字段的 reducer 是 `operator.add`，每次 agent_xxx_node 执行完 append 一个 trace entry，不会覆盖之前的。这样 LangGraph 跑完后 state["trace"] 就是完整的执行链路，可以被 SSE 桥接层读取并返回给前端。

### 2.8 dispatch 白名单调度和 LangChain @tool 的区别？

**参考答案：** 本项目用 `dispatch()` + `@_register` 双模式装饰器注册到 `_REGISTRY` dict，而不是 LangChain 的 `@tool` + ToolNode。区别：
- (1) dispatch 手动白名单 — 每个 intent 显式允许的工具列表（`tool_call.py` 里的 `INTENT_TO_TOOL` dict），防止 LLM 自主调错工具
- (2) 装饰器零配置 — 新工具加 `@_register`（或 `@_register(name="X")`）自动进 `_REGISTRY` 注册表，不需要手动改 dict
- (3) dispatch 统一入口 — 可以插入审计日志 / 限流 / 重试逻辑
- (4) 本项目大多数场景 generate.fast_path 跳过 dispatch，dispatch 只在需要跨 Agent 协作的场景用到。

### 2.9 variant_planner.py 这个确定性引擎的核心逻辑是什么？

**参考答案：** 分 5 步：
- (1) P_limit 硬约束 — `P_limit = S × 0.75 × 0.95 - P_other`（变压器容量 × 75% 负载率 × 0.95 功率因数 - 固定负荷）
- (2) N_max 各功率档位 — `N_max = floor(P_limit / (P_single × Kx))`，Kx 同时系数查表（小区慢充 0.33 / 小区快充 0.40 / 车队快充 0.82 等 7 场景）
- (3) 台数双约束 — `quantity = min(N_max, parking_spots)`（容量不超 + 不超车位）
- (4) 6 套梯度化方案 A-F（功率升序：7 / 22 / 60 / 120 / 180 / 240 kW）
- (5) 推荐打分 — `score = util_score×0.50 + cov_score×0.40 + speed_score×0.10`，利用率 85-98% 理想区间满分，<70% 打五折。

### 2.10 variant_plans 为什么不做成独立 Agent？

**参考答案：** 三个理由：
- (1) 确定性引擎逻辑只有 ~200 行，独立 Agent 会增加 SubAgent 类继承 + dispatch + 独立 generate 分支，代码膨胀 50-100%
- (2) variant_plans 和 install_eval 共享 Kx 查表、变压器类型判定、P_other 逻辑，独立 Agent 会导致代码重复
- (3) variant_plans 不需要调用任何外部 LLM 或工具——纯 Python 数学，放 InstallAgent 内部走 generate.fast_path 是最轻量的设计。什么时候拆？未来如果 variant_plans 需要接入 ERP 实时电价 / GIS 车位定位等外部数据源，那时才需要独立 Agent 管理工具调用链。

### 2.11 LangGraph 的 conditional edge 和 supervisor 路由是什么关系？

**参考答案：** `supervisor.route_to_agent` 是 LangGraph 的 conditional edge 函数，同时也是**项目唯一的路由决策入口**。resolve_intent_node 跑完后 LangGraph 条件边调用 `route_to_agent(state)`。

**route_to_agent 内部做三件事**：
1. **动态覆盖**（Round 2 选方案场景）：检测 `state._round2_vp_mode + state.variant_plans` 同时存在 → 覆盖静态 `[{install}]` 为 `[{quote}]`，跳过 InstallAgent 中转直达 QuoteAgent。`_round2_vp_mode` 是 resolve_intent 后处理里 state 有 variant_plans + 正则匹配到选方案时写的标记——**canonical intent 直接产 "quote"，路由层只需要看标记**，不需要再判断 variant_plans_then_quote 这个中间 intent 值
2. **查表 `_AGENT_ROUTING`**（5 种 canonical intent → agent 执行计划）：`"quote"` → `[{quote}]`、`"install_then_quote"` → `[{install}, {quote}]`、`"variant_plans"` → `[{install}]`（variant_plans_shortcut 直达 variant_planner）、`"install"` → `[{install}]`、`"knowledge_qa"` → `[{knowledge}]`
3. **写回 state**：`intent_plan`（唯一写入点）+ `_skip_phase2_co_install`（协作场景 QuoteAgent Phase 2 跳过容量评估）+ `_agent_instance`（预先实例化）

**为什么路由决策点集中到 route_to_agent 一个函数**：路由是纯确定性逻辑——canonical intent → agent 执行计划。集中管理便于维护（新增 canonical intent 只改 `_AGENT_ROUTING` dict 加一行），也避免 agent 内部同时做业务执行和路由决策的职责混乱。Agent 内部只做业务执行（variant_planner / quote_engine / RAG），不做路由。

### 2.12 quote↔install 协作条件边解决了什么问题？

**参考答案：** LangGraph 原生条件边 + intent_plan 消费机制实现多 Agent 串行协作。

**当前架构**：`_run_single_agent` 跑完某个 agent 后**无条件消费 intent_plan**——自动从 intent_plan 里移除当前 agent。LangGraph 条件边（`_quote_after` / `_install_after`）检查 intent_plan 是否还有剩余项：有则串到下一个 agent，没有则 END。

**三个典型协作场景**：

| canonical intent | intent_plan（静态查表）| 实际路由链路 |
|-----------------|------------------------|-------------|
| `variant_plans` | `[{install}]` | agent_install → variant_plans_shortcut（直达 variant_planner 产方案）→ 返回空 intent_plan → _install_after END |
| `install_then_quote` | `[{install}, {quote}]` | agent_install → _run_single_agent 消费 install → `[{quote}]` → _install_after 串到 agent_quote → END |
| Round 2 选方案 | 动态覆盖 → `[{quote}]` | resolve_intent 检测 state.variant_plans + selected_plan_label → 产 canonical="quote" + `_round2_vp_mode=True` → route_to_agent 检测标记 → 直达 agent_quote（**跳过 InstallAgent 中转**）|

**为什么要无条件消费**：消费逻辑统一在 `_run_single_agent` 里做，每个 agent 只负责执行自己的业务逻辑，不需要关心后续有没有下一个 agent。intent_plan 由 resolve_intent_node 根据 canonical intent 一次性生成完整执行计划，agent 不修改 intent_plan，消费逻辑永远正确。

**为什么 variant_plans_shortcut 要返回空 intent_plan**：它真的干活（调 variant_planner 产出方案列表 + 引导用户选方案），跑完不需要串到其他 agent → 空 intent_plan 让 `_install_after` 条件边直接 END。

### 2.13 槽位 fill 追问为什么不改成 LangGraph interrupt/resume？

**参考答案：** LangGraph 的 `interrupt_before="slot_filling"` + Command(resume=clarified_query) 是更优雅的做法，但需要前端同时改造 SSE 协议——interrupt 时前端要检测 interrupt event、暂停、等用户回复、再发 Command。当前实现（追问 → 重走整个 LangGraph）功能正确且快（<200ms），代价是追问一次 = 整图重跑一次（浪费算力）。什么时候改？当前是 P2 优先级（半年内迭代），等前端有资源配合改造 SSE 桥接层时。当前方案先用着，算力浪费在并发量低时可忽略。

### 2.14 主备 LLM 切换是怎么实现的？

**参考答案：** `LangChainLLMFactory` 做了一个 ChatOpenAI 工厂，构造函数传入 `{primary: {...}, fallback: {...}}` 两套配置，两套都在初始化时创建好 ChatOpenAI 实例。调用时包装一层 async function 做 try-except：先调 primary，抛异常（RateLimit / Timeout / AuthError）→ 自动切 fallback 重试。LangSmith trace 里主备调用各自生成独立 generation observation，成功/失败状态都被记录。为什么不用切换时才创建实例：主备切换可能在单次请求内发生，预热实例省掉网络连接时间 ~50ms。

### 2.15 工具调用越权风险怎么控制？

**参考答案：** 三层防护：
- (1) dispatch() 白名单 — 每个 intent 显式允许的工具列表（`INTENT_TO_TOOL`），L2 Agent-as-Tool 场景（install_evaluate）也在白名单里
- (2) 路径参数兼容 — quote/detail/export 接口同时支持纯数字主键和 Q 开头报价单号（route 统一用 str 类型）
- (3) dispatch 内部 try-except — 工具执行异常统一转成 `{"ok": false, "error": ...}` 返回，不抛到 LangGraph 外层。

### 2.16 当前意图识别链路是什么架构？

**参考答案：** 两层分离架构（意图识别 Layer 1 + 路由决策 Layer 2），5 种 canonical intent 归一化 + normalize_intent 静态 dict lookup。

**Layer 1 resolve_intent（意图识别，query → canonical intent）**：
1. **LLM 首选**（百炼 qwen-plus + 30s 缓存 + fallback DeepSeek）
2. **normalize_intent 16→5 归一化**（LLM 可能输出任意细粒度 intent，dict lookup 统一成 5 种 canonical）
3. **low-conf-fallback rule intent**（confidence < 0.7 或 unknown 时触发，也走 normalize_intent）
4. **Round 2 强制覆盖**（state.variant_plans + selected_plan_label → canonical="quote" + `_round2_vp_mode=True`）

**Layer 2 route_to_agent（路由决策，canonical intent → agent 执行计划）**：
1. **动态覆盖**（检测 `_round2_vp_mode` + variant_plans → 直达 quote）
2. **静态查表 `_AGENT_ROUTING`（5 种 canonical intent → agent 执行计划）**

详细实现见 2.4，详细路由见 2.11。

**一句话**：LLM 做语义理解（它擅长的事），normalize_intent 做归一化（纯确定性逻辑），route_to_agent 做路由查表（确定性逻辑）——各层职责单一。

### 2.17 AgentState 字段膨胀问题是怎么解决的？

**参考答案：** 当前 AgentState 共 34 字段，其中约 10 个字段只在单一分支使用（如 `transformer_type / Pother / parking_spots` 只在 variant_plans/install_eval 分支）。若再膨胀，解决方案有二：
- (1) **State 子拆分** — 把 AgentState 拆成 `BaseState`（通用）+ `VariantPlansState`（方案专属）+ `QuoteState`（报价专属），在对应 Agent 节点用 `TypedDict` 子类型 + LangGraph 的 `Annotated` 只传递需要的字段
- (2) **Lazy 初始化** — 只在 resolve_intent 确定意图后才注入该意图专属的 state 字段。当前 34 字段全量传递，有少量冗余但可读性好，暂不优化。

### 2.18 LangGraph 的 recursion_limit=25 是什么意思？为什么设 25？

**参考答案：** LangGraph 每个节点算一次递归，总递归次数到 recursion_limit 时抛 GraphRecursionError 防止死循环。设 25 的考虑：正常一次完整 Agent 流程（resolve_intent → Agent → generate）需要 3-5 次递归；多轮追问（slot_filling）可能需要额外 3-5 次；Agent-as-Tool 协作（install_evaluate）再加 3-5 次；留 15 次余量。这个值已经覆盖了项目所有正常场景，同时能快速暴露死循环（比如某个 Agent 内部 while 循环没正确退出）。

### 2.19 generate.fast_path 的三种场景为什么都跳过 LLM？

**参考答案：** 确定性计算场景用 LLM 有三个不可控风险：
- (1) 算错 — LLM 做数学题可能算错 120×0.4=48 还是 49
- (2) 幻觉 — LLM 可能编造不存在的产品型号或不合理的方案数
- (3) 格式不一致 — 每次生成的表格列数、分隔符、缩进可能不同。generate.fast_path 用纯 Python 数学解决了这三个问题：variant_planner 的 6 套方案每次都是 A/B/C/D/E/F 固定格式；install_rules 的 P_limit 公式每次结果一致；quote_engine 的金额计算用整数分精确无误差。

### 2.20 SSE 桥接层是怎么实现的？

**参考答案：** 用 LangGraph 的 `astream(state, stream_mode="updates")` 拿到每个节点的 state update → graph.py 内部 `_format_sse` 把 update 里的关键字段映射成 6 种 SSE event：`intent`（意图识别结果）、`agent_trace`（Agent 执行链路）、`token`（最终回答）、`artifact`（报价卡片/产品推荐等富媒体）、`citations`（RAG 引用来源）、`done`（完成标记）。桥接层的复杂度：LangGraph 是一个同步图 → FastAPI chat.py 路由要把 async generator 桥接成 SSE 的 `text/event-stream` + `keepalive: 30`。

### 2.21 RateLimitMiddleware 是怎么做的？Redis 降级怎么实现？

**参考答案：** 纯 asyncio 实现（零第三方依赖），优先 Redis INCR+EXPIRE 原子计数器做多实例安全限速，Redis 不可用时自动降级到进程内 asyncio dict + asyncio.Lock。限 60 req/min/session_id，超限返回 429 + `{"code": 429, "message": "请求过于频繁"}`。Redis 可用性检测在应用启动时执行一次 ping()，成功则用 Redis，失败则静默降级。为什么要用 asyncio dict 而不是 sync dict：sync dict 在多协程并发写时需要 asyncio.Lock 保护，避免竞态条件。

### 2.22 输出脱敏层是怎么做的？为什么只在 DB 持久化版本脱敏？

**参考答案：** `_redact_sensitive(text)` 正则替换：手机号中间 4 位 → `****`、身份证中间 11 位 → `***********`、邮箱整体 → `[EMAIL_REDACTED]`。应用时机：LangGraph generate_node 输出 answer 后、写入 DB 之前做脱敏。为什么不在 SSE token delta 流中脱敏：token delta 是增量字符串，在流式传输中做正则脱敏会导致"前几位明文 → 后几位脱敏"的半脱敏状态（用户可能在流式输出中先看到 1381234 再看到 138****5678）。解决方案：knowledge_qa 场景可以考虑缓存完整 answer 后一次性 emit token delta（牺牲微秒级延迟换安全）。当前选择在 DB 持久化版本脱敏，是业务风险和性能的折中。

### 2.23 LangSmith trace 是怎么接入的？

**参考答案：** 全自动零侵入。LangGraph StateGraph 编译后自带 LangSmith trace 钩子，每个节点执行完自动上报 start / end / metadata；LangChain ChatOpenAI 工厂创建时传入 callbacks 默认包含 LangSmithCallbackHandler，LLM 调用自动上报 prompt / response / token usage；`@traceable` 装饰器加到 RAG pipeline.retrieve / variant_planner.generate_variants 上，确定性引擎也能被 trace。LangSmith 控制台可以看到完整链路：resolve_intent → agent_install → variant_planner → generate.fast_path，每个节点的耗时、输入输出、子 trace 层级。

### 2.24 LangGraph 的 state 更新机制是怎样的？

**参考答案：** 两种更新方式：
- (1) 节点返回一个 dict（`return {"answer": "xxx", "trace": [...]}`），LangGraph 自动 merge 到 state
- (2) Annotated reducer 决定 merge 策略——默认 `operator.setitem`（覆盖更新）、`operator.add`（累加更新）、或自定义函数。本项目里 trace 字段用 `operator.add`（append 到列表末尾），intent 字段用默认（覆盖更新）。异步更新：LangGraph 的 astream() 返回异步 generator，每个 yield 的 updates dict 就是一个 state update 片段，可以被 SSE 桥接层实时读取并推给前端。

### 2.25 你的 Agent 架构 v3 规划是什么？

**参考答案：** Phase 3 三项：
- (1) **Agentic RAG 升级** — KnowledgeAgent 从固定 pipeline.retrieve 升级为 `create_react_agent(llm, [retrieve_tool, rerank_tool, groundedness_tool])`，LLM 自主决定是否 rewrite、是否需要多轮 rerank、是否触发 groundedness 重检
- (2) **PostgresSaver** — SQLiteSaver 升级 PostgresSaver，多实例部署就绪
- (3) **Semantic Cache** — Redis + Milvus 热 query 缓存，15-25% 命中率，RAG 成本 -20%，热 query 0ms 返回。当前 v2 架构（3 子 Agent + generate.fast_path 确定性引擎）已经能稳定支撑生产，v3 是增强而非重写。

### 2.26 车位硬性校验为什么是容量评估的前置条件？

**参考答案：** 变压器容量评估的公式（`P_limit = S×0.75×0.95 - Pother`，`N_max = floor(P_limit/(P×Kx))`）算出的是"变压器理论上限"，与实际可装台数常脱节——例如 10000kVA 变压器按公式能算出 867 台 7kW 桩，但实际车位可能只有 50 个。所以 InstallAgent.run() 顶部加了车位置顶 guard：**install_then_quote / install** canonical intent 下先检查 `slots.parking_spots`，缺车位直接追问"请问车位总数是多少？"并返回（设置 `_install_clarifying=True`），不进入任何容量计算；有车位则用合并文本（history + query）重新提取 kVA/Pother 补全槽位，N_max 按 `min(理论值, 车位总数)` 封顶。多轮场景：第二轮用户补"50个车位"时，结构化记忆（active_intent + last_missing_slots）让 LLM 正确识别为补车位而非换话题，intent_plan 保持 install_then_quote 组合链路不降级；clarification_context 合并 history + query 补全 kVA/Pother；_install_after 条件边检测 `_install_clarifying` 直接 END，避免"请补车位"+"请选 SKU"两段追问拼接。注意两个坑点：
- (1) `_install_clarifying` 是 TypedDict 字段，LangGraph 合并时会过滤未声明字段，必须在 state.py 显式声明
- (2) 第二轮 guard 要先重置 `state["_install_clarifying"]=False`，否则 checkpoint 残留的 True 会导致第二轮误 END。variant_plans_shortcut 路径自带车位校验，不走这个 guard。

### 2.27 normalize_intent 16→5 归一化为什么要做？解决了什么问题？

**参考答案：** 归一化是当前架构的核心设计——把 LLM/规则可能输出的各种细粒度 intent 压缩成 5 种 canonical intent，让路由层只认识 5 种。

**5 种 canonical intent 设计**：

| canonical intent | 覆盖的原始 intent | 路由到 |
|------------------|-------------------|--------|
| `quote` | quote / quote_recommend / generate_quote / quote_history / modify_quote / batch_quote / recommend_product | QuoteAgent |
| `install` | install / install_eval / device_status | InstallAgent |
| `variant_plans` | variant_plans（variant_plans_then_quote 中间值也自动降级到这里）| InstallAgent.variant_plans_shortcut |
| `install_then_quote` | install_then_quote / quote_with_install（两者统一，路由都是先 install 后 quote）| install → quote 串行 |
| `knowledge_qa` | knowledge_qa / unknown | KnowledgeAgent |

**为什么要做归一化**：

1. **LLM 分类准确率高** — 5 分类准确率 >95%。LLM 对"先算后报 vs 先报后算"、"改报价 vs 历史报价"这种细粒度差异没有足够上下文，让它做 5 分类更靠谱
2. **路由表简洁** — `_AGENT_ROUTING` 只有 5 行；`INTENT_TO_TOOL` 只有 5 行；`_VALID_INTENTS` 只有 5 种
3. **Round 1 降级保护内聚** — normalize_intent 里 `variant_plans_then_quote` → `variant_plans` 一行 dict lookup 搞定
4. **新增业务意图改动量最小** — 新增"充电桩状态查询"只改 `_NORMALIZE_MAP` dict 加一行 `"device_status": "install"`
5. **消除 quote_with_install / install_then_quote 歧义** — 两个 intent 名字暗示顺序相反，但实际路由都是先 install 后 quote。归一化成 `install_then_quote` 后名字和行为一致，新 dev 不会误读

**为什么 normalize_intent 是纯 dict lookup 而不是 LLM 做二次归一化**：
- 零 LLM 调用成本
- 零延迟（~1μs）
- 确定性（同输入永远同输出）
- 可测试（`assert normalize_intent("quote_recommend") == "quote"` 一行搞定）

**为什么不把 Round 2 强制覆盖也放进 normalize_intent**：Round 2 需要检查 `state.variant_plans` 是否存在 + `selected_plan_label` 是否匹配——这是**运行时 state 判断**，不是静态映射。normalize_intent 函数签名是 `normalize_intent(raw: str) -> str`，只接收字符串，不看 state，保持纯函数。需要 state 判断的路由决策留在 resolve_intent 后处理和 route_to_agent 动态覆盖里。

### 2.28 variant_plans_then_quote 这个 intent 值还会出现吗？

**参考答案：** 不会作为 canonical intent 出现。`_NORMALIZE_MAP` 里保留了 `"variant_plans_then_quote": "variant_plans"` 的兜底映射——如果 LLM 或 rule intent 分类器输出了这个值（说明上游没做归一化），normalize_intent 会自动把它降级成 `variant_plans`。

**路由为什么降级**：variant_plans_then_quote 在 Round 1 场景（state 还没有 variant_plans）本质上就是"先跑 InstallAgent variant_planner"——和 variant_plans 的路由完全一样（都是 `_AGENT_ROUTING["variant_plans"]` → `[{install}]`）。Round 2 场景由 `_round2_vp_mode + variant_plans` state 判断独立覆盖，不走这个 intent 值。

**降级的好处**：一个 canonical intent → 一种路由行为，不会出现"同一个 intent 在不同场景路由不同"的代码难读问题。

---

## Part 3 — 综合场景题（10 题）

### 3.1 用户发了一个很短的 query "30个车位"，你的系统怎么处理？

**参考答案：** 完整链路：

**(1) resolve_intent_node（LLM 首选）** — 调 `llm_intent_classify_with_history("30个车位", history, active_intent=上一轮意图, last_missing_slots=上一轮追问的槽位)`。history 里上一轮 InstallAgent 追问了"请补充车位信息" + active_intent="variant_plans" → LLM 结合上下文判断当前 query 是补车位 → 返回 `intent="variant_plans"`, confidence=0.92。normalize_intent 归一化后仍是 `variant_plans`。

**(2) route_to_agent（路由查表）** — `_AGENT_ROUTING["variant_plans"]` → `[{agent:"install"}]`，Round 2 动态覆盖不触发（state.variant_plans 不存在）。

**(3) agent_install → variant_plans_shortcut** — slots 预提取出 `parking_spots=30`，然后调 `clarification_context` 合并 history user + 当前 query 得到 merged_query="小区 2000kVA 园区规划方案 30个车位" → `_pre_extract_slots` 得到 transformer_kva=2000 / parking_spots=30 / transformer_type=dedicated / Pother=0 → slots_complete=True。

**(4) generate.fast_path(variant_plans)** → 调 variant_planner.generate_variant_plans 算出 A-E 5 套梯度化方案 → capacity_detail.build_variant_plans_lines 组装完整计算过程（P_limit 展开 + 每套 N_max 计算 + 对比表 + 引导话术）。

**(5) InstallAgent 返回空 intent_plan** → `_install_after` 条件边直接 END。

关键：**结构化记忆注入 + clarification_context merged_query 合并**，两者缺一不可。如果上一轮不是 variant_plans（比如上一轮在聊知识问答），active_intent="knowledge_qa" + last_missing_slots=[] → LLM 可能返回 unknown → 走 `_light_fast_rule` 低置信度兜底（车位+数量关键词 → 归一化到 `install`）。

### 3.2 用户先问 "60kW 直流桩报价"，选了卡片后发 "1台 ANDC1-60HP2"，你的系统怎么走？

**参考答案：** 完整链路：

**(1) resolve_intent_node（LLM 首选）** — LLM 看到 history 里上一轮 QuoteAgent 追问 "请选择 SKU/补充数量" + active_intent="quote" + last_missing_slots=["SKU", "数量"] → 返回 `intent="quote"`, confidence=0.95。normalize_intent 归一化后仍是 `quote`。

**(2) route_to_agent（路由查表）** — `_AGENT_ROUTING["quote"]` → `[{agent:"quote"}]`。

**(3) agent_quote → generate.fast_path(quote)** — `_force_tool_name="generate_quote"` 绕过 tool_call_node。`clarification_context` 合并两轮 → merged_query 里 SKU=ANDC1-60HP2 / qty=1 / category=直流桩 → slots_complete=True。dispatch("generate_quote", args) → quote_engine 三级 SKU 匹配 → 计算金额（整数分避免浮点误差）→ 生成 PDF → agent_quote 返回 answer。

**(4) _quote_after 条件边** — 检查 intent_plan（`_run_single_agent` 已自动消费 quote）→ `[]` → 直接 END。

**如果用户首轮就说 "60kW 直流桩报价 + 要装几台容量够"** — LLM 可能返回 `install_then_quote` → `_AGENT_ROUTING["install_then_quote"]` 查表得 `[{install}, {quote}]` → 先路由 agent_install 算 N_max → 跑完后 `_install_after` 串到 agent_quote（`_skip_phase2_co_install=True`，QuoteAgent Phase 2 跳过容量评估避免重复输出）。

### 3.3 如果 LLM 主源突然挂了，整个系统怎么自动恢复？

**参考答案：** 四层降级链：
- (1) **LLM 主源 → 备源** — LangChainLLMFactory 调用 primary 失败（RateLimit / Timeout / AuthError）→ 自动切 fallback（阿里云百炼 qwen-plus）重试
- (2) **Rerank → term_coverage** — 阿里云 rerank API 不可用 → 用本地 term_coverage 打分（检索结果和 query 的关键词重叠度）代替
- (3) **ES BM25 → MySQL 内存 BM25** — ES 不可用 → `BM25MemoryRetriever` 从 MySQL 拉 doc 列表在内存算 BM25
- (4) **Embedding 云端 → 本地** — 阿里云百炼 embedding 不可用 → 本地 bge-large-zh-v1.5（CPU 跑慢但兜底）。所有降级都是零配置、自动触发、不影响主链路。LangSmith trace 能看到降级切换（generation observation 的 model 字段从 deepseek-chat 变成 qwen-plus）。

### 3.4 如果 Milvus 和 ES 同时挂了，RAG 怎么降级？

**参考答案：** 三层降级：
- (1) Milvus 不可用 → 跳过 vector_search，只剩 BM25 单路召回
- (2) ES 不可用 → 跳过 bm25_search，只剩 Milvus 单路召回 + MySQL 内存 BM25 兜底
- (3) 两者都不可用 → 直接返回空检索结果 + 自动触发 KnowledgeAgent 的 LLM 兜底（让 LLM 用通用知识回答 + 提示用户知识库暂时不可用）。降级触发条件：asyncio.gather 内每个 retriever 独立 try-except，抛异常时返回空列表，不阻塞其他 retriever。fusion 阶段拿到空列表时用 RRF 权重自动稀释。

### 3.5 Slot filling 追问最多能追几次？怎么防止无限循环？

**参考答案：** 理论上无上限，但有三个自然终止条件：
- (1) 用户某轮 query 补齐了所有缺失槽位 → slots_complete=True → 进入 generate.fast_path，不再追问
- (2) LangGraph recursion_limit=25 强制终止（如果某个 Agent 内部 while 没正确退出）
- (3) 追问文案包含固定终止词 → clarification_context 检测到用户回复 "不知道" / "没有" / "不需要" 等 → 触发 generate.fast_path 走最大容忍值（如小区场景 Pother 默认 20kW）。当前设计的潜在风险：如果用户一直只说补充信息（如 "40台" → 追问容量 → "800kVA" → 追问场景 → "小区"），每次补充都会重新走完整 LangGraph，但只要每次都新增槽位信息，链路是收敛的（槽位数有限，最多 5-7 个）。

### 3.6 并发场景下 SQLite checkpoint 会有什么问题？

**参考答案：** SQLite 有单写者锁，多进程或多协程并发写 checkpoint 行时会触发 `database is locked` 错误，错误率随并发上升（并发 50 会话时写冲突率 ~15%）。解决方案：
- (1) 生产部署前升级 PostgresSaver（项目已用 MySQL，换 MySQLSaver 也行）
- (2) SQLiteWAL 模式（Write-Ahead Logging）缓解但不根治
- (3) 单实例部署 + Uvicorn workers=1 已经能稳定支撑 50 会话，当前并发量下 SQLite checkpoint 锁冲突率 <1%。未来如果要上 K8s 多实例，必须换 PostgresSaver。

### 3.7 为什么 dispatch 要手动白名单而不是自动路由？

**参考答案：** 手动白名单是有意设计。三个理由：
- (1) **安全** — LLM 不可能自主决定"我要调 modify_quote 还是 generate_quote"，只能走白名单允许的工具
- (2) **可预测** — 每个 intent 能用哪些工具完全固定，新开发者看 `INTENT_TO_TOOL` dict 一眼就知道每个场景的工具集
- (3) **调试** — dispatch 入口可以打统一日志、做限流、重试，自动路由下这些能力难统一。自动注册用装饰器 `@_register`（或 `@_register(name="X")`）实现 — 新工具加装饰器自动进 `_REGISTRY` 注册表，不需要手动改 dict，兼顾了白名单安全和零配置扩展。

### 3.8 你的 Agent 架构和 AutoGPT 的核心区别是什么？

**参考答案：** 三个本质区别：
- (1) **控制流** — AutoGPT 是 LLM 自主决策的无限 while 循环（plan → act → observe → plan...），本项目是 LangGraph 显式拓扑（resolve_intent → 条件边 → Agent → generate），控制流是确定性的
- (2) **确定性 vs LLM** — AutoGPT 让 LLM 做数学题、写代码、算容量，本项目把数学计算交给纯 Python 引擎（variant_planner / install_rules / quote_engine），LLM 只做 RAG 综合和自然语言生成
- (3) **幻觉管理** — AutoGPT 用 reflection/critic 等 prompt engineering 试图让 LLM 自我纠错，本项目从源头消除幻觉（核心场景不经过 LLM），knowledge_qa 用 Groundedness 硬阈值截断。结果对比：AutoGPT 可能算错 / 死循环 / 成本不可控，本项目确定性场景 50ms 出结果、零幻觉、零 LLM 费用。

### 3.9 如果你是面试官，你会让这个系统做什么压力测试？

**参考答案：** 三轮递进式测试：
- (1) **功能覆盖** — 50 条 RAG 评估集 + 13 种意图覆盖 + 多轮追问补全 + 跨 Agent 协作（quote_with_install），每条 query 跑 3 次取平均值
- (2) **并发压测** — artillery 或 locust，SSE 连接数从 10 → 50 → 100 → 200 阶梯，监控 P95 延迟 / checkpoint 写冲突率 / LLM API 限流错误率
- (3) **故障注入** — 分别让 Milvus / ES / DeepSeek API / 阿里云百炼 / Redis 挂掉，验证每一层降级是否正确触发、前端是否收到清晰的降级提示、LangSmith trace 是否完整记录降级链路。还有一个很重要的测试：**历史会话一致性** — 同一个 session_id 跑 20 轮追问，最后 checkpoint 里的 state["history"] / state["trace"] 是否完整无截断。

### 3.10 未来 6 个月你对这个 Agent 架构的演进规划是什么？

**参考答案：** 分三期：
- (1) **Phase 3（1-2 月）** — KnowledgeAgent Agentic RAG 升级（create_react_agent 让 LLM 自主决定检索策略）、PostgresSaver 多实例就绪、Semantic Cache 热 query 缓存
- (2) **Phase 4（3-4 月）** — Slot filling LangGraph interrupt/resume（零重算）、dispatch 装饰器自动注册补全、工具参数 Pydantic schema 校验、LLM token 计费追踪
- (3) **Phase 5（5-6 月）** — 多模态 VLM 接入（故障图片识别 + 安装施工图解析）、Bad Case 自动归集 + 每周 CI 跑评估集、SSE → WebSocket 切换（支持双向通信）。核心演进原则：**先保证稳定性和可观测性，再增强 Agent 自主能力**，避免为了"更智能"牺牲"更可靠"。

---

## 评分说明

| 难度 | 题号示例 | 对应能力 |
|------|---------|---------|
| 初级 | 2.1 / 2.11 / 2.13 / 3.1 | 理解 LangGraph 基础、RAG 基本流程 |
| 中级 | 1.3 / 1.4 / 2.3 / 2.9 / 2.22 / 3.2 | 理解 hybrid retrieval、rerank 阈值、generate.fast_path 设计、脱敏方案 |
| 高级 | 1.8 / 2.6 / 2.14 / 2.25 / 3.3 / 3.8 | 理解多层降级链、AsyncSqliteSaver 升级、主备 LLM、与主流方案差异 |
| 专家 | 1.7 / 2.20 / 2.23 / 3.9 / 3.10 | 理解 Semantic Cache 设计权衡、SSE 桥接层、LangSmith 全链路 trace、压力测试方法论、架构演进方向 |
