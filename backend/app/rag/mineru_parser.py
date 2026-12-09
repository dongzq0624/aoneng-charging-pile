"""MinerU 深度 PDF 解析 + LLM Markdown 优化 + 标题树分块。

对齐保险项目 RAGPipeline（app/rag/pipeline.py）的核心思路：
    MinerU PDF 解析 → LLM 优化 Markdown → MarkdownHeaderTextSplitter 按标题树切父块

本模块是 PDF 入库的"黄金路径"，替代 document.py 原生 pypdf 解析。
- 原生 pypdf 按页切 → 丢失标题层级/表格结构
- MinerU 输出完整 Markdown → 保留 h1/h2/h3 标题树 + 表格 + 公式 + 图片引用
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Callable

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# LLM 优化 prompt（充电桩场景专用，对齐保险项目的 MARKDOWN_OPTIMIZATION_PROMPT）
# ---------------------------------------------------------------------------

MINERU_OPTIMIZE_PROMPT = """
下面这份 Markdown 文档是从充电桩相关的 PDF（技术手册 / 产品画册 / 安装规范）
解析得来，可能存在以下问题：
- 页眉页脚被误识别为正文（如 "AONENG 360kW 直流桩 | 第 2/15 页"）
- 目录项被误当成正文标题
- 表格里的文字和正文混乱
- 标题层级错乱（应该是 h1 的被识别成了 h3）

你帮我转为格式正确的 Markdown：
1. 标题等级要从 1 级（#）开始，逐层增加。目录、文档标题、页眉页脚不计入标题。
2. 删除重复的页眉页脚、页码标记。
3. 表格保留 Markdown 表格格式，不要把表格拆散。
4. 正文保持原文，不要修改任何技术内容。
5. 只输出优化后的 Markdown 正文，不要解释或代码围栏（``` ）。
""".strip()

# ---------------------------------------------------------------------------
# MinerU 客户端（单例，线程安全）
# ---------------------------------------------------------------------------

_mineru_instance = None
_mineru_lock = asyncio.Lock()

async def _get_mineru():
    """惰性加载 MinerU 客户端（首次调用时初始化）。

    MinerU 4.x 新版 API（2025 重构）：
        from mineru import MinerUApiParser
        parser = MinerUApiParser(api_key=settings.MINERU_TOKEN)
        result = parser.parse(pdf_path)   # 返回 ParseResult
        markdown = result.markdown        # 跟老版 MinerU(token).extract() 的 result.markdown 一致
    """
    global _mineru_instance
    if _mineru_instance is not None:
        return _mineru_instance
    async with _mineru_lock:
        if _mineru_instance is not None:
            return _mineru_instance
        try:
            from mineru import MinerUApiParser  # noqa: WPS433  运行时可选依赖

            token = getattr(settings, "MINERU_TOKEN", None)
            if token:
                _mineru_instance = MinerUApiParser(api_key=token)
                logger.info("MinerU 客户端初始化完成 ✅ (v4.x ApiParser 模式)")
            else:
                logger.warning("MINERU_TOKEN 未配置，MinerU 无法使用")
        except ImportError:
            logger.warning("mineru 包未安装，跳过 MinerU 深度解析（降级原生 pypdf）")
    return _mineru_instance

def _mineru_available() -> bool:
    """同步检查 MinerU 是否已安装并可导入（v4.x MinerUApiParser）。"""
    try:
        from mineru import MinerUApiParser  # noqa: WPS433  运行时可选依赖
        return True
    except ImportError:
        return False

# ---------------------------------------------------------------------------
# LLM Markdown 优化（对齐保险项目 self._model.invoke）
# ---------------------------------------------------------------------------

async def optimize_markdown(raw_markdown: str, llm_chat_func: Callable | None = None) -> str:
    """用 LLM 优化 MinerU 输出的 Markdown。

    Args:
        raw_markdown: MinerU 输出的原始 Markdown。
        llm_chat_func: 外部注入的 LLM 调用函数（可用于测试替换）。
                       签名: async def f(system_prompt: str, user_content: str) -> str
    """
    if not raw_markdown or not raw_markdown.strip():
        return raw_markdown

    if llm_chat_func is not None:
        return await llm_chat_func(MINERU_OPTIMIZE_PROMPT, raw_markdown)

 # 默认：用项目已有的 deepseek-chat
    from app.llm.client import chat  # noqa: WPS433  运行时导入

    resp = await chat(
        [
            {"role": "system", "content": MINERU_OPTIMIZE_PROMPT},
            {"role": "user", "content": raw_markdown},
        ],
        max_tokens=10000,
        temperature=0.0,
    )
    return resp.strip()

# ---------------------------------------------------------------------------
# MarkdownHeaderTextSplitter —— 按标题树切父块（对齐保险项目）
# ---------------------------------------------------------------------------

def split_markdown_by_headers(markdown: str) -> list[dict]:
    """按 Markdown 标题树切分，返回 section 列表。

    每个 section dict:
        - path: list[str] — 标题路径，如 ["产品概述", "技术规格", "工作电压范围"]
        - content: str — 该 section 的完整正文（含表格/公式）
    """
    if not markdown.strip():
        return []

    try:
        from langchain_text_splitters import MarkdownHeaderTextSplitter  # noqa: WPS433

        splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=[
                ("#", "h1"),
                ("##", "h2"),
                ("###", "h3"),
                ("####", "h4"),
            ],
            strip_headers=True,  # 标题本身不当正文重复
        )
        docs = splitter.split_text(markdown)
        sections = []
        for doc in docs:
            metadata = doc.metadata or {}
 # 把 metadata 里的 h1/h2/h3/h4 按层级顺序拼成 path
            path = []
            for level in ("h1", "h2", "h3", "h4"):
                v = metadata.get(level)
                if v:
                    path.append(str(v).strip())
            sections.append({
                "path": path,
                "content": doc.page_content.strip(),
            })
        return sections
    except ImportError:
        logger.warning("langchain_text_splitters 未安装，降级到简单换行切分")
        return _simple_newline_split(markdown)

def _simple_newline_split(markdown: str) -> list[dict]:
    """降级方案：按空行+标题切分（不依赖 langchain）。"""
    sections: list[dict] = []
    current_path: list[str] = []
    buf_lines: list[str] = []

    def _flush() -> None:
        if buf_lines:
            content = "\n".join(buf_lines).strip()
            if content:
                sections.append({"path": list(current_path), "content": content})

    for line in markdown.split("\n"):
        stripped = line.strip()
        if stripped.startswith("#"):
            _flush()
 # 解析标题层级
            level = 1
            for ch in stripped[1:]:
                if ch == "#":
                    level += 1
                else:
                    break
            title = stripped[level:].strip()
            current_path = current_path[: level - 1] + [title]
        else:
            buf_lines.append(line)
    _flush()

    return sections

# ---------------------------------------------------------------------------
# 主入口：MinerU 解析 PDF → 优化 → 标题树切分
# ---------------------------------------------------------------------------

async def parse_pdf_with_mineru(
    pdf_path: str | Path,
    *,
    skip_llm_optimize: bool = False,
    llm_chat_func: Callable | None = None,
) -> tuple[list[dict], str]:
    """MinerU 深度解析 PDF → LLM 优化 Markdown → 标题树切父块。

    Args:
        pdf_path: PDF 文件路径。
        skip_llm_optimize: 跳过 LLM 优化（测试用 / MinerU 输出已经足够干净时）。
        llm_chat_func: 可选的 LLM 调用函数（便于测试 mock）。

    Returns:
        (sections, raw_markdown):
            - sections: list[{"path": [...], "content": "..."}] — 标题树切分的父块
            - raw_markdown: MinerU 原始 Markdown（保留用于调试/审计）

    Raises:
        RuntimeError: MinerU 不可用或解析失败时。
    """
    if not _mineru_available():
        raise RuntimeError("mineru 包未安装，无法使用 MinerU 深度解析")

    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF 文件不存在: {pdf_path}")

 # Step 1: MinerU 解析（run_in_executor 因为 MinerU.extract 是同步阻塞）
    mineru = await _get_mineru()
    if mineru is None:
        raise RuntimeError("MinerU 客户端初始化失败（可能 MINERU_TOKEN 未配置）")

    logger.info("MinerU 开始解析 PDF: {}", pdf_path.name)
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, lambda: mineru.extract(str(pdf_path)))
    raw_markdown = getattr(result, "markdown", "") or str(result)
    logger.info("MinerU 解析完成 raw_markdown_chars={}", len(raw_markdown))

    if not raw_markdown.strip():
        raise RuntimeError(f"MinerU 解析结果为空: {pdf_path.name}")

 # Step 2: LLM 优化 Markdown
    if not skip_llm_optimize:
        logger.info("LLM 优化 Markdown: {} chars", len(raw_markdown))
        raw_markdown = await optimize_markdown(raw_markdown, llm_chat_func)
        logger.info("LLM 优化完成: {} chars", len(raw_markdown))

 # Step 3: 标题树切父块
    sections = split_markdown_by_headers(raw_markdown)
    logger.info("标题树切分完成 sections={}", len(sections))

    return sections, raw_markdown

# ---------------------------------------------------------------------------
# 降级入口：MinerU 失败时回退到原生 pypdf
# ---------------------------------------------------------------------------

def safe_mineru_available() -> bool:
    """检查 MinerU + MINERU_TOKEN 是否都就绪。"""
    if not _mineru_available():
        return False
    token = getattr(settings, "MINERU_TOKEN", None)
    return bool(token)
