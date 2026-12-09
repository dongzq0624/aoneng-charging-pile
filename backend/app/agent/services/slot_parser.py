"""槽位/意图/客户名/订单号 提取 — 从 graph.py 拆件而来，节点共享。

所有函数保持 graph.py 原版签名和返回值，零业务逻辑改动。
节点 import 这个模块即可，graph.py 后续也会改为 re-export 以保持向后兼容。
"""
from __future__ import annotations

import re
from typing import Any
import logging

logger = logging.getLogger("aoneng.agent.slot_parser")

# prompt_key 和 DB prompt 表对应，早期灰度 用独立 key
_LLM_INTENT_WITH_HISTORY_PROMPT_KEY = "intent_with_history"

# LLM 合法意图标签（严格 4 种 canonical，prompt 里只枚举这 4 种）
_VALID_INTENTS = frozenset({
    "knowledge_qa", "install", "quote", "install_then_quote",
})

# 槽位追问关键词（route_slots 里也用了同一套，这里简化版）
_CLARIFY_HINTS = ("请告诉我", "请提供", "请确认", "请问", "还需要", "缺少", "需要提供", "请选择")
_SLOT_NAMES = (
    "车位", "变压器", "kVA", "KVA", "容量", "功率", "kW", "KW", "客户",
    "设备", "品牌", "桩型", "数量", "方案", "报价", "项目",
)

def _semantic_compact_history(
    history: list[dict] | None,
    active_intent: str = "",
    last_missing_slots: list[str] | None = None,
) -> str:
    """语义抽取压缩（当前版本增强 优化，替代 _truncate_history_for_llm）。

    只给 LLM 意图分类器看最有用的信息：
      ① 上一轮 intent（从 state.active_intent 拿，不是反向搜 messages）
      ② 上一轮 agent 是否在追槽位？追什么槽位？
      ③ 最近 2 轮用户说了什么（纯 user query，50 字截断）
    预期输出 ≤ 300 chars / ≤ 75 tokens。
    """
    if not history and not active_intent:
        return "（无历史对话）"

    parts: list[str] = []

 # ① 上一轮 intent（结构化字段，比反向搜 messages 准）
    if active_intent:
        parts.append(f"上一轮意图: {active_intent}")

 # ② 上一轮 agent 追问槽位
    missing = last_missing_slots or []
    if missing:
        parts.append(f"上一轮Agent在追问槽位: {'/'.join(missing)}")
    else:
 # 从 history 最后一条 assistant 消息尝试识别
        last_ai_content = ""
        for m in reversed(history or []):
            if m.get("role") == "assistant":
                last_ai_content = str(m.get("content", ""))
                break
        if last_ai_content and any(h in last_ai_content for h in _CLARIFY_HINTS):
            matched = [s for s in _SLOT_NAMES if s in last_ai_content]
            parts.append(
                f"上一轮Agent在追问槽位: {'/'.join(matched) if matched else '未指定'}"
            )

 # ③ 最近 2 轮用户说了什么
    user_queries = [
        str(m.get("content", "")) for m in (history or []) if m.get("role") == "user"
    ]
    recent = user_queries[-2:]
    if recent:
        parts.append("最近用户说:")
        for i, q in enumerate(reversed(recent)):
            stripped = q.strip()
            if len(stripped) > 50:
                stripped = stripped[:50] + "..."
            parts.append(f"  [{i}轮前] {stripped}")

    result = "\n".join(parts)
    if len(result) > 500:
        result = result[-500:]
    return result

def _light_fast_rule(query: str) -> str | None:
    """仅在 LLM 低置信度时的兜底，按严格 4 种 canonical intent 分类。

    优先级（从上到下依次检查，第一个命中即返回）：
      1. 已知型号数量 + 报价词 → quote（优先级最高！不需要先算容量）
      2. 容量评估词 + 报价词 → install_then_quote
      3. 只有容量评估词 → install
      4. 只有方案规划词 → install_then_quote（但有已知数量时走 1）
      5. 只有报价词 → quote
      6. 都不命中 → None
    """
    import re
    q = query.lower()
    _quote_terms = ("报价", "多少钱", "价格", "询价", "报价单", "报个价", "费用")
    _install_terms = ("kva", "变压器", "能装", "装几台", "装多少", "容量")
    _variant_terms = ("方案", "多套", "对比", "设计", "配置", "规划", "选型", "车位")

    has_quote = any(t in q for t in _quote_terms)
    has_install = any(t in q for t in _install_terms)
    has_variant = any(t in q for t in _variant_terms)

    # ★ 已知型号数量检测（关键！用户说了具体台数 → quote 优先）
    # 匹配 "10台"、"10 台"、"2台"、"2 台"、"几套" 等
    _has_known_qty = bool(re.search(r"\d+\s*台|\d+\s*套", query))
    # 也检测功率/型号词（辅助判断是不是已知型号）
    _has_device_spec = bool(re.search(r"\d+\s*(kw|kwh)|直流桩|交流桩|aev|型号|kw", q))

    # 1️⃣ 已知型号数量 + 报价词 → quote（最高优先级！不需要容量评估）
    if _has_known_qty and has_quote and not has_install:
        return "quote"
    if _has_known_qty and _has_device_spec and has_quote:
        return "quote"

    # 2️⃣ 容量评估词 + 报价词 → install_then_quote
    if has_install and has_quote:
        return "install_then_quote"

    # 3️⃣ 纯容量评估 → install（无报价词）
    if has_install and not has_quote:
        return "install"

    # 5️⃣ 方案规划词（有车位/小区场景，但**没报价词**）→ install（纯规划，不调 quote_agent）
    if has_variant and not has_quote:
        return "install"

    # 6️⃣ 方案规划词 + 报价词 → install_then_quote
    if has_variant and has_quote:
        return "install_then_quote"

    # 7️⃣ 纯报价（已知 SKU/型号，无容量评估词）
    if has_quote and not has_install and not has_variant:
        return "quote"

    return None


# —— canonical intent 归一化（严格 4 种，零容错）——
# LLM prompt 只枚举这 4 种，normalize 只做自映射 + 非 canonical 降级
_NORMALIZE_MAP: dict[str, str] = {
    "knowledge_qa": "knowledge_qa",
    "install": "install",
    "quote": "quote",
    "install_then_quote": "install_then_quote",
}
_CANONICAL_INTENTS = _VALID_INTENTS  # 直接引用，不再双定义


def normalize_intent(raw: str) -> str:
    """严格 4 种 intent 归一化 —— 非 canonical 值一律降级 knowledge_qa（零容错）。

    canonical: knowledge_qa | install | quote | install_then_quote
    """
    if not raw:
        return "knowledge_qa"
    v = raw.strip()
    if v in _VALID_INTENTS:
        return v
    # ★ 零容错：不做静默语义归并（"install_eval"→"install" 这种），直接降级
    logger.warning("normalize_intent 收到非 canonical 值=%s，降级 knowledge_qa", raw)
    return "knowledge_qa"

async def llm_intent_classify_with_history(
    query: str,
    history: list[dict] | None = None,
    active_intent: str = "",
    last_missing_slots: list[str] | None = None,
) -> dict:
    """LLM 带记忆的意图分类（当前版本增强: 语义抽取压缩）。

    Returns:
        dict: {"intent": str, "confidence": float, "is_slot_fill": bool, "reason": str}
    """
    fallback_result = {"intent": "unknown", "confidence": 0.0, "is_slot_fill": False, "reason": "fallback"}

    try:
        from app.core.database import AsyncSessionLocal
        from app.llm.prompt_manager import get_prompt
        from app.llm.langchain_llm import langchain_chat_with_fallback
        import json

 # 当前版本增强: 语义抽取压缩（替代时间窗口截断）
        context_text = _semantic_compact_history(
            history, active_intent=active_intent, last_missing_slots=last_missing_slots,
        )

        async with AsyncSessionLocal() as db:
            prompt_template = await get_prompt(_LLM_INTENT_WITH_HISTORY_PROMPT_KEY, db)
            if not prompt_template:
                logger.warning("[llm_intent_with_history] prompt_key=%s 不存在，fallback", _LLM_INTENT_WITH_HISTORY_PROMPT_KEY)
                prompt_template = _HARDCODED_INTENT_WITH_HISTORY_PROMPT

        formatted = prompt_template.format(context=context_text, query=query)
        raw = await langchain_chat_with_fallback(
            messages=[{"role": "user", "content": formatted}],
            temperature=0.0, max_tokens=200,
        )
        text = raw.strip()
 # 尝试 JSON 解析（LLM 可能包 ```json ... ```）
        json_start = text.find("{")
        json_end = text.rfind("}") + 1
        if 0 <= json_start < json_end:
            text = text[json_start:json_end]
        parsed = json.loads(text)
        intent = parsed.get("intent", "unknown")
        confidence = float(parsed.get("confidence", 0.0))
        is_slot_fill = bool(parsed.get("is_slot_fill", False))
        reason = str(parsed.get("reason", ""))
        if intent not in _VALID_INTENTS:
            logger.warning("[llm_intent_with_history] LLM 返回无效 intent=%s", intent)
            intent = "unknown"
        logger.info(
            "[llm_intent_with_history] intent=%s conf=%.2f slot_fill=%s reason=%s",
            intent, confidence, is_slot_fill, reason[:80],
        )
        return {"intent": intent, "confidence": confidence, "is_slot_fill": is_slot_fill, "reason": reason}
    except Exception as exc:  # noqa: BLE001
        logger.warning("[llm_intent_with_history] error_type=%s fallback", type(exc).__name__)
        return fallback_result

# Hardcoded prompt — DB 里 intent_with_history prompt 存在时会覆盖
_HARDCODED_INTENT_WITH_HISTORY_PROMPT = """你是充电桩业务的意图分类器。根据对话历史和当前用户输入，判断用户意图。

## 可用意图标签（严格 4 种，只输出这 4 种！）
- knowledge_qa: 知识问答（参数、规格、故障、安装要求、技术说明、功能、使用方法）
- install: 容量评估（算能装多少台、安装条件判定、变压器能否装下）
- quote: 已知型号数量 → 直接报价（用户已经告诉了你具体型号和数量，不需要先算容量）
- install_then_quote: 组合意图 —— 先算容量/规划方案，再报价（用户没有型号，或同时问"能装多少"+"报价"）

## 判断规则（重要！按优先级从上到下执行）
1. **先看 history 最后 2 轮**：
   - 如果 agent 上一轮在追问槽位（"请告诉我车位"、"请提供变压器容量"）
   - 当前 query 是纯补参数（"120kW"、"50个车位"、"10000kVA"、"商场"）
   → is_slot_fill=true, intent=history 里 agent 追问对应的 intent

2. **独立知识问句优先**（即使 history 里有 install 追问）：
   - markers: 参数/规格/额定/故障/怎么/如何/是什么/要求/条件/标准/规范/原因/接地/压降/距离/保护/功能
   - 只要命中 marker 且没有明确的安装/报价 blocker → knowledge_qa, is_slot_fill=false

3. **history 为空** → 只看当前 query 字面语义

4. **quote vs install_then_quote 边界（关键！区分这两种）**：
   ✅ quote（已知型号数量 + 报价词，无容量评估词）：
     - 用户已经说了具体型号和数量："10台120kW直流桩"、"AEV-7K 2台"
     - 或者明确说"生成报价方案"、"出报价单"、"给我报价"（不需要先算能装多少）
     - 同时没有容量评估词（"能装多少"、"装几台"、"变压器 KVA"、"车位"）
   
   ✅ install_then_quote（必须有"报价/价格/多少钱"明确表达报价意图）：
     - 容量评估词 + 报价词（同时出现）
     - "规划方案并报价"、"设计方案多少钱"（方案 + 报价词）
     - 单纯的"方案规划词"（"规划"、"设计方案"、"多套对比"、"配置方案"、"选型"）**≠ install_then_quote**！
     
5. **install（纯容量评估 / 纯方案规划，没有报价词）**：
   - 有容量评估词，没有报价词 → install
   - 有方案规划词（"方案"、"对比"、"规划"、"设计"、"配置"），**没有报价词** → install
   - "变压器2000kVA能装多少台直流桩" ← install ✅
   - "小区20个车位、630kVA变压器可以装多少台7kW交流桩" ← install ✅
   - "小区40个车位、1250kVA独立变压器，生成多套配置方案对比" ← install ✅
   - "帮我规划充电方案" ← install ✅（没报价词 = 纯规划）

## 反例（非常重要，不要误判！）
❌ 以下都是 quote（已知型号数量，不需要先算容量）：
- "帮我生成一份10台120kW直流桩报价方案" ← 已知10台+120kW，→ quote
- "10台120kW直流桩报价多少钱" ← 已知数量型号 → quote
- "出一份 5 台 7kW 交流桩报价单" ← 已知数量型号 → quote
- "AEV-7K 2台报价" ← 已知 SKU → quote

❌ 以下才是 install_then_quote（需要先算容量/规划，**且明确说了报价**）：
- "商场里10000kVA变压器，可以装多少台120kW直流桩，给我报个价" ← 有报价词 → install_then_quote
- "80 个车位帮我规划方案并报价" ← 有报价词 → install_then_quote
- "能装多少台，多少钱" ← 有报价词 → install_then_quote

❌ 以下是 install（纯方案规划 / 纯容量评估，**没有报价词**）：
- "小区 40 个车位、1250kVA 独立变压器，生成多套配置方案对比" ← 纯方案规划 → install ✅
- "小区20个车位、630kVA变压器可以装多少台7kW交流桩" ← 纯容量 → install ✅
- "帮我规划充电方案" ← 纯规划 → install ✅
- "变压器2000kVA能装几台直流桩" ← 纯容量 → install ✅

## 输出要求：严格输出 JSON，不要其他文字
{{"intent": "xxx", "confidence": 0.95, "is_slot_fill": false, "reason": "一句话说明判断依据"}}

## 历史上下文（已压缩）
{context}

## 当前用户输入
{query}"""

def clarification_context(mode: str, query: str, history: list[dict]) -> str:
    """只在上一轮明确追问当前能力的缺参时，沿用最近一条用户输入补齐槽位。

    修复（2026-12-04）: 增加 variant_plans 场景的追问识别和 context 合并，
    确保用户补充车位/kVA 等参数时，query 会自动拼接上一轮完整描述。
    """
    if not history or history[-1].get("role") != "assistant":
        return query

    prompt = str(history[-1].get("content") or "")
    if mode == "order_query":
        is_clarifying = any(x in prompt for x in ("订单号", "施工单号"))
    elif mode in ("quote",):
        is_clarifying = any(x in prompt for x in (
            "请问", "没能完全识别", "还需要补充", "请补充",
            "客户名称", "报价单必填", "SKU", "型号",
        ))
    elif mode in ("install", "install_then_quote"):
        is_clarifying = any(x in prompt for x in (
            "电表容量", "安装条件", "车位", "充电车位", "物业", "接地", "许可",
            "变压器容量", "kVA", "固定负荷", "桩功率", "独立专用", "共用变压器",
            "请告诉我", "请提供",
        ))
    elif mode == "variant_plans":
 # variant_plans 专属追问关键词（槽位缺失 → 追问）
        is_clarifying = any(x in prompt for x in (
            "车位", "充电车位", "桩位", "充电位",
            "变压器容量", "kVA", "变压器",
            "独立专用", "共用变压器",
            "固定负荷", "Pother",
            "请告诉我", "请提供",
        ))
    else:
        is_clarifying = "请补充以下信息" in prompt
    if not is_clarifying:
        return query

    previous_user = next(
        (str(item.get("content") or "") for item in reversed(history[:-1]) if item.get("role") == "user"),
        "",
    )
    return f"{previous_user}\n{query}" if previous_user else query

# ============================================================================
# 订单号提取
# ============================================================================

def extract_order_number(query: str) -> str | None:
    """仅从订单查询文本中提取显式编号，不将缺号请求送入 mock 查询。

    修复（重构时发现）：原 regex 用 \b 词边界，中英混合文本里中文不是 word char，
    导致 "订单BJ20261119001" 无法匹配（"单" 和 "B" 之间没有 \b）。
    改用非贪婪匹配首尾 + 最小长度约束，兼容中英混合场景。
    """
    match = re.search(
        r"[A-Za-z]{1,6}\d{6,}(?![A-Za-z])"
        r"|[A-Za-z]{1,6}(?:[-_][A-Za-z0-9]{2,}){1,4}"
        r"|(?<![A-Za-z0-9])\d{8,}(?![A-Za-z0-9])",
        query,
    )
    return match.group(0) if match else None

# ============================================================================
# 槽位提取主入口
# ============================================================================

# 变压器类型分类规则（确定性 regex，从上到下命中即返回）
_TRANSFORMER_TYPE_RULES: list[tuple[str, tuple[str, ...]]] = [
 # dedicated — 充电桩独立专用（用户明确说独立/专用/专供/自建变压器）
    ("dedicated", (
        r"(?:充电桩|充电设施|充电机).{0,4}(?:独立|专用|专供|专属|自建|单独).{0,4}(?:变压器|变)",
        r"(?:独立|专用|专供|专属|自建|单独).{0,4}(?:变压器|变).{0,4}(?:充电桩|充电设施|充电机)",
        r"(?:专用|专供|专属).{0,4}(?:变压器|变)",
        r"(?:仅|只|专供).{0,4}(?:充电桩|充电).{0,4}(?:使用|用).{0,4}(?:变压器|变)",
    )),
 # shared_residential — 小区共用
    ("shared_residential", (
        r"(?:小区|住宅|业主|物业).{0,4}(?:共用|公用|共有|现有|已有).{0,4}(?:变压器|变)",
        r"(?:共用|公用|共有).{0,4}(?:变压器|变).{0,8}(?:小区|住宅|业主)",
    )),
 # shared_commercial — 商场/商业体共用
    ("shared_commercial", (
        r"(?:商场|超市|购物中心|综合体|写字楼|办公楼|商业).{0,4}(?:共用|公用|共有|现有).{0,4}(?:变压器|变)",
        r"(?:共用|公用|共有).{0,4}(?:变压器|变).{0,8}(?:商场|超市|购物中心|写字楼)",
    )),
 # shared_public_station — 公共充电站共用
    ("shared_public_station", (
        r"(?:公共充电|快充站|充电站|换电站).{0,4}(?:共用|公用|现有|已有).{0,4}(?:变压器|变)",
        r"(?:共用|公用|现有).{0,4}(?:变压器|变).{0,8}(?:公共充电|快充站|充电站)",
    )),
]

def _classify_transformer_type(query: str, scenario: str = "") -> str:
    """确定性分类变压器类型。

    新规则（2026-12-04 优化）：
      ✅ 默认 dedicated — 除非用户明确给了固定负荷值，才判定为 shared
      ✅ 用户 query 里提了 "固定负荷 / 已有负荷 / 负载 / Pother" 这类词 → shared
      ✅ 用户明确说 "独立专用 / 专供 / 专属 / 自建变压器" → dedicated
      ✅ 用户明确说 "共用 / 公用 / 现有变压器" → shared_unknown

    返回值：
      dedicated              — 默认（Pother=0，不追问）
      shared_residential     — 用户给了 Pother + 提到小区
      shared_commercial      — 用户给了 Pother + 提到商场
      shared_public_station  — 用户给了 Pother + 提到充电站
      shared_unknown         — 用户说"共用"但没说哪类 + 给了 Pother
      unknown                — 没提到变压器（纯电表场景）
    """
    import re
    q = str(query)

 # ── Step 1: 用户明确说了独立专用 → dedicated（最高优先级） ──
    if re.search(r"(?:充电桩|充电|充电机?|我们)?\s*(?:独立|专供|专属|自建|单独)\s*(?:专用)?\s*变压器", q):
        return "dedicated"
    if re.search(r"(?:独立|专供|专属|自建).{0,4}(?:专用)?变压器", q) and "充电桩" in q:
        return "dedicated"

 # ── Step 2: 用户明确说了共用（但没给 Pother）→ dedicated（因为默认独立） ──
 # 这一条是关键反转：以前看到"共用/现有"就判定 shared_unknown 强制追问
 # 现在规则是"没给 Pother 就当独立专用"
 # 只有用户既说了共用又给了 Pother，才算共用

 # ── Step 3: 关键词表精确匹配（只在用户**同时给了固定负荷值**时生效） ──
    has_pother_keyword = bool(re.search(
        r"(?:固定|已有|现有|存量).{0,4}(?:负荷|负载)|Pother|固定负荷|已有负荷|现有负荷",
        q, re.IGNORECASE,
    ))

    if has_pother_keyword:
 # 用户给了 Pother + 场景关键词 → 精确分类
        for ttype, patterns in _TRANSFORMER_TYPE_RULES:
            for pat in patterns:
                if re.search(pat, q, re.IGNORECASE):
                    return ttype

 # 有 Pother 但没场景关键词 → 按场景推断 shared 类型
        if "小区" in q or scenario == "residential":
            return "shared_residential"
        if any(x in q for x in ("商场", "超市", "购物中心", "写字楼", "商业")):
            return "shared_commercial"
        if any(x in q for x in ("充电站", "快充站", "换电站", "公共充电")):
            return "shared_public_station"

 # 有 Pother + 明确说了共用
        if re.search(r"(共用|公用|共有|现有|已有)", q):
            return "shared_unknown"

 # 有 Pother 但啥都没说 → dedicated（用户给了 Pother 但没说共用，可能是先估着）
        return "dedicated"

 # ── Step 4: 没有任何变压器关键词 → unknown（走电表判定） ──
    if not re.search(r"变压器|kVA|KVA", q):
        return "unknown"

 # ── Step 5: 兜底 — 说了变压器/kVA 但没给 Pother + 没说独立/共用 → 默认 dedicated ──
 # 以前是 shared_unknown 强制追问，现在改成默认独立
    return "dedicated"

def _is_shared_transformer(ttype: str) -> bool:
    """shared 类 = 必填 Pother；dedicated/unknown = 不强求。"""
    return ttype in (
        "shared_residential", "shared_commercial",
        "shared_public_station", "shared_unknown",
    )

def extract_tool_slots(intent: str, query: str) -> dict[str, Any]:
    """从当前明确选择的能力消息提取保守、可验证的结构化参数。"""
    if intent == "quote_batch":
        return _extract_batch_slots(query)
    if intent == "quote_history":
        return _extract_history_slots(query)
    if intent == "quote_modify":
        return _extract_modify_slots(query)

    if intent == "quote":
        return _extract_quote_slots(query)

 # install_eval — meter_capacity_kw 必须从 kVA 变压器容量提取，不能用 kW（kW 是桩功率）
 # 优先用 extract_transformer_kva 的严格逻辑，兜底宽松一点的 kVA regex
    meter_kva = extract_transformer_kva(query)
    if meter_kva is None:
        meter = re.search(r"(\d{2,4})\s*(?:k?VA|变压器)", query, re.IGNORECASE)
        meter_kva = int(meter.group(1)) if meter else None
 # 纯电表场景：单相 80A / 三相 100A → 估算 kW
    if meter_kva is None:
        single_phase = re.search(r"单相\s*(\d+)\s*A", query)
        three_phase = re.search(r"三相\s*(\d+)\s*A", query)
        if three_phase:
            meter_kva = int(three_phase.group(1)) * 0.38 * 0.95  # 三相 A × 380V × 0.95PF ≈ kW
        elif single_phase:
            meter_kva = int(single_phase.group(1)) * 0.22 * 0.95  # 单相 A × 220V × 0.95PF ≈ kW
    parking_type = None
    if any(word in query for word in ("固定车位", "租赁车位", "自有车位")):
        parking_type = "fixed" if "固定车位" in query or "自有车位" in query else "rented_fixed"
    property_permit = _yes_no_value(query, ("物业许可", "物业同意", "物业批准"))
    grounding = _yes_no_value(query, ("可靠接地", "接地条件"))

 # ✨ 新增：变压器类型 + Pother 固定负荷
    transformer_type = _classify_transformer_type(query, scenario=extract_scenario(query))
    Pother = None
 # 识别用户给的固定负荷
    m = re.search(
        r"(?:固定|已有|现有|存量|其他).{0,4}(?:负荷|负载|功率|用电)\D{0,6}(\d+)\s*kW",
        query, re.IGNORECASE,
    )
    if not m:
        m = re.search(r"(?:固定|已有|现有).{0,6}(\d+)\s*kW", query, re.IGNORECASE)
    if not m:
        m = re.search(r"P\s*other?\s*[=:：]\s*(\d+)", query, re.IGNORECASE)
    if m:
        Pother = float(m.group(1))

    return {
        "meter_capacity_kw": float(meter_kva) if meter_kva is not None else None,
        "parking_type": parking_type,
        "has_property_permit": property_permit,
        "has_grounding": grounding,
        "transformer_type": transformer_type,
        "Pother": Pother,
    }

# 真实 SKU 编码正则（与 sku_matcher._extract_kw 保持一致）
# 匹配 AN-ACE1-H7K-W / ANDC1-120HP2 / ANDCE1-120K 等；纯功率串 "120kW" 不会命中
_EXPLICIT_SKU_RE = re.compile(r"\b([A]{1,3}[A-Z]+\d*[-\w]+)\b", re.IGNORECASE)

def query_has_explicit_sku(query: str) -> bool:
    """当前 query 是否包含明确的产品 SKU 选型（而非功率/方案描述）。

    用于协作路径判定：variant_plans 注入只应发生在"用户选方案后首次要推荐"阶段；
    一旦用户已在当前轮明确选了具体 SKU 型号，必须尊重用户选择，禁止再用方案功率覆盖。
    """
    if not query:
        return False
    try:
        rp = extract_tool_slots("quote", query).get("raw_products") or []
    except Exception:  # noqa: BLE001
        rp = []
    for p in rp:
        sku = str(p.get("sku") or "")
        if sku and _EXPLICIT_SKU_RE.search(sku.upper()):
            return True
    return False

def extract_install_devices(query: str) -> list[dict]:
    """从 query 提取所有"桩功率 + 类型"对，供 install_then_quote 做多设备容量评估。

    返回按出现顺序去重的列表：[{power_kw, category_hint, device_type}, ...]
    category 判定：窗口内 交流/慢充/AC → AC；直流/快充/超充/DC → DC；
                 无标注则按功率推断：≥30kW → DC（快充），否则 → AC（慢充）。
    自动排除"固定负荷 5000kW"、"变压器 10000kW"等非桩功率语境。
    """
    if not query:
        return []
    devices: list[dict] = []
    seen: set[tuple[int, str]] = set()
 # (?<!\d) 防止匹配到 4 位数负荷（如 5000kW）内部的子串
    for m in re.finditer(r"(?<!\d)(\d{1,3})\s*(?:kW|千瓦)", query, re.IGNORECASE):
        kw = int(m.group(1))
        start = max(0, m.start() - 10)
        excl_window = query[start:m.end() + 10]
 # 排除固定负荷 / 已有负荷 / 变压器容量语境
        if re.search(r"(?:固定|已有|现有|存量|其他).{0,8}(?:负荷|负载|功率|用电)", excl_window):
            continue
        if "变压器" in excl_window or "变电" in excl_window or "kVA" in excl_window.upper():
            continue
 # 类别判定：只看 kW 紧邻的窄窗口（后 6 字优先，再看前 6 字），
 # 避免 "7kW交流桩和120kW直流桩" 里 120kW 吃到前一个设备的"交流"
        after = query[m.end():m.end() + 6]
        before = query[max(0, m.start() - 6):m.start()]
        cat = None
        for ctx in (after, before):
            if re.search(r"交流|慢充|AC", ctx, re.IGNORECASE):
                cat = "AC"
                break
            if re.search(r"直流|快充|超充|DC", ctx, re.IGNORECASE):
                cat = "DC"
                break
        if cat is None:
            cat = "DC" if kw >= 30 else "AC"
        key = (kw, cat)
        if key in seen:
            continue
        seen.add(key)
        type_label = "交流" if cat == "AC" else "直流"
        devices.append({
            "power_kw": kw,
            "category_hint": cat,
            "device_type": f"{kw}kW{type_label}桩",
        })
    return devices

def _yes_no_value(query: str, phrases: tuple[str, ...]) -> bool | None:
    negative_phrases = (
        "没有物业许可", "物业未许可", "物业不许可", "物业未批准", "物业不批准",
        "物业不同意", "物业不允许", "没有可靠接地", "无可靠接地", "不可靠接地",
        "不具备可靠接地", "没有接地条件", "无接地条件", "不具备接地条件",
    )
    if any(phrase in query for phrase in negative_phrases):
        return False
    for phrase in phrases:
        if phrase in query:
            return True
    return None

# ---- quote 场景 ----

_CATEGORY_PREFIX = {
    "直流": "直流桩", "交流": "交流桩",
 # ★ category 已更新为 5 类：交流桩 / 直流桩 / 大功率柔性群充 / 移动充储机器人 / 智慧储充车
    "超充": "大功率柔性群充", "液冷": "大功率柔性群充", "风冷": "大功率柔性群充",
    "群充": "大功率柔性群充", "柔性群充": "大功率柔性群充",
    "分体": "大功率柔性群充", "一体式": "直流桩", "一体": "直流桩",
    "壁挂": "交流桩", "立柱": "直流桩", "落地": "交流桩",
    "便携": "直流桩", "移动": "直流桩",
    "储充": "智慧储充车", "智慧储充": "智慧储充车",
    "充储": "移动充储机器人", "充储机器人": "移动充储机器人",
    "桩": "充电桩", "充电机": "充电桩",
}

def _extract_quote_slots(query: str) -> dict[str, Any]:
    raw_products: list[dict] = []

 # 模式 0: 功率描述（qty 与 kW 之间可能被 category 隔开）
    _kw_re = re.compile(
        r"(?:(\d+)\s*(?:台|套|个)\s*)?([\u4e00-\u9fa5A-Za-z]*?)(\d{1,5})\s*(?:K?W|千瓦)",
        re.IGNORECASE,
    )
    for m in _kw_re.finditer(query):
        qty = int(m.group(1)) if m.group(1) else 1
        cat_captured = m.group(2) or ""
        kw = int(m.group(3))
        cat_hint = None
        for prefix, cat in _CATEGORY_PREFIX.items():
            if prefix in cat_captured:
                cat_hint = cat; break
        if cat_hint is None:
            after_immediate = query[m.end():]
            for prefix, cat in _CATEGORY_PREFIX.items():
                if after_immediate.startswith(prefix):
                    cat_hint = cat; break
        if cat_hint is None:
            before_raw = query[:m.start()].rstrip()
            for prefix, cat in _CATEGORY_PREFIX.items():
                if before_raw.endswith(prefix):
                    cat_hint = cat; break
        raw_products.append({"sku": f"{kw}kW", "qty": qty, "category_hint": cat_hint})

 # 模式 1: "ANDC1-C640 × 2" / "*2" / "x2"（注意不含大写 X — SKU 编码常有）
    for m in re.finditer(r"([A-Z]{1,3}[-\w]+)\s*[×x*]\s*(\d+)", query):
        sku = m.group(1).upper()
        if len(sku) < 6:
            continue
        already = any(sku == str(p.get("sku")) for p in raw_products)
        if not already:
            raw_products.append({"sku": sku, "qty": int(m.group(2))})

 # 模式 2: "2台 ANDC1-C640"
    for m in re.finditer(r"(?:(\d+)\s*(?:台|套|个))?\s*([A-Z]{1,3}[A-Z0-9-]{5,})", query):
        sku = m.group(2).upper()
        if sku in ("KW", "W", "K"):
            continue
        already = any(sku == str(p.get("sku")) for p in raw_products)
        if not already:
            qty = int(m.group(1)) if m.group(1) else 1
            raw_products.append({"sku": sku, "qty": qty})

 # 兜底：单 SKU
    model = re.search(r"\b([A-Z]{1,3}[-\w]+)\b", query)
    quantity = re.search(r"(?:数量\s*)?(\d+)\s*(?:台|套|个|$)", query)
    product_model = model.group(1).upper() if model else None
    qty = int(quantity.group(1)) if quantity else None
    if product_model and not raw_products:
        raw_products.append({"sku": product_model, "qty": qty or 1})

 # 兜底 2: 纯产品类别关键词（没 SKU 也没 kW 数字，但有 "直流桩"/"大功率柔性群充" 等）
    if not raw_products:
        _PRODUCT_CATEGORY_HINTS = [
 # ★ 与 DB 5 类 category 对齐
            ("大功率柔性群充", "大功率柔性群充"), ("超充桩", "大功率柔性群充"), ("超充", "大功率柔性群充"),
            ("群充", "大功率柔性群充"), ("液冷", "大功率柔性群充"), ("风冷", "大功率柔性群充"),
            ("直流桩", "直流桩"), ("直流充", "直流桩"), ("分体", "大功率柔性群充"),
            ("交流桩", "交流桩"), ("交流充", "交流桩"),
            ("智慧储充车", "智慧储充车"), ("储充系统", "智慧储充车"), ("储充", "智慧储充车"),
            ("移动充储机器人", "移动充储机器人"), ("充储机器人", "移动充储机器人"),
            ("便携", "直流桩"), ("壁挂", "交流桩"), ("立柱", "直流桩"), ("落地", "交流桩"),
            ("充电桩", "充电桩"), ("充电机", "充电机"),
        ]
        for hint_text, hint_cat in _PRODUCT_CATEGORY_HINTS:
            if hint_text in query:
                shared_qty = 1
                qty_m = re.search(r"(\d+)\s*(?:台|套|个)", query)
                if qty_m:
                    shared_qty = int(qty_m.group(1))
                raw_products.append({"sku": hint_text, "qty": shared_qty, "category_hint": hint_cat})
                break

 # ---- 安装项 ----
    install_items: list[dict] = []
    install_keywords = [
        ("基础安装", 30000), ("标准安装", 50000), ("专业安装", 100000),
        ("液冷", 600000), ("液冷模块", 600000), ("液冷散热", 600000),
        ("漏保", 2400), ("漏保开关", 2400),
        ("功率模块", 200000), ("60kW功率模块", 200000),
        ("运营平台", 100000), ("平台对接", 100000),
        ("3年质保", 80000), ("5年质保", 150000), ("质保", 0),
    ]
    for name, price in install_keywords:
        if name in query:
            install_items.append({"name": name, "price": price})

 # ---- 客户名（四层精准匹配，无前缀不猜） ----
    customer_name = ""
    for pat in (
        r"客户\s*[:：是为]\s*([\u4e00-\u9fa5A-Za-z0-9]{2,20})",
        r"(?:给|针对|面向)\s*([\u4e00-\u9fa5、]{2,40})",
    ):
        m = re.search(pat, query)
        if m:
            customer_name = m.group(1).strip()
            customer_name = re.sub(
                r"(?:的报价单|的报价|的方案|的安装|的评估|做个报价|出个报价|提个报价|的订单)$",
                "", customer_name,
            )
            customer_name = re.sub(
                r"(?:各|共|要|帮|请|来|提|做|报|配|买|订|加|换|改|装|设|算|查|看看|出|找|看|选|挑|几|一|两|三|四|五|六|七|八|九|十).*$",
                "", customer_name,
            )
            customer_name = re.sub(r"[，,。.！!？?、\s]+$", "", customer_name)
            if customer_name:
                break
    if not customer_name:
        suffix_pat = r"([\u4e00-\u9fa5]{2,12}(?:集团|公司|物业|地产|置业|置地|中心|项目|科技|能源|电力|建设|工程|投资|发展|控股|股份|有限))"
        m = re.search(suffix_pat, query)
        if m:
            candidate = m.group(1)
            if not any(kw in candidate for kw in ("充电桩", "充电机", "直流桩", "交流桩", "功率", "模块")):
                customer_name = candidate
    if not customer_name:
        for pat in (r'["\u201c]([^"\u201d]{2,30})["\u201d]', r"[\u300c]([^\u300d]{2,30})[\u300d]", r"[\u300a]([^\u300b]{2,30})[\u300b]"):
            m = re.search(pat, query)
            if m:
                customer_name = m.group(1).strip(); break
    if not customer_name:
        query_stripped = query.strip()
        head_m = re.match(r"^([\u4e00-\u9fa5A-Za-z]{2,6})(?=[\s，,。.!！?？、])", query_stripped)
        if head_m:
            head = head_m.group(1)
            _NOT_CUSTOMER_EXACT = {
                "帮我", "请帮", "我想", "我要", "请问", "问一下",
                "生成", "做", "报", "出", "算", "评估", "检查",
                "这个", "那个", "这些", "那些", "怎么", "如何", "什么",
                "有没有", "可以", "能够", "是否",
                "一套", "一台", "一个", "一些", "一款",
            }
            _PRODUCT_HEAD = {"直流", "交流", "一体式", "分体式", "液冷", "风冷", "超充", "快充", "慢充", "移动", "壁挂", "立柱"}
            _ACTION_PREFIX = ("帮", "请", "想", "要", "生成", "做", "报", "出", "算", "评估", "查", "看看")
            _QTY_PREFIX = ("一套", "一台", "一个", "一些", "一款", "一台", "2套", "3套", "1套", "2台", "3台", "1台")
            is_not_customer = (
                head in _NOT_CUSTOMER_EXACT
                or head[0].isdigit()
                or head in _PRODUCT_HEAD
                or head.startswith(_ACTION_PREFIX)
                or head.startswith(_QTY_PREFIX)
                or re.match(r"^\d", head) is not None
                or "充电桩" in head
                or "充电机" in head
            )
            if not is_not_customer:
                customer_name = head

 # 备注
    remark = ""
    remark_m = re.search(r"(含.*?|带.*?|.*?要求.*?)(?:[，,。.]|$)", query)
    if remark_m and "质保" in query:
        remark = remark_m.group(1).strip()

    return {
        "product_model": product_model,
        "quantity": qty,
        "raw_products": raw_products,
        "install_items": install_items,
        "custom_installs": [],
        "customer_name": customer_name,
        "remark": remark,
    }

# ---- quote_batch ----

def _extract_batch_slots(query: str) -> dict[str, Any]:
    m = re.search(r"(?:给|对)?\s*([\u4e00-\u9fa5A-Za-z0-9、，,\s]+?)\s*(?:各|分别)\s*(\d+)\s*(?:台|套)", query)
    if m:
        companies = re.split(r"[、,，和与及]+", m.group(1).strip())
        companies = [c.strip() for c in companies if c.strip() and len(c.strip()) >= 2]
        shared_qty = int(m.group(2))
    else:
        companies = []
        shared_qty = None

    raw_products: list[dict] = []
    for m2 in re.finditer(r"([A-Z]{1,3}[-\w]+?)\s*[×xX*]\s*(\d+)", query):
        raw_products.append({"sku": m2.group(1).upper(), "qty": int(m2.group(2))})
    if not raw_products:
        for m2 in re.finditer(r"(?:(\d+)\s*(?:台|套|个)\s*)?(\d{2,5})\s*(?:K?W|千瓦)", query, re.IGNORECASE):
            qty = int(m2.group(1)) if m2.group(1) else (shared_qty or 1)
            kw = int(m2.group(2))
            raw_products.append({"sku": f"{kw}kW", "qty": qty})
    if not raw_products:
        for m2 in re.finditer(r"(?:(\d+)\s*(?:台|套|个))?\s*([A-Z]{1,3}[-\w]+)", query):
            qty = int(m2.group(1)) if m2.group(1) else (shared_qty or 1)
            raw_products.append({"sku": m2.group(2).upper(), "qty": qty})

    install_items: list[dict] = []
    for name, price in (
        ("基础安装", 30000), ("标准安装", 50000), ("专业安装", 100000),
        ("液冷", 600000), ("液冷模块", 600000), ("漏保", 2400),
    ):
        if name in query:
            install_items.append({"name": name, "price": price})

    return {
        "companies": companies,
        "raw_products": raw_products,
        "install_items": install_items,
        "custom_installs": [],
    }

# ---- quote_history ----

def _extract_history_slots(query: str) -> dict[str, Any]:
    quote_no = extract_order_number(query) or ""

    cleaned = re.sub(r"^(帮我查一下|查一下|查询|查|查找|看一下)\s*", "", query)

    customer_name = ""
    m = re.search(
        r"([\u4e00-\u9fa5A-Za-z]{2,20}(?:集团|公司|物业|地产|置业|中心|项目|科技|能源|电力|建设|工程|投资|发展|控股|股份|有限))"
        r"(?:之前|以前|历史|的|)?\s*(?:的报价|报价单|报价)",
        cleaned,
    )
    if m:
        customer_name = m.group(1).strip()
    if not customer_name:
        m = re.search(r"([\u4e00-\u9fa5A-Za-z]{2,10})\s*(?:的报价单|的报价|报价)", cleaned)
        if m:
            customer_name = m.group(1).strip()

    return {
        "quote_no": quote_no,
        "customer_name": customer_name,
    }

# ---- quote_modify ----

def _extract_modify_slots(query: str) -> dict[str, Any]:
    quote_no = extract_order_number(query) or ""
    patches: list[dict] = []

    m = re.search(
        r"([A-Z]{1,3}[-\w]+)\s*(?:从\s*\d+\s*台?\s*)?(?:减到|降到|改成|调整为)\s*(\d+)\s*台?",
        query,
    )
    if m:
        patches.append({"op": "change_qty", "sku": m.group(1).upper(), "qty": int(m.group(2))})

    m = re.search(r"([A-Z]{1,3}[-\w]+)\s*(?:换成|替换为?|换成了)\s*([A-Z]{1,3}[-\w]+)", query)
    if m and not any(p.get("old_sku") == m.group(1).upper() for p in patches):
        patches.append({"op": "replace", "old_sku": m.group(1).upper(), "new_sku": m.group(2).upper()})

    if not patches:
        m = re.search(r"(?:换成|改成|替换为?)\s*(\d{2,5})\s*(?:K?W|千瓦)", query, re.IGNORECASE)
        if m:
            patches.append({"op": "add_kw", "kw": int(m.group(1)), "qty": 1})

    for m in re.finditer(r"(?:去掉|删除|移除|不要)\s*([A-Z]{1,3}[-\w]+)", query):
        patches.append({"op": "remove", "sku": m.group(1).upper()})

    for m in re.finditer(r"(?:再加|新增|增加)\s*(\d+)?\s*台?\s*([A-Z]{1,3}[-\w]+)", query):
        qty = int(m.group(1)) if m.group(1) else 1
        patches.append({"op": "add", "sku": m.group(2).upper(), "qty": qty})

    return {"quote_no": quote_no, "patches": patches}

# ============================================================================
# 变压器参数提取（协作场景 quote_with_install 需要）
# ============================================================================

def extract_transformer_kva(query: str) -> int | None:
    r"""从 query 里提取变压器容量 kVA。例：'630kVA 变压器' → 630。

    支持 3-5 位数（兼容 10000 这种大容量），原 regex 只有 \d{3,4} 会漏掉。
    用 findall 取**最后一个**匹配 —— 多轮对话里用户后说的容量应该覆盖旧值。
    """
    matches = re.findall(r"(\d{3,5})\s*k?VA", query, re.IGNORECASE)
    if matches:
        return int(matches[-1])  # 最后一个 = 最新提到的
 # 兜底：'630 的变压器'
    matches = re.findall(r"(\d{3,5})\s*(?:的)?\s*变压器", query)
    if matches:
        return int(matches[-1])
    return None

def extract_scenario(query: str) -> str:
    """从 query 里提取场景标签（public / fleet / residential / factory）。"""
    q = query.lower()
    if any(x in q for x in ("小区", "住宅", "居民区", "住户")):
        return "residential"
    if any(x in q for x in ("车队", "网约车", "公交", "物流车", "固定班车")):
        return "fleet"
    if any(x in q for x in ("厂区", "工业园", "工厂", "员工")):
        return "factory"
    return "public"

