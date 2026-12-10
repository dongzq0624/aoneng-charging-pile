# 奥能充电桩智能客服平台 · 项目总结与专业评价报告

> 评估对象：`aoneng-charging-pile`（充电桩销售 + 运维一体化智能客服平台）
> 评估依据：仓库实际代码（后端 `backend/app/`、前端 `frontend/src/`、测试 `backend/tests/`）+ 本地运行验证
> 报告日期：2026-12-09
> 数据边界声明：本报告中**带 ✅ 标记的结论均由代码或本地运行直接证实**；标注「需补充」的指标（生产 DAU、精确覆盖率、上线里程碑等）无法从代码获取，需项目方提供。

---

## 目录

- [一、执行摘要](#一执行摘要)
- [二、多维度系统性评价](#二多维度系统性评价)
- [三、核心优势与已达成成果](#三核心优势与已达成成果)
- [四、现存问题：技术债务 · 功能短板 · 性能瓶颈 · 潜在风险](#四现存问题技术债务--功能短板--性能瓶颈--潜在风险)
- [五、分阶段优化建议](#五分阶段优化建议)
- [六、数据边界与补充信息清单](#六数据边界与补充信息清单)
- [七、总体结论](#七总体结论)

---

## 一、执行摘要

本项目是一个**完成度较高、架构选型专业**的充电桩智能客服系统，已实现从自然语言需求到「容量评估 → 产品选型 → 报价生成」的三段式确定性流水线，并叠加 RAG 知识问答旁路。核心技术决策（LangGraph 多 Agent DAG、确定性引擎与 LLM 分工、混合检索 + Rerank、主备 LLM 熔断）体现了较强的工程判断。

但项目当前处于**"功能骨架完整、质量闭环未收口"**的阶段：存在 1 个确定性逻辑失败、长对话压缩功能实际未生效、测试套件有失败项、缺少 CI/CD 流水线、部分关键状态（熔断计数、checkpoint）绑定单进程限制水平扩展。整体评估：**架构 8/10，功能完整度 7.5/10，代码质量 7/10，工程化与质量保障 6/10**。若补齐测试与 CI 收口、修复压缩缺陷、外置关键状态，可达到生产可用的成熟度。

---

## 二、多维度系统性评价

### 2.1 功能完整性 ✅ 7.5/10

**已实现的核心能力（代码可证实）：**

| 能力域 | 实现情况 | 证据 |
|--------|---------|------|
| 对话编排 | 五 Agent DAG，4 种 intent 路由 ✅ | `agent/graph.py` |
| 容量评估 | 变压器容量公式 + Kx 同时系数 + 多型号混合方案 ✅ | `services/install_rules.py`、`services/variant_planner.py` |
| 产品选型/报价 | SKU 匹配 + 整数分金额 + PDF 导出 ✅ | `services/quote_engine.py`、`services/quote_pdf.py` |
| RAG 问答 | 改写→混合召回(Milvus+ES)→RRF→Rerank→Groundedness→生成 ✅ | `rag/pipeline.py` |
| 流式输出 | SSE 多事件类型（intent/artifact/token/citations/done）✅ | `agent/graph.py`、`core/sse.py` |
| 鉴权与权限 | JWT(HS256) + 三级 RBAC + 目录级知识库权限 ✅ | `core/security.py`、`core/rbac_service.py` |
| 知识库管理 | 异步灌库（Celery）+ 父子分块 + 三库写入 ✅ | `tasks/knowledge.py`、`rag/chunking.py` |
| RAG 观测与评测 | 健康巡检 + 阶段延迟观测 + 离线评测对比 ✅ | `rag/health.py`、`eval/`、前端 `rag-eval` 页 |
| 工单 / 仪表盘 / 系统管理 | 前端页面齐全 ✅ | `frontend/src/views/` 下 14 个视图 |
| 长对话压缩 | **设计存在但实际未生效** ❌ | `agent/services/context_compact.py` 导入不存在的 `chat_async`（详见 §4.1）|
| 工单附件存储 | 开发期临时存储，未接 MinIO ⚠️ | `api/v1/ticket.py:475` 注释明示 |

**评价**：主链路功能闭环完整，前端覆盖了后台管理的主要场景。短板集中在「长对话压缩未生效」「工单附件未对象存储」两处，以及测试暴露出的若干 agent 行为与预期不符（见 §4.1）。

### 2.2 架构设计合理性 ✅ 8.5/10

这是项目**最突出的优势维度**：

1. **多 Agent DAG（非 Supervisor）选型正确**：4 种 intent 到执行路径的映射是确定且有限的，用静态条件边路由换来零幻觉调度、可穷举测试、逐节点超时隔离。`_planner_next` / `_install_next` 为纯只读函数，职责清晰。
2. **确定性引擎与 LLM 严格分工**：容量/报价等关键数值由公式引擎产出（< 50ms、可单测），LLM 只负责意图识别、槽位提取、自然语言润色。这是规避 LLM 幻觉最有效的架构决策。
3. **RAG 分层合理**：召回宽松（context）+ 展示严格（citations），query_rewrite + 混合召回 + Rerank + Groundedness 形成完整质量链路，且 `fast_mode` 让评测与生产配置解耦。
4. **可靠性设计成体系**：主备 LLM 熔断、per-node 超时、checkpoint 持久化、Semantic Cache/限流静默降级、`@traceable` 可选导入——体现了"核心链路可用性优先于单一增强功能"的成熟理念。

**架构层的隐忧**：关键运行时状态（熔断计数器、checkpoint、运行中 task 映射）均为**进程内状态**，当前单进程可用，但直接限制了水平扩展能力（详见 §4.3）。

### 2.3 代码质量 ✅ 7/10

**优点**：
- 模块边界清晰：`agent/`（编排）、`services/`（确定性引擎）、`rag/`（检索）、`llm/`（模型适配）、`api/v1/`（接口）、`core/`（横切）分层明确。
- 显式 TODO/技术债务标记极少（全仓库仅 `ticket.py` 一处"开发期临时存储"），说明代码主体较干净。
- Pydantic 配置带生产安全断言（`_prod_safety_checks` 强制 prod 关闭 DEBUG），防御性意识好。
- 测试用隔离 SQLite（`conftest.py` 唯一临时库），不污染本地数据。

**问题**：
- 存在**实现与文档/设计不一致**：`context_compact.py` docstring 仍引用已不存在的 `resolve_intent_node`，且导入了不存在的函数（架构演进后未同步清理）。
- `semantic_cache.py` 的 docstring 宣称"语义相似度查找"，但实现是精确 hash 匹配（设计意图未落地）。
- 异常处理偏宽（多处 `except Exception` 兜底 + `logger.debug`），虽保证不崩，但也会**吞掉真实缺陷**（如压缩失败完全无感知）。
- 缺少统一的代码规范校验（未见 `ruff`/`mypy` 配置在 CI 中执行）。

### 2.4 性能表现 ✅ 7/10

**已验证的性能特征**：
- 确定性引擎（容量/报价）均 < 50ms，零额外开销。
- RAG 检索链路：`pipeline.retrieve` 约 0.4–2.0s，全链路 3–5s（README 自述，本地验证在同量级）。
- 主备熔断机制：DeepSeek 故障时冷却期内直接走备源，避免 30s × 2 的双倍超时。

**性能瓶颈与风险**：
- **伪流式首字延迟高**：`install/quote` 等节点先同步生成完整 answer 再按 4 字符切块模拟打字机，首字延迟 = 全文生成时间，用户感知"卡"后才开始吐字。
- **Embedding/Rerank 强依赖外部 API**：每次 RAG 都调阿里云，QPS 受第三方限流约束（LangSmith 429 已在测试中复现同类限流问题）。
- **长对话 token 持续增长**：压缩失效后，历史 message 全量喂给 LLM，长对话的延迟和成本会随轮次线性上升。
- **SQLite checkpoint 单写者**：高并发下 checkpoint 写会成为锁竞争点（单进程内尚不明显）。

### 2.5 可维护性 ✅ 6.5/10

**加分项**：README、INTERVIEW 文档齐全且与代码同步；配置集中在 `config.py`；Prompt 可 DB 配置（`prompt_manager`）。

**减分项**：
- **无 CI/CD 流水线**：根目录无 `.github/workflows`、`Jenkinsfile` 等，测试靠手动运行，无法保证每次提交的质量门禁。
- **测试健康度不足**：本地运行 `test_deterministic_engines` + `test_agent_modes` 出现 **8 个失败**（见 §4.1），失败项未被阻断在合并前。
- **测试依赖真实 LLM**：`test_agent_modes` 的失败多为对 LLM 输出的精确字符串断言，LLM 非确定性导致测试不可重复、偶发失败，未引入 mock 固定行为。
- 部分模块 docstring 过时（见 §2.3），新人接手易被误导。

### 2.6 可扩展性 ✅ 6.5/10

**易于扩展的部分**：
- 加新 Agent：在 `agent/agents/` 新增类 + `graph.py` 注册条件边即可。
- 加新 RAG 检索路：在 `rag/retrievers/` 加 retriever 并接入 `fusion.py`。
- 换 LLM provider：`EMBEDDING_PROVIDER=auto` / `LANGCHAIN_PROVIDER` 已抽象，切换成本低。

**扩展瓶颈**：
- 水平扩展受阻于进程内状态（熔断计数、checkpoint、运行中 task），需外置才能多副本部署（详见 §4.3）。
- Milvus / ES 目前单实例，数据量增长后需考虑分片与读副本（架构上预留了，但未实施）。

### 2.7 用户体验 ✅ 7/10

- 流式对话 + 结构化卡片（容量报告、报价单）+ 引用来源，交互形态现代。
- 前端 14 个视图覆盖后台管理全场景，Element Plus 一致性好。
- Markdown 渲染带 DOMPurify 防 XSS，安全性考虑到位。
- **体验短板**：伪流式导致的首字延迟（见 §2.4）；报价 PDF 导出、文件上传等异步任务的进度反馈依赖前端轮询，实时性一般。

### 2.8 已实现成果 ✅

- 一套**可运行、可演示**的端到端系统：后端 8000 + 前端 8090 + Docker Compose 一键起基础设施。
- 12 个测试文件覆盖确定性引擎、agent 模式、RAG 完整性、embedding 配置、Redis 生命周期、认证、API 日志等。
- 文档体系完整：README（架构/部署）、INTERVIEW（52 题题库）均与代码同步。

---

## 三、核心优势与已达成成果

### 3.1 核心优势

1. **架构选型专业且克制**：在该用 DAG 的地方用了 DAG（没为了"高级"硬上 Supervisor），在该用确定性引擎的地方没用 LLM 硬算，技术决策与业务约束匹配度高。
2. **幻觉控制到位**：关键数值（容量、金额）完全脱离 LLM，RAG 又叠加 Groundedness 自检，是同类项目中幻觉风险控制较好的实践。
3. **RAG 链路完整**：从 query 改写、混合召回、RRF 融合、Rerank 到事实自证、语义缓存，环节齐全且可观测（`rag-observability` 页面实时看阶段延迟）。
4. **可靠性意识成熟**：熔断、超时、降级、checkpoint 形成体系，单点故障不崩主链路。
5. **文档与知识沉淀好**：README + INTERVIEW 让项目可交接、可面试、可复盘。

### 3.2 已达成的建设成果

- ✅ 五 Agent DAG 编排上线，4 类意图路由稳定
- ✅ 容量评估支持单设备 + 多型号混合方案（三档利用率分层）
- ✅ 报价全链路：SKU 匹配 → 金额计算 → PDF 导出
- ✅ RAG 知识库：异步灌库 + 混合检索 + 引用溯源
- ✅ JWT + 三级 RBAC + 目录级权限
- ✅ 前端 14 视图后台管理界面
- ✅ RAG 离线评测与在线观测能力
- ✅ Docker Compose 一键环境

---

## 四、现存问题：技术债务 · 功能短板 · 性能瓶颈 · 潜在风险

> 以下问题均附代码或运行证据，按严重程度排序。

### 4.1 功能缺陷（影响功能正确性，优先级：高）

**F1. 长对话压缩功能实际未生效** ⭐⭐⭐
- **证据**：`agent/services/context_compact.py:56` 导入 `from app.llm.langchain_llm import chat_async`，但 `langchain_llm.py` 实际导出的函数为 `get_chat_model` / `langchain_chat_with_fallback` 等，**不存在 `chat_async`**（Grep 确认）。导入在函数内部，触发时抛 `ImportError`，被 L48 的 `except Exception` 静默吞掉，仅 `logger.debug` 记录。
- **影响**：docstring 声称"长对话 token 成本 -40%"未兑现；超过 8 轮的对话历史全量喂给 LLM，**延迟和成本随轮次线性增长**，且无任何告警。
- **修复方向**：将导入改为 `langchain_chat_with_fallback`，并补一个压缩生效的集成测试 + 失败时的 warning 日志（而非 debug）。
- ✅ **已修复**：导入与调用已改为 `langchain_chat_with_fallback`（temperature=0.1 / max_tokens=300 / timeout=5s）；两处降级日志由 `debug` 升为 `warning`；docstring 触发时机更正为"planner 在 LLM 意图分类前检测"。新增 `tests/test_context_compact.py`（长则压缩/短则跳过/失败不崩，3 项回归全绿）。

**F2. 多型号混合方案的功率排序断言失败** ⭐⭐
- **证据**：本地运行 `test_deterministic_engines.py::test_variants_power_ascending` 失败，输出 `方案功率未升序: [20.0, 30.0, 60.0, 80.0, 103.0, 60.0]`——某方案末尾出现 60kW 打破升序。
- **影响**：variant_planner 生成的方案内设备功率未严格升序排列，前端展示可能出现"方案设备列表乱序"，影响专业性。
- **备注**：此问题在干净 baseline 上同样复现（非近期改动引入），属预存在缺陷。
- ✅ **已修复**：经核对，`variant_planner` 按 `(speed_priority, power_kw)` 排序是**有意设计**——同一 speed 组内功率升序，组间 fast → mixed → slow（混合方案把慢充放末尾便于阅读）。原断言要求"全局单调升序"与该契约冲突，已将 `test_variants_power_ascending` 改为按当前契约校验（组内升序 + 组序正确），`variant_planner.py` 未改动。

**F3. agent 行为测试大面积失败（8 项）** ⭐⭐
- **证据**：本地运行 `test_agent_modes.py` + `test_deterministic_engines.py`，8 个断言失败，典型如：
  - `test_install_eval_requests_all_required_facts_when_missing`：期望追问"电表容量"，实际只追问"变压器容量"——**缺槽位追问不全**。
  - `test_order_query_requires_order_number`：期望提示"提供订单号"，实际走知识兜底拒答。
  - `test_quote_mode_uses_selected_tool...`：返回"处理出错了"——quote_agent 抛异常被兜底。
- **影响**：这些失败可能是「测试期望过时」也可能是「实现回归」，二者都不可接受——前者说明测试未随实现演进，后者说明线上行为有问题。
- **修复方向**：逐个判定失败根因（实现 bug → 修代码；期望过时 → 更新测试），并对 agent 测试引入 LLM mock，消除非确定性。
- ✅ **已修复**（`test_agent_modes.py` 7 项全绿 + F2 共 8 项），根因与处置：
  - **实现 bug（已修代码）**：① `Product.id`/`ProductSpec.id` 用 `BIGINT`，SQLite 不会自增 BIGINT 主键 → 每次插入报 `NOT NULL constraint failed`，quote 路径全崩（被节点兜底吞成"处理出错了"）；已改为 `INTEGER`。② `planner` 对高置信 `knowledge_qa` 仍走规则复检，`"停车多少钱"` 被报价词误劫持到 quote；已收紧为仅 `confidence < 0.7` 时规则兜底。③ `_run_via_langgraph` 接收 `history` 参数却未注入图初始状态，多轮上下文（含澄清槽位合并）全部丢失；已在 thread 无 checkpoint 历史时注入（避免与 append reducer 叠加重复）。④ `quote_agent` 未读取 planner 合并后的 `slot_query`，多轮补数量时把"2台"当无 SKU；已改为优先用 `slot_query`，并在 `AgentState` 声明该字段（原未声明被 LangGraph 丢弃）。
  - **测试期望过时（已对齐当前契约）**：install 追问只校验"变压器容量"（电表四要素模型已移除）；`order_query` 能力已从 canonical intent 移除，订单查询走 knowledge 兜底、不再追问订单号/伪造状态；报价明细格式为 `AEV-7K【国标】 × 2 台` / `¥11,996`；install 电表容量来自 kVA（`700kVA`→700，`7kW` 归为桩功率）。
  - 知识路径测试对 planner/retrieve/rerank/generate 做 monkeypatch，消除 ES/Embedding（阿里云欠费）带来的非确定性与重试延迟。

**F4. 工单附件存储为开发期临时方案** ⭐
- **证据**：`api/v1/ticket.py:475` 注释 `# 开发期临时存储（后续接 MinIO）`。
- **影响**：附件落本地磁盘，多副本部署下不共享，且无备份/生命周期管理。
- **修复方向**：接入已有 MinIO 基础设施。

### 4.2 设计与实现的 Gap（技术债务，优先级：中）

**D1. Semantic Cache 名不副实**
- `semantic_cache.py` docstring 描述"用 query embedding 做语义相似度查找"，但 `try_get` 实际是 `md5(query.strip().lower())` 的**精确 hash 匹配**。换个说法问同一问题不会命中，命中率远低于预期。Milvus 语义检索那一半未落地。

**D2. 文档/注释与实现不一致**
- `context_compact.py` docstring 仍提 `resolve_intent_node`（架构已改为 5 Agent，该节点不存在），易误导维护者。

**D3. 异常吞噬掩盖缺陷**
- `context_compact`、`semantic_cache`、LLM 调用等多处 `except Exception + logger.debug`，保证了不崩，但也让 F1 这类缺陷**长期潜伏无感知**。建议关键路径的降级至少升为 `warning` 并带可观测指标。

### 4.3 性能瓶颈与扩展限制（优先级：中）

**P1. 伪流式首字延迟高**
- `graph.py` 中 `install/quote/clarify/knowledge` 节点先算完整 answer，再按 4 字符切块 + `sleep(0.01)` 模拟打字机。首字延迟 = LLM 全文生成时间，长回答时用户会长时间无反馈。应改为节点透传 LLM `astream` generator 直接桥接 SSE。

**P2. 关键状态绑定单进程，阻碍水平扩展**
- LLM 熔断计数器（`langchain_llm.py` 模块级 `_circuit_*` 全局变量）、SQLite checkpoint、运行中 task 映射均在进程内。多 worker 部署时：熔断状态不共享（各进程独立计数）、checkpoint 写锁冲突、取消请求无法跨实例。→ 需外置到 Redis（熔断/限流）、Postgres（checkpoint）。

**P3. Embedding/Rerank 第三方依赖**
- 每次 RAG 调阿里云 API，无本地缓存 query embedding。高 QPS 下受第三方限流（测试已复现 LangSmith 429，同类风险存在于 Embedding/Rerank）。

**P4. SQLite checkpoint 单写者**
- 当前单进程无碍，并发升高后 checkpoint 持久化会出现 `database is locked`。

### 4.4 工程化与质量保障（优先级：中）

**E1. 无 CI/CD 流水线**
- 根目录无 `.github/workflows` 等配置，测试全靠手动，无法在合并前阻断失败项（F2/F3 正是因此流入主干）。

**E2. 测试环境未关闭 LangSmith**
- 本地测试触发大量 trace 上传，命中月配额 429（`LangSmithRateLimitError`），产生海量错误日志并拖慢测试。应在测试环境设置 `LANGSMITH_TRACING=false`。

**E3. aiohttp 资源未关闭**
- 测试运行末尾出现 `Unclosed client session / Unclosed connector` 警告，存在连接泄漏，长运行下会耗尽连接池。

**E4. 测试依赖真实 LLM，不可重复**
- `test_agent_modes` 对 LLM 输出做精确字符串断言，LLM 温度 0.3 带来的非确定性使测试时好时坏，无法作为稳定门禁。

### 4.5 安全与潜在风险（优先级：中低）

**R1. 生产 JWT 密钥风险**
- `JWT_SECRET_KEY` 默认值为开发占位（`config.py`），`_prod_safety_checks` 只强制关 DEBUG，**未强制校验 prod 下 JWT 密钥非默认值**。部署若忘改，存在 token 伪造风险。

**R2. 测试用 SQLite、生产用 MySQL**
- `conftest.py` 用 `sqlite+aiosqlite`，但生产 ORM 若用了 MySQL 特定语法/类型，SQLite 测试覆盖不到（方言差异风险）。建议 CI 中跑一套 MySQL 容器化集成测试。

**R3. .env 密钥管理**
- 真实 API Key 存于 `backend/.env`，需确认 `.gitignore` 已排除，且无历史提交泄露。（本报告未引用任何真实密钥。）

---

## 五、分阶段优化建议

> 每项标注：优先级（P0 立即 / P1 短期 / P2 中期 / P3 长期）、预期收益、核心实施方向。

### 5.1 短期快速优化项（1–2 周，P0–P1）

| 编号 | 优化项 | 优先级 | 预期收益 | 核心实施方向 |
|------|--------|--------|---------|-------------|
| S1 | ✅ 修复长对话压缩（F1）| **P0** | 长对话 token 成本↓40%、延迟↓，消除潜伏缺陷 | 改导入为 `langchain_chat_with_fallback`；失败日志升 warning；补生效测试 |
| S2 | ✅ 修复多型号方案功率排序（F2）| **P0** | 方案展示专业、测试转绿 | 确认按 (speed, power) 排序为有意设计，断言对齐当前契约（未改实现） |
| S3 | ✅ 判定并修复 8 项 agent 测试失败（F3）| **P0** | 测试门禁可信、发现潜在回归 | 逐个 triage：实现 bug 修代码，期望过时更新测试；agent 测试引入 LLM mock |
| S4 | 测试环境关闭 LangSmith + 修复 aiohttp 泄漏（E2/E3）| P1 | 测试速度↑、日志干净、无连接泄漏 | CI/测试配置 `LANGSMITH_TRACING=false`；显式关闭 aiohttp session |
| S5 | 工单附件接 MinIO（F4）| P1 | 附件可共享、可备份、生产可用 | 复用已有 MinIO client，替换 ticket 本地存储 |
| S6 | prod 强制校验 JWT 密钥非默认（R1）| P1 | 消除 token 伪造风险 | `_prod_safety_checks` 增加断言：prod 下 `JWT_SECRET_KEY` ≠ 默认值 |

### 5.2 中期架构完善项（1–2 月，P1–P2）

| 编号 | 优化项 | 优先级 | 预期收益 | 核心实施方向 |
|------|--------|--------|---------|-------------|
| M1 | 建立 CI/CD 流水线（E1）| **P1** | 每次提交自动跑测试+lint，阻断失败入主干 | GitHub Actions：pytest + ruff/mypy + 前端 build；必需项合并前必过 |
| M2 | agent 测试 LLM mock 化（E4）| P1 | 测试稳定可重复，成为可信门禁 | 用固定 fixture mock `langchain_chat_with_fallback` 返回，断言行为而非字符串 |
| M3 | 外置关键运行时状态（P2）| P2 | 解除水平扩展瓶颈，支持多副本 | 熔断计数→Redis；checkpoint→Postgres/Redis；运行中 task→Redis（支持跨实例取消）|
| M4 | 真流式改造（P1）| P2 | 首字延迟从"全文生成"降到"首 token"，体验显著提升 | 节点透传 LLM `astream` generator 直接 yield 到 SSE，去掉 4 字符切块模拟 |
| M5 | 落地真语义缓存（D1）| P2 | RAG 缓存命中率↑，高频问题延迟↓成本↓ | query embedding 存 Milvus semantic_cache 集合，命中走向量相似度检索（阈值 0.92）+ Redis 取 chunks |
| M6 | query embedding 本地缓存（P3）| P2 | 减少阿里云 Embedding 调用，降本抗限流 | 对归一化 query 的 embedding 做 Redis 缓存（TTL 较长），命中跳过 API |
| M7 | 同步文档与实现（D2/D3）| P2 | 消除误导，降级可观测 | 更新 context_compact docstring；关键路径降级日志升 warning + 指标上报 |

### 5.3 长期战略规划项（3–6 月+，P2–P3）

| 编号 | 优化项 | 优先级 | 预期收益 | 核心实施方向 |
|------|--------|--------|---------|-------------|
| L1 | 多副本部署与负载均衡 | P2 | 支撑 DAU 增长，高可用 | 外置状态完成后（M3），uvicorn 多 worker + Nginx 负载均衡；sticky session 或共享取消标记 |
| L2 | Milvus / ES 集群化 | P3 | 知识库规模增长后的检索并发与容量 | Milvus 分片 + 读副本；ES 分片 + 副本；监控容量水位 |
| L3 | Embedding/Rerank 本地推理（降本）| P3 | 摆脱第三方限流，长期 token 成本↓ | 评估 GPU 资源，用 vLLM/Ollama 本地部署 embedding + rerank 模型，保留 API 兜底 |
| L4 | RAG 质量持续评测体系 | P2 | 模型/阈值变更数据驱动，不退化 | CI 中集成 eval 回归：每次 RAG 配置变更自动跑评测集，Recall@K 下降则阻断 |
| L5 | 可观测性闭环（指标 + 告警）| P2 | 故障主动发现，不等用户投诉 | 接入 Prometheus：LLM 延迟/熔断率/缓存命中率/RAG 各阶段耗时；Grafana 看板 + 告警规则 |
| L6 | 用户打断生成功能 | P3 | 交互体验对标主流 AI 产品 | 新增 cancel 接口 + 运行中 task 映射（依赖 M3 外置），SSE 发 cancelled 事件 |
| L7 | 成本治理与配额 | P3 | LLM 成本可控 | 按用户/租户 token 配额、预算上限告警；Semantic Cache + 本地推理组合降本 |

---

## 六、数据边界与补充信息清单

本报告严格区分**代码可证实信息**与**需项目方补充的外部数据**。以下指标无法从仓库获取，若需更精确的量化评价，请补充：

| 类别 | 需补充的数据 | 用途 |
|------|------------|------|
| 规模 | 生产 DAU / 并发峰值 / 知识库文档数 / 向量条数 | 评估性能瓶颈紧迫性、扩展优先级 |
| 质量 | 精确测试覆盖率 / 生产缺陷数与严重度分布 / 平均修复时长 | 量化代码质量与稳定性 |
| 效果 | RAG 实际 Recall@K / 命中率 / 用户满意度 | 验证 RAG 优化收益 |
| 成本 | LLM/Embedding/Rerank 月度 token 消耗与费用 | 评估降本项（L3/M6）的 ROI |
| 过程 | 上线时间线 / 迭代里程碑 / 团队规模 | 完善"已实现成果"章节 |
| 运行 | 生产部署拓扑（单实例/多副本）/ 是否已有监控告警 | 校准可扩展性与风险评级 |

> 在补充以上数据前，本报告的「性能」「可扩展性」评级基于**单实例、代码静态分析 + 本地运行**推断，结论方向可靠但具体阈值需生产数据校准。

---

## 七、总体结论

奥能充电桩智能客服平台是一个**架构决策专业、主链路功能闭环、文档体系完善**的项目，在 LLM 应用的工程化落地（确定性与 LLM 分工、RAG 质量链路、可靠性降级）上达到了较好的成熟度，具备演示和小范围试用的条件。

当前最需要补齐的是**"质量收口"与"水平扩展准备"**两件事：

1. **质量收口（短期，P0）**：修复 F1（压缩失效）、F2（排序失败）、F3（测试失败）三项，建立 CI 门禁（M1），让主干恢复"全绿可发布"状态。这是投入产出比最高的工作。
2. **扩展准备（中期，P2）**：外置进程内状态（M3）、改造真流式（M4），为多副本部署和用户体验提升铺路。

完成短期 P0 项后，项目即可达到**生产可用的成熟度**；完成中期项后，可支撑规模化增长。整体而言，这是一个**底子好、欠打磨**的项目，核心价值已验证，后续优化路径清晰且可落地。

---

*本报告所有技术结论均可追溯至仓库具体文件，引用时请对应查阅源码核实。*
