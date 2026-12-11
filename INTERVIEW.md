# 奥能充电桩智能客服平台 · 面试参考

> 适用对象：候选人讲解本项目、面试官评估真实掌握程度
> 内容边界：所有结论均基于仓库**实际代码**与本地运行验证，关键处标注出处文件便于核验；无法从代码获取的指标（生产 DAU、团队规模等）以「需据实补充」标注。
> 难度标记：★ 基础 · ★★ 中等 · ★★★ 深入

---

## 目录

- [一、项目介绍](#一项目介绍)
  - [1.1 项目背景与业务定位](#11-项目背景与业务定位)
  - [1.2 平台包含哪些业务模块](#12-平台包含哪些业务模块)
  - [1.3 用一条用户旅程串起全貌](#13-用一条用户旅程串起全貌)
  - [1.4 智能客服为什么要划分多个工作流](#14-智能客服为什么要划分多个工作流)
  - [1.5 一分钟项目介绍：可直接练习的口述版](#15-一分钟项目介绍可直接练习的口述版)
  - [1.6 三分钟项目介绍：展开重点与口述示例](#16-三分钟项目介绍展开重点与口述示例)
  - [1.7 团队分工与个人职责表达](#17-团队分工与个人职责表达)
- [二、项目架构与核心链路](#二项目架构与核心链路)
  - [2.1 整体架构：前后端分离，后端模块化](#21-整体架构前后端分离后端模块化)
  - [2.2 关键技术各自解决什么问题](#22-关键技术各自解决什么问题)
  - [2.3 主 Graph 与子 Agent](#23-主-graph-与子-agent)
  - [2.4 RAG 离线链路](#24-rag-离线链路)
  - [2.5 RAG 在线链路](#25-rag-在线链路)
  - [2.6 业务事实、知识依据和会话状态为什么分开存](#26-业务事实知识依据和会话状态为什么分开存)
  - [2.7 一次流式对话的完整执行过程](#27-一次流式对话的完整执行过程)
  - [2.8 生命周期与并发隔离](#28-生命周期与并发隔离)
- [三、简历书写参考](#三简历书写参考)
  - [3.1 项目经历完整示例](#31-项目经历完整示例)
  - [3.2 投递 AI 应用开发岗位：建议保留的五条](#32-投递-ai-应用开发岗位建议保留的五条)
  - [3.3 专业技能示例](#33-专业技能示例)
  - [3.4 把技术点写成工作成果](#34-把技术点写成工作成果)
  - [3.5 如何讲一项最有代表性的工作](#35-如何讲一项最有代表性的工作)
- [四、RAG 专题面试题与参考答案](#四rag-专题面试题与参考答案)
  - [4.1 请画出本项目 RAG 的在线链路，并说明每一步在防什么问题](#41-请画出本项目-rag-的在线链路并说明每一步在防什么问题)
  - [4.2 为什么同时用 Milvus 向量和 ES BM25 双路召回](#42-为什么同时用-milvus-向量和-es-bm25-双路召回)
  - [4.3 query_rewrite 为什么能提升召回，怎么控制改写不跑偏](#43-query_rewrite-为什么能提升召回怎么控制改写不跑偏)
  - [4.4 RRF 融合是怎么算的，为什么 k=60 且给向量路加权](#44-rrf-融合是怎么算的为什么-k60-且给向量路加权)
  - [4.5 检索之后为什么还要 Cross-Encoder rerank，它和向量相似度有何区别](#45-检索之后为什么还要-cross-encoder-rerank它和向量相似度有何区别)
  - [4.6 什么是父子分块，为什么它能同时提升召回精度与生成质量](#46-什么是父子分块为什么它能同时提升召回精度与生成质量)
  - [4.7 Groundedness 事实自证是做什么的，失败时怎么降级](#47-groundedness-事实自证是做什么的失败时怎么降级)
  - [4.8 召回阈值和 citations 展示阈值为什么不设成同一个值](#48-召回阈值和-citations-展示阈值为什么不设成同一个值)
  - [4.9 Semantic Cache 是怎么命中的，为什么叫语义缓存却不是真语义匹配](#49-semantic-cache-是怎么命中的为什么叫语义缓存却不是真语义匹配)
  - [4.10 文档更新后怎么保证不会检索到已删除或过期的内容](#410-文档更新后怎么保证不会检索到已删除或过期的内容)
  - [4.11 目录级 RBAC 权限是怎么在检索层落地的，会不会越权召回](#411-目录级-rbac-权限是怎么在检索层落地的会不会越权召回)
  - [4.12 怎么评估 RAG 好不好，离线评测与在线巡检分别看什么](#412-怎么评估-rag-好不好离线评测与在线巡检分别看什么)
  - [4.13 RAG 链路上有哪些静默降级点，设计哲学是什么](#413-rag-链路上有哪些静默降级点设计哲学是什么)
  - [4.14 Embedding 与 Rerank 为什么用 provider=auto，为什么锁定 1024 维](#414-embedding-与-rerank-为什么用-providerauto为什么锁定-1024-维)
- [五、Agent 专题面试题与参考答案](#五agent-专题面试题与参考答案)
  - [5.1 已经有 LangChain create_agent，为什么还要 LangGraph？](#51-已经有-langchain-create_agent为什么还要-langgraph)
  - [5.2 为什么不把所有工具交给一个大 Agent？](#52-为什么不把所有工具交给一个大-agent)
  - [5.3 意图识别如何实现，为什么要结合上一轮状态？](#53-意图识别如何实现为什么要结合上一轮状态)
  - [5.4 为什么每轮重新判定 intent，而不是沿用上一轮？active_intent / 上轮状态起什么作用？](#54-为什么每轮重新判定-intent而不是沿用上一轮active_intent--上轮状态起什么作用)
  - [5.5 State、Context、config 和 app.state 有什么区别？](#55-statecontextconfig-和-appstate-有什么区别)
  - [5.6 Reducer 的作用是什么？history / trace 为什么需要它？](#56-reducer-的作用是什么history--trace-为什么需要它)
  - [5.7 多个节点如何共享状态？闲聊会串到别的会话吗？](#57-多个节点如何共享状态闲聊会串到别的会话吗)
  - [5.8 工具调用到底是谁执行？模型会直接访问数据库吗？](#58-工具调用到底是谁执行模型会直接访问数据库吗)
  - [5.9 候选筛选为什么不让模型从全部产品里自己选？](#59-候选筛选为什么不让模型从全部产品里自己选)
  - [5.10 如何防止 Agent 伪造产品、金额或保存错误数据？](#510-如何防止-agent-伪造产品金额或保存错误数据)
  - [5.11 多方案为什么要"先 END 等用户选"，而不是让 AI 问一句"确认用哪套"？](#511-多方案为什么要先-end-等用户选而不是让-ai-问一句确认用哪套)
  - [5.12 "续跑"恢复后会从暂停行继续吗？写操作（落库）放在哪里？](#512-续跑恢复后会从暂停行继续吗写操作落库放在哪里)
  - [5.13 Checkpoint 恢复与 chat_message 持久化有什么区别？](#513-checkpoint-恢复与-chat_message-持久化有什么区别)
  - [5.14 会话运行态为什么用 SQLite/PostgreSQL 持久化，而不是进程内存？](#514-会话运行态为什么用-sqlitepostgresql-持久化而不是进程内存)
  - [5.15 SSE 怎么对接 Agent？为什么不把完整 Graph 事件原样发给前端？](#515-sse-怎么对接-agent为什么不把完整-graph-事件原样发给前端)
  - [5.16 文本、结构化事件和链路消息如何避免丢失或错绑？](#516-文本结构化事件和链路消息如何避免丢失或错绑)
- [六、综合场景题：把 RAG、Agent 与充电桩业务串起来](#六综合场景题把-ragagent-与充电桩业务串起来)
  - [6.1 用户说"预算两万，给我推荐"，Agent 应该如何处理？](#61-用户说预算两万给我推荐agent-应该如何处理)
  - [6.2 用户说"这款和刚才那款，功率有什么区别？"](#62-用户说这款和刚才那款功率有什么区别)
  - [6.3 用户从方案咨询突然问"我的订单/安装进度到哪了"](#63-用户从方案咨询突然问我的订单安装进度到哪了)
  - [6.4 模型说"方案已经保存"，但页面没有方案，如何定位？](#64-模型说方案已经保存但页面没有方案如何定位)
  - [6.5 命中了某产品章节，却把"不适用"答成了"适用"，怎么分析？](#65-命中了某产品章节却把不适用答成了适用怎么分析)
  - [6.6 服务重启后还能聊天，为什么这不等于所有任务都自动恢复？](#66-服务重启后还能聊天为什么这不等于所有任务都自动恢复)
  - [6.7 如何评价一次端到端对话是不是成功？](#67-如何评价一次端到端对话是不是成功)
  - [6.8 如果让你介绍最难的两个问题，你怎么回答？](#68-如果让你介绍最难的两个问题你怎么回答)
- [附录：延伸追问题库](#附录延伸追问题库)

---

## 一、项目介绍

### 1.1 项目背景与业务定位

**奥能充电桩智能客服平台**是一个充电桩 **销售 + 运维一体化** 的智能客服系统。

业务痛点：充电桩的容量评估与报价长期依赖**销售工程师的个人经验**——"这个小区 1500kVA 变压器、20 个车位，能装多少桩、怎么配比、报多少钱"需要工程师手算变压器容量、查同时系数、对产品表、算金额，过程慢、易错、因人而异，且新人难上手。

项目目标：用自然语言对话把这条链路标准化为**可复现、零幻觉**的流水线——用户说人话，系统自动完成 **容量评估 → 产品选型 → 报价生成** 三段式计算，并输出带计算过程的结构化结果（容量报告卡片、报价单卡片、PDF）；同时叠加 **RAG 知识问答旁路**，回答停车收费、安装规范、售后政策等知识库问题。

> 出处：[README.md](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/README.md)、[PROJECT_REVIEW.md](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/PROJECT_REVIEW.md)

### 1.2 平台包含哪些业务模块

后端 `api/v1/` 下 12 个 APIRouter，前端 14 个视图，覆盖：

| 模块 | 说明 |
|------|------|
| **智能对话（Chat）** | SSE 流式对话入口，承载三段式流水线 + RAG 旁路 |
| **报价管理** | 报价单列表 / 详情 / 审计日志 / PDF 导出 |
| **产品库** | SKU 维护（型号、功率、单价、执行标准国标/欧标/美标）—— 报价匹配的数据源 |
| **知识库** | 文档上传 / 分类 / 目录级权限 / 异步灌库（Celery） |
| **RAG 评测与观测** | 离线评测集对比（开/关 query_rewrite 等配置）、在线阶段延迟健康巡检 |
| **Prompt 管理** | 意图分类、槽位提取等 Prompt 可 DB 配置，热更新 |
| **工单** | 售后工单（附件当前为开发期本地存储，待接 MinIO） |
| **系统管理 / 仪表盘 / RBAC** | 用户、角色、权限点（三级 RBAC + 目录级知识库权限）、运营数据可视化 |
| **认证** | JWT(HS256) 登录鉴权 |

> 出处：`backend/app/api/v1/`、`frontend/src/views/`、[README.md §3.4](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/README.md)

### 1.3 用一条用户旅程串起全貌

**场景：小区运营商要建充电站，先看方案再报价。**

1. 用户输入："小区 20 个车位，变压器 1500kVA，帮我规划方案再报价。"
2. `planner_agent` 意图识别 → `install_then_quote`，预提取槽位 `{kVA:1500, spots:20}`，SSE 推 `intent` 事件。
3. 条件边路由到 `install_agent` → 槽位校验通过 → `variant_planner` 生成覆盖不同容量利用率段的多套方案（激进/均衡/保守），产出 `capacity_report` artifact（`mode=variant_planner`）。
4. 因为是多方案模式，图在此 **END**（不自动报价），前端把方案卡片渲染给用户选。
5. 用户（Round 2）："按方案 A 给我报价。" 同一 `session_id` → LangGraph 从 **checkpoint** 恢复上一轮的 `capacity_report`。
6. `planner_agent` 识别到用户选择了具体方案（确定性规则命中）→ 路由 `quote_agent` → `sku_matcher` 按功率/标准匹配 DB SKU → `quote_engine` 用**整数分**算金额 → `quote_pdf` 生成 PDF → 产出 `quote_card` artifact。
7. 前端渲染报价单卡片，后端把报价单与聊天消息**持久化**到 MySQL，SSE 推 `done`。

**旁路旅程：** 用户问"小区停车费怎么收？" → `planner_agent` 判 `knowledge_qa` → `knowledge_agent` 独立走 RAG 全链路 → 返回带引用来源的回答，不碰流水线字段。

> 出处：`backend/app/agent/graph.py`、`backend/app/api/v1/chat.py`、[README.md §五](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/README.md)

### 1.4 智能客服为什么要划分多个工作流

核心原因是**不同意图的执行路径、状态依赖和失败模式完全不同**，硬塞进一个工作流会互相污染：

1. **路径不同**：`knowledge_qa` 只需检索生成，不需要容量/报价；`quote` 已知 SKU 可跳过评估；`install_then_quote` 要走完整三段。用 LangGraph 的 `add_conditional_edges` 把分支显式化，比一个大函数里 if/else 清晰且可观测。
2. **状态隔离**：RAG 旁路不消费 `capacity_report`/`slots` 等流水线字段，避免检索噪声污染报价；流水线也不碰 RAG 的 `citations`。
3. **失败隔离**：每个 Agent 节点独立包 `asyncio.wait_for` 超时，单节点（如 RAG 的 rerank 超时）不会拖垮报价；反之 RAG 检索挂了也不影响报价主链路。
4. **确定性与 LLM 分工**：容量/金额由确定性引擎算（<50ms、可单测、零幻觉），LLM 只做意图识别、槽位提取、自然语言润色。拆成独立 Agent 后，每段的"该用引擎还是 LLM"边界清晰。
5. **可穷举测试**：4 种 canonical intent 到路径的映射是确定有限的，DAG 让每条路径都能写集成测试回归。

> 出处：`backend/app/agent/graph.py`、[PROJECT_REVIEW.md §2.2](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/PROJECT_REVIEW.md)

### 1.5 一分钟项目介绍：可直接练习的口述版

> "我做的是一个**充电桩销售+运维一体化的智能客服平台**。用户用自然语言描述需求，比如'小区 20 车位、1500kVA 变压器，帮我规划方案再报价'，系统会自动完成**容量评估、产品选型、报价生成**三段式流水线，输出带计算过程的结构化报告和报价单 PDF；同时支持知识库 RAG 问答。
>
> 技术上后端用 **FastAPI + LangGraph 多 Agent DAG**，关键数值（变压器容量、桩数、金额）全部由**确定性引擎**计算，LLM 只负责意图识别和语言润色，做到零幻觉；RAG 用 **Milvus + Elasticsearch 混合召回 + Rerank + 事实自证**。前端 Vue3 + Element Plus，SSE 流式输出。
>
> 我主要负责后端的 Agent 编排、确定性引擎、RAG 链路和可靠性保障（主备熔断、checkpoint 多轮续跑、每节点超时隔离），并把测试从依赖真实 LLM 改成可 mock 的确定性回归。"

### 1.6 三分钟项目介绍：展开重点与口述示例

**第一段：业务与价值（约 40 秒）**
讲清"为什么做"——充电桩报价/评估依赖销售工程师经验，慢且易错。平台把经验固化为公式引擎 + 知识库，让非专业客服也能给出专业、一致、可追溯的评估与报价。强调"零幻觉"是核心卖点：容量和金额一旦算错会导致工程事故或报价纠纷，所以关键计算绝不交给 LLM。

**第二段：架构与技术决策（约 80 秒）**
- 编排选型：**多 Agent DAG，不是 Supervisor**。4 种意图到路径映射确定有限，用静态条件边路由换来零幻觉调度、可逐节点超时隔离、可穷举测试。
- 三段式流水线：`install_agent`（容量评估）→ `quote_agent`（选型+报价），中间 `variant_planner` 出多方案时 END 等用户选，下一轮靠 checkpoint 恢复续跑。
- 确定性引擎与 LLM 严格分工：容量公式 `P_limit = S×0.75×0.95 − Pother`、同时系数 Kx 查表、金额整数分计算，都在 `services/` 下；LLM 只做意图/槽位/润色。
- RAG：query 改写 → Milvus 向量 + ES BM25 混合召回 → RRF 融合 → 阿里云 Rerank → Groundedness 事实自证 → 生成，带引用溯源；离线父子分块，三库写入。

**第三段：你的贡献与难点（约 60 秒）**
挑 1–2 个有代表性的工作讲（见 [3.5](#35-如何讲一项最有代表性的工作)），比如：
- 设计了 LLM 主备熔断 + 每节点超时，把主源故障时的延迟从 ~60s 降到备源单次；
- 把 Agent 端到端测试从"依赖真实 LLM 的精确字符串断言"改造成 monkeypatch 固定行为，消除非确定性，让 CI 可回归；
- 修复了多轮对话上下文丢失（history 未注入图状态）和高置信知识问句被规则误劫持到报价两个真实 bug。

> 注意：涉及的团队规模、上线时间、DAU 等**无法从代码获取**，需据实补充，不要编造。

### 1.7 团队分工与个人职责表达

团队规模与真实分工请据实补充。下面给出一种**典型的、与代码模块对应的职责切分**，候选人可按实际情况调整：

| 模块 | 典型职责 | 对应代码 |
|------|---------|---------|
| Agent 编排 | graph 拓扑、state 设计、SSE 桥接、checkpoint 多轮续跑 | `agent/graph.py`、`agent/state.py` |
| 确定性引擎 | 容量公式、同时系数、多方案规划、报价金额与 PDF | `services/install_rules.py`、`variant_planner.py`、`quote_engine.py` |
| RAG | 离线灌库、混合检索、Rerank、Groundedness、评测 | `rag/`、`agent/nodes/`、`eval/` |
| LLM 接入与可靠性 | provider 工厂、主备熔断、Embedding/Rerank provider 抽象 | `llm/` |
| 后端 API 与横切 | chat SSE 接口、鉴权 RBAC、限流、配置安全断言 | `api/v1/`、`core/` |
| 前端 | SSE 消费、卡片渲染、权限路由、Markdown 安全渲染 | `frontend/src/` |
| 测试与质量 | 确定性引擎单测、Agent 集成测试（mock LLM）、回归收口 | `tests/` |

**表达建议**：不要说"我负责整个后端"，而要说"我主导了 Agent 编排层和确定性引擎，RAG 的在线链路是我和 XX 协作、我负责检索融合这一段"——具体到模块，面试官才好追问，也更可信。

---

## 二、项目架构与核心链路

### 2.1 整体架构：前后端分离，后端模块化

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
│  planner_agent ──┬── install_agent ──┬── quote_agent ── END       │
│                  │                    ├── clarify_agent ── END    │
│                  │                    └── END（纯评估/多方案）      │
│                  ├── quote_agent ── END（快速路径，跳过评估）       │
│                  └── knowledge_agent ── END（RAG 独立旁路）        │
│  ✔ checkpoint 持久化（SQLite WAL）│ ✔ 每节点 asyncio.wait_for 超时  │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│       基础设施（RAG 双路检索 + DB + 缓存 + 任务队列）              │
│  Milvus │ Elasticsearch │ MySQL │ Redis │ MinIO │ etcd │ RabbitMQ │
└─────────────────────────────────────────────────────────────────┘
```

后端分层（`backend/app/`）：`agent/`（编排）→ `services/`（确定性引擎）/ `rag/`（检索）/ `llm/`（模型适配）→ `api/v1/`（接口）→ `core/`（横切：config/database/security/rate_limit/sse/rbac）。

> 出处：[README.md §三](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/README.md)

### 2.2 关键技术各自解决什么问题

| 技术 | 解决的问题 | 为什么是它 |
|------|-----------|-----------|
| **LangGraph** | 多分支对话编排 + 状态共享 + 多轮续跑 | 显式状态图（DAG）+ 静态条件边路由 + checkpointer 持久化；比 prompt chain 可观测、可隔离 |
| **FastAPI + Uvicorn** | async HTTP 服务与 SSE 长连接 | async-first、自动 OpenAPI、Pydantic 校验；Uvicorn 支持 asyncio worker 与长连接 |
| **确定性引擎（纯 Python）** | 容量/报价关键数值零幻觉 | 公式+查表驱动，<50ms、可单测、可追溯；LLM 无法保证数值正确 |
| **Milvus + Elasticsearch** | RAG 混合召回 | 向量（语义）+ BM25（关键词/型号/SKU）互补，RRF 融合去重 |
| **阿里云 Embedding/Rerank** | 向量化与精排 | `provider=auto` 有 Key 走 API（毫秒级、固定 1024 维），无 Key 回退本地模型 |
| **Redis** | 限流 + Semantic Cache | 热 query 缓存与滑动窗口限流；不可用时静默降级不阻断主链路 |
| **Celery + RabbitMQ** | 知识库异步灌库 | 文档解析+分块+embedding+写三库耗时，异步化让上传接口秒返、可重试 |
| **LangSmith** | 全链路 trace 观测 | 零侵入（环境变量自动生效 + 可选导入装饰器），缺失时自动降级 |
| **Vue3 + Pinia + Element Plus** | 前端交互与状态 | 会话流式状态复杂，Pinia 模块化管理；Element Plus 覆盖企业后台组件 |

> 出处：[README.md §一](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/README.md)

### 2.3 主 Graph 与子 Agent

主图是一张 **5 节点 + 2 条件边 + 3 固定边** 的静态 DAG：

```
START → planner_agent ──┬── knowledge_agent ── END    (knowledge_qa，RAG 旁路)
                        ├── install_agent ──┬── quote_agent ── END   (install_then_quote)
                        │                    ├── clarify_agent ── END (缺槽位追问)
                        │                    └── END                 (install 纯评估 / 多方案)
                        └── quote_agent ── END          (quote 快速路径)
```

- **planner_agent**：意图识别（LLM 首选 + 规则兜底）+ 槽位预提取，**只识别不调度**。
- **_planner_next**（纯只读条件边）：按 canonical intent 查表路由。
- **install_agent**：槽位校验 → 容量评估（单设备 `install_rules` / 多方案 `variant_planner`）→ `capacity_report`。
- **_install_next**（纯只读条件边）：`error`/`missing_slots`/`capacity_ok==False`/`variant_planner` 模式/`intent==install` → END 或 clarify 或 quote。
- **quote_agent**：`sku_matcher` 匹配 → `quote_engine` 算金额 → `quote_pdf` 导出 → `quote_card`。
- **clarify_agent**：缺槽位时生成追问文案。
- **knowledge_agent**：RAG 旁路，内部顺序调用 retrieve → rerank → groundedness → generate 四个节点函数，不消费流水线字段。

> 架构定性：**多 Agent DAG 协作，而非 Supervisor 调度**——下一跳由写死在纯函数里的状态查表决定，不存在 LLM 动态选专家。
> 出处：`backend/app/agent/graph.py`、`backend/app/agent/state.py`

### 2.4 RAG 离线链路

文档上传 → 异步灌库（Celery + RabbitMQ），与在线检索完全解耦：

```
上传接口（落盘原始文件 + 发任务到 RabbitMQ，立即返回 job_id）
  → Celery worker 消费（tasks/knowledge.py）
    → 文档解析（MinerU / pypdf）
    → 父子分块（rag/chunking.py）：子块 250 token(overlap 50) 向量化；父块 1200 token 存原文
    → embedding（阿里云 / 本地回退）
    → 三库写入：Milvus（子块向量）+ Elasticsearch（BM25 文本）+ MySQL（父块原文 + 文档元信息）
  → 前端轮询 job 状态
```

设计要点：
- **父子分块**：子块粒度细保证向量匹配精度，检索命中子块后回溯 `parent_id` 取完整父块喂 LLM，兼顾召回精度与上下文完整性。
- **三库非事务，靠幂等 + 补偿保证最终一致**：以 `doc_id` 做幂等键，子任务可重跑；有 `MAX_ATTEMPTS` 重试和 `STALE_MINUTES` 超时回收。
- **目录级 RBAC**：检索时传 `allowed_doc_ids` 白名单，无权限文档即使在库里也不召回。

> 出处：`backend/app/tasks/knowledge.py`、`backend/app/rag/chunking.py`、`backend/app/rag/ingest.py`

### 2.5 RAG 在线链路

`knowledge_agent` 独立旁路，全链路：

```
query
  → Semantic Cache 命中检查（Redis，TTL 3600s，可配置关闭）
  → query_rewrite 生成 ≤3 个改写变体
  → 变体与原 query 做余弦相似度过滤（≥0.55 才保留，去冗余）
  → 混合召回：每个变体并行跑 Milvus 向量(top-20) + ES BM25(top-20)
  → RRF 融合去重（k=60，Milvus 权重 2.0 / BM25 1.0）→ pre_rerank top-20
  → Cross-Encoder Rerank（阿里云 qwen3.7-text-rerank）→ top-5 + 阈值过滤
  → Groundedness 事实自证（LLM 校验回答与上下文一致性，失败降级 Embedding 相似度）
  → LLM generate（带 citations）
  → 写回 Semantic Cache
```

质量分层：**召回宽松**（`RAG_RELEVANCE_THRESHOLD` 较低，让 LLM 看全候选）、**展示严格**（`CITATION_MIN_SCORE` + margin 门控控制引用来源数量与可信度）。

> 出处：`backend/app/rag/pipeline.py`、`backend/app/rag/fusion.py`、`backend/app/agent/nodes/`、[README.md §4.3](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/README.md)

### 2.6 业务事实、知识依据和会话状态为什么分开存

项目里有四类数据，分别落在不同存储，原因是它们的**读写模式、一致性要求和扩展路径完全不同**：

| 数据类型 | 存储 | 典型表/集合 | 为什么单独存 |
|---------|------|------------|-------------|
| **业务事实** | MySQL（强一致） | `product` / `quote` / `install_item` / `sys_user` / `chat_session` / `chat_message` / `rag_eval_sample` | 产品价格、报价金额是强一致、可审计、需 SQL 聚合查询的核心数据；不能接受最终一致 |
| **知识依据** | Milvus + ES + MySQL（最终一致） | Milvus 向量集合、ES 索引、`knowledge_doc` 父块 | 检索是读多写少、高并发低延迟场景；向量检索只能用专用引擎；三库写入用幂等+补偿达成最终一致 |
| **会话运行态** | LangGraph checkpoint（SQLite WAL，生产换 Postgres） | checkpoint 表（thread_id → state_json） | 图的中间状态（capacity_report/slots/history）需按 `thread_id` 跨轮恢复、每节点低延迟读写；与业务表解耦，避免图状态 schema 变更影响业务库 |
| **缓存/限流** | Redis | Semantic Cache、RateLimit 窗口 | 可丢、可重建，放内存型存储；挂了静默降级不影响主链路 |

分开的收益：
1. **故障域隔离**：RAG 检索（Milvus/ES）挂了，报价主链路（MySQL）不受影响；Redis 挂了对话仍可用。
2. **扩展路径独立**：业务库可单独加读副本，向量库可单独分片，互不牵制。
3. **schema 演进解耦**：AgentState 字段调整只动 checkpoint，不波及业务表迁移。
4. **合规审计**：报价/消息在 MySQL 留痕可审计，向量库里的 chunk 不需要审计语义。

> 出处：[README.md §4.6](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/README.md)、`backend/app/models/db/`、`backend/app/agent/graph.py`

### 2.7 一次流式对话的完整执行过程

以"按方案 A 报价"为例（Round 2，依赖上一轮 checkpoint）：

1. **请求接入**：前端 `POST /api/chat/stream`，带 JWT。中间件依次过 Auth → RBAC → RateLimit（Redis，不可用降级）。
2. **加载历史**：`chat.py` 从 MySQL 读该 `session_id` 的历史消息，传入 `run_agent_stream(history=...)`。
3. **构建图初始状态**：`_run_via_langgraph` 组装 `initial`（query/user_id/session_id/trace），并在**该 thread 无 checkpoint 历史时**把外部 `history` 注入初始状态（多轮上下文/澄清槽位合并依赖它；已有 checkpoint 则不注入，避免与 append reducer 叠加重复）。
4. **驱动 LangGraph**：`compiled.astream(initial, stream_mode="updates", config={thread_id: session_id})`。
5. **planner_agent**：长对话先压缩旧段（≥8 轮触发，失败静默降级）→ LLM 意图分类（带上轮 `active_intent`/`last_missing_slots`）→ 低置信时规则兜底 → 预提取槽位 → 计算 `slot_query`（合并历史澄清上下文）→ 发 `intent` + `agent_trace` 事件。
6. **条件边路由**：`_planner_next` 按 intent 选下一跳。命中"选择方案 A"确定性规则 → `quote_agent`。
7. **quote_agent**：优先用 `slot_query` 命中 SKU → `sku_matcher` 查 MySQL 产品表 → `quote_engine` 整数分算金额 → `quote_pdf` 生成 → 返回 `artifact(quote_card)` + `answer` + trace。节点被 `_make_agent_node` 包了 30s 超时。
8. **SSE 桥接**：每个节点的增量 state 映射成语义事件（`artifact` 用 `type|quote_no` 去重防重复渲染；`answer` 按 4 字符切块 + `sleep(0.01)` 模拟打字机）推给前端。
9. **收尾持久化**：流结束后，`chat.py` 把用户消息和 assistant 回答（含 artifacts/trace）写入 MySQL `chat_message`，报价单写入 `quote`，最后推 `done` 事件。

> 出处：`backend/app/api/v1/chat.py`、`backend/app/agent/graph.py`、`backend/app/agent/agents/planner_agent.py`

### 2.8 生命周期与并发隔离

- **图单例**：`_COMPILED_GRAPH` 模块级单例，首次调用编译一次（含 checkpoint 连接建立），后续复用。改拓扑/ checkpoint 配置需重启进程。
- **会话隔离**：checkpoint 按 `thread_id = session_id` 存储，不同会话状态互不干扰；LangGraph 恢复时只取该 thread 的快照。
- **并发模型**：每个 SSE 请求是一个独立的 `asyncio.Task`，节点内的 LLM/检索调用都是 async，单进程可并发处理多会话。
- **安全阀**：`recursion_limit=25` 防回环死循环；每节点 `asyncio.wait_for` 超时降级不抛 500。
- **当前局限（水平扩展前需外置）**：① 编译后的图与 checkpoint SQLite 连接绑定进程；② 熔断计数器是模块级全局变量，多进程不共享；③ SQLite checkpoint 是单写者，高并发写会锁竞争。多副本部署时需把 checkpoint 换 Postgres/Redis checkpointer、熔断状态放 Redis。
- **同会话并发**：设计上期望同一 `session_id` 同一时刻只有一个活动请求；若并发提交，checkpoint 写可能竞争（SQLite 锁），属于已知边界，生产应在前端层做"发消息中禁用输入"。

> 出处：`backend/app/agent/graph.py`、[PROJECT_REVIEW.md §2.2/§4.3](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/PROJECT_REVIEW.md)

---

## 三、简历书写参考

### 3.1 项目经历完整示例

> **奥能充电桩智能客服平台**　|　AI 应用开发（后端 / 全栈）　|　2025.XX – 2026.XX
>
> 充电桩销售+运维一体化智能客服，用户用自然语言完成「容量评估→产品选型→报价生成」三段式流水线，并叠加 RAG 知识问答。后端 FastAPI + LangGraph 多 Agent DAG，关键数值由确定性引擎计算（零幻觉），前端 Vue3 SSE 流式输出。
>
> - 设计并实现 **LangGraph 五 Agent DAG 编排**，4 类意图静态条件边路由，支持 checkpoint 多轮续跑；容量/报价等关键数值与 LLM 严格分离，确定性引擎 <50ms、可单测。
> - 落地 **RAG 全链路**：Milvus + ES 混合召回（RRF 融合）+ query 改写 + Cross-Encoder Rerank + Groundedness 事实自证 + 引用溯源；离线父子分块、三库异步灌库（Celery）。
> - 构建 **可靠性体系**：LLM 主备熔断（主源故障延迟从 ~60s 降至备源单次）、每节点超时隔离、Redis 不可用静默降级、长对话自动压缩。
> - 主导 **测试收口**：将 Agent 端到端测试从依赖真实 LLM 改造为 monkeypatch 固定行为，消除非确定性；修复多轮上下文丢失、知识问句被规则误劫持等真实缺陷，核心回归套件 35 项全绿。

（数据指标如 DAU、报价单量、转化率需据实补充，勿编造。）

### 3.2 投递 AI 应用开发岗位：建议保留的五条

1. **LangGraph 多 Agent 编排 + 状态管理**（checkpoint、reducer、条件边、多轮续跑）—— AI 应用岗的核心硬技能。
2. **确定性引擎与 LLM 分工、幻觉控制**（数值计算脱离 LLM、Groundedness、整数分金额）—— 体现对 LLM 边界的工程判断。
3. **RAG 工程化**（混合召回、Rerank、分块、评测驱动、可观测）—— AI 应用岗高频考点。
4. **LLM 接入与可靠性**（主备熔断、provider 抽象、流式、降级）—— 生产可用度的体现。
5. **测试与质量收口**（mock LLM 的可重复集成测试、CI 回归意识）—— 区分"demo"与"工程"的关键。

> 可弱化/删除：纯 CRUD 后台页面（除非岗位偏全栈）、与 AI 无关的通用脚手架工作。

### 3.3 专业技能示例

- **语言/框架**：Python 3.11+、FastAPI、SQLAlchemy 2.x（async）、Vue 3 + TypeScript + Pinia
- **Agent/LLM**：LangGraph、LangChain、函数式多 Agent DAG（非 Supervisor）、Prompt 工程、主备熔断降级
- **RAG**：Milvus、Elasticsearch（BM25）、RRF 融合、Cross-Encoder Rerank、父子分块、Groundedness、离线评测
- **数据/基础设施**：MySQL 8、Redis、Celery + RabbitMQ、Docker Compose、LangSmith 可观测
- **工程能力**：pytest（async + monkeypatch）、SSE 流式协议、JWT/RBAC、配置安全断言

### 3.4 把技术点写成工作成果

避免只写"用了 LangGraph"，要写成**做了什么决策 + 解决什么问题 + 可量化/可验证的结果**：

| 单薄写法（技术罗列） | 成果写法（决策+问题+结果） |
|---------------------|--------------------------|
| 用了 LangGraph 做多 Agent | 选型多 Agent DAG 而非 Supervisor，把 4 类意图的路由静态化，实现零幻觉调度、逐节点超时隔离，路径可穷举测试 |
| 用了 Milvus + ES 做检索 | 设计 Milvus 向量 + ES BM25 混合召回 + RRF 融合，解决纯向量漏召回型号/SKU、纯 BM25 不理解同义改写的问题 |
| 接了 LLM | 封装主备熔断：主源连续失败 5 次熔断 60s，冷却期直走备源，把故障时延迟从 ~60s 降到备源单次 |
| 写了测试 | 把 Agent 端到端测试从依赖真实 LLM 改造成 monkeypatch 固定行为，消除偶发失败，核心回归 35 项可在 CI 重复通过 |
| 做了 RAG | 建立 RAG 离线评测集 + 在线健康巡检，让检索配置调整（换模型/调阈值）数据驱动而非凭感觉 |

### 3.5 如何讲一项最有代表性的工作

推荐用 **STAR + 量化验证** 讲"多 Agent 编排与确定性分工"或"可靠性体系"，因为最能体现 AI 工程判断力：

> **S（情境）**：充电桩报价/评估依赖销售工程师经验，慢且易错；如果全交给 LLM 算容量和金额，会有幻觉风险。
>
> **T（任务）**：设计一套既能自然语言交互、又能保证关键数值零幻觉的对话架构，并支持多轮（先看方案、再选方案报价）。
>
> **A（行动）**：
> 1. 选 LangGraph 多 Agent DAG，把 4 类意图的路由写成静态条件边（纯函数），不交给 LLM 动态调度；
> 2. 把容量公式、同时系数、金额计算下沉到 `services/` 确定性引擎，LLM 只做意图/槽位/润色；
> 3. 多方案场景用 checkpoint 跨轮恢复：Round 1 出方案后 END，Round 2 用户选定后从 checkpoint 恢复 capacity_report 再报价；
> 4. 给每个节点加超时隔离，LLM 加主备熔断，保证单节点故障不拖垮主链路。
>
> **R（结果）**：确定性引擎 <50ms 且可单测；主源故障延迟从 ~60s 降到备源单次；多轮上下文通过 checkpoint 正确续跑；核心回归套件可重复通过。难点在于平衡"LLM 的灵活理解"与"关键数值的确定性"——这也是这类 AI 应用最核心的工程判断。


## 四、RAG 专题面试题与参考答案

> 下列题目针对本项目的 RAG 链路设计，参考答案均基于实际代码与运行常量（`backend/app/rag/`、`backend/app/agent/nodes/`、`backend/app/core/config.py`）；难度标记同前。RAG 的简短速查见附录 A1–A10。

### 4.1 请画出本项目 RAG 的在线链路，并说明每一步在防什么问题？★★

`knowledge_agent` 调用 `rag/pipeline.py`，完整链路：

```
query
  → Semantic Cache 命中检查（Redis，可配关闭）
  → query_rewrite 生成 ≤3 个改写变体（QUERY_REWRITE_ENABLED 可关）
  → 变体与原 query 余弦过滤（≥0.55 才保留，去冗余）
  → 混合召回：每个变体并行 Milvus 向量(top-20) + ES BM25(top-20)
  → RRF 融合去重（k=60，Milvus 权重 2.0 / BM25 1.0）→ pre_rerank top-20
  → 无召回兜底：主路径空时单独跑一次 BM25 top-1
  → Cross-Encoder Rerank（阿里云 qwen3.7-text-rerank）→ top-5
  → Groundedness 事实自证（失败降级 Embedding 相似度）
  → LLM generate（带 citations）
  → 写回 Semantic Cache
```

每一步防的问题：
- **Semantic Cache**：防热 query 重复算 embedding/检索，降本降延迟。
- **query_rewrite + 余弦过滤**：防用户口语化/省略导致召回不全；余弦过滤防改写跑偏引入噪声。
- **双路召回**：向量防关键词漏召，BM25 防语义召不到型号/SKU。
- **RRF**：防两路排序尺度不一致无法直接拼，用排名融合。
- **无召回兜底**：防 RRF 把模糊候选过滤掉后彻底空结果。
- **Rerank**：防召回 top-20 里真正相关的排后面。
- **Groundedness**：防 LLM 基于检索内容编造。
- **写回 Cache**：让相似问题下次命中。

> 出处：`backend/app/rag/pipeline.py`、[README.md §4.3](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/README.md)

### 4.2 为什么同时用 Milvus 向量和 ES BM25 双路召回？只用一路会怎样？★★

两路互补的是**匹配方式**的盲区：
- **纯向量（语义）**：能理解同义改写（"充电枪"vs"充电插头"），但对**精确关键词/型号/SKU/缩写**召回差——比如用户问"AEV-7K 国标执行标准"，向量可能把语义相近但不含该型号的文档排前面。
- **纯 BM25（词频）**：型号、SKU、编号类关键词精确命中很好，但不理解语义——用户问"快充桩和慢充桩区别"，BM25 只看字面词，召回不全。

双路 + RRF 融合后：语义相关的文档和含精确关键词的文档都能进候选集，再交给 rerank 精排。本项目还给向量路加权 2.0（>BM25 的 1.0），因为业务问句偏自然语言语义理解，rerank 不可用时倾向保留语义路结果。

> 出处：`backend/app/rag/pipeline.py`、`backend/app/rag/fusion.py`

### 4.3 query_rewrite 为什么能提升召回？怎么控制改写不跑偏？★★★

**提升召回的原理**：用户输入往往口语化、省略、带指代（"这个怎么装"、"7kw 那个"），直接拿去检索会漏召。rewrite 让 LLM 把 query 扩展成 2–3 个更规范、信息更全的变体（补全指代、给出同义表述），相当于用多路 query 去"打捞"不同措辞的文档，提升 Recall。

**控制不跑偏的两道闸**：
1. **余弦相似度过滤**：每个改写变体与原 query 做 Embedding 余弦，**< 0.55 的变体直接丢弃**（`pipeline.py` L107），防止 LLM 改写得离题万里、引入无关候选。
2. **改写结果缓存**：rewrite 结果写 Redis（key 前缀 `rag:query_rewrite:`，TTL 24h），相同 query 不重复让 LLM 改写，既省成本也保证改写稳定不抖动。

另外整条 rewrite 失败时（LLM 异常），**静默降级为只用原 query**，不阻断检索（`pipeline.py` L88 try/except）。

> 出处：`backend/app/rag/pipeline.py`、`backend/app/rag/query_rewrite.py`

### 4.4 RRF 融合是怎么算的？为什么 k=60、为什么给向量路加权？★★★

**RRF（Reciprocal Rank Fusion）公式**（`fusion.py`）：

```
score(doc) = Σ  weight_i / (k + rank_i + 1)
```

- 对每个召回路，doc 的排名越靠前（rank 越小），贡献分越高；只看**排名**不看原始分数——这正好解决了向量相似度（0–1）和 BM25 分数（无上限、尺度不同）**无法直接相加**的问题。
- 多路命中同一 doc 时分数累加，实现"多路都觉得相关 → 更靠前"的去重融合。

**为什么 k=60**：k 是平滑常数，k 越大各路排名差异被压缩得越平（防止某一路 rank=1 碾压其它路），k 越小越放大头部排名。60 是工业界经验折中值，让头部文档有优势但不独大。

**为什么给向量路加权 2.0（BM25 为 1.0）**：业务问句偏自然语言，向量路整体质量更高；当 rerank 不可用（降级）时，希望融合结果偏向语义路而非字面匹配，所以给向量路更高权重。权重可配（`RRF_WEIGHT_MILVUS` / `RRF_WEIGHT_BM25`）。

> 出处：`backend/app/rag/fusion.py`、`backend/app/core/config.py`

### 4.5 检索之后为什么还要 Cross-Encoder rerank？它和向量相似度有何本质区别？★★★

**为什么需要 rerank**：召回阶段（向量/BM25）是**双塔/独立编码**——query 和 doc 分别编码后算相似度，速度快但精度有限，top-20 里真正最相关的可能排在后面。rerank 用 Cross-Encoder 把 **query 和 doc 拼在一起**过模型做精细打分，能捕捉细粒度语义匹配，把 top-20 重排成 top-5 喂给 LLM，既保证上下文质量又控制 token 成本。

**本质区别**：

| 维度 | 向量相似度（Bi-Encoder） | Cross-Encoder Rerank |
|------|------------------------|---------------------|
| 编码方式 | query、doc 各自独立编码，doc 向量可离线预存 | query+doc 拼接后联合编码，需在线计算 |
| 速度 | 快（检索时只算 query 向量） | 慢（每个候选都要与 query 现拼现算） |
| 精度 | 较低，适合粗召回 | 较高，适合精排 |
| 位置 | 召回阶段（top-20） | 召回之后（top-20 → top-5） |

所以是**召回求全（粗、快）、rerank 求精（准、慢）**的两级漏斗。rerank 失败时降级为按 RRF 分数截取 top-5，不阻断。

> 出处：`backend/app/rag/pipeline.py`、`backend/app/rag/reranker.py`

### 4.6 什么是父子分块？为什么它能同时提升召回精度与生成质量？★★★

**父子分块（Parent-Child Chunking）**：一篇文档被切成两层：
- **子块（child）**：粒度小（本项目约 250 token，overlap 50），单独向量化存入 Milvus，用于**检索匹配**——粒度小才能精准命中用户问的那个点。
- **父块（parent）**：粒度大（约 1200 token），完整原文存 MySQL，**不向量化**——命中某个子块后，回溯它的 `parent_id` 取出完整父块喂给 LLM 生成。

**为什么兼顾两端**：
- 只切大块：向量化时一个大块含多个主题，相似度被稀释，召不准；
- 只切小块：召得准，但喂给 LLM 的上下文太碎，缺少前后文，生成质量差、容易断章取义；
- 父子分块：**小块负责"找对位置"（召回精度），大块负责"给够上下文"（生成质量）**，用一次检索 + 一次回溯同时满足两者。

> 出处：`backend/app/rag/chunking.py`、`backend/app/rag/pipeline.py`（聚父块逻辑）

### 4.7 Groundedness 事实自证是做什么的？它和 rerank 防的是同一类错误吗？失败时怎么降级？★★★

**不是同一类**，二者防的错误处在不同阶段：
- **rerank** 防的是**检索错误**：候选集里相关文档排太靠后 → 解决"给 LLM 的上下文对不对"。
- **Groundedness** 防的是**生成错误**：即使上下文对，LLM 仍可能超出上下文编造、或把上下文里"不适用"读成"适用" → 解决"LLM 的回答是否忠于给定上下文"。

**怎么做**：`groundedness_node` 在生成后，让 LLM 校验回答的关键事实是否都能在检索到的上下文里找到依据；不基于上下文的断言会被标记或剔除。

**失败降级**：如果 groundedness 的 LLM 校验本身调用失败（超时/异常），**降级为用 Embedding 相似度**近似判断回答与上下文的一致性，而不是直接放行——保证至少有一层事实约束，只是精度不如 LLM 校验。

> 出处：`backend/app/agent/nodes/groundedness.py`、`backend/app/agent/agents/knowledge_agent.py`

### 4.8 召回阈值和 citations 展示阈值为什么不设成同一个值？★★

因为**召回阶段和展示阶段的目标相反**：

- **召回要"宽松不漏"**：`RAG_RELEVANCE_THRESHOLD = 0.5`（config L90）设得较低，让尽量多的候选进入 rerank/生成上下文——宁可多给 LLM 一点上下文，也不能把真正相关的文档挡在外面（漏召是 RAG 最致命的错误，LLM 无法弥补没看到的内容）。
- **展示要"严格不错"**：`CITATION_MIN_SCORE = 0.50` + margin 门控（`CITATION_MARGIN_HIGH = 0.20`、`CITATION_MARGIN_LOW = 0.10`，最多显示 `CITATION_MAX_DOCS = 3` 个）控制**引用来源的数量与可信度**——margin 大说明 top1 明显领先，只展示 top1；margin 小说明前几个都相关，保留所有达标的，防止用户看到一堆弱相关引用或枚举类内容刷屏。

一句话：**召回漏斗开口大（求全），展示漏斗收口严（求准）**，两个阈值服务于不同环节，不能统一。

> 出处：`backend/app/core/config.py`

### 4.9 Semantic Cache 是怎么命中的？为什么叫"语义缓存"却不是真语义匹配？挂了会怎样？★★★

**命中机制（当前实现）**：把 query 归一化后计算 **hash**，用精确匹配查 Redis（TTL 3600s）。也就是说，**只有字面完全相同（归一化后）的 query 才能命中**，并不是真正的"语义相似就命中"。

**为什么名不副实**：理想的 Semantic Cache 应该把 query 向量化后用 Milvus 做相似度检索，命中语义相近的历史结果。但当前为了简单和性能先用了精确 hash 方案——它能缓存"用户反复问同一问题"的高频请求（收益最大的一类），但换个说法就不命中。这是已知的简化，真语义命中需接 Milvus 相似度检索（尚未落地，面试中可作为改进点提出）。

**挂了会怎样**：Redis 不可用时，Semantic Cache（以及限流）都**静默降级为禁用**，RAG 正常走完整链路返回结果，只是不再命中缓存、延迟略增——缓存是可丢可重建的旁路，绝不阻断主链路。

> 出处：`backend/app/rag/semantic_cache.py`、`backend/app/rag/pipeline.py`、`backend/app/core/rate_limit.py`

### 4.10 文档更新后，怎么保证用户不会检索到已删除或过期的内容？★★★

本项目知识数据存在 **Milvus（向量）+ ES（BM25）+ MySQL（父块原文）** 三库，更新时要保证三库一致，靠的是**幂等 + 补偿的最终一致性**，而非跨库事务（向量库不支持分布式事务）：

1. **以 doc_id 做幂等键**：重新灌库同一文档时，先按 doc_id 删除三库旧 chunk（Milvus 按 doc_id 过滤删、ES 删、MySQL 删），再写入新 chunk——重跑不会产生重复。
2. **清 Semantic Cache**：文档变更后清掉相关缓存，避免旧答案被命中。
3. **异步任务可重试**：灌库走 Celery，失败按 `MAX_ATTEMPTS` 重试，超时（`STALE_MINUTES`）的任务被回收重跑。
4. **检索时回溯父块**：召回结果回溯 MySQL 父块，若父块已被删则不会返回。

代价是存在**短暂不一致窗口**（旧 chunk 已删、新 chunk 写入中），对知识库场景可接受；金融/医疗等强一致场景才需要"先写新再切流"的灰度切换。

> 出处：`backend/app/tasks/knowledge.py`、`backend/app/rag/ingest.py`

### 4.11 目录级 RBAC 权限是怎么在检索层落地的？会不会越权召回？★★

**落地方式**：检索接口接收当前用户的 `allowed_doc_ids`（有权限的文档白名单），在调用 Milvus `vector_search` 和 ES `bm25_search` 时都传入 `doc_ids=allowed_doc_ids` 作为过滤条件——无权限的文档**即使在库里、语义再相关，也不会被召回**。

**为什么在检索层过滤而不是返回后再过滤**：如果先全量召回再在应用层剔，会出现两个问题：① 越权文档的内容已经进了 LLM 上下文，可能被生成进回答（造成泄露）；② 浪费 token 和算力。在召回引擎层用 `doc_ids` 过滤，从源头保证越权文档不进候选集。

这是**最小权限原则**在 RAG 里的体现：权限控制必须下沉到数据访问层，不能只靠前端隐藏。

> 出处：`backend/app/rag/pipeline.py`（`doc_ids=allowed_doc_ids`）、`backend/app/core/rbac_service.py`

### 4.12 怎么评估 RAG 好不好？离线评测与在线巡检分别看什么？★★★

**离线评测（`eval/` + 前端 rag-eval 页）**：
- 维护评测集（`rag_eval_sample`：query + ground_truth_context + answer_key_facts）。
- 跑 `fast_mode`（跳过 rewrite + rerank，只测召回质量，50 条并行 10s 内完成），算 **Recall@K** 等指标——验证调配置（换模型、调阈值）是变好还是变坏，数据驱动而非凭感觉。
- 前端可对比开/关某项配置的效果差异。

**在线巡检（`rag/health.py`）**：
- 每小时（3600s）自动跑一条完整检索链路（embedding → Milvus → ES → rerank），把可用性和阶段延迟写入 Redis（key `rag:health:last`，TTL 2h），`/api/rag-observability/health` 可读。
- 价值：RAG 劣化（如 embedding 服务挂了、rerank 欠费）往往**不报错、只是回答变差**，巡检能在用户感知前暴露。

两者互补：离线评测看"**效果好不好**"，在线巡检看"**链路活不活**"。

> 出处：`backend/app/eval/`、`backend/app/rag/health.py`、`backend/app/api/v1/rag_eval.py`、`backend/app/api/v1/rag_observability.py`

### 4.13 RAG 链路上有哪些静默降级点？设计哲学是什么？★★★

本项目 RAG 链路几乎每个增强环节都有降级，主链路永不因单点故障中断：

| 环节 | 故障时降级为 |
|------|------------|
| Semantic Cache | Redis 不可用 → 禁用缓存，走完整检索 |
| query_rewrite | LLM 异常 → 只用原 query |
| Embedding | 阿里云不可用 → 回退本地 FlagEmbedding |
| Milvus 向量召回 | 失败 → 仅用 BM25 路 |
| BM25 | 主路径无召回 → 单独跑 BM25 top-1 兜底 |
| Rerank | 失败/不可用 → 按 RRF 分数截取 top-5 |
| Groundedness | LLM 校验失败 → 降级 Embedding 相似度 |
| LLM 生成 | 主源熔断 → 切备源（详见附录 C1） |

**设计哲学**：**核心链路可用性优先于单个增强功能**。RAG 里每个环节都是"锦上添花"——缓存、rewrite、rerank、groundedness 挂了都不该让用户拿不到回答。所以每个增强点都 try/except 降级到"没有它也能工作"的路径，把故障影响圈在局部，而不是让一次 embedding 超时导致整个 RAG 500。这也是面试中体现"工程成熟度"的要点：不是堆功能，而是知道每个功能挂了怎么办。

> 出处：`backend/app/rag/pipeline.py`、`backend/app/agent/nodes/groundedness.py`

### 4.14 Embedding 与 Rerank 为什么用 provider=auto？为什么锁定 1024 维？★★

**provider=auto**：检测到 `DASHSCOPE_API_KEY` 就走阿里云 API（毫秒级、质量稳定），没有 Key 时自动回退本地模型（FlagEmbedding）。好处：① 开发/测试环境不必配真实 Key 也能跑通；② 生产用 API、本地用模型，**同一套代码无缝切换**，避免环境差异导致行为不一致。

**锁定 1024 维**：`ALIYUN_EMBED_DIMENSIONS = 1024`。向量维度一旦写进 Milvus 集合就**不能改**——改维度必须重建整个集合、重新灌库。所以把维度固定为 1024，并在配置注释里推荐的模型（text-embedding-v4 / qwen3.7-text-embedding-flash）都默认 1024 维，确保**换 embedding 模型时不用重建向量库**，避免大规模数据迁移。

> 出处：`backend/app/core/config.py`、`backend/app/llm/embedding.py`

---
---

## 五、Agent 专题面试题与参考答案

> 下列题目针对本项目的 Agent 架构设计，参考答案均基于实际代码。标注 ★ 数量表示深度。

### 5.1 已经有 LangChain create_agent，为什么还要 LangGraph？★★

三个原因：

1. **多分支路由**：意图不同走完全不同的链路（`knowledge_qa` 走 RAG 旁路、`install` 只评估、`quote` 跳过评估直接报价、`install_then_quote` 走完整三段）。`add_conditional_edges` 把分支显式化，比一个大函数 if/else 清晰且可观测。
2. **状态共享 + checkpoint**：多轮对话中 `capacity_report`、`slots` 等中间产物要跨轮恢复（用户第一轮看方案、第二轮才确认报价）。LangGraph 的 checkpointer 按 `thread_id` 持久化状态，天然支持断点续跑。
3. **可观测 + 超时隔离**：每个 Agent 节点可独立包 `asyncio.wait_for` 超时，单节点失败不拖垮全图；配合 LangSmith 逐节点 trace。

> 出处：`backend/app/agent/graph.py` `build_compiled_graph`、`_make_agent_node`

### 5.2 为什么不把所有工具交给一个大 Agent？★★

因为**不同环节的容错要求和最优解法完全不同**，塞给一个大 Agent（让 LLM 自己决定调哪个工具、甚至自己算）会带来三个问题：

1. **数值幻觉**：让 LLM 调工具算容量/金额，或更糟让 LLM 自己算，关键数值会错。本项目把容量公式、同时系数、金额计算放到确定性引擎，LLM 不碰数值。
2. **调度不可控**：一个大 Agent 靠 LLM 动态选工具 = Supervisor 模式，路由可能偏离预期、难穷举测试。本项目意图→路径映射确定有限，用静态 DAG 更可控。
3. **故障不隔离**：大 Agent 里检索超时会卡住报价。拆开后 RAG 旁路和流水线互不影响，每节点可独立超时降级。

本质是"**该用 DAG 的地方用 DAG，该用确定性引擎的地方不用 LLM 硬算**"——技术决策与业务约束匹配。

> 出处：[PROJECT_REVIEW.md §2.2/§3.1](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/PROJECT_REVIEW.md)

### 5.3 意图识别如何实现，为什么要结合上一轮状态？★★★

`planner_agent` 的意图识别是 **LLM 首选 + 规则兜底** 的分层：

1. LLM（带上 `active_intent` 与 `last_missing_slots`，以及压缩后的 `history`）给出 canonical intent（4 选 1）+ confidence。
2. `normalize_intent` 把十几种细粒度 intent（`generate_quote`、`recommend_product`、`variant_plans` 等）归一化到 4 个 canonical。
3. **仅当 confidence < 0.7 时**走 `_light_fast_rule` 关键词/正则规则兜底；高置信判定（含 `knowledge_qa`）直接信任 LLM——避免"停车多少钱一个月"这类知识问句被规则里的报价词（多少钱）误劫持到 quote。
4. 还叠加两条**确定性前置规则**（不走 LLM）：用户明确选择某套方案 → 直接 quote；明确功率+桩型+报价词且无对比词 → install_then_quote + 自动选款。

结合上一轮状态的原因：多轮对话里本轮往往是**省略/指代**表达（"按方案 A 报价"、"2 台"），单看本轮 query 无法理解，必须结合上一轮的 `active_intent`、`capacity_report`、`history` 才能正确路由和补槽。

> 出处：`backend/app/agent/agents/planner_agent.py`、`backend/app/agent/services/slot_parser.py`

### 5.4 为什么每轮重新判定 intent，而不是沿用上一轮？active_intent / 上轮状态起什么作用？★★★

**每轮重判 intent** 是因为用户可能随时切换话题（问完方案突然问停车费、问订单进度），锁死上一轮 intent 会路由错误。但"重判"不等于"从零开始"——上一轮状态通过两条渠道参与本轮：

1. **checkpoint 恢复运行态**：同一 `session_id` 进来时，LangGraph 自动恢复上一轮的 `capacity_report`、`slots`、`history`，所以 Round 2 报价能读到 Round 1 的方案。
2. **LLM 分类带上下文**：`llm_intent_classify_with_history` 传入 `history` + `active_intent` + `last_missing_slots`，让 LLM 在理解本轮 query 时参考上轮在做什么；planner 还会算 `slot_query`（用上一轮澄清上下文合并本轮 query），供下游 quote 做多轮槽位合并。

所以是"**意图每轮重判（灵活切换）+ 状态跨轮续跑（承接上下文）**"的组合，两者不矛盾。低置信时规则兜底进一步保证路由稳定。

> 出处：`backend/app/agent/graph.py`、`backend/app/agent/agents/planner_agent.py`

### 5.5 State、Context、config 和 app.state 有什么区别？★★

| 概念 | 是什么 | 在本项目的体现 |
|------|--------|---------------|
| **State（AgentState）** | LangGraph 图的共享状态，节点之间读写的数据载体（TypedDict） | `backend/app/agent/state.py`：`query/history/intent/slots/capacity_report/selected_skus/answer/trace` 等；节点返回 dict 即更新 state |
| **Context** | 喂给 LLM 的上下文（prompt 里的内容） | 由节点从 state 组装，如 `history`、检索到的父块文本、`slot_query`；是 state 的"投影"，不是独立存储 |
| **config** | LangGraph 运行配置，控制本次执行 | `{"configurable": {"thread_id": session_id}, "recursion_limit": 25}`；`thread_id` 决定 checkpoint 读写哪个会话，**不进 state** |
| **app.state** | FastAPI 应用级全局对象，进程生命周期内共享 | 用于挂全局资源（如 DB 引擎、Redis 客户端）；与单次对话的图状态无关 |

关键区分：`thread_id` 在 config 里、不在 state 里——它是"这是哪个会话"的寻址键，而 state 是"这个会话当前算到哪了"的数据。

> 出处：`backend/app/agent/state.py`、`backend/app/agent/graph.py`

### 5.6 Reducer 的作用是什么？history / trace 为什么需要它？★★★

LangGraph 中，节点返回的状态默认是**覆盖**旧值（override）。但 `history`（对话历史）和 `trace`（执行链路）需要**追加**而不是覆盖——否则每个节点返回的 trace 会把前面节点的 trace 冲掉，history 会丢前面轮次。

`AgentState` 里用 `Annotated[list, operator.add]` 声明 **reducer**：告诉 LangGraph 这个字段用列表拼接合并，新返回的 list 追加到旧值后面。

不加的后果：`trace` 只剩最后一个节点的记录（前端看不到完整链路），`history` 丢失前面对话轮次（多轮上下文断裂、澄清合并失效）。

> 出处：`backend/app/agent/state.py`（`history`、`trace` 字段）

### 5.7 多个节点如何共享状态？闲聊会串到别的会话吗？★★★

- **节点间共享**：5 个节点都读写同一份 `AgentState`（经 reducer 合并）。planner 写 `intent/slots/slot_query`，install 写 `capacity_report`，quote 读 `capacity_report`/`slot_query` 写 `quote_card`，knowledge 写 `answer/citations`。
- **knowledge 旁路隔离**：`knowledge_agent` 不读不写流水线字段（`capacity_report`/`selected_skus`），所以检索噪声不会污染报价，反之亦然。
- **会不会串到别的会话**：**不会**。checkpoint 按 `thread_id = session_id` 隔离，`compiled.astream` 每次带自己的 config，状态快照只在同 thread 内读写；不同会话对应不同 session_id，同一会话的多轮共用同一 session_id。并发的两个会话是两个独立 asyncio task + 两个独立 checkpoint 快照。
- 注意：本项目 knowledge 内部的 retrieve/rerank/groundedness/generate 是在一个节点内顺序调用的函数（共享 state），不是嵌套子图；不存在"子图状态泄露"问题。

> 出处：`backend/app/agent/state.py`、`backend/app/agent/graph.py`、`backend/app/agent/agents/knowledge_agent.py`

### 5.8 工具调用到底是谁执行？模型会直接访问数据库吗？★★★

**模型不直接访问数据库，也不做 function-calling 调工具。** 本项目的"工具"是确定性引擎服务，由 Agent 代码在节点内直接调用：

- `install_agent` 调 `install_rules.evaluate_capacity` / `variant_planner.generate_variant_plans`（纯 Python 公式引擎）。
- `quote_agent` 调 `sku_matcher`（查 MySQL `product` 表）+ `quote_engine.calc_quote` + `quote_pdf`。

LLM 的职责仅限于：意图分类、槽位提取（自然语言→结构化槽位）、澄清文案/回答的自然语言生成。**所有数据库读写和数值计算都在确定性代码里**，LLM 输出只作为"输入理解"，不直接产生业务事实。

这种设计的好处：数值正确性由代码保证（可单测、可追溯），LLM  hallucination 不会变成错误的容量或金额。

> 出处：`backend/app/agent/agents/`、`backend/app/services/`

### 5.9 候选筛选为什么不让模型从全部产品里自己选？★★★

让 LLM 从产品目录里选 SKU 有三个风险：① 幻觉（编出不存在的型号或错的价格）；② 成本/延迟（每次把全量产品塞 prompt）；③ 不可控（换个问法选不同结果，报价不稳定）。

本项目用 `sku_matcher` 做**确定性匹配**：按容量报告给出的功率档位、执行标准（国标/欧标/美标）、桩类型去 MySQL `product` 表查匹配 SKU，是查表逻辑而非生成。LLM 只负责把用户说的"7kW 交流桩"解析成槽位 `{power:7, category:交流}`，匹配动作由代码完成。这样报价结果可复现、可审计、零幻觉。

> 出处：`backend/app/agent/services/sku_matcher.py`、`backend/app/agent/agents/quote_agent.py`

### 5.10 如何防止 Agent 伪造产品、金额或保存错误数据？★★★

多层防御：

1. **数值不来自 LLM**：金额由 `quote_engine` 用**整数分**（price_cents）计算，避免浮点误差；单价来自 DB SKU，LLM 不参与。
2. **SKU 来自 DB 匹配**：`sku_matcher` 查表，不存在的型号匹配不到，不会被"造出来"。
3. **多方案约束**：`variant_planner` 强制每套方案包含用户指定的全部型号且满足容量公式 `Σ(Nᵢ×Pᵢ×Kxᵢ) ≤ P_limit`，不满足的方案被过滤。
4. **Groundedness**：RAG 回答做事实自证，无依据的内容降级/拒答。
5. **持久化在流结束后**：报价单和消息在 `chat.py` 流结束、拿到完整产物后才写 MySQL，不写半成品；artifact 事件用 `type|quote_no` 去重，前端不会重复渲染。
6. **槽位二次校验**：下游 Agent 会重新校验槽位，缺关键槽位走 `clarify_agent` 追问，不会用错数据硬算。

> 出处：`backend/app/services/quote_engine.py`、`backend/app/services/variant_planner.py`、`backend/app/api/v1/chat.py`

### 5.11 多方案为什么要"先 END 等用户选"，而不是让 AI 问一句"确认用哪套"？★★★

当用户要多方案（`variant_planner` 模式）时，`_install_next` 检测到 `capacity_report.mode == "variant_planner"` → 直接 **END**，把方案卡片推给前端，等用户选定后**下一轮请求**再报价。而不是让 AI 在本轮继续追问"选哪套"。

原因：
1. **交互形态适配**：多方案是富结构化卡片（含功率配比、台数、利用率），适合用户在前端点选，不适合在纯文本里让 LLM 追问再解析用户回答（解析易出错）。
2. **状态正确承接**：用户选定后是一次新请求，靠 checkpoint 恢复 `capacity_report`，确定性规则识别"按方案 X 报价"直接进 quote，比 LLM 解析自然语言选择更稳。
3. **与 LangGraph interrupt 的取舍**：LangGraph 的 `interrupt_before` 可以暂停图等外部输入再恢复，但本项目选择了更简单的"END + 下一轮 + checkpoint"——前端驱动、无状态恢复复杂度、天然支持用户中途改主意。代价是多一次 HTTP 往返，但对本场景可接受。

> 出处：`backend/app/agent/graph.py` `_install_next`、`backend/app/agent/agents/install_agent.py`

### 5.12 "续跑"恢复后会从暂停行继续吗？写操作（落库）放在哪里？★★★

本项目的"续跑"**不是 LangGraph interrupt 式的行级恢复**，而是 **checkpoint 状态恢复 + 新一轮从头执行图**：

- Round 2 进来时，LangGraph 从 checkpoint 恢复 `capacity_report`/`slots`/`history`，但图仍从 `planner_agent` 开始重新跑（不是从上次暂停的那一行继续）。因为本项目没有用 interrupt，没有"暂停在某节点中间"的状态。
- 这要求节点逻辑对"已有状态"幂等/短路：如 `install_agent` 检测到已选方案就不再重新生成方案，直接进 quote。
- **写操作（落库）放在图外面**：报价单、聊天消息的持久化在 `chat.py` 的 `event_gen` 里、流结束后执行（拿到完整 answer 与 artifacts 才写），不在图节点内写。好处是图节点保持纯计算/可重入，落库动作与 SSE 生命周期解耦，也避免图重试导致重复写库。

> 如果改用 interrupt：恢复会从暂停节点的下一行继续，写操作仍建议放图外或用幂等键。
> 出处：`backend/app/agent/graph.py`、`backend/app/api/v1/chat.py`

### 5.13 Checkpoint 恢复与 chat_message 持久化有什么区别？★★★

两个存储，目的不同：

| | Checkpoint（SQLite/Postgres） | chat_message（MySQL） |
|---|---|---|
| 存什么 | 图的**完整运行态**：capacity_report、slots、history、intent 等全部 state | **用户看到的消息**：role/content/创建时间 |
| 用途 | 下一轮对话**恢复计算上下文**（续跑） | 会话历史**展示、审计、刷新页面重载** |
| 写入时机 | 每个节点执行后由 LangGraph 自动写 | 流结束后由 `chat.py` 显式写 |
|  schema 归属 | AgentState（图内部） | 业务表（chat 模块） |

为什么分两份：checkpoint 的 state schema 会随图演进频繁变，不适合当业务展示/审计的数据源；chat_message 是稳定的业务留痕。两者通过 `session_id`/`thread_id` 关联。重启后能"继续聊"靠的是 checkpoint（恢复运行态），而页面刷新能看到历史消息靠的是 chat_message。

> 出处：[README.md §4.6](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/README.md)、`backend/app/agent/graph.py`、`backend/app/api/v1/chat.py`

### 5.14 会话运行态为什么用 SQLite/PostgreSQL 持久化，而不是进程内存？★★

因为会话状态要满足：**跨请求（多轮）、跨进程重启、可水平扩展**。进程内存做不到：

1. **多轮续跑**：Round 1 和 Round 2 是两次独立 HTTP 请求（甚至不同时间），内存态在请求结束就没了，必须落盘才能下一轮恢复。
2. **服务重启不丢**：进程重启后内存清空，用户的未完成方案/报价上下文就丢了；持久化后重启仍可续跑。
3. **水平扩展**：多 worker 时内存态不共享，用户 Round 2 可能打到另一个进程。持久化（尤其换 Postgres/Redis checkpointer）后任意副本都能恢复。

本项目当前用 `AsyncSqliteSaver`（WAL 模式），单进程可用；生产多副本应换 Postgres/Redis checkpointer。SQLite 的局限是单写者，高并发 checkpoint 写会锁竞争。

> 出处：`backend/app/agent/graph.py` L293–L320

### 5.15 SSE 怎么对接 Agent？为什么不把完整 Graph 事件原样发给前端？★★★

`_run_via_langgraph` 用 `compiled.astream(stream_mode="updates")` 拿到每个节点的**增量 state 更新**，然后在 SSE 桥接层**翻译成前端语义事件**：`intent` / `artifact` / `token` / `citations` / `agent_trace` / `done`。

不把完整 Graph 事件（原始 state dict）原样发前端的原因：
1. **图内部状态 ≠ 前端展示模型**：state 里有 `slots`、`trace`、内部字段，前端不需要也不该感知图的内部结构；只关心"意图是什么、出了什么卡片、吐了什么字"。
2. **增量更新会重复**：`stream_mode="updates"` 同一 artifact 可能在多次 state 更新中重复出现，桥接层用 `emitted_artifact_keys`（`type|quote_no`）去重，前端才能幂等渲染。
3. **流式体验**：节点拿到的是完整 answer 字符串，桥接层按 4 字符切块模拟打字机，统一前端消费逻辑。
4. **解耦演进**：图内部 state schema 改了（加字段），只要桥接层翻译不变，前端无需改动。

> 出处：`backend/app/agent/graph.py` `_run_via_langgraph`、`backend/app/core/sse.py`

### 5.16 文本、结构化事件和链路消息如何避免丢失或错绑？★★★

- **事件类型区分**：文本走 `token`（增量 delta，前端拼接），结构化走 `artifact`（带 `type` 区分卡片种类），链路走 `agent_trace`（带 `node` + `detail` + `ts`），互不混淆。
- **artifact 去重与幂等**：用 `type|quote_no` 做 key 去重，防止 LangGraph 增量更新导致同一张卡片重复渲染。
- **done 收尾**：`done` 事件携带完整 trace，前端据此知道流结束、做最终持久化与状态收尾。
- **心跳保活**：SSE 长连接用心跳帧防代理超时断连。
- **持久化兜底**：assistant 消息在流结束后落库（拿到完整 answer 才写），即使前端断连，服务端已生成的内容不会丢；用户刷新能从 chat_message 重载。
- **顺序保证**：单会话串行处理（发消息中前端禁用输入），避免并发写 checkpoint 导致状态错乱。

> 出处：`backend/app/agent/graph.py`、`backend/app/api/v1/chat.py`

---

## 六、综合场景题：把 RAG、Agent 与充电桩业务串起来

> 这类题考察把架构知识落到具体业务场景的能力，没有唯一答案，重点是思路清晰、能定位到代码层。

### 6.1 用户说"预算两万，给我推荐"，Agent 应该如何处理？

走 `quote` 路径：

1. planner 识别 `quote`，槽位提取到 `budget=20000`，但缺关键槽位（型号/功率/数量、执行标准）。
2. `clarify_agent` 追问：需要确认桩功率（如 7kW 交流 / 120kW 直流）、数量、国标/欧标/美标——因为只有这些确定才能匹配 SKU 算金额，单有预算无法唯一确定方案。
3. 若用户补全（如"7kW 国标，尽量多"），`quote_agent` 用 `sku_matcher` 匹配 `product` 表，`quote_engine` 按预算反推可买台数（整数分计算），输出报价单。
4. 若用户始终不给型号，可结合容量评估（引导走 `install_then_quote`）先出方案再报价，而不是凭空推荐。

考察点：**预算是约束不是完整槽位**，不能用 LLM 编一个型号凑预算；缺关键槽位必须追问，确定性匹配不臆造。

### 6.2 用户说"这款和刚才那款，功率有什么区别？"

这是一个**多轮指代 + 产品数据查询**场景：

1. "这款/刚才那款"是指代，单看本轮 query 无法解析。planner 带上 `history`（上一轮展示过的产品/方案）做意图分类，判为产品对比。
2. 解析指代：从 checkpoint 的 `history` / 上一轮 `selected_skus` 或 `sku_list` 中取出最近提及的两个产品。
3. 数据来源：功率、标准等在 MySQL `product` 表（确定性数据），产品卖点/适用场景在知识库（RAG）。两者结合：参数对比用 DB 确定性数据，解释性内容走 RAG。
4. 输出带 citations 的对比回答。

考察点：**指代消解依赖多轮状态**（history/selected_skus 从 checkpoint 恢复），以及**结构化数据（DB）与非结构化知识（RAG）的分工**。

### 6.3 用户从方案咨询突然问"我的订单/安装进度到哪了"

考察**意图切换 + 能力边界**：

1. planner 每轮重判 intent，本轮会判为非报价/评估类。本项目的 canonical intent 只有 4 类（knowledge_qa/install/quote/install_then_quote），**没有 order_query 工具能力**，所以会归到 `knowledge_qa` 走 RAG 兜底——回答"订单/安装进度请通过 App 或官方渠道查询"，而不是伪造一个"设备配送中"的状态。
2. 如果未来要支持真实订单查询，应新增 canonical intent + 对接订单系统 API，并在意图识别里正确路由；在那之前，**宁可不答也不伪造**是正确的安全边界。

考察点：知道**哪些能力在系统边界内、哪些在边界外**，以及边界外的请求如何优雅降级（RAG 兜底/拒答）而非幻觉编造。

### 6.4 模型说"方案已经保存"，但页面没有方案，如何定位？

分层排查：

1. **前端渲染层**：是否收到 `artifact` 事件？`capacity_report` 的 `type` 是否被前端正确识别为方案卡片？`emitted_artifact_keys` 去重是否误杀？（打开浏览器 Network 看 SSE 流里有没有 artifact 事件）
2. **SSE 桥接层**：`graph.py` 里该节点是否产出了 `artifact`？`mode` 是否为 `variant_planner` 但 `_install_next` 走了 END 没推？（看 `agent_trace` 事件确认节点执行顺序与 detail）
3. **图执行层**：`install_agent` 是否真的生成了方案？查 `capacity_report.capacity_ok` 和 `variants`——可能容量不足（`capacity_ok=False`）或槽位缺失走了 clarify，根本没出方案。
4. **持久化层**：方案是否需要落库？本项目 `capacity_report` 主要是运行态（checkpoint），展示靠 SSE artifact；如果用户刷新页面，运行态可能没持久化到业务表，需要确认产品是否把方案存了 MySQL（`install_item`）。
5. **checkpoint**：多轮时是否恢复对了 thread？session_id 是否一致？

考察点：能按 **前端 → SSE → 图节点 → 持久化** 的链路逐层定位，而不是只猜"模型出错了"。

### 6.5 命中了某产品章节，却把"不适用"答成了"适用"，怎么分析？

这是 RAG 幻觉/误判问题，按链路排查：

1. **召回对不对**：命中的章节是不是真的相关？查检索阶段返回的 chunks 与 rerank 后的 top-5——可能 rerank 把不相关的排到了前面，或 `RAG_RELEVANCE_THRESHOLD` 太松放进了噪声。
2. **上下文够不够**：父子分块回溯的父块是否完整？是否只给了 LLM 子块的零碎内容导致它误读？
3. **Groundedness 是否生效**：`groundedness_node` 应该校验"回答关键事实是否有上下文依据"，若它降级了（如 LLM 调用失败回退到 embedding 相似度），可能放过了无依据的断言。查日志看 groundedness 是通过还是降级。
4. **生成 prompt**：是否明确要求 LLM 只能基于给定上下文、不明确就说"不适用/未提及"？prompt 里有无反幻觉约束。
5. **评测验证**：用 `eval/` 跑这条 query 看 Recall 和事实一致性，定位是召回问题还是生成问题。

考察点：理解 RAG 各环节的职责边界（召回/重排/事实自证/生成），能逐层定位幻觉来源，而不是笼统说"模型不行"。

### 6.6 服务重启后还能聊天，为什么这不等于所有任务都自动恢复？

因为**不同类型的状态持久化能力不同**：

1. **能恢复的**：① 会话运行态（checkpoint 落盘）→ 重启后同一 session 可续跑；② 聊天消息（MySQL）→ 刷新能看到历史；③ 已完成的报价单（MySQL）→ 不丢。
2. **不能恢复的**：① **进行中的异步任务**（Celery 灌库任务在 RabbitMQ 里可重跑，但正在执行的 worker 进程任务会中断，靠幂等重试补偿）；② **正在流式生成的请求**（进程死了，那个 asyncio task 没了，前端 SSE 断连，需用户重发）；③ **进程内状态**（熔断计数器、运行中 task 映射表）重启清零。

所以"还能聊天"只说明 checkpoint + 业务持久化生效，不等于"所有进行中的任务无缝接续"。要做到后者需把运行中 task 映射外置（Redis）+ 幂等可恢复的任务设计。

考察点：区分**持久化状态**与**运行时/进程内状态**，知道哪些能跨重启、哪些不能。

### 6.7 如何评价一次端到端对话是不是成功？

分维度，且要**可量化**：

1. **路由正确**：intent 分类是否命中预期路径（可用评测集算准确率）。
2. **业务结果正确**：容量评估的 N_max 与公式手算一致、报价金额 = 单价×数量（整数分）无误——这是硬指标，可单测断言。
3. **RAG 质量**：回答是否 grounded（有 citations 支撑）、Recall@K、无幻觉（可由 eval 集的 answer_key_facts 校验）。
4. **体验指标**：首字延迟、端到端耗时、是否流式、是否因超时降级。
5. **完成度**：用户是否拿到了期望产物（报价单卡片 / 容量报告 / 带引用的回答），而不是被反复追问或报错。
6. **业务转化（需真实数据）**：报价单生成量、转化率——代码里拿不到，需据实补充。

本项目已有 `eval/` 做 RAG 离线评测、`rag/health.py` 做在线健康巡检，但 Agent 端到端的自动化评测（mock LLM 断言路由与产物）正是测试收口要补的方向。

### 6.8 如果让你介绍最难的两个问题，你怎么回答？

选两个体现深度与诚实度的（不唯一，供参考）：

**问题一：伪流式的首字延迟。** 现状是确定性节点先算出完整 answer 再按 4 字符切块模拟打字机，首字延迟 = 完整生成时间，用户感知"卡"后才吐字。改进方向是让节点透传 LLM 的 `astream` generator 直接桥接 SSE，而不是等完整 answer——但要处理流式中途失败切换备源的状态一致性。这个问题难在"体验优化"与"故障一致性"的权衡。

**问题二：水平扩展的状态外置。** 现状 checkpoint（SQLite）、熔断计数器、运行中 task 映射都在进程内，单进程可用但限制多副本。要外置到 Postgres/Redis，难点是：checkpoint 换 checkpointer 后多写者并发、熔断状态跨进程共享的一致性、运行中 task 取消的跨实例寻址（需 sticky session 或共享取消标记）。这是从"能跑"到"生产高可用"的关键一跳。

（能说出自己项目的不足与改进路径，比只讲亮点更能体现系统思维。）

---

## 附录：延伸追问题库

> 以下为按技术域整理的追加追问，均基于代码核验，供面试官深挖或候选人自查。

### A. RAG 检索全链路

> 本节为 RAG 的简短速查；详细展开（含在线链路图、阈值/常量、降级设计）见 [第四章 RAG 专题](#四rag-专题面试题与参考答案)。

- **A1 ★★** 为什么同时用 Milvus（向量）和 ES（BM25）？单路不行吗？→ 纯向量漏召回型号/SKU/缩写，纯 BM25 不理解同义改写；RRF 融合兼顾，且给向量路加权 2.0（rerank 不可用时偏向语义路）。出处 `rag/fusion.py`、`rag/pipeline.py`。
- **A2 ★★** Embedding/Rerank 为什么 `provider=auto`？→ 有 `DASHSCOPE_API_KEY` 走阿里云（毫秒级、固定 1024 维），否则回退本地 FlagEmbedding；锁定 1024 维避免换模型重建集合。出处 `llm/embedding.py`。
- **A3 ★★★** RRF 公式？为什么 k=60？为什么加权？→ `score=Σ weight/(k+rank+1)`；k=60 是折中常数；加权让 rerank 降级时偏向语义路。出处 `rag/fusion.py`。
- **A4 ★★★** rerank 之后为什么还要 groundedness？→ rerank 管"检索对不对"，groundedness 管"生成信不信"，抑制 LLM 超出上下文编造。出处 `agent/nodes/groundedness.py`。
- **A5 ★★** `fast_mode=True` 跳过什么？为什么评测用它？→ 跳过 query_rewrite 和 rerank（不影响 Recall@K），50 条评测集 10s 内跑完，评测与生产配置解耦。出处 `rag/pipeline.py`。
- **A6 ★★** 父子分块怎么存？→ 子块 250token 向量化存 Milvus（精细匹配），父块 1200token 原文存 MySQL（喂 LLM 保证完整），命中子块回溯父块。出处 `rag/chunking.py`。
- **A7 ★★** context 与 citations 阈值为什么不统一？→ 召回宽松不漏（`RAG_RELEVANCE_THRESHOLD` 低），展示严格不错（`CITATION_MIN_SCORE` + margin 门控）。出处 `core/config.py`。
- **A8 ★★★** 文档更新怎么保证不返回过期内容？→ 三库同步删旧 chunk（Milvus 按 doc_id / ES / MySQL）+ 清 Semantic Cache + 目录级 RBAC 白名单；非事务靠幂等+补偿最终一致。出处 `rag/ingest.py`、`tasks/knowledge.py`。
- **A9 ★★** Semantic Cache 怎么命中？→ 当前实现是 query 归一化后的精确 hash 匹配（非真语义相似度），Redis 不可用静默降级；真语义命中需写 Milvus 相似度检索（未落地）。出处 `rag/semantic_cache.py`。
- **A10 ★★** RAG 健康巡检怎么做？→ 每小时跑完整链路（embedding→Milvus→ES→rerank），暴露可用性与延迟，避免"回答变差"无显式报错。出处 `rag/health.py`。

### B. 确定性引擎与业务建模

- **B1 ★★** 容量评估核心公式？→ `P_limit = S×0.75×0.95 − Pother`，`N_max = floor(P_limit/(P_single×Kx))`，`quantity = min(N_max, parking_spots)`。出处 `services/install_rules.py`。
- **B2 ★★★** 同时系数 Kx 怎么来？为什么 0.33 vs 0.82 差别大？→ 工程手册按 (scenario, speed_type) 查表；小区慢充 0.33（用车分散）vs 车队 0.82（集中补能）；Kx 直接决定 N_max，场景判错偏差大。出处 `services/install_rules.py`。
- **B3 ★★★** 用户要 120kW + 480kW 两种型号怎么给方案？→ `variant_planner` 生成覆盖 ~92%/76%/58% 三档利用率的混合方案，每套必须含全部指定型号，满足 `Σ(NᵢPᵢKxᵢ)≤P_limit`，mode=variant_planner → END 等用户选。出处 `services/variant_planner.py`。
- **B4 ★★** 报价金额怎么算？怎么避免浮点误差？→ 全程整数分（price_cents）计算，最后除 100 转元；避免 float 累加误差。出处 `services/quote_engine.py`。
- **B5 ★★** `_risk_checklist` 的作用？→ N_max 算完附加边界风险提示（谐波、无功补偿、有序充电、电缆瓶颈等），体现"给上限参考+风险告知，而非施工许可"。出处 `services/install_rules.py`。

### C. LLM 接入与可靠性

- **C1 ★★** 主备 LLM 怎么切换？为什么不每次失败都重试主源？→ 主源连续失败 5 次熔断 60s，冷却期直走备源，把故障延迟从 ~60s 降到备源单次。出处 `llm/langchain_llm.py`。
- **C2 ★★★** 流式主源失败时备源为什么用非流式再模拟？→ 流式中途失败已吐部分 token 无法干净回滚；备源非流式拿全文再模拟，统一前端 SSE 消费逻辑。出处 `llm/langchain_llm.py`。
- **C3 ★★** `get_chat_model` 单例但调用方传不同 temperature？→ 单例只缓存默认参数实例，指定参数则新建配置化实例，互不污染。出处 `llm/langchain_llm.py`。
- **C4 ★★** LangSmith 为什么"零侵入"？→ ChatOpenAI 自动读环境变量 trace；`@_traceable` 是可选导入装饰器，失败降级为空操作。出处 `rag/pipeline.py`、`llm/langchain_llm.py`。
- **C5 ★★** LLM 温度为什么 0.3 不是 0 或默认？→ 0 太生硬，默认 0.7 太发散；0.3 折中保证数字/SKU 不错又保留表达多样性，关键数值由引擎产出不受影响。出处 `core/config.py`。

### D. 流式输出与 API

- **D1 ★★** SSE 推哪些 event？→ start/intent/artifact/token/citations/agent_trace/done。出处 `agent/graph.py`、`core/sse.py`。
- **D2 ★★★** 这是真流式吗？→ 对确定性流水线是伪流式（完整 answer 算完再 4 字符切块）；真流式来自 LLM astream 但当前节点未透传。出处 `agent/graph.py`。
- **D3 ★★** artifact 为什么用 `emitted_artifact_keys` 去重？→ LangGraph updates 模式同一 artifact 可能重复出现，用 `type|quote_no` 去重保证前端幂等渲染。出处 `agent/graph.py`。
- **D4 ★★** 为什么 SSE 而不是 WebSocket？→ 单向流，SSE 更轻（基于 HTTP、自动重连、兼容 JWT header）；双向控制（如打断生成）才需 WebSocket 或独立 cancel 接口。

### E. 工程化与运维

- **E1 ★★** JWT 为什么 HS256 不是 RS256？→ 单服务密钥只后端持有，对称简单性能好；RS256 用于多服务共享公钥验签。生产务必改默认密钥。出处 `core/security.py`。
- **E2 ★★** `_prod_safety_checks` 做什么？为什么 model_validator？→ 启动时断言 prod 下 DEBUG 强制关；用 after 模式可交叉读 APP_ENV 与 DEBUG。出处 `core/config.py`。
- **E3 ★★** RateLimit Redis 挂了怎么办？→ 启动 ping + 周期重连，恢复自动切回分布式限流，期间不阻断请求。出处 `core/rate_limit.py`。
- **E4 ★★★** 项目里有哪些静默降级？→ Redis 不可用（缓存/限流降级）、Embedding 阿里云不可用（回退本地）、query_rewrite/rerank 失败（降级）、LLM 主源失败（熔断+备源）、groundedness 失败（降级 embedding 相似度）、LangSmith 未配置（空操作）、节点超时（降级 answer）。哲学：核心链路可用性优先于单个增强功能。
- **E5 ★★** 灌库为什么用 Celery+RabbitMQ 异步？→ 解析+分块+embedding+写三库耗时，异步化让上传秒返、可重试、可多 worker。出处 `tasks/worker.py`、`tasks/knowledge.py`。
- **E6 ★★** 怎么验证 RAG 效果？→ `eval/` 离线评测（Recall@K 等）+ 前端 rag-eval 页对比配置，数据驱动调参。出处 `eval/`、`api/v1/rag_eval.py`。

### F. 前端

- **F1 ★★** 前端怎么收 SSE？为什么用 `@microsoft/fetch-event-source`？→ 原生 EventSource 不支持 POST/自定义 header（带不了 JWT）；fetch-event-source 支持且自动重连。出处 `frontend/src/api/sse.ts`、`stores/chat.ts`。
- **F2 ★★** Markdown 怎么防 XSS？→ markdown-it 解析 + highlight.js 高亮 + dompurify 消毒后再注入。出处 `frontend/src/utils/markdown.ts`。
- **F3 ★★** 前端路由与权限？→ Vue Router 全局守卫 + 后端拉菜单权限动态 addRoute，三级 RBAC + 目录级知识库权限。出处 `frontend/src/router/permission.ts`。
- **F4 ★★** 为什么 Pinia 不是 Vuex？→ Vue3 官方推荐，TS 类型完整、Composition API 风格、模块化轻；按域拆 user/chat/knowledge 等 store。

### G. 开放 / 系统设计

- **G1 ★★★** 用户量涨到 10 万 DAU，哪些先成瓶颈？怎么演进？→ ①LLM 调用（限流+成本）→ 提缓存命中率/前置规则/多 provider；②Embedding/Rerank API → 本地 GPU/query embedding 缓存；③SQLite checkpoint 单写者 → 换 Postgres/Redis；④Milvus/ES → 分片读副本；⑤单进程 → 多 worker + 外置 checkpoint 与熔断状态。
- **G2 ★★★** 加"用户中途打断生成"怎么设计？→ 前端发 cancel HTTP → 后端按 session_id 找 asyncio.Task 取消 → 节点内 wait_for/LLM 流收 CancelledError（代码已对 CancelledError 做 raise 不吞）→ SSE 发 cancelled 收尾；难点是同步计算无法立即中断、多副本 cancel 需 sticky session 或共享取消标记。
- **G3 ★★★** 回顾最大的技术风险/债务？重做怎么改？→ 伪流式首字延迟、Semantic Cache 名不副实、关键状态进程内限制水平扩展、Agent 端到端测试依赖外部服务（需 mock provider）。能说出不足比只讲亮点更重要。

---

> 维护说明：本文档题目与答案均绑定代码出处，重构（尤其 `graph.py` 拓扑、`state.py` 字段、LLM 配置、RAG 链路）后需同步核验对应内容是否仍然准确。
