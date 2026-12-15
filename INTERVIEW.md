# 奥能充电桩智能客服平台 · 面试参考

> 适用对象：候选人讲解本项目、面试官评估真实掌握程度
> 内容边界：所有结论均基于仓库**实际代码**与本地运行验证，关键处标注出处文件便于核验；无法从代码获取的指标（生产 DAU、团队规模等）以「需据实补充」标注。
> 难度标记：★ 基础 · ★★ 中等 · ★★★ 深入
> 最近复核：2026-12-15（按当前代码全量核验；已失效的能力会显式标注"当前局限"，面试讲解时请勿把设计意图说成已生效能力）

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
  - [4.4 RRF 融合是怎么算的，为什么 k=60、权重为什么按 query_type 动态切换](#44-rrf-融合是怎么算的为什么-k60权重为什么按-query_type-动态切换)
  - [4.5 检索之后为什么还要 Cross-Encoder rerank，它和向量相似度有何区别](#45-检索之后为什么还要-cross-encoder-rerank它和向量相似度有何区别)
  - [4.6 什么是父子分块，为什么它能同时提升召回精度与生成质量](#46-什么是父子分块为什么它能同时提升召回精度与生成质量)
  - [4.7 独立 Groundedness 节点为什么被移除？现在的质量门控怎么做](#47-独立-groundedness-节点为什么被移除现在的质量门控怎么做)
  - [4.8 现在的召回/引用门控常量有哪些？为什么说"召回宽松、展示严格"](#48-现在的召回引用门控常量有哪些为什么说召回宽松展示严格)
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
  - [5.14 会话运行态为什么要持久化而不是放进程内存？当前真的持久化了吗？](#514-会话运行态为什么要持久化而不是放进程内存当前真的持久化了吗)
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

后端 `api/v1/` 下 12 个 APIRouter、104 条路由（99 条带登录鉴权），前端 18 个页面级视图（另含 9 个可观测性子组件），覆盖：

| 模块 | 说明 |
|------|------|
| **智能对话（Chat）** | SSE 流式对话入口，承载三段式流水线 + RAG 旁路 |
| **报价管理** | 报价单列表 / 详情 / 审计日志 / PDF 导出 |
| **产品库** | SKU 维护（型号、功率、单价、执行标准国标/欧标/美标）—— 报价匹配的数据源 |
| **知识库** | 文档上传 / 分类 / 目录级权限 / 进程内 asyncio 异步灌库（Celery 仅为可选骨架，默认不启用）|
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
5. 用户（Round 2）："按方案 A 给我报价。" 同一 `session_id` → 后端从 MySQL 读取最近 12 条历史消息重建上下文，planner 合并上一轮槽位与确定性规则识别"选方案"。注意：LangGraph checkpoint 当前在运行时会回退进程内存（见 5.14），跨轮承接实际依赖 MySQL 历史 + 槽位合并，而非 checkpoint 落盘。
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
> 技术上后端用 **FastAPI + LangGraph 多 Agent DAG**，关键数值（变压器容量、桩数、金额）全部由**确定性引擎**计算，LLM 只负责意图识别和语言润色，做到零幻觉；RAG 用 **QueryPlanner + Milvus/ES 混合召回 + 动态权重 RRF + 双后端 Rerank 门控 + 引用有效性校验**。前端 Vue3 + Element Plus，SSE 流式输出。
>
> 我主要负责后端的 Agent 编排、确定性引擎、RAG 链路和可靠性保障（主备熔断、每节点超时隔离、长对话压缩），并把测试从依赖真实 LLM 改成可 mock 的确定性回归。"

### 1.6 三分钟项目介绍：展开重点与口述示例

**第一段：业务与价值（约 40 秒）**
讲清"为什么做"——充电桩报价/评估依赖销售工程师经验，慢且易错。平台把经验固化为公式引擎 + 知识库，让非专业客服也能给出专业、一致、可追溯的评估与报价。强调"零幻觉"是核心卖点：容量和金额一旦算错会导致工程事故或报价纠纷，所以关键计算绝不交给 LLM。

**第二段：架构与技术决策（约 80 秒）**
- 编排选型：**多 Agent DAG，不是 Supervisor**。4 种意图到路径映射确定有限，用静态条件边路由换来零幻觉调度、可逐节点超时隔离、可穷举测试。
- 三段式流水线：`install_agent`（容量评估）→ `quote_agent`（选型+报价），中间 `variant_planner` 出多方案时 END 等用户选，下一轮靠 MySQL 历史消息 + 槽位合并续跑（checkpoint 当前回退内存，详见 5.14）。
- 确定性引擎与 LLM 严格分工：容量公式 `P_limit = S×0.75×0.95 − Pother`、同时系数 Kx 查表、金额整数分计算，都在 `services/` 下；LLM 只做意图/槽位/润色。
- RAG：QueryPlanner 查询规划 → query 改写 → Milvus 向量 + ES BM25 混合召回 → 动态权重 RRF 融合 → 云端/本地双后端 Rerank（门控 + 早停）→ 带引用有效性校验的生成；离线父子分块，三库写入。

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
| Agent 编排 | graph 拓扑、state 设计、SSE 桥接、多轮上下文（MySQL 历史 + 槽位合并；checkpoint 持久化当前回退内存，待修复）| `agent/graph.py`、`agent/state.py` |
| 确定性引擎 | 容量公式、同时系数、多方案规划、报价金额与 PDF | `services/install_rules.py`、`variant_planner.py`、`quote_engine.py` |
| RAG | 离线灌库、QueryPlanner、混合检索、双后端 Rerank、门控与引用校验、评测 | `rag/`、`agent/nodes/`、`eval/` |
| LLM 接入与可靠性 | provider 工厂、主备熔断、Embedding/Rerank provider 抽象 | `llm/` |
| 后端 API 与横切 | chat SSE 接口、鉴权 RBAC、审计日志（限流中间件已写但未注册、生产安全断言已移除，见附录 E2/E3）| `api/v1/`、`core/` |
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
│  Auth(JWT + 三级 RBAC) │ CORS │ ApiLog │ ExceptionHandler          │
│  ⚠ RateLimit 代码已实现但未在 main.py 注册（当前不生效）             │
│  LangSmith/Langfuse trace（默认关闭）│ SSE Bridge                   │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│       LangGraph StateGraph（五 Agent 流水线 + RAG 旁路）           │
│  planner_agent ──┬── install_agent ──┬── quote_agent ── END       │
│                  │                    ├── clarify_agent ── END    │
│                  │                    └── END（纯评估/多方案）      │
│                  ├── quote_agent ── END（快速路径，跳过评估）       │
│                  └── knowledge_agent ── END（RAG 独立旁路）        │
│  ⚠ checkpoint 设计为 SQLite WAL，运行中静默回退 InMemory（见 5.14） │
│  ✔ 每节点 asyncio.wait_for 超时                                     │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│       基础设施（RAG 双路检索 + DB + 缓存 + 异步灌库）              │
│  Milvus │ Elasticsearch │ MySQL │ Redis │ RabbitMQ(已编排无消费者) │
│  ⚠ MinIO 已 docker-compose 编排但业务未接入（附件仍落本地盘）       │
└─────────────────────────────────────────────────────────────────┘
```

后端分层（`backend/app/`）：`agent/`（编排）→ `services/`（确定性引擎）/ `rag/`（检索）/ `llm/`（模型适配）→ `api/v1/`（接口）→ `core/`（横切：config/database/security/rate_limit/sse/rbac）。

> 出处：[README.md §三](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/README.md)

### 2.2 关键技术各自解决什么问题

| 技术 | 解决的问题 | 为什么是它 |
|------|-----------|-----------|
| **LangGraph** | 多分支对话编排 + 状态共享 + 多轮续跑 | 显式状态图（DAG）+ 静态条件边路由 + checkpointer（设计 SQLite，当前运行时回退内存，多轮实际靠 MySQL 历史）；比 prompt chain 可观测、可隔离 |
| **FastAPI + Uvicorn** | async HTTP 服务与 SSE 长连接 | async-first、自动 OpenAPI、Pydantic 校验；Uvicorn 支持 asyncio worker 与长连接 |
| **确定性引擎（纯 Python）** | 容量/报价关键数值零幻觉 | 公式+查表驱动，<50ms、可单测、可追溯；LLM 无法保证数值正确 |
| **Milvus + Elasticsearch** | RAG 混合召回 | 向量（语义）+ BM25（关键词/型号/SKU）互补，RRF 融合去重 |
| **Embedding/Rerank（云端+本地双后端）** | 向量化与精排 | `provider=auto`：有 DASHSCOPE Key 走云端 API，否则本地 bge-m3 / bge-reranker-large；固定 1024 维，2026-12 从 bge-large-zh 升级到 bge-m3 后 Milvus 免重建 |
| **Redis** | Semantic Cache + （限流预留）| 热 query 精确 hash 缓存；不可用时静默降级不阻断主链路。⚠ 限流窗口代码在 `core/rate_limit.py` 但中间件未注册，当前不生效 |
| **进程内 asyncio worker（Celery 为可选骨架）** | 知识库异步灌库 | 文档解析+分块+embedding+写三库耗时，lifespan 启动轮询 worker 让上传接口秒返、可重试；Celery+RabbitMQ 代码保留在 `ai` 可选依赖组，默认不启用 |
| **LangSmith / Langfuse** | 全链路 trace 观测 | 零侵入（环境变量自动生效 + 可选导入装饰器）；当前 `LANGSMITH_TRACING=False` 默认关闭，缺失时自动降级为空操作 |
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
- **knowledge_agent**：RAG 旁路，内部顺序调用 retrieve → rerank → generate 三个节点函数（独立 groundedness 节点已移除，质量门控改为 rerank 门控 + generate 内引用有效性校验，见 4.7），不消费流水线字段。

> 架构定性：**多 Agent DAG 协作，而非 Supervisor 调度**——下一跳由写死在纯函数里的状态查表决定，不存在 LLM 动态选专家。
> 出处：`backend/app/agent/graph.py`、`backend/app/agent/state.py`

### 2.4 RAG 离线链路

文档上传 → 异步灌库，与在线检索完全解耦。当前实际运行的是 **FastAPI lifespan 启动的进程内 asyncio worker**（不是 Celery）：

```
上传接口（落盘原始文件 + 在 MySQL 写 pending job，立即返回 job_id）
  → 进程内 worker 轮询（tasks/knowledge.py，每 2s 一轮）
    → SELECT ... FOR UPDATE SKIP LOCKED 领取 pending job（多进程安全）
    → 文档解析（MinerU / pypdf）
    → 父子分块（rag/chunking.py）：父块 800 token 存原文；子块 200 token（overlap 20%）向量化
    → embedding（云端 / 本地 bge-m3 回退）
    → 三库写入：Milvus（子块向量）+ Elasticsearch（BM25 文本）+ MySQL（父块原文 + 文档元信息）
  → 前端轮询 job 状态
```

设计要点：
- **进程内 worker 的可靠性机制**：每 30s 写心跳；超过 `KNOWLEDGE_JOB_STALE_MINUTES=10` 分钟无心跳视为僵死、回收重领；单 job 最多重试 `KNOWLEDGE_JOB_MAX_ATTEMPTS=3` 次后置 failed。
- **Celery 是可选骨架而非运行链路**：`tasks/worker.py` 的 Celery app 位于 pyproject 的 `ai` optional-dependencies 组；docker-compose 编排了 RabbitMQ 但当前没有消费者，默认部署走进程内 worker。
- **父子分块**：子块粒度细保证向量匹配精度，检索命中子块后回溯 `parent_id` 取完整父块喂 LLM，兼顾召回精度与上下文完整性。（旧的单层 500/50 分块仅保留兼容接口。）
- **三库非事务，靠幂等 + 补偿保证最终一致**：以 `doc_id` 做幂等键，子任务可重跑；删除文档时三库同步删旧 chunk 并清 Semantic Cache。
- **目录级 RBAC**：检索时传 `allowed_doc_ids` 白名单，无权限文档即使在库里也不召回。

> 出处：`backend/app/tasks/knowledge.py`、`backend/app/rag/chunking.py`、`backend/app/rag/ingest.py`

### 2.5 RAG 在线链路

`knowledge_agent` 独立旁路，全链路：

```
query
  → Semantic Cache 命中检查（Redis，注意当前是 query 归一化后的精确 md5 hash，非语义相似度）
  → QueryPlanner（qwen3.7-text-mini；规则先提 hard_tokens，LLM 判 query_type 与子问题权重；
     precision_query / coverage_query 等；QUERY_PLANNER_ENABLED=True）
  → 第一波混合召回：Milvus 向量(top-20) + ES BM25(top-20) 并行（precision query 给 BM25 加 MUST 子句）
  → 自适应扩召回：召回质量不达标（_should_expand_recall 判 top5 质量）才触发 query_rewrite 第二波；
     达标则早停跳过改写。LLM 改写失败降级硬编码别名扩展，变体始终含原 query
  → parent 级去重：先按 parent_id 聚类取最高分，再跨 parent 做 cosine>0.8 语义去重
  → 动态权重 RRF 融合（k=60；基础权重 Milvus 0.6/BM25 0.4，并按 query_type 切换：
     precision 0.4/0.6 偏关键词，coverage 0.7/0.3 偏语义）→ pre_rerank 裁剪到 top-12
  → Cross-Encoder Rerank（云端 qwen3.7-text-rerank 主、本地 bge-reranker-large 兜底、再降级原序；
     hard_tokens 旁路 cross-encoder；top3 均 >0.75 且满 6 对时自适应早停；top1<0.25 直接拒答）→ top-5
  → 父块展开（CONTEXT_MAX_CHARS=4000）→ LLM generate（引用最多 3 条 + 硬数字引用有效性校验，仅记 trace 不拦截）
  → 写回 Semantic Cache
```

质量分层：**召回宽松**（top-20 双路召回让 LLM 看全候选，靠 rerank 收口）、**展示严格**（rerank `MIN_TOP1_SCORE=0.25` 门控拒答 + generate 端引用上限 3 条与硬数字匹配率校验）。注意旧版的 `CITATION_MIN_SCORE`/margin 常量与 0.55 变体余弦过滤已从 config 移除，面试时按上面的新门控讲。

> 出处：`backend/app/rag/pipeline.py`、`backend/app/rag/fusion.py`、`backend/app/agent/nodes/`、[README.md §4.3](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/README.md)

### 2.6 业务事实、知识依据和会话状态为什么分开存

项目里有四类数据，分别落在不同存储，原因是它们的**读写模式、一致性要求和扩展路径完全不同**：

| 数据类型 | 存储 | 典型表/集合 | 为什么单独存 |
|---------|------|------------|-------------|
| **业务事实** | MySQL（强一致） | `product` / `quote` / `install_item` / `sys_user` / `chat_session` / `chat_message` / `rag_eval_sample` | 产品价格、报价金额是强一致、可审计、需 SQL 聚合查询的核心数据；不能接受最终一致 |
| **知识依据** | Milvus + ES + MySQL（最终一致） | Milvus 向量集合、ES 索引、`knowledge_doc` 父块 | 检索是读多写少、高并发低延迟场景；向量检索只能用专用引擎；三库写入用幂等+补偿达成最终一致 |
| **会话运行态** | 设计：LangGraph checkpoint（`AsyncSqliteSaver`，SQLite WAL，生产换 Postgres）；⚠ 当前运行时在事件循环内初始化失败后静默回退 `InMemorySaver`，磁盘无库文件、重启丢状态 | 设计上的 checkpoint 表（thread_id → state_json） | 图的中间状态设计上按 `thread_id` 低延迟读写、与业务表解耦；**当前实际的跨轮承接靠 MySQL `chat_message` 最近 12 条 + 槽位合并**（见 5.14）|
| **缓存** | Redis | Semantic Cache（精确 hash） | 可丢、可重建，放内存型存储；挂了静默降级不影响主链路。限流窗口代码存在但中间件未注册，Redis 当前不承担线上限流 |

分开的收益：
1. **故障域隔离**：RAG 检索（Milvus/ES）挂了，报价主链路（MySQL）不受影响；Redis 挂了对话仍可用。
2. **扩展路径独立**：业务库可单独加读副本，向量库可单独分片，互不牵制。
3. **schema 演进解耦**：AgentState 字段调整只动图状态层，不波及业务表迁移。
4. **合规审计**：报价/消息在 MySQL 留痕可审计，向量库里的 chunk 不需要审计语义。

> 出处：[README.md §4.6](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/README.md)、`backend/app/models/db/`、`backend/app/agent/graph.py`

### 2.7 一次流式对话的完整执行过程

以"按方案 A 报价"为例（Round 2，依赖上一轮产物；当前跨轮承接实际来自 MySQL 历史而非 checkpoint 落盘）：

1. **请求接入**：前端 `POST /api/chat/stream`，带 JWT。中间件依次过 CORS → ApiLog → Auth 依赖 → RBAC。⚠ `RateLimitMiddleware` 虽已实现但未在 `main.py` 注册，当前请求不经过限流。
2. **加载历史**：`chat.py` 从 MySQL 读该 `session_id` 最近的历史消息（最多 `HISTORY_MAX_TURNS=8` 轮 / 取最近 12 条消息），传入 `run_agent_stream(history=...)`。
3. **构建图初始状态**：`_run_via_langgraph` 组装 `initial`（query/user_id/session_id/trace），并把外部 `history` 注入初始状态（多轮上下文/澄清槽位合并依赖它；checkpointer 当前为进程内存，历史注入是跨轮承接的真正来源）。
4. **驱动 LangGraph**：`compiled.astream(initial, stream_mode="updates", config={thread_id: session_id})`。
5. **planner_agent**：长对话先压缩旧段（≥8 轮触发 context compact，失败时降级保留原文并记 warning，不再静默）→ LLM 意图分类（带上轮 `active_intent`/`last_missing_slots`）→ 低置信时规则兜底 → 预提取槽位 → 计算 `slot_query`（合并历史澄清上下文）→ 发 `intent` + `agent_trace` 事件。
6. **条件边路由**：`_planner_next` 按 intent 选下一跳。命中"选择方案 A"确定性规则 → `quote_agent`。
7. **quote_agent**：优先用 `slot_query` 命中 SKU → `sku_matcher` 查 MySQL 产品表 → `quote_engine` 整数分算金额 → `quote_pdf` 生成 → 返回 `artifact(quote_card)` + `answer` + trace。节点被 `_make_agent_node` 包了 30s 超时。
8. **SSE 桥接**：每个节点的增量 state 映射成语义事件（`artifact` 用 `type|quote_no` 去重防重复渲染；`answer` 按 4 字符切块 + `sleep(0.01)` 模拟打字机）推给前端。
9. **收尾持久化**：流结束后，`chat.py` 把用户消息和 assistant 回答（含 artifacts/trace）写入 MySQL `chat_message`，报价单写入 `quote`，最后推 `done` 事件。

> 出处：`backend/app/api/v1/chat.py`、`backend/app/agent/graph.py`、`backend/app/agent/agents/planner_agent.py`

### 2.8 生命周期与并发隔离

- **图单例**：`_COMPILED_GRAPH` 模块级单例，首次调用编译一次，后续复用。改拓扑/checkpointer 配置需重启进程。
- **会话隔离**：设计上 checkpointer 按 `thread_id = session_id` 存储，不同会话状态互不干扰。⚠ 当前 checkpointer 回退 `InMemorySaver`，隔离仅在单进程生命周期内成立，进程重启后图状态丢失（跨轮靠 MySQL 历史重建）。
- **并发模型**：每个 SSE 请求是一个独立的 `asyncio.Task`，节点内的 LLM/检索调用都是 async，单进程可并发处理多会话。
- **安全阀**：`recursion_limit=25` 防回环死循环；每节点 `asyncio.wait_for` 超时降级不抛 500。
- **当前局限（水平扩展前需外置）**：① checkpointer 实际在进程内存（设计的 SQLite saver 初始化失败静默回退，见 5.14）；② 熔断计数器是模块级全局变量，多进程不共享；③ 运行中 task 映射也在进程内，跨实例取消需 sticky session 或共享取消标记。多副本部署时需先修复 checkpointer 落盘（或换 Postgres/Redis）、熔断状态放 Redis。
- **同会话并发**：设计上期望同一 `session_id` 同一时刻只有一个活动请求；当前内存 checkpointer 下并发提交的状态竞争属于已知边界，生产应在前端层做"发消息中禁用输入"。

> 出处：`backend/app/agent/graph.py`、[PROJECT_REVIEW.md §2.2/§4.3](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/PROJECT_REVIEW.md)

---

## 三、简历书写参考

### 3.1 项目经历完整示例

> **奥能充电桩智能客服平台**　|　AI 应用开发（后端 / 全栈）　|　2025.XX – 2026.XX
>
> 充电桩销售+运维一体化智能客服，用户用自然语言完成「容量评估→产品选型→报价生成」三段式流水线，并叠加 RAG 知识问答。后端 FastAPI + LangGraph 多 Agent DAG，关键数值由确定性引擎计算（零幻觉），前端 Vue3 SSE 流式输出。
>
> - 设计并实现 **LangGraph 五 Agent DAG 编排**，4 类意图静态条件边路由，多轮上下文经 MySQL 历史 + 槽位合并承接；容量/报价等关键数值与 LLM 严格分离，确定性引擎 <50ms、可单测。
> - 落地 **RAG 全链路**：QueryPlanner 查询规划 + Milvus/ES 混合召回（按 query_type 动态权重 RRF）+ 自适应扩召回 + 云端/本地双后端 Cross-Encoder Rerank（门控拒答/早停）+ 引用有效性校验；离线父子分块、进程内 asyncio worker 三库异步灌库。
> - 构建 **可靠性体系**：LLM 主备熔断（主源故障延迟从 ~60s 降至备源单次）、每节点超时隔离、Redis 不可用静默降级、长对话自动压缩。
> - 主导 **测试收口**：将 Agent 端到端测试从依赖真实 LLM 改造为 monkeypatch 固定行为，消除非确定性；修复多轮上下文丢失、知识问句被规则误劫持等真实缺陷，测试套件 11 个文件 81 个用例（2026-12-15 复验确定性引擎与上下文压缩 28 项全绿）。

（数据指标如 DAU、报价单量、转化率需据实补充，勿编造。）

### 3.2 投递 AI 应用开发岗位：建议保留的五条

1. **LangGraph 多 Agent 编排 + 状态管理**（reducer、条件边、多轮上下文重建；能讲清 checkpointer 当前回退内存的坑更显真实）—— AI 应用岗的核心硬技能。
2. **确定性引擎与 LLM 分工、幻觉控制**（数值计算脱离 LLM、rerank 门控拒答、引用有效性校验、整数分金额）—— 体现对 LLM 边界的工程判断。
3. **RAG 工程化**（混合召回、Rerank、分块、评测驱动、可观测）—— AI 应用岗高频考点。
4. **LLM 接入与可靠性**（主备熔断、provider 抽象、流式、降级）—— 生产可用度的体现。
5. **测试与质量收口**（mock LLM 的可重复集成测试、CI 回归意识）—— 区分"demo"与"工程"的关键。

> 可弱化/删除：纯 CRUD 后台页面（除非岗位偏全栈）、与 AI 无关的通用脚手架工作。

### 3.3 专业技能示例

- **语言/框架**：Python 3.11+、FastAPI、SQLAlchemy 2.x（async）、Vue 3 + TypeScript + Pinia
- **Agent/LLM**：LangGraph、LangChain、函数式多 Agent DAG（非 Supervisor）、Prompt 工程、主备熔断降级
- **RAG**：Milvus、Elasticsearch（BM25）、QueryPlanner、动态权重 RRF 融合、Cross-Encoder Rerank（云端+本地双后端）、父子分块、引用有效性校验、离线评测
- **数据/基础设施**：MySQL 8、Redis、进程内 asyncio 灌库 worker（Celery 为可选骨架）、Docker Compose、LangSmith/Langfuse（默认关闭）
- **工程能力**：pytest（async + monkeypatch）、SSE 流式协议、JWT/RBAC、审计日志

### 3.4 把技术点写成工作成果

避免只写"用了 LangGraph"，要写成**做了什么决策 + 解决什么问题 + 可量化/可验证的结果**：

| 单薄写法（技术罗列） | 成果写法（决策+问题+结果） |
|---------------------|--------------------------|
| 用了 LangGraph 做多 Agent | 选型多 Agent DAG 而非 Supervisor，把 4 类意图的路由静态化，实现零幻觉调度、逐节点超时隔离，路径可穷举测试 |
| 用了 Milvus + ES 做检索 | 设计 Milvus 向量 + ES BM25 混合召回 + RRF 融合，解决纯向量漏召回型号/SKU、纯 BM25 不理解同义改写的问题 |
| 接了 LLM | 封装主备熔断：主源连续失败 5 次熔断 60s，冷却期直走备源，把故障时延迟从 ~60s 降到备源单次 |
| 写了测试 | 把 Agent 端到端测试从依赖真实 LLM 改造成 monkeypatch 固定行为，消除偶发失败，11 个测试文件 81 个用例可在 CI 重复通过 |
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
> 3. 多方案场景 Round 1 出方案后 END，Round 2 用户选定后，后端从 MySQL 历史消息重建上下文并由 planner 合并槽位，再进入报价节点（设计上的 SQLite checkpointer 当前运行时回退内存，这是我在复盘中识别并记录的已知缺口，见 5.14）；
> 4. 给每个节点加超时隔离，LLM 加主备熔断，保证单节点故障不拖垮主链路。
>
> **R（结果）**：确定性引擎 <50ms 且可单测；主源故障延迟从 ~60s 降到备源单次；多轮上下文经历史注入 + 槽位合并正确续跑；81 个测试用例可重复通过。难点在于平衡"LLM 的灵活理解"与"关键数值的确定性"——这也是这类 AI 应用最核心的工程判断。


## 四、RAG 专题面试题与参考答案

> 下列题目针对本项目的 RAG 链路设计，参考答案均基于实际代码与运行常量（`backend/app/rag/`、`backend/app/agent/nodes/`、`backend/app/core/config.py`）；难度标记同前。RAG 的简短速查见附录 A1–A11。

### 4.1 请画出本项目 RAG 的在线链路，并说明每一步在防什么问题？★★

`knowledge_agent` 调用 `rag/pipeline.py`，完整链路：

```
query
  → Semantic Cache 命中检查（Redis，精确 md5 hash；可配关闭）
  → QueryPlanner：规则提 hard_tokens + LLM 判 query_type（precision/coverage 等）与子问题权重
  → 第一波混合召回：Milvus 向量(top-20) + ES BM25(top-20) 并行（precision 给 BM25 加 MUST）
  → 自适应扩召回：_should_expand_recall 判 top5 质量，不达标才触发 query_rewrite 第二波
  → parent 级去重（parent_id 聚类 + 跨 parent cosine>0.8）
  → 动态权重 RRF（k=60；基础 0.6/0.4，按 query_type 切换）→ pre_rerank top-12
  → Cross-Encoder Rerank（云端主、本地兜底、再降级原序；门控 top1<0.25 拒答；自适应早停）→ top-5
  → 父块展开（4000 字符上限）→ LLM generate（引用≤3 条 + 硬数字引用有效性校验记 trace）
  → 写回 Semantic Cache
```

每一步防的问题：
- **Semantic Cache**：防热 query 重复算 embedding/检索，降本降延迟（当前只防字面完全相同的重复提问）。
- **QueryPlanner**：防"一种检索策略套所有问题"——型号类问题偏关键词、开放类问题偏语义，先分类再定权重和 hard_tokens。
- **自适应扩召回（query_rewrite 第二波）**：防用户口语化/省略导致召回不全；只在第一波质量不达标时才付 LLM 改写成本，达标早停省延迟。
- **双路召回**：向量防关键词漏召，BM25 防语义召不到型号/SKU。
- **parent 级 cosine 去重**：防同一父块的多个子块、或语义重复的父块刷屏候选位。
- **动态权重 RRF**：防两路排序尺度不一致无法直接拼，用排名融合；权重随 query_type 变，避免固定权重在型号类问题上丢精确命中。
- **Rerank 门控**：防召回 top 里真正相关的排后面；top1 低于 0.25 直接拒答，防"硬编答案"。
- **引用有效性校验**：防 LLM 给出上下文支撑不了的硬数字（当前只记 trace 不拦截，是已知的宽松点）。
- **写回 Cache**：让相同问题下次命中。

> 出处：`backend/app/rag/pipeline.py`、[README.md §4.3](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/README.md)

### 4.2 为什么同时用 Milvus 向量和 ES BM25 双路召回？只用一路会怎样？★★

两路互补的是**匹配方式**的盲区：
- **纯向量（语义）**：能理解同义改写（"充电枪"vs"充电插头"），但对**精确关键词/型号/SKU/缩写**召回差——比如用户问"AEV-7K 国标执行标准"，向量可能把语义相近但不含该型号的文档排前面。
- **纯 BM25（词频）**：型号、SKU、编号类关键词精确命中很好，但不理解语义——用户问"快充桩和慢充桩区别"，BM25 只看字面词，召回不全。

双路 + RRF 融合后：语义相关的文档和含精确关键词的文档都能进候选集，再交给 rerank 精排。本项目 RRF 权重不是固定值：基础权重 Milvus 0.6 / BM25 0.4，并由 QueryPlanner 按 query_type 动态切换——precision_query（型号/SKU 类）调成向量 0.4/BM25 0.6 偏关键词，coverage_query（开放咨询类）调成向量 0.7/BM25 0.3 偏语义。

> 出处：`backend/app/rag/pipeline.py`、`backend/app/rag/fusion.py`

### 4.3 query_rewrite 为什么能提升召回？怎么控制改写不跑偏？★★★

**提升召回的原理**：用户输入往往口语化、省略、带指代（"这个怎么装"、"7kw 那个"），直接拿去检索会漏召。rewrite 让 LLM 把 query 扩展成 2–3 个更规范、信息更全的变体（补全指代、给出同义表述、拆子问题），相当于用多路 query 去"打捞"不同措辞的文档，提升 Recall。

**当前链路里 rewrite 的位置变了——它不是每请求必跑，而是"第二波"扩召回**：
1. 第一波先用 QueryPlanner 产出的 plan（含 hard_tokens）直接跑双路召回；`_should_expand_recall` 检查两路 top5 质量（Milvus/BM25 各自的达标数），**质量够就自适应早停，跳过 rewrite**，省一次 LLM 调用的延迟与成本；不达标才触发 rewrite 第二波，变体结果并联进已有候选。
2. **改写结果缓存**：rewrite 结果写 Redis（key 前缀 `rag:query_rewrite:`，TTL 24h），相同 query 不重复让 LLM 改写，既省成本也保证改写稳定不抖动。
3. **变体始终包含原 query 兜底**，LLM 再发散也不会丢掉原始问法。

另外 rewrite 的 LLM 调用失败时，**降级为硬编码别名扩展**（`_ALIAS_GROUPS`，如"三相电↔380V""充电口↔充电枪"等 7 组领域别名），别名也没有时只用原 query，不阻断检索。注意：旧版"变体与原 query 余弦 ≥0.55 才保留"的过滤已移除，现在的去冗余靠 RRF 之后的 parent 级 cosine>0.8 去重。

> 出处：`backend/app/rag/pipeline.py`、`backend/app/rag/query_rewrite.py`

### 4.4 RRF 融合是怎么算的？为什么 k=60、为什么给向量路加权？★★★

**RRF（Reciprocal Rank Fusion）公式**（`fusion.py`）：

```
score(doc) = Σ  weight_i / (k + rank_i + 1)
```

- 对每个召回路，doc 的排名越靠前（rank 越小），贡献分越高；只看**排名**不看原始分数——这正好解决了向量相似度（0–1）和 BM25 分数（无上限、尺度不同）**无法直接相加**的问题。
- 多路命中同一 doc 时分数累加，实现"多路都觉得相关 → 更靠前"的去重融合。

**为什么 k=60**：k 是平滑常数，k 越大各路排名差异被压缩得越平（防止某一路 rank=1 碾压其它路），k 越小越放大头部排名。60 是工业界经验折中值，让头部文档有优势但不独大。

**权重怎么定（当前为动态权重，非固定 2.0/1.0）**：基础权重 `RRF_WEIGHT_MILVUS=0.6` / `RRF_WEIGHT_BM25=0.4`，并由 QueryPlanner 的 query_type 动态覆盖——precision_query 用 0.4/0.6（型号/SKU 类问题让 BM25 主导），coverage_query 用 0.7/0.3（开放咨询让语义主导）。相比旧版固定给向量路 2.0，动态权重避免了"型号类问题被语义路稀释"的坏 case。权重常量均可在 `core/config.py` 配置。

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

所以是**召回求全（粗、快）、rerank 求精（准、慢）**的两级漏斗。rerank 是三级降级：云端 qwen3.7-text-rerank 失败 → 本地 bge-reranker-large 兜底 → 本地也不可用则保持 RRF 原序截取 top-5，不阻断。另外 rerank 还有两个自适应机制：hard_tokens 命中的候选旁路 cross-encoder 直接保留（省调用）；top3 分数均 >0.75 且满足 6 个配对时触发早停（`RERANK_EARLY_STOP_*`），不必算完全部 12 个候选。

> 出处：`backend/app/rag/pipeline.py`、`backend/app/rag/reranker.py`

### 4.6 什么是父子分块？为什么它能同时提升召回精度与生成质量？★★★

**父子分块（Parent-Child Chunking）**：一篇文档被切成两层（当前常量 `CHILD_CHUNK_TOKENS=200`、`CHILD_CHUNK_OVERLAP=0.2`、`PARENT_CHUNK_TOKENS=800`）：
- **子块（child）**：粒度小（200 token，20% overlap），单独向量化存入 Milvus，用于**检索匹配**——粒度小才能精准命中用户问的那个点。
- **父块（parent）**：粒度大（800 token），完整原文存 MySQL，**不向量化**——命中某个子块后，回溯它的 `parent_id` 取出完整父块喂给 LLM 生成（喂给 LLM 时还有 `CONTEXT_MAX_CHARS=4000` 的总长度上限）。

**为什么兼顾两端**：
- 只切大块：向量化时一个大块含多个主题，相似度被稀释，召不准；
- 只切小块：召得准，但喂给 LLM 的上下文太碎，缺少前后文，生成质量差、容易断章取义；
- 父子分块：**小块负责"找对位置"（召回精度），大块负责"给够上下文"（生成质量）**，用一次检索 + 一次回溯同时满足两者。

> 出处：`backend/app/rag/chunking.py`、`backend/app/rag/pipeline.py`（聚父块逻辑）

### 4.7 独立 Groundedness 节点为什么被移除？现在的质量门控怎么做？★★★

> ⚠ 代码现状：`agent/nodes/` 下只有 retrieve/rerank/generate，**没有 groundedness.py**；独立的 groundedness 节点已被移除。面试时如果被问"事实自证"，先讲清这个演进，再讲替代方案，比背旧设计更可信。

**旧设计解决什么问题**：rerank 防的是**检索错误**（上下文对不对），Groundedness 防的是**生成错误**（回答是否忠于上下文）——让 LLM 在生成后校验关键事实能否在上下文找到依据，失败再降级 embedding 相似度。

**为什么移除**：它是一次**生成后的额外 LLM 调用**，给每个知识问句增加一跳延迟和失败面，而且校验结论只做标记、不真正拦截，收益/成本不划算。

**现在的两层门控（前移 + 轻量化）**：
1. **检索侧门控前移到 rerank**：cross-encoder 打分后 `MIN_TOP1_SCORE=0.25`，top1 低于阈值直接走拒答话术，不把弱相关上下文喂给 LLM——在"入口"就挡住编造风险，比生成后补救更省。
2. **生成侧轻量化校验**：`generate.py` 的 `_validate_citation_effectiveness` 用正则从回答里抽硬信息（数字、型号等），逐条检查是否精确出现在 citations 的 excerpt 里，算出 `effective_rate`（硬数字匹配率）写进 trace；回答没有硬数字时跳过（开放式问答不校验）。**注意当前只记 trace 不拦截回答**，这是已知的宽松点，可作为改进方向（如匹配率过低时追加"请以原文为准"提示或触发重生成）。

另外引用数量上限收敛到最多 3 条，父块展开有 `CONTEXT_MAX_CHARS=4000` 上限，共同控制上下文质量。

> 出处：`backend/app/agent/nodes/rerank.py`、`backend/app/agent/nodes/generate.py`、`backend/app/agent/agents/knowledge_agent.py`

### 4.8 现在的召回/引用门控常量有哪些？为什么说"召回宽松、展示严格"？★★

> ⚠ 旧版的 `CITATION_MIN_SCORE`、`CITATION_MARGIN_HIGH/LOW` 已从 config 删除；`RAG_RELEVANCE_THRESHOLD=0.5` 虽然还留在 config（并在 `system.py` 配置接口暴露），但 RAG 链路已无引用、实际不生效——真正的拒答门控是 `MIN_TOP1_SCORE=0.25`。不要再按旧常量回答，当前生效常量全部在 `core/config.py`。

**召回阶段（宽松不漏）**：
- 双路各取 top-20（`VECTOR_SEARCH_TOP_K=20`、`BM25_SEARCH_TOP_K=20`），不在召回端做高阈值过滤，尽量让候选进池。
- 第一波质量不达标才触发 rewrite 第二波（`RECALL_EXPAND_*` 系列常量控制触发条件），用额外召回补漏。
- RRF 之后只裁剪到 `PRE_RERANK_TOP_K=12` 交给精排，而不是在粗排阶段就大量丢候选。

**精排/展示阶段（严格不错）**：
- `MIN_TOP1_SCORE=0.25`：rerank top1 低于此值直接拒答，是最强的一道硬门控。
- `RERANK_TOP_K=5`：只把精排后 top-5 的父块展开进上下文，再受 `CONTEXT_MAX_CHARS=4000` 约束。
- 生成端 citations 最多 3 条，并做硬数字引用有效性校验（记 trace，见 4.7）。
- 去重靠 `DEDUP_PARENT_SIMILARITY_THRESHOLD=0.8` 的 parent 级 cosine 去重，防止重复父块占用引用位。

一句话：**召回漏斗开口大（双路 top-20 + 二波扩召回求全），精排/展示收口严（0.25 硬门控拒答 + top-5 + 引用上限 3 条求准）**，两组常量服务于不同环节，不能统一。

> 出处：`backend/app/core/config.py`、`backend/app/rag/pipeline.py`

### 4.9 Semantic Cache 是怎么命中的？为什么叫"语义缓存"却不是真语义匹配？挂了会怎样？★★★

**命中机制（当前实现）**：把 query 归一化后计算 **hash**，用精确匹配查 Redis（TTL 3600s）。也就是说，**只有字面完全相同（归一化后）的 query 才能命中**，并不是真正的"语义相似就命中"。

**为什么名不副实**：理想的 Semantic Cache 应该把 query 向量化后用 Milvus 做相似度检索，命中语义相近的历史结果。但当前为了简单和性能先用了精确 hash 方案——它能缓存"用户反复问同一问题"的高频请求（收益最大的一类），但换个说法就不命中。这是已知的简化，真语义命中需接 Milvus 相似度检索（尚未落地，面试中可作为改进点提出）。

**挂了会怎样**：Redis 不可用时，Semantic Cache **静默降级为禁用**，RAG 正常走完整链路返回结果，只是不再命中缓存、延迟略增——缓存是可丢可重建的旁路，绝不阻断主链路。（注：`core/rate_limit.py` 的限流中间件当前未在 `main.py` 注册，线上请求并不经过它，Redis 目前不承担线上限流。）

> 出处：`backend/app/rag/semantic_cache.py`、`backend/app/rag/pipeline.py`、`backend/app/core/rate_limit.py`

### 4.10 文档更新后，怎么保证用户不会检索到已删除或过期的内容？★★★

本项目知识数据存在 **Milvus（向量）+ ES（BM25）+ MySQL（父块原文）** 三库，更新时要保证三库一致，靠的是**幂等 + 补偿的最终一致性**，而非跨库事务（向量库不支持分布式事务）：

1. **以 doc_id 做幂等键**：重新灌库同一文档时，先按 doc_id 删除三库旧 chunk（Milvus 按 doc_id 过滤删、ES 删、MySQL 删），再写入新 chunk——重跑不会产生重复。
2. **清 Semantic Cache**：文档变更后清掉相关缓存，避免旧答案被命中。
3. **异步任务可重试**：灌库走进程内 asyncio worker（Celery 仅是可选骨架），失败按 `KNOWLEDGE_JOB_MAX_ATTEMPTS=3` 重试，超过 `KNOWLEDGE_JOB_STALE_MINUTES=10` 分钟无心跳的僵死任务被回收重领。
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
- ⚠ 代码里虽然定义了周期 `loop()`，但**当前没有任何调用方，不会自动定时跑**；实际触发方式是访问 `/api/rag-observability/health` 时按需执行 `run_and_cache()`，把可用性和阶段延迟写入 Redis（key `rag:health:last`，TTL 2h）。要实现"每小时自动巡检"需在 lifespan 里注册该 loop（可作为改进点讲）。
- 价值：RAG 劣化（如 embedding 服务挂了、rerank 欠费）往往**不报错、只是回答变差**，巡检能在用户感知前暴露。

两者互补：离线评测看"**效果好不好**"，在线巡检看"**链路活不活**"。

> 出处：`backend/app/eval/`、`backend/app/rag/health.py`、`backend/app/api/v1/rag_eval.py`、`backend/app/api/v1/rag_observability.py`

### 4.13 RAG 链路上有哪些静默降级点？设计哲学是什么？★★★

本项目 RAG 链路几乎每个增强环节都有降级，主链路永不因单点故障中断：

| 环节 | 故障时降级为 |
|------|------------|
| Semantic Cache | Redis 不可用 → 禁用缓存，走完整检索 |
| QueryPlanner | LLM 异常 → 规则兜底（hard_tokens 规则提取 + 默认 query_type）|
| query_rewrite（二波扩召回）| LLM 异常 → 硬编码别名扩展；再不行只用原 query |
| Embedding | 云端不可用 → 回退本地 bge-m3（provider=auto）|
| Milvus 向量召回 | 失败 → 仅用 BM25 路 |
| BM25 | 主路径无召回 → 单独跑 BM25 top-1 兜底 |
| Rerank | 云端失败 → 本地 bge-reranker-large → 再失败保持 RRF 原序截取 top-5 |
| 引用有效性校验 | 纯本地正则计算，无外部依赖；无硬数字时跳过 |
| LLM 生成 | 主源熔断 → 切备源（详见附录 C1）|

**设计哲学**：**核心链路可用性优先于单个增强功能**。RAG 里每个环节都是"锦上添花"——缓存、planner、rewrite、rerank 挂了都不该让用户拿不到回答。所以每个增强点都 try/except 降级到"没有它也能工作"的路径，把故障影响圈在局部，而不是让一次 embedding 超时导致整个 RAG 500。这也是面试中体现"工程成熟度"的要点：不是堆功能，而是知道每个功能挂了怎么办。

> 出处：`backend/app/rag/pipeline.py`、`backend/app/agent/nodes/rerank.py`、`backend/app/agent/nodes/generate.py`

### 4.14 Embedding 与 Rerank 为什么用 provider=auto？为什么锁定 1024 维？★★

**provider=auto**：`EMBEDDING_PROVIDER`/`RERANKER_PROVIDER` 检测到 `DASHSCOPE_API_KEY` 就走阿里云 API（毫秒级、质量稳定），没有 Key 时自动回退本地模型。当前本地默认 embedding 是 **bge-m3**（`EMBEDDING_MODEL="models/bge-m3"`，HF 源 `BAAI/bge-m3`，2026-12-11 从 bge-large-zh-v1.5 升级），本地 rerank 是 bge-reranker-large。好处：① 开发/测试环境不必配真实 Key 也能跑通；② 生产用 API、本地用模型，**同一套代码无缝切换**，避免环境差异导致行为不一致。

**锁定 1024 维**：向量维度一旦写进 Milvus 集合就**不能改**——改维度必须重建整个集合、重新灌库。bge-m3 与云端 embedding 都输出 1024 维，所以这次本地模型升级**不需要重建 Milvus 集合**；固定维度也保证后续换模型时避免大规模数据迁移。

> 出处：`backend/app/core/config.py`、`backend/app/llm/embedding.py`

---
---

## 五、Agent 专题面试题与参考答案

> 下列题目针对本项目的 Agent 架构设计，参考答案均基于实际代码。标注 ★ 数量表示深度。

### 5.1 已经有 LangChain create_agent，为什么还要 LangGraph？★★

三个原因：

1. **多分支路由**：意图不同走完全不同的链路（`knowledge_qa` 走 RAG 旁路、`install` 只评估、`quote` 跳过评估直接报价、`install_then_quote` 走完整三段）。`add_conditional_edges` 把分支显式化，比一个大函数 if/else 清晰且可观测。
2. **状态共享 + 多轮承接**：多轮对话中 `capacity_report`、`slots` 等中间产物要跨轮恢复（用户第一轮看方案、第二轮才确认报价）。LangGraph 的 checkpointer 设计上按 `thread_id` 持久化状态——⚠ 但本项目当前运行时回退了 `InMemorySaver`（见 5.14），实际跨轮靠 MySQL 历史消息注入 + 槽位合并，回答时要能讲清这个区别。
3. **可观测 + 超时隔离**：每个 Agent 节点可独立包 `asyncio.wait_for` 超时，单节点失败不拖垮全图；trace 装饰器零侵入（LangSmith/Langfuse 当前默认关闭，trace 数据主要落在 SSE 的 agent_trace 事件与日志）。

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

1. **历史消息重建运行态（当前实际机制）**：同一 `session_id` 进来时，`chat.py` 从 MySQL 读最近 12 条消息作为 `history` 注入图初始状态，planner 据此恢复上一轮语境并合并槽位，所以 Round 2 报价能承接 Round 1 的方案。设计上的 checkpointer 落盘当前回退内存（见 5.14），面试不要说成"靠 SQLite 自动恢复"。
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
- **会不会串到别的会话**：**不会**。每个请求的 state 是独立的 AgentState 实例，config 里 `thread_id = session_id` 彼此不同；不同会话对应不同 session_id，同一会话的多轮共用同一 session_id。并发的两个会话是两个独立 asyncio task + 两份独立 state（当前 checkpointer 为进程内存，隔离在单进程生命周期内成立）。
- 注意：本项目 knowledge 内部的 retrieve/rerank/generate 是在一个节点内顺序调用的函数（共享 state，groundedness 独立节点已移除），不是嵌套子图；不存在"子图状态泄露"问题。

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
4. **RAG 门控**：rerank top1 低于 `MIN_TOP1_SCORE=0.25` 直接拒答；generate 端做硬数字引用有效性校验（当前记 trace 不拦截，见 4.7），无依据的内容在检索入口就被挡住。
5. **持久化在流结束后**：报价单和消息在 `chat.py` 流结束、拿到完整产物后才写 MySQL，不写半成品；artifact 事件用 `type|quote_no` 去重，前端不会重复渲染。
6. **槽位二次校验**：下游 Agent 会重新校验槽位，缺关键槽位走 `clarify_agent` 追问，不会用错数据硬算。

> 出处：`backend/app/services/quote_engine.py`、`backend/app/services/variant_planner.py`、`backend/app/api/v1/chat.py`

### 5.11 多方案为什么要"先 END 等用户选"，而不是让 AI 问一句"确认用哪套"？★★★

当用户要多方案（`variant_planner` 模式）时，`_install_next` 检测到 `capacity_report.mode == "variant_planner"` → 直接 **END**，把方案卡片推给前端，等用户选定后**下一轮请求**再报价。而不是让 AI 在本轮继续追问"选哪套"。

原因：
1. **交互形态适配**：多方案是富结构化卡片（含功率配比、台数、利用率），适合用户在前端点选，不适合在纯文本里让 LLM 追问再解析用户回答（解析易出错）。
2. **状态正确承接**：用户选定后是一次新请求，后端从 MySQL 历史重建上下文、确定性规则识别"按方案 X 报价"直接进 quote，比 LLM 解析自然语言选择更稳（checkpoint 落盘当前回退内存，承接实际由历史消息 + 槽位合并完成）。
3. **与 LangGraph interrupt 的取舍**：LangGraph 的 `interrupt_before` 可以暂停图等外部输入再恢复，但本项目选择了更简单的"END + 下一轮 + 历史重建"——前端驱动、无状态恢复复杂度、天然支持用户中途改主意。代价是多一次 HTTP 往返，但对本场景可接受。

> 出处：`backend/app/agent/graph.py` `_install_next`、`backend/app/agent/agents/install_agent.py`

### 5.12 "续跑"恢复后会从暂停行继续吗？写操作（落库）放在哪里？★★★

本项目的"续跑"**不是 LangGraph interrupt 式的行级恢复**，而是 **历史消息重建上下文 + 新一轮从头执行图**：

- Round 2 进来时，`chat.py` 从 MySQL 读历史消息注入初始 state，图仍从 `planner_agent` 开始重新跑（不是从上次暂停的那一行继续）。因为本项目没有用 interrupt，没有"暂停在某节点中间"的状态。
- ⚠ 要诚实说明：设计上这里应由 checkpointer 恢复 `capacity_report`/`slots`，但当前 `AsyncSqliteSaver` 在请求的运行事件循环内初始化失败后**静默回退 `InMemorySaver`**（见 5.14），进程重启后图状态不保留；实际承接靠 MySQL 历史 + planner 的槽位合并与确定性规则（如"选方案"规则直接路由 quote）。
- 这要求节点逻辑对"已有状态"幂等/短路：如命中"选择方案"确定性规则就不再重新生成方案，直接进 quote。
- **写操作（落库）放在图外面**：报价单、聊天消息的持久化在 `chat.py` 的 `event_gen` 里、流结束后执行（拿到完整 answer 与 artifacts 才写），不在图节点内写。好处是图节点保持纯计算/可重入，落库动作与 SSE 生命周期解耦，也避免图重试导致重复写库。

> 如果改用 interrupt：恢复会从暂停节点的下一行继续，写操作仍建议放图外或用幂等键。
> 出处：`backend/app/agent/graph.py`、`backend/app/api/v1/chat.py`

### 5.13 Checkpoint 恢复与 chat_message 持久化有什么区别？★★★

两个存储，目的不同（⚠ 下表 checkpoint 列为**设计职责**；当前运行时实际回退内存，见表后警告）：

| | Checkpoint（设计为 SQLite/Postgres） | chat_message（MySQL） |
|---|---|---|
| 存什么 | 图的**完整运行态**：capacity_report、slots、history、intent 等全部 state | **用户看到的消息**：role/content/创建时间 |
| 用途 | 下一轮对话**恢复计算上下文**（续跑） | 会话历史**展示、审计、刷新页面重载** |
| 写入时机 | 每个节点执行后由 LangGraph 自动写 | 流结束后由 `chat.py` 显式写 |
|  schema 归属 | AgentState（图内部） | 业务表（chat 模块） |

为什么分两份：checkpoint 的 state schema 会随图演进频繁变，不适合当业务展示/审计的数据源；chat_message 是稳定的业务留痕。两者通过 `session_id`/`thread_id` 关联。

> ⚠ **当前代码的真实状态（2026-12-15 核验）**：`build_compiled_graph` 里 `AsyncSqliteSaver` 的初始化在请求运行中的事件循环内 `run_until_complete` 失败，被 except 捕获后**静默回退 `InMemorySaver`**——磁盘上没有 checkpoint 库文件，进程重启图状态即丢。因此"重启后还能继续聊"实际靠的是 **MySQL chat_message 历史注入 + 槽位合并**，而不是 checkpoint 恢复；页面刷新看历史同样靠 chat_message。这是已知缺口（PROJECT_REVIEW 的 N 系列问题之一），修复方向是在 lifespan 启动阶段、应用事件循环内完成 saver 初始化，或直接换 MySQL/Redis checkpointer。

> 出处：[README.md §4.6](file:///c:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/README.md)、`backend/app/agent/graph.py`、`backend/app/api/v1/chat.py`

### 5.14 会话运行态为什么要持久化而不是放进程内存？当前真的持久化了吗？★★

**先讲设计道理**：会话状态要满足**跨请求（多轮）、跨进程重启、可水平扩展**，进程内存做不到：

1. **多轮续跑**：Round 1 和 Round 2 是两次独立 HTTP 请求（甚至不同时间），请求结束内存态就没了，必须落盘才能下一轮恢复。
2. **服务重启不丢**：进程重启后内存清空，用户的未完成方案/报价上下文就丢了；持久化后重启仍可续跑。
3. **水平扩展**：多 worker 时内存态不共享，用户 Round 2 可能打到另一个进程。持久化（尤其换 Postgres/Redis checkpointer）后任意副本都能恢复。

**再讲当前代码的真实情况（这题最能体现诚实度）**：
- 设计选型是 `AsyncSqliteSaver`（SQLite WAL），单进程可用，生产多副本再换 Postgres/Redis。
- 但实际运行时，saver 的异步初始化发生在请求的运行事件循环内，`run_until_complete` 嵌套调用失败，异常被捕获后**静默回退 `InMemorySaver`**：checkpoint 只活在进程内存，磁盘无库文件、重启丢状态。
- 所以现状是：**跨轮承接没有断**，因为 `chat.py` 每轮从 MySQL 读最近 12 条消息重建 history、planner 做槽位合并；但"checkpoint 落盘续跑"这个设计意图当前并未生效，SQLite 单写者锁竞争之类的问题在现状下也无从发生（根本没写盘）。
- 修复路径：① 在 FastAPI lifespan 启动期（应用级事件循环）初始化 saver 并注入编译图；② 或直接实现 MySQL/Redis checkpointer 支撑多副本。这是 PROJECT_REVIEW 里记录的头号可靠性缺口之一。

> 出处：`backend/app/agent/graph.py`（`build_compiled_graph` 的 saver 初始化与 except 回退分支）、`backend/app/api/v1/chat.py`（history 注入）

### 5.15 SSE 怎么对接 Agent？为什么不把完整 Graph 事件原样发给前端？★★★

`_run_via_langgraph` 用 `compiled.astream(stream_mode="updates")` 拿到每个节点的**增量 state 更新**，然后在 SSE 桥接层**翻译成前端语义事件**：`start` / `intent` / `agent_trace` / `artifact` / `token` / `retrieval_evidence`（RAG 检索证据）/ `citations` / `done` / `error`，另有每 15s 一次的心跳注释行保活。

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
- **顺序保证**：单会话串行处理（发消息中前端禁用输入），避免并发请求的 state 写入错乱（当前 checkpointer 在进程内存，更依赖前端串行约束）。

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
2. 解析指代：从注入的 MySQL 历史 `history` / 上一轮 `selected_skus` 或 `sku_list` 中取出最近提及的两个产品。
3. 数据来源：功率、标准等在 MySQL `product` 表（确定性数据），产品卖点/适用场景在知识库（RAG）。两者结合：参数对比用 DB 确定性数据，解释性内容走 RAG。
4. 输出带 citations 的对比回答。

考察点：**指代消解依赖多轮状态**（history/selected_skus 由 MySQL 历史消息重建注入，checkpoint 当前为进程内存），以及**结构化数据（DB）与非结构化知识（RAG）的分工**。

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
4. **持久化层**：方案是否需要落库？本项目 `capacity_report` 主要是运行态（当前 checkpointer 回退进程内存，不落盘），展示靠 SSE artifact；如果用户刷新页面，运行态不会保留，需要确认方案是否存了 MySQL（`install_item`）、或前端是否缓存了卡片。
5. **多轮承接**：下一轮请求的 history 注入是否包含上一轮消息？session_id 是否一致？planner 的槽位合并是否命中？

考察点：能按 **前端 → SSE → 图节点 → 持久化** 的链路逐层定位，而不是只猜"模型出错了"。

### 6.5 命中了某产品章节，却把"不适用"答成了"适用"，怎么分析？

这是 RAG 幻觉/误判问题，按链路排查：

1. **召回对不对**：命中的章节是不是真的相关？查检索阶段返回的 chunks 与 rerank 后的 top-5——可能 rerank 把不相关的排到了前面；注意当前没有召回端分数阈值，粗排靠双路 top-20 + parent 去重，质量收口全在 rerank。
2. **上下文够不够**：父子分块回溯的父块是否完整？是否只给了 LLM 子块的零碎内容导致它误读？
3. **门控为什么没挡住**：查 rerank top1 分数是否低于 `MIN_TOP1_SCORE=0.25` 却没走拒答（正常应拒答）；再查 generate 的 `_validate_citation_effectiveness` trace——硬数字匹配率 `effective_rate` 是多少。⚠ 该校验当前只记 trace 不拦截，所以低匹配率的回答仍会发出，这正是这类误判能漏到用户侧的机制原因。
4. **生成 prompt**：是否明确要求 LLM 只能基于给定上下文、不明确就说"不适用/未提及"？prompt 里有无反幻觉约束。
5. **评测验证**：用 `eval/` 跑这条 query 看 Recall 和事实一致性，定位是召回问题还是生成问题。

考察点：理解 RAG 各环节的职责边界（召回/重排门控/引用校验/生成），知道独立 groundedness 节点已移除、校验当前不拦截，能逐层定位幻觉来源，而不是笼统说"模型不行"。

### 6.6 服务重启后还能聊天，为什么这不等于所有任务都自动恢复？

因为**不同类型的状态持久化能力不同**：

1. **能恢复的**：① 聊天消息（MySQL）→ 重启后同一 session 靠历史消息注入 + 槽位合并继续对话；② 已完成的报价单（MySQL）→ 不丢；③ 灌库 job（MySQL 记录状态）→ worker 重启后靠 `FOR UPDATE SKIP LOCKED` 重新领取 pending/stale job。
2. **不能恢复的**：① **图运行态**——⚠ checkpoint 当前回退 `InMemorySaver`，重启即丢（设计上的 SQLite 落盘未生效，见 5.14），目前靠 MySQL 历史弥补但不等于完整 state 恢复；② **进行中的灌库任务**（进程内 worker 正在执行的那个会中断，靠 10 分钟心跳超时回收 + 最多 3 次幂等重试补偿；Celery/RabbitMQ 已编排但默认无消费者）；③ **正在流式生成的请求**（进程死了，那个 asyncio task 没了，前端 SSE 断连，需用户重发）；④ **进程内状态**（熔断计数器、运行中 task 映射表）重启清零。

所以"还能聊天"只说明 MySQL 业务持久化 + 历史重建生效，不等于"所有进行中的任务无缝接续"。要做到后者需修复 checkpointer 落盘、把运行中 task 映射外置（Redis）+ 幂等可恢复的任务设计。

考察点：区分**持久化状态**与**运行时/进程内状态**，知道哪些能跨重启、哪些不能。

### 6.7 如何评价一次端到端对话是不是成功？

分维度，且要**可量化**：

1. **路由正确**：intent 分类是否命中预期路径（可用评测集算准确率）。
2. **业务结果正确**：容量评估的 N_max 与公式手算一致、报价金额 = 单价×数量（整数分）无误——这是硬指标，可单测断言。
3. **RAG 质量**：回答是否 grounded（有 citations 支撑）、Recall@K、无幻觉（可由 eval 集的 answer_key_facts 校验）。
4. **体验指标**：首字延迟、端到端耗时、是否流式、是否因超时降级。
5. **完成度**：用户是否拿到了期望产物（报价单卡片 / 容量报告 / 带引用的回答），而不是被反复追问或报错。
6. **业务转化（需真实数据）**：报价单生成量、转化率——代码里拿不到，需据实补充。

本项目已有 `eval/` 做 RAG 离线评测、`rag/health.py` 提供按需触发的在线健康巡检（周期 loop 已写但未注册，见 4.12），但 Agent 端到端的自动化评测（mock LLM 断言路由与产物）正是测试收口要补的方向。

### 6.8 如果让你介绍最难的两个问题，你怎么回答？

选两个体现深度与诚实度的（不唯一，供参考）：

**问题一：伪流式的首字延迟。** 现状是确定性节点先算出完整 answer 再按 4 字符切块模拟打字机，首字延迟 = 完整生成时间，用户感知"卡"后才吐字。改进方向是让节点透传 LLM 的 `astream` generator 直接桥接 SSE，而不是等完整 answer——但要处理流式中途失败切换备源的状态一致性。这个问题难在"体验优化"与"故障一致性"的权衡。

**问题二：水平扩展的状态外置。** 现状 checkpointer 实际回退进程内存（设计的 SQLite saver 初始化失败静默回退，见 5.14）、熔断计数器、运行中 task 映射也都在进程内，单进程可用但限制多副本。要外置到 Postgres/Redis，难点是：先修复 saver 初始化时机让落盘真正生效、checkpointer 多写者并发、熔断状态跨进程共享的一致性、运行中 task 取消的跨实例寻址（需 sticky session 或共享取消标记）。这是从"能跑"到"生产高可用"的关键一跳。

（能说出自己项目的不足与改进路径，比只讲亮点更能体现系统思维。）

---

## 附录：延伸追问题库

> 以下为按技术域整理的追加追问，均基于代码核验，供面试官深挖或候选人自查。

### A. RAG 检索全链路

> 本节为 RAG 的简短速查；详细展开（含在线链路图、阈值/常量、降级设计）见 [第四章 RAG 专题](#四rag-专题面试题与参考答案)。

- **A1 ★★** 为什么同时用 Milvus（向量）和 ES（BM25）？单路不行吗？→ 纯向量漏召回型号/SKU/缩写，纯 BM25 不理解同义改写；RRF 融合兼顾，权重按 QueryPlanner 的 query_type 动态切换（基础 0.6/0.4，precision 偏 BM25、coverage 偏向量）。出处 `rag/fusion.py`、`rag/pipeline.py`。
- **A2 ★★** Embedding/Rerank 为什么 `provider=auto`？→ 有 `DASHSCOPE_API_KEY` 走云端（毫秒级、固定 1024 维），否则回退本地 bge-m3 / bge-reranker-large；锁定 1024 维使 bge-m3 升级免重建集合。出处 `llm/embedding.py`。
- **A3 ★★★** RRF 公式？为什么 k=60？为什么加权？→ `score=Σ weight/(k+rank+1)`；k=60 是折中常数；动态权重让型号类问题偏向 BM25、开放类问题偏向语义路。出处 `rag/fusion.py`。
- **A4 ★★★** 独立 groundedness 节点去哪了？→ 已移除：它是生成后额外 LLM 调用且只标记不拦截，性价比低。现门控前移到 rerank（top1<0.25 拒答）+ generate 内硬数字引用有效性校验（记 trace 不拦截）。出处 `agent/nodes/rerank.py`、`agent/nodes/generate.py`。
- **A5 ★★** `fast_mode=True` 跳过什么？为什么评测用它？→ 跳过 query_rewrite 和 rerank（不影响 Recall@K），评测集可快速跑完，评测与生产配置解耦。出处 `rag/pipeline.py`。
- **A6 ★★** 父子分块怎么存？→ 子块 200token（overlap 20%）向量化存 Milvus（精细匹配），父块 800token 原文存 MySQL（喂 LLM 保证完整，总上下文受 4000 字符上限），命中子块回溯父块。出处 `rag/chunking.py`。
- **A7 ★★** 召回与展示的门控为什么不统一？→ 召回宽松不漏（双路 top-20 + 二波扩召回 + pre-rerank top-12），展示严格不错（rerank `MIN_TOP1_SCORE=0.25` 拒答 + top-5 + 引用上限 3 条）。旧 CITATION_* 常量已删除。出处 `core/config.py`。
- **A8 ★★★** 文档更新怎么保证不返回过期内容？→ 三库同步删旧 chunk（Milvus 按 doc_id / ES / MySQL）+ 清 Semantic Cache + 目录级 RBAC 白名单；非事务靠幂等+补偿最终一致。出处 `rag/ingest.py`、`tasks/knowledge.py`。
- **A9 ★★** Semantic Cache 怎么命中？→ 当前实现是 query 归一化后的精确 md5 hash 匹配（非真语义相似度），Redis 不可用静默降级；真语义命中需写 Milvus 相似度检索（未落地）。出处 `rag/semantic_cache.py`。
- **A10 ★★** RAG 健康巡检怎么做？→ `rag/health.py` 提供完整链路探活（embedding→Milvus→ES→rerank）与分阶段延迟，经 `/rag-observability/health` 按需触发并缓存 Redis；⚠ 周期 `loop()` 已写但无调用方，当前不会自动每小时跑。出处 `rag/health.py`。
- **A11 ★★★** QueryPlanner 解决什么问题？→ 规则先抽 hard_tokens（型号/SKU 等），LLM 再判 query_type（precision/coverage）与子问题权重；下游据此切 RRF 权重、给 BM25 加 MUST 子句、决定 hard_tokens 候选旁路 rerank。LLM 失败有规则兜底。出处 `rag/query_planner.py`、`rag/pipeline.py`。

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
- **C4 ★★** LangSmith/Langfuse 为什么"零侵入"？→ ChatOpenAI 自动读环境变量 trace；`@_traceable` 是可选导入装饰器，失败降级为空操作。当前 `LANGSMITH_TRACING=False` 默认关闭，日常 trace 主要看 SSE agent_trace 事件与日志。出处 `rag/pipeline.py`、`llm/langchain_llm.py`。
- **C5 ★★** LLM 温度为什么 0.3 不是 0 或默认？→ 0 太生硬，默认 0.7 太发散；0.3 折中保证数字/SKU 不错又保留表达多样性，关键数值由引擎产出不受影响。出处 `core/config.py`。

### D. 流式输出与 API

- **D1 ★★** SSE 推哪些 event？→ start/intent/agent_trace/artifact/token/retrieval_evidence/citations/done/error，另加 15s 心跳注释帧。出处 `agent/graph.py`、`core/sse.py`。
- **D2 ★★★** 这是真流式吗？→ 对确定性流水线是伪流式（完整 answer 算完再 4 字符切块）；真流式来自 LLM astream 但当前节点未透传。出处 `agent/graph.py`。
- **D3 ★★** artifact 为什么用 `emitted_artifact_keys` 去重？→ LangGraph updates 模式同一 artifact 可能重复出现，用 `type|quote_no` 去重保证前端幂等渲染。出处 `agent/graph.py`。
- **D4 ★★** 为什么 SSE 而不是 WebSocket？→ 单向流，SSE 更轻（基于 HTTP、自动重连、兼容 JWT header）；双向控制（如打断生成）才需 WebSocket 或独立 cancel 接口。

### E. 工程化与运维

- **E1 ★★** JWT 为什么 HS256 不是 RS256？→ 单服务密钥只后端持有，对称简单性能好；RS256 用于多服务共享公钥验签。生产务必改默认密钥。出处 `core/security.py`。
- **E2 ★★** 生产配置安全断言还在吗？→ ⚠ 旧的 `_prod_safety_checks`（model_validator 启动断言 prod 关 DEBUG）已从 `config.py` 移除；当前 DEBUG 默认 False、JWT 默认密钥仍是 `dev-secret-change-me`，生产环境改密钥/配置要靠部署规范保证，面试可作为治理缺口讲。出处 `core/config.py`。
- **E3 ★★** RateLimit 现在生效吗？→ 代码实现了 60 次/分固定窗口 + Redis 不可用时进程内降级（启动 ping + 周期重连），但 ⚠ 中间件未在 `main.py` 注册，线上请求当前不经过限流；启用需补一行注册并验证多进程窗口语义。出处 `core/rate_limit.py`、`main.py`。
- **E4 ★★★** 项目里有哪些静默降级？→ Redis 不可用（缓存禁用）、Embedding 云端不可用（回退本地 bge-m3）、QueryPlanner/query_rewrite 失败（规则/别名兜底）、rerank 三级降级（云端→本地→原序）、LLM 主源失败（熔断+备源）、checkpointer 初始化失败（静默回退 InMemory，见 5.14）、trace 未配置（空操作）、节点超时（降级 answer）。哲学：核心链路可用性优先于单个增强功能。
- **E5 ★★** 灌库为什么异步？Celery 在用吗？→ 解析+分块+embedding+写三库耗时，异步化让上传秒返、可重试。当前实际运行的是 lifespan 启动的进程内 asyncio worker（2s 轮询、SKIP LOCKED 领 job、30s 心跳、10 分钟僵死回收、最多重试 3 次）；Celery+RabbitMQ 是 `ai` 可选依赖组里的骨架，默认无消费者。出处 `tasks/knowledge.py`、`tasks/worker.py`。
- **E6 ★★** 怎么验证 RAG 效果？→ `eval/` 离线评测（Recall@K 等）+ 前端 rag-eval 页对比配置，数据驱动调参。出处 `eval/`、`api/v1/rag_eval.py`。

### F. 前端

- **F1 ★★** 前端怎么收 SSE？为什么用 `@microsoft/fetch-event-source`？→ 原生 EventSource 不支持 POST/自定义 header（带不了 JWT）；fetch-event-source 支持且自动重连。出处 `frontend/src/api/sse.ts`、`stores/chat.ts`。
- **F2 ★★** Markdown 怎么防 XSS？→ markdown-it 解析 + highlight.js 高亮 + dompurify 消毒后再注入。出处 `frontend/src/utils/markdown.ts`。
- **F3 ★★** 前端路由与权限？→ Vue Router 全局守卫 + 后端拉菜单权限动态 addRoute，三级 RBAC + 目录级知识库权限。出处 `frontend/src/router/permission.ts`。
- **F4 ★★** 为什么 Pinia 不是 Vuex？→ Vue3 官方推荐，TS 类型完整、Composition API 风格、模块化轻；按域拆 user/chat/knowledge 等 store。

### G. 开放 / 系统设计

- **G1 ★★★** 用户量涨到 10 万 DAU，哪些先成瓶颈？怎么演进？→ ①先补注册 RateLimit 并外置限流窗口（当前限流不生效）；②LLM 调用（成本）→ 提缓存命中率/前置规则/多 provider；③Embedding/Rerank API → 本地 GPU/query embedding 缓存；④先修复 checkpointer 落盘再换 Postgres/Redis（当前回退 InMemory，见 5.14）；⑤Milvus/ES → 分片读副本；⑥单进程 → 多 worker + 外置 checkpoint 与熔断状态、灌库 worker 独立部署或启用 Celery。
- **G2 ★★★** 加"用户中途打断生成"怎么设计？→ 前端发 cancel HTTP → 后端按 session_id 找 asyncio.Task 取消 → 节点内 wait_for/LLM 流收 CancelledError（代码已对 CancelledError 做 raise 不吞）→ SSE 发 cancelled 收尾；难点是同步计算无法立即中断、多副本 cancel 需 sticky session 或共享取消标记。
- **G3 ★★★** 回顾最大的技术风险/债务？重做怎么改？→ checkpointer 静默回退内存（落盘设计未生效）、伪流式首字延迟、Semantic Cache 名不副实、限流中间件未注册、引用有效性校验只记 trace 不拦截、Agent 端到端测试依赖外部服务（需 mock provider）。能说出不足比只讲亮点更重要。

---

> 维护说明：本文档题目与答案均绑定代码出处，重构（尤其 `graph.py` 拓扑、`state.py` 字段、LLM 配置、RAG 链路）后需同步核验对应内容是否仍然准确。最近一次全量核验：2026-12-15（重点修正：进程内 worker 取代 Celery 运行链路、checkpointer 回退内存、Groundedness 节点移除、QueryPlanner 与动态 RRF、bge-m3、限流未注册、健康巡检无定时调用）。
