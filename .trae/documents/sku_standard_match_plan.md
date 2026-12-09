# 智能助手 SKU 匹配 — 国标/欧标/美标标准体系 Implementation Plan

## 仓库调研结论

### 现有产品标准标识体系（已存在，但未被智能助手消费）

1. **标识提取权威函数**：[`app/api/v1/product.py`](file:///C:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/backend/app/api/v1/product.py) 中的 `_extract_standard(specs, name)`：
   - 优先取 `ProductSpec` 中 label 含"充电标准"的规格值；
   - 否则按产品名称推断：含"美标"→美标，含"欧标"→欧标；
   - 都未命中 → 默认"国标"。
2. **DB 实际分布**（已用脚本验证）：在售产品 **国标 26 / 欧标 24 / 美标 2**。spec 表中目前没有任何含"标准"的 label，全部靠名称推断，且推断结果准确（欧标样例 `AN-ACE1-T7K-W` 名称含"欧标"，美标 `AN-ACE1-US7K6-W` 名称含"美标"）。
3. **产品列表 API 已支持** `GET /product/list?standard=国标|欧标|美标` 筛选（内存过滤）。
4. **`seed_products.py`** 的 `PRODUCT_SEED` 字段顺序注释里有 `standard`，但**未实际写入 DB**（历史遗留），不构成数据依赖。

### 智能助手匹配链路（缺口所在）

- 匹配入口：[`quote_agent.py`](file:///C:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/backend/app/agent/agents/quote_agent.py) 的 3 条路径都调用 `match_products_with_recommend`：
  - `_auto_pick_best_and_quote`（auto_quote 单设备自动选款）
  - `_match_skus_from_slots`（slots 驱动，多组功率）
  - `_match_skus`（capacity_report 驱动）
- 核心匹配器：[`sku_matcher.py`](file:///C:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/backend/app/agent/services/sku_matcher.py)
  - `_load_catalog_by_skus` / `_load_catalog_by_power` / `_load_recommendations` 查产品时**完全不区分标准**；
  - 返回的 product dict **没有 `standard` 字段**，无法标注。
- 用户 query 解析：[`slot_parser.py`](file:///C:/Users/Administrator.DESKTOP-VH55UL7/Desktop/aoneng/aoneng-charging-pile/backend/app/agent/services/slot_parser.py) 的 `_extract_quote_slots` 只提取功率/类型/数量/SKU，**未识别用户的标准类型需求**。

### 调用方影响面

`match_products_with_recommend` 仅被 `quote_agent.py` 调用（3 处），`match_product` 仅被 sku_matcher 内部 `match_products` 调用。改函数签名（新增带默认值的 `standard` 参数）不破坏现有调用。

## 需求 → 实现映射

| 用户规则 | 实现点 |
|---------|--------|
| 1. 建立标准化标识体系，区分国标/欧标/美标属性标签 | 把 `_extract_standard` 下沉为数据层权威函数 `extract_standard`，sku_matcher 给每个产品 dict 补 `standard` 字段 |
| 2. 默认最高优先级匹配国标 | sku_matcher 所有查询默认 `standard="国标"` 过滤 |
| 3. 仅用户明确提出欧标/美标需求才切换 | 新增 `detect_standard_requirement(query)` 语义识别，仅明确命中才覆盖默认 |
| 4. 模糊需求兜底→国标 | 默认值即国标，识别为 None/歧义时回落国标 |
| 5. 匹配结果标注标准类型 | product dict 带 `standard`，quote_agent 的 detail_text / answer 中标注 |
| 6. 语义识别校验，避免歧义 | 严格关键词 + 标准代号白名单，否定/疑问语境不触发非国标 |

## 改动文件与模块

- **新增** `backend/app/models/db/product.py`：下沉模块级纯函数 `extract_standard(specs, name)`（从 api/v1/product.py 迁移，作为唯一权威）。
- **修改** `backend/app/api/v1/product.py`：`_extract_standard` 改为 `from app.models.db.product import extract_standard` 的薄包装（保持向后兼容，避免影响其他可能的引用）。
- **新增** `backend/app/agent/services/standard_detector.py`：`detect_standard_requirement(query) -> str`（国标/欧标/美标），严格语义识别。
- **修改** `backend/app/agent/services/sku_matcher.py`：
  - 所有 `_load_catalog_*` / `_load_recommendations` / `match_product` / `match_products_with_recommend` / `match_products` 新增 `standard: str = "国标"` 参数；
  - 候选加载后按 `extract_standard` 过滤；
  - 返回的每个 product dict 增加 `standard` 字段；
  - **显式 SKU 精确匹配分支不过滤 standard**（用户明确指定型号，尊重选择并标注真实标准）。
- **修改** `backend/app/agent/agents/quote_agent.py`：
  - `run()` 入口检测 standard，写入 `slots["standard"]`；
  - 3 处 `match_products_with_recommend` 调用透传 standard；
  - 构建 `detail_text` / `answer` 时标注每组产品的执行标准。

## 实现步骤（按依赖顺序）

1. **下沉权威标识函数**：在 `app/models/db/product.py` 新增 `extract_standard(specs, name)`；`app/api/v1/product.py` 改为 re-export 包装，验证产品 API 行为不变。
2. **新增标准需求识别器** `standard_detector.py`：
   - 欧标白名单：`欧标`、`欧规`、`欧盟标准`、`Type 2`/`Type2`、`IEC 62196`、`CEE 7`、`欧洲`（须与"桩/充电/标准/接口"语境共现，避免误触发）。
   - 美标白名单：`美标`、`美规`、`美国标准`、`J1772`/`J-1772`/`SAE J1772`、`CCS1`、`Type 1`/`Type1`、`NACS`、`北美`、`美国`（同上语境约束）。
   - 国标显式词：`国标`、`国规`、`GB/T`、`中国标准` → 显式返回国标（不改变默认，但用于标注"用户确认国标"）。
   - **歧义校验**：否定语境（`不要欧标`、`非美标`）不切换；疑问/咨询语境（`欧标是什么`、`美标参数`）不触发选型切换（仅当同时有选型/报价意图时才生效，由 quote_agent 在 quote 路径调用）。
   - 优先级：美标 = 欧标 > 国标显式；若同时出现欧标和美标 → 返回 None 并由 quote_agent 回落国标 + 在 answer 提示"检测到多个标准需求，已默认按国标匹配，请明确指定"。
   - 返回值为 canonical：`"国标" | "欧标" | "美标"`，无法判定或歧义 → `None`（quote_agent 当作国标）。
3. **改造 sku_matcher**：
   - `_load_catalog_by_skus(db, sku_list, standard="国标")`：查 DB 后批量取 specs → `extract_standard` 过滤（显式 SKU 路径调用方传 `standard=None` 表示不过滤，见步骤 4）；返回 dict 加 `standard`。
   - `_load_catalog_by_power(db, kw, category, standard="国标")`：同上过滤。
   - `_load_recommendations(..., standard="国标")`：同上过滤。
   - `match_product(item, standard="国标")` / `match_products_with_recommend(items, standard="国标")` / `match_products(items, standard="国标")`：透传。
   - 过滤后若结果为空：不回退到其他标准（保持优先级语义），返回空 → quote_agent 提示"未找到该标准下的匹配产品"。
4. **贯通 quote_agent**：
   - `run()` 顶部：`std = detect_standard_requirement(query) or "国标"`；若检测到多标准冲突，记录提示文案。
   - 3 处 matcher 调用：传 `standard=std`。
   - **显式 SKU 路径**（`_extract_explicit_skus` → `_calc_quote`）：不过滤，在报价明细标注每个 SKU 的真实 standard（从 DB 查时补 `standard`）。
   - `_match_skus_from_slots` / `_match_skus` 的 `detail_text`：在每组标题后追加 `（执行标准：国标）`；recommendations 每项已有 `standard` 字段供前端展示。
   - answer 中：若 std != "国标"，开头标注"已按您指定的【欧标/美标】匹配产品"；若歧义回落，提示"未明确指定标准，已默认按国标匹配"。
5. **前端可选增强**（本次不强制，仅后端字段就绪）：`recommendations` 每项已带 `standard`，前端卡片可渲染"国标/欧标/美标"标签。本次后端先保证字段输出。

## 依赖与注意事项

- `extract_standard` 下沉后，`api/v1/product.py` 与 `sku_matcher.py` 共用同一逻辑，避免标准判定漂移。
- `standard` 过滤在**候选加载后内存过滤**（与现有 `_load_catalog_by_power` 功率精确匹配的做法一致），因为 standard 来自 specs/名称，无法直接 SQL 化。性能：候选集已按 category/status 预过滤，量级小（≤50 条），可接受。
- 显式 SKU 精确匹配保留"尊重用户选择"原则：用户给了具体型号就按型号走，不强制标准过滤，但会标注真实标准。这与需求 2（"无特殊指令时优先国标"）不冲突——给具体 SKU 属于"特殊指令/明确选型"。
- 不改动 DB schema、不补 spec 数据：现有名称推断已覆盖全部在售产品且准确。若后续产品命名不规范，再补"充电标准"spec（`extract_standard` 已优先支持）。

## 验证

1. **单元级**：用 `.venv` python 调用 `detect_standard_requirement` 覆盖用例：
   - `"10台120kW直流桩报价"` → 国标
   - `"要欧标7kW交流桩"` → 欧标
   - `"美标 J1772 充电桩"` → 美标
   - `"欧标是什么意思"` → None（咨询语境，quote 路径回落国标）
   - `"不要美标，要普通的"` → None/国标（否定不触发）
   - `"欧标和美标都要"` → None（冲突回落国标）
2. **匹配级**：调用 `match_products_with_recommend([{"sku":"7kW","category_hint":"AC"}], standard="欧标")`，确认只返回欧标 7kW 产品（如 `AN-ACE1-T7K-W`），且每项带 `standard="欧标"`；`standard="国标"` 返回国标款；`standard="美标"` 返回美标款。
3. **端到端**：重启服务，通过对话触发：
   - "给我报 10 台 7kW 交流桩" → 明细标注国标；
   - "我要欧标 7kW 交流桩，10 台报价" → 匹配欧标产品并标注；
   - 观察日志无报错。
4. **回归**：产品列表 API `/product/list?standard=欧标` 行为不变；现有 quote 流程不因新增参数报错。

## 风险与处置

- **风险 1：名称推断漏判**（某欧标产品名称不含"欧标"）→ 已验证 52 款在售产品分布与名称一致；`extract_standard` 优先读 spec"充电标准"，未来补 spec 即可修正，无需改代码。
- **风险 2：语义识别误触发**（如"美国客户"被当成美标需求）→ 白名单要求标准词与"桩/充电/标准/接口/报价"语境共现，纯场景词不触发；并在 quote 路径才生效。
- **风险 3：改签名影响其他调用方** → 已确认 `match_products_with_recommend` 仅 quote_agent 调用，新参数带默认值，向后兼容。
- **风险 4：过滤后无结果导致流程卡住** → quote_agent 对空结果已有"未找到匹配产品"兜底文案，本次补充"指定标准下未找到"提示。
