"""语义分块 + 父子分块（方案 7.2）。

父块：按段落累积至 ~PARENT_CHUNK_TOKENS，作为上下文块存 MySQL（检索命中子块后展开父块）。
子块：在父块内按 ~CHILD_CHUNK_TOKENS 滑窗（带重叠 + 语义边界），向量化存 Milvus 供召回。

token 计数优先级：tiktoken cl100k_base（真实 GPT 分词）> 字符 / CHARS_PER_TOKEN 估算。
"""
from __future__ import annotations

import logging
import re

from app.core.config import settings

logger = logging.getLogger(__name__)

# 问答边界模式：储能知识百问这类问答文档里常见的 "XX. 什么是..."、"XX. 如何..." 格式
_QA_PATTERN = re.compile(r"^\s*\d{1,3}[\.、)]\s+", re.MULTILINE)

# 语义边界分隔符（优先换行，再句末标点）
_SEPARATORS = ("\n", "。", "！", "？", ". ", "! ", "? ")

# tiktoken 懒加载 + 缓存
_tiktoken_enc = None
_TIKTOKEN_WARNED = False


def _get_tiktoken_enc():
    global _tiktoken_enc, _TIKTOKEN_WARNED
    if _tiktoken_enc is not None:
        return _tiktoken_enc
    try:
        import tiktoken

        _tiktoken_enc = tiktoken.get_encoding("cl100k_base")
    except Exception:  # noqa: BLE001
        if not _TIKTOKEN_WARNED:
            logger.warning("tiktoken 不可用，降级到字符估算")
            _TIKTOKEN_WARNED = True
        _tiktoken_enc = False
    return _tiktoken_enc


def estimate_tokens(text: str) -> int:
    """真实 token 计数：tiktoken cl100k_base，不可用时降级字符 / 1.6。"""
    enc = _get_tiktoken_enc()
    if enc is False or enc is None:
        return max(1, int(len(text or "") / settings.CHARS_PER_TOKEN))
    return len(enc.encode(text or ""))


def _tokens_to_chars(tokens: int) -> int:
    """token 数 → 近似字符窗口（中文字符 ~1 token，英文单词 ~2-3 token）。"""
    return max(50, int(tokens * 1.4))


def _window_with_boundary(text: str, window: int, overlap: int) -> list[str]:
    """按字符窗口切分，未到末尾时尽量在语义边界处提前断开，支持重叠。"""
    text = (text or "").strip()
    if not text:
        return []
    window = max(50, int(window))
    overlap = max(0, min(int(overlap), window // 2))
    pieces: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + window, n)
        if end < n:
            cut = -1
            for sep in _SEPARATORS:
                cut = text.rfind(sep, start + window // 2, end)
                if cut != -1:
                    end = cut + len(sep)
                    break
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return pieces


def _split_qa_boundaries(text: str) -> list[str]:
    """先把文档按问答编号边界拆开，确保每个问答独立成段。

    储能知识百问这类文档格式为：
        31. 如何判断工商业项目的优劣？
        答案: ...
        32. 什么是 SOH, DOD？
        答案: ...
    如果只按 \n 切，"31. 问题" 和 "32. 问题" 可能分别在不同段落里，
    但段落太短时又被合到一个 parent 里。这里先按编号边界切，保证问答不跨 parent。
    """
    text = text or ""
    # 找所有 "数字." 或 "数字、" 或 "数字)" 的位置
    positions = [(m.start(), m.group()) for m in _QA_PATTERN.finditer(text)]
    if not positions:
        return [p.strip() for p in text.split("\n") if p.strip()]

    segments = []
    for i, (start, header) in enumerate(positions):
        end = positions[i + 1][0] if i + 1 < len(positions) else len(text)
        segments.append(text[start:end].strip())
    # 文档开头第一个编号前如果有导言，也加进去
    if positions[0][0] > 0:
        preamble = text[:positions[0][0]].strip()
        if preamble:
            segments.insert(0, preamble)
    return segments


# ===== 表格感知分块 =====
# Markdown 表格行（docx/xlsx 转换生成）：以 | 开头且含至少 2 个 |
_TABLE_LINE_RE = re.compile(r"^\s*\|.*\|")
# 表头分隔行：| --- | --- | ...
_TABLE_SEP_RE = re.compile(r"^\|[\s\-:|]+\|$")


def _is_table_line(line: str) -> bool:
    """判断一行是否是 Markdown 表格行。"""
    s = (line or "").strip()
    return bool(s) and _TABLE_LINE_RE.match(s) and s.count("|") >= 2


def _group_table_blocks(lines: list[str]) -> list[dict]:
    """把按行切好的 segments 聚合成「文本块 / 表格块」。

    连续的表格行视为一个完整表格（原子单元），与正文块分开，
    避免表格被段落累积逻辑在行间切散、导致表头与后续数据行分离。

    额外处理：text → table 边界时，把 text block 末尾的「短引导行」
    （≤ 60 字符、非完整句号结尾）并入 table block 开头。这样
    "表 4  交流桩常见故障与处理对策" 这类标题不会被单独分出去，
    否则它会在检索中因完整标题匹配而压过真正的表格数据。
    """
    blocks: list[dict] = []
    i = 0
    n = len(lines)
    while i < n:
        if _is_table_line(lines[i]):
            j = i
            while j < n and _is_table_line(lines[j]):
                j += 1
            blocks.append({"type": "table", "lines": lines[i:j]})
            i = j
        else:
            j = i
            while j < n and not _is_table_line(lines[j]):
                j += 1
            blocks.append({"type": "text", "lines": lines[i:j]})
            i = j

    # 二次扫描：把 text → table 边界处 text block 末尾的短引导行并入 table block
    _TABLE_LEADIN_MAX = 60
    k = 0
    while k < len(blocks) - 1:
        cur, nxt = blocks[k], blocks[k + 1]
        if cur["type"] == "text" and nxt["type"] == "table":
            # 从 text block 末尾往前找所有短引导行
            move_count = 0
            for idx in range(len(cur["lines"]) - 1, -1, -1):
                line = cur["lines"][idx].strip()
                if (
                    len(line) > 0
                    and len(line) <= _TABLE_LEADIN_MAX
                    and not line.endswith("。")
                    and not line.endswith(".")
                    and not line.endswith("！")
                    and not line.endswith("？")
                ):
                    move_count += 1
                else:
                    break
            if move_count > 0:
                moved = cur["lines"][-move_count:]
                del cur["lines"][-move_count:]
                nxt["lines"] = moved + nxt["lines"]
        k += 1

    return blocks


def _split_table_with_header(table_lines: list[str], budget_chars: int) -> list[str]:
    """把超长表格切成多个碎片，每个碎片前重复表头，保证语义完整。

    - 整表 ≤ 2×budget：作为一个原子 parent，不切
    - 整表超长：识别表头（分隔行之前的行 + 分隔行本身），按 body 行分组，
      每组 + 表头拼成一个碎片，确保每个碎片都能独立被 LLM 理解
    """
    full = "\n".join(table_lines)
    if len(full) <= budget_chars * 2:
        return [full]

    # 定位分隔行，表头 = 分隔行及之前的行；body = 分隔行之后
    sep_idx = None
    for idx, ln in enumerate(table_lines):
        if _TABLE_SEP_RE.match(ln.strip()):
            sep_idx = idx
            break
    if sep_idx is not None:
        header_lines = table_lines[: sep_idx + 1]
        body_lines = table_lines[sep_idx + 1 :]
    else:
        # 没有标准分隔行，退化为首行当表头
        header_lines = table_lines[:1]
        body_lines = table_lines[1:]

    header_text = "\n".join(header_lines)
    header_size = len(header_text)
    # 留给 body 的字符预算（表头会重复出现，需扣除）
    body_budget = max(budget_chars - header_size - 20, 80)

    fragments: list[str] = []
    cur: list[str] = []
    cur_size = 0
    for ln in body_lines:
        if cur and cur_size + len(ln) > body_budget:
            fragments.append(header_text + "\n" + "\n".join(cur))
            cur = [ln]
            cur_size = len(ln)
        else:
            cur.append(ln)
            cur_size += len(ln)
    if cur:
        fragments.append(header_text + "\n" + "\n".join(cur))
    return fragments or [full]


def chunk_parent(text: str, max_tokens: int | None = None) -> list[str]:
    """语义切分出父块（上下文块）。

    策略：
      1. 如果文档有 QA 编号边界（如 "27. PCS 有哪些品牌？"），每个 QA segment
         默认独立成一个 parent — 问答是语义完整单元，合并会导致检索结果被污染
         （PCS 品牌答案和无关的电芯优劣势揉在一起 → cosine 被稀释）。
      2. 如果 segment 本身就超长（> 2×budget），再在 segment 内按窗口兜底切分。
      3. 如果文档没有 QA 编号（普通散文/手册），回退到原来的"段落累积至 token 上限"。
    """
    max_tokens = max_tokens or settings.PARENT_CHUNK_TOKENS
    budget_chars = _tokens_to_chars(max_tokens)

    segments = _split_qa_boundaries(text)

    # 判断原文是否有 QA 编号边界（_split_qa_boundaries 能识别到）
    has_qa_boundaries = len(segments) > 1 and _QA_PATTERN.search(text)

    if has_qa_boundaries:
        # 每个 QA segment 独立成 parent，超长才兜底切
        parents: list[str] = []
        for seg in segments:
            if len(seg) == 0:
                continue
            if len(seg) <= budget_chars * 2:
                parents.append(seg)
            else:
                parents.extend(_window_with_boundary(seg, budget_chars, 0))
        return parents or [text or ""]

    # 非 QA 文档：表格感知分块
    # 先把逐行 segments 聚合成「文本块 / 表格块」：连续 | 开头的行视为一个完整表格，
    # 作为原子单元整体进 parent，不被段落累积逻辑在行间切散（否则表头只在第一段、
    # 后续裸数据行 embedding 相似度低 → 检索召回不全）。
    blocks = _group_table_blocks(segments)
    parents: list[str] = []
    buf = ""  # 正文累积缓冲

    def _flush_buf() -> None:
        nonlocal buf
        if buf:
            parents.append(buf)
            buf = ""

    for block in blocks:
        if block["type"] == "table":
            # 先把累积的正文 flush 出去，避免表格与正文揉进同一个 parent
            _flush_buf()
            # 表格作为原子单元：整表 ≤ 2×budget 不切；超长则每碎片前重复表头
            parents.extend(_split_table_with_header(block["lines"], budget_chars))
        else:
            # 正文块：逐段累积至 budget，与原逻辑保持一致
            for p in block["lines"]:
                if buf and len(buf) + len(p) > budget_chars:
                    parents.append(buf)
                    buf = p
                else:
                    buf = (buf + "\n\n" + p).strip() if buf else p
    _flush_buf()

    result: list[str] = []
    for p in parents:
        if len(p) <= budget_chars * 2:
            result.append(p)
        else:
            # 兜底：超长 parent 再切（表块已由 _split_table_with_header 处理过，
            # 这里主要防正文异常超长；_window_with_boundary 按语义边界断开）
            result.extend(_window_with_boundary(p, budget_chars, 0))
    return result or [text or ""]


def chunk_children(
    parent: str, max_tokens: int | None = None, overlap: float | None = None
) -> list[str]:
    """在父块内切子块（检索块），带重叠与语义边界。

    overlap 同时支持两种语义：
      - 0 < overlap < 1：比例（如 0.2 → 重叠 20%）
      - overlap >= 1：绝对值 tokens（如 50 → 重叠 50 tokens）
    """
    max_tokens = max_tokens or settings.CHILD_CHUNK_TOKENS
    overlap_val = settings.CHILD_CHUNK_OVERLAP if overlap is None else overlap
    window = _tokens_to_chars(max_tokens)

    if 0 < overlap_val < 1:
        # 比例语义
        step = max(1, int(window * (1 - overlap_val)))
    else:
        # 绝对值语义（tokens）
        overlap_chars = _tokens_to_chars(int(overlap_val))
        overlap_chars = min(overlap_chars, window // 2)
        step = max(1, window - overlap_chars)

    ov = max(0, window - step)
    return _window_with_boundary(parent, window, ov) or [parent]
