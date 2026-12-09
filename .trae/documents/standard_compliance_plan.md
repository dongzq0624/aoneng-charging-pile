# 方案生成全链路标准合规约束 实现计划

## 仓库调研结论

### 权威来源
全仓唯一的产品标准判定函数是 `backend/app/models/db/product.py` 的 `extract_standard(specs, name)`：
优先读 `ProductSpec` 中 label 含"充电标准"的规格项 → 产品名称含"美标/欧标"推断 → 默认"国标"。
返回 canonical 值：`"国标" | "欧标" | "美标"`。

标准需求识别在 `backend/app/agent/services/standard_detector.py` 的 `detect_standard_requirement(query)`，
从用户 query 严格语义识别指定标准，未识别返回 None（调用方默认国标）。

### 已实现（上一任务）
- `quote_agent`：识别 standard → 写入 `slots["_standard"]` → 透传 `sku_matcher`
- `sku_matcher._standard_for_products(db, products)`：批量查 ProductSpec → 每个产品调 `extract_standard` → 按目标 standard 过滤候选产品
- 即：**设备选型/报价阶段（quote 链路）已具备标准过滤**

### 缺失（本次需补）
方案生成前段（install 链路）完全不感知 standard：

1. **`install_agent.run()`** 不调用 `detect_standard_requirement`，不识别、不透传 standard。
2. **`variant_planner.load_power_tiers_from_db()`** 用原生 SQL 查 `WHERE status=1` 的**全部**在售产品，
   提取功率档位时**不按标准过滤** → 美标专属档位（7.6kW / 9.6kW）会混入国标方案，反之亦然。
   且缓存 `_db_tiers_cache` 是单份，不区分标准。
3. **`_POWER_TIERS_FALLBACK`** 硬编码了全量档位（含美标 7.6/9.6），无 standard 标注，DB 失败时无法按标准过滤。
4. **`generate_variant_plans()`** 无 standard 形参。
5. **`capacity_report` artifact** 无 `standard` / `compliance` 字段，前端无法展示本方案遵循的标准与合规性。
6. **无合规校验**：用户显式指定的功率若在指定标准下无在售产品，不会提示冲突。

### 链路确认
- `planner_agent` 只路由 intent + 预提取 slots，不涉及 standard（standard 由各 stage agent 自行从 query 识别，符合现有架构）。
- `quote_agent` 会自行重新识别 standard（从当前轮 query），所以 install→quote 透传不是必须，但保持 slots["_standard"] 一致可避免多轮歧义。

## 设计决策（假设，请确认）
1. **标准约束范围**：标准只作用于"设备选型"层（功率档位池 + SKU 匹配）。容量计算公式（Kx 同时系数、P_limit）保持通用工程公式，不按标准区分。理由：现有系统标准仅定义在产品层；若需按标准条款调整容量公式，需额外输入标准条文，超出当前数据模型。
2. **fallback 档位标准归属**：硬编码 fallback 中仅 7.6kW / 9.6kW 明确为美标（注释已标注），其余默认国标；欧标无专属 fallback 档位，依赖 DB 数据。DB 不可用且指定欧标时 → 档位池为空 → 返回合规警示而非编造方案。
3. **默认国标**：`detect_standard_requirement` 返回 None 时，install 链路默认"国标"，与 quote 链路一致。

## 涉及文件与模块
- `backend/app/services/variant_planner.py`：功率档位按标准过滤（核心）
- `backend/app/agent/agents/install_agent.py`：识别 standard + 透传 + artifact 记录 + detail_text 标注 + slots 回填
- `frontend/src/views/chat/index.vue`：capacity_report 卡片展示执行标准与合规信息

## 实现步骤（依赖序）

### 步骤 1：variant_planner — 功率档位池按标准过滤
**文件**：`backend/app/services/variant_planner.py`

1.1 给 `_POWER_TIERS_FALLBACK` 每个档位加 `"standard"` 字段：7.6/9.6kW 标 `"美标"`，其余标 `"国标"`。
1.2 改造 `load_power_tiers_from_db(standard: str | None = None)`：
    - 改用 ORM 加载 `Product`（status=1）+ 关联 `ProductSpec`，复用 `extract_standard` 判定每个产品标准（与 sku_matcher 同模式）。
    - 若传入 standard，过滤掉标准不匹配的产品，再提取功率档位。
    - 缓存改为按 standard 分桶（`dict[str, list]` 或 key 含 standard），TTL 不变。
    - DB 失败/无产品时走 fallback：按 standard 过滤 fallback 档位。
1.3 给 `generate_variant_plans(..., standard: str | None = None)` 增加 standard 形参，透传给 `load_power_tiers_from_db`；返回的 `summary` 中记录 `"standard": standard or "国标"`。
1.4 合规校验：若用户显式指定功率（`user_powers`）在指定标准下无对应在售产品，在 summary 里记录 `compliance.conflicts`（如"指定 120kW 在欧标下无在售产品"）。

### 步骤 2：install_agent — 识别、透传、记录
**文件**：`backend/app/agent/agents/install_agent.py`

2.1 `run()` 入口调用 `detect_standard_requirement(query)`，`standard = result or "国标"`。
2.2 透传给 `_run_variant_planner(query, slots, standard)` → `generate_variant_plans(..., standard=standard)`。
2.3 `capacity_report` dict 与 `artifact` 增加字段：
    - `"standard": standard`
    - `"compliance": {"standard": standard, "verified": True, "conflicts": [...]}`（conflicts 来自 variant_planner summary）
2.4 `_build_detail_text` 头部标注：`## 执行标准：{standard}`（让 Markdown 报告首行即声明合规基准）。
2.5 回填 slots 时写入 `slots["_standard"] = standard`，与 quote_agent 保持一致。

### 步骤 3：前端 — 展示合规信息
**文件**：`frontend/src/views/chat/index.vue`

3.1 capacity_report artifact 卡片头部（`.rec-header` 同级或卡片顶部）展示：`执行标准：{{ art.standard || '国标' }}`。
3.2 若 `art.compliance?.conflicts?.length`，展示警示条（el-alert warning）列出冲突项。

### 步骤 4：验证
4.1 单元级：`load_power_tiers_from_db("美标")` 返回的功率档位不含国标档位（如无 7kW 国标，含 7.6/9.6 美标）；`load_power_tiers_from_db("国标")` 不含 7.6/9.6。
4.2 端到端（后端 TestClient 或 HTTP）：
    - 默认 query（不指定标准）→ capacity_report.standard == "国标"，功率档位为国标产品池。
    - 指定"美标"的 query → capacity_report.standard == "美标"，档位池只有美标产品。
    - 指定标准但该标准下无某档位 → compliance.conflicts 有记录，不编造。
4.3 持久化回归：生成方案 → 切会话 → 切回，capacity_report 卡片展示标准信息不丢失（复用已修复的 persist 链路）。
4.4 回归：quote 链路标准过滤行为不变（未改动 sku_matcher）。

## 依赖与考量
- `variant_planner` 改用 ORM 加载产品需引入 `Product` / `ProductSpec` / `extract_standard` / `AsyncSessionLocal`，注意与现有原生 SQL 的功率提取正则兼容（正则逻辑保留，只是数据源先按标准过滤）。
- 缓存分桶：现有 `_db_tiers_cache` 是模块级单例，改为 `dict[str, list]`（key 为 standard），避免不同标准请求互相污染。
- `standard_detector` 的 None → 国标兜底在 install_agent 入口统一处理，variant_planner 内部收到 None 时视为"不过滤"（全量），保持函数灵活性；但 install 入口保证传入的总是非空 canonical 值。
- 前端改动仅展示，不改变交互逻辑。

## 风险
- **DB 产品标准数据不完整**：若部分在售产品未维护"充电标准"spec 且名称不含美标/欧标字样，`extract_standard` 会默认国标。这是数据质量问题，非代码缺陷；计划通过"默认国标"兜底，不会编造。若发现欧标产品被误判国标，需补数据。
- **fallback 与 DB 不一致**：DB 可用时以 DB 为准（权威），fallback 仅在 DB 失败时兜底，且 fallback 已按标准标注，不会引入冲突档位。
- **缓存污染**：改为按 standard 分桶后规避；若仍担心，可在验证时观察不同标准连续请求的档位池。
- **容量公式不按标准**：已在设计决策中声明，若用户后续要求按标准条款调整容量计算，需扩展数据模型（输入标准条文），不在本次范围。
