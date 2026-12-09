"""用户标准类型需求语义识别（国标 / 欧标 / 美标）。

设计原则（对应用户规则 3 / 4 / 6）：
  - 默认 / 模糊 / 无法判定 → 返回 None，由调用方回落国标（规则 4 兜底）。
  - 仅当用户**明确、直接**提出欧标或美标需求时才返回对应标准（规则 3）。
  - 严格歧义校验：否定语境、纯咨询语境、多标准冲突均不触发非国标切换（规则 6）。

canonical 返回值："国标" | "欧标" | "美标" | None
"""
from __future__ import annotations

import re

STANDARD_GB = "国标"
STANDARD_EU = "欧标"
STANDARD_US = "美标"

# ── 非国标触发白名单（必须"明确、直接"，避免裸场景词歧义）──
# 欧标：标准代号 + 中文标类词
_EU_PATTERNS = (
    r"欧标", r"欧规", r"欧盟标准",
    r"IEC\s*62196",
    r"Type\s*2\b", r"\bType2\b",
    r"CEE\s*7",
)
# 美标
_US_PATTERNS = (
    r"美标", r"美规", r"美国标准",
    r"J\s*[-]?\s*1772", r"SAE\s*J1772",
    r"CCS\s*1\b",
    r"Type\s*1\b", r"\bType1\b",
    r"\bNACS\b",
)
# 国标显式词（用于标注"用户确认国标"，不改变默认行为）
_GB_PATTERNS = (
    r"国标", r"国规", r"GB/T", r"中国标准",
)

# 选型/报价语境锚点：非国标需求需在该语境下才被视为选型需求
_SELECTION_CTX = (
    "桩", "充电", "接口", "枪", "标准", "型号", "款",
    "报价", "价格", "多少钱", "询价", "台", "kW", "千瓦",
    "选", "配", "买", "订", "换",
)

# 纯咨询/疑问语境（不触发选型切换）："欧标是什么"、"美标参数"
_CONSULT_PATTERNS = (
    r"(欧标|美标).{0,8}(是什么|什么意思|区别|参数|规格|怎么选|如何选|有哪些)",
    r"(是什么|什么意思|区别|参数|规格).{0,8}(欧标|美标)",
)


def _hit(text: str, patterns) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


def _negated(text: str, standard: str) -> bool:
    """该标准是否被否定（不要/非/不是/无需/排除 + 标准词）。"""
    tag = "欧" if standard == STANDARD_EU else "美"
    return bool(re.search(
        rf"(不要|非|不是|无需|不用|排除|去掉)\s{{0,3}}({tag}标|{tag}规)",
        text,
    ))


def _is_consultation(text: str) -> bool:
    return _hit(text, _CONSULT_PATTERNS)


def _has_selection_intent(text: str) -> bool:
    return any(kw in text for kw in _SELECTION_CTX)


def detect_standard_requirement(query: str) -> str | None:
    """识别用户对产品执行标准的明确需求。

    返回：
      "欧标" / "美标" — 明确且无歧义地指定了非国标
      "国标"          — 明确指定了国标（仅用于标注，不改变默认匹配）
      None            — 未指定 / 模糊 / 歧义 / 否定 / 纯咨询 → 调用方回落国标
    """
    q = str(query or "")
    if not q:
        return None

    has_eu = _hit(q, _EU_PATTERNS)
    has_us = _hit(q, _US_PATTERNS)

    # ── 歧义 1：同时出现欧标 + 美标 → 冲突，回落国标（规则 6）──
    if has_eu and has_us:
        return None

    # 过滤被否定的标准（"不要美标" → 美标不算需求）
    if has_eu and _negated(q, STANDARD_EU):
        has_eu = False
    if has_us and _negated(q, STANDARD_US):
        has_us = False

    has_non_gb = has_eu or has_us

    # ── 歧义 2：纯咨询语境且无选型意图 → 不触发切换（规则 6）──
    #    例："欧标是什么意思" → None；"欧标 7kW 桩报价" → 有选型意图，放行
    if has_non_gb and _is_consultation(q) and not _has_selection_intent(q):
        return None

    # ── 歧义 3：非国标需求必须落在选型/报价语境里（规则 3：明确、直接提出）──
    #    例："我们是欧洲项目" 无选型锚点 → 不触发；"要欧标充电桩" → 触发
    if has_non_gb and not _has_selection_intent(q):
        return None

    if has_eu:
        return STANDARD_EU
    if has_us:
        return STANDARD_US

    # 国标显式指定（用于标注"用户确认国标"）
    if _hit(q, _GB_PATTERNS):
        return STANDARD_GB

    return None
