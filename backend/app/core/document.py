"""文档文本提取与分块工具（轻量实现，不依赖重型 AI 栈）。

支持：txt / md / pdf / docx / xlsx 的文本提取；基于字符窗口 + 语义边界的分块。
用于知识库上传后的自动分块与在线预览（文本类）。
"""
from __future__ import annotations

import re
import zipfile
from collections import Counter
from pathlib import Path

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# 可提取文本的扩展名（小写，不含点）
TEXT_EXTRACTABLE = {"txt", "md", "pdf", "docx", "xlsx"}
# 可在线预览的扩展名
PREVIEWABLE = TEXT_EXTRACTABLE | {"png", "jpg", "jpeg", "gif", "bmp", "webp"}
ZIP_MAX_UNCOMPRESSED_BYTES = 256 * 1024 * 1024

# ---- 噪声过滤 ----

# 纯页码行："- 3 -"、"— 3 —"、"Page 3"、"第 3 页 / 共 15 页"
_PAGE_PATTERNS = [
    re.compile(r"^[\s\-—–_]{0,3}\d{1,4}[\s\-—–_]{0,3}$"),
    re.compile(r"^(?:page|p\.?)\s*\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?$", re.IGNORECASE),
    re.compile(r"^第\s*\d{1,4}\s*页(?:\s*/\s*共\s*\d{1,4}\s*页)?$"),
]

# 目录行（独立一行的目录标记）
_TOC_PATTERNS = [
    re.compile(r"^目\s*录$"),
    re.compile(r"^contents$", re.IGNORECASE),
    re.compile(r"^目\s*\s*录$"),
]

# 目录条目行（带省略号结尾跟页码）
_TOC_ENTRY = re.compile(r"^.{1,80}\.{3,}\s*\d{1,4}\s*$")

# 纯标点 / 纯符号行
_PUNCT_ONLY = re.compile(r"^[\s\-—–_·・•。！？、，；：「」『』（）()《》<>【】\[\]{}~*=#/\\|%&@$]+$")

# 纯数字行（含空格分隔的多个数字）
_NUM_ONLY = re.compile(r"^[\s\d\.,，。%]+$")


def _is_noise_line(line: str, page_footer_candidates: set[str] | None = None) -> bool:
    """判断单行是否是噪声（页码、目录、纯标点、纯数字、过短、页眉页脚）。"""
    stripped = line.strip()
    if not stripped:
        return True
    # Markdown 表格行（docx 转换生成）整体豁免：避免表头分隔行「| --- |」被纯标点
    # 过滤误删，也避免纯数字数据行被 _NUM_ONLY 误删，保证表格结构完整。
    if stripped.startswith("|") and stripped.count("|") >= 2:
        return False
    if len(stripped) < 3:
        return True
    for p in _PAGE_PATTERNS:
        if p.match(stripped):
            return True
    for p in _TOC_PATTERNS:
        if p.match(stripped):
            return True
    if _TOC_ENTRY.match(stripped):
        return True
    if _PUNCT_ONLY.match(stripped):
        return True
    if _NUM_ONLY.match(stripped) and not any(c.isalpha() for c in stripped):
        return True
    if page_footer_candidates and stripped in page_footer_candidates:
        return True
    return False


def _detect_page_footers(lines: list[str], threshold: float = 0.3) -> set[str]:
    """检测 PDF 每页重复的页眉页脚行（高频出现且位置在头/尾的行）。"""
    if len(lines) < 20:
        return set()
    counter: Counter = Counter()
    for line in lines:
        s = line.strip()
        if 5 <= len(s) <= 60:
            counter[s] += 1
    n_pages_est = max(20, len(lines) // 2)
    # 出现在 >30% 页面的短行视为页眉页脚候选
    return {line for line, cnt in counter.items() if cnt >= n_pages_est * threshold}


def clean_document_text(text: str) -> str:
    """清洗文档文本：过滤页码、目录、页眉页脚、空行、纯标点。"""
    if not text:
        return ""
    raw_lines = text.split("\n")
    footer_candidates = _detect_page_footers(raw_lines)
    cleaned: list[str] = []
    prev_blank = False
    for line in raw_lines:
        stripped = line.strip()
        if _is_noise_line(stripped, footer_candidates):
            continue
        # 连续空行压缩
        is_blank = stripped == ""
        if is_blank and prev_blank:
            continue
        prev_blank = is_blank
        cleaned.append(stripped)
    result = "\n".join(cleaned).strip()
    # 最终把 3+ 个连续换行缩成 2 个
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result


def _validate_zip_document(path: Path, required_prefix: str) -> None:
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if not infos or not any(i.filename.startswith(required_prefix) for i in infos):
                raise ValueError("文件内部结构与扩展名不匹配")
            if sum(i.file_size for i in infos) > ZIP_MAX_UNCOMPRESSED_BYTES:
                raise ValueError("压缩文件解压后内容过大")
            # Do not decompress the entire archive on the upload request path.
            # The background parser validates entries while extracting them.
    except (zipfile.BadZipFile, OSError) as exc:
        raise ValueError("文件内部结构已损坏") from exc


def validate_uploaded_file(file_path: str, file_type: str) -> str | None:
    """校验扩展名对应的文件签名和可解析内容，文本类返回提取结果。"""
    ext = (file_type or "").lower().lstrip(".")
    path = Path(file_path)
    if not path.is_file() or path.stat().st_size <= 0:
        raise ValueError("文件内容为空")

    with path.open("rb") as stream:
        header = stream.read(16)

    if ext == "pdf" and not header.startswith(b"%PDF-"):
        raise ValueError("文件内容不是有效的 PDF")
    if ext == "docx":
        _validate_zip_document(path, "word/")
    elif ext == "xlsx":
        _validate_zip_document(path, "xl/")
    elif ext in {"doc", "xls"} and not header.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        raise ValueError("文件内容与扩展名不匹配")
    elif ext in {"txt", "md"}:
        try:
            sample = path.read_bytes()[:64 * 1024]
            if b"\x00" in sample:
                raise ValueError("文本文件包含二进制内容")
            sample.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("文本文件必须使用 UTF-8 编码") from exc
    elif ext == "png" and not header.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("文件内容不是有效的 PNG 图片")
    elif ext in {"jpg", "jpeg"} and not header.startswith(b"\xff\xd8\xff"):
        raise ValueError("文件内容不是有效的 JPEG 图片")
    elif ext == "gif" and header[:6] not in {b"GIF87a", b"GIF89a"}:
        raise ValueError("文件内容不是有效的 GIF 图片")
    elif ext == "bmp" and not header.startswith(b"BM"):
        raise ValueError("文件内容不是有效的 BMP 图片")
    elif ext == "webp" and not (header.startswith(b"RIFF") and header[8:12] == b"WEBP"):
        raise ValueError("文件内容不是有效的 WebP 图片")

    # Full extraction belongs to the background ingest job. Parsing again here
    # doubled CPU/memory costs before the durable job had even been enqueued.
    return None


def _iter_docx_blocks(document):
    """按 docx body 原始顺序产出 Paragraph / Table。

    python-docx 的 document.paragraphs 只含段落、document.tables 只含表格，
    两者分开遍历会丢失「段落与表格交错」的原始位置。直接遍历 body 的子元素
    可还原真实顺序，保证标题→正文→表格的相对位置不被打乱。
    """
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for child in document.element.body.iterchildren():
        tag = child.tag
        if tag == qn("w:p"):
            yield Paragraph(child, document)
        elif tag == qn("w:tbl"):
            yield Table(child, document)


def _table_to_markdown(table) -> str:
    """将 docx 表格转为 Markdown 表格文本，保留行列结构便于 LLM 理解。

    - 合并单元格在 row.cells 中可能重复，按底层 _tc 元素去重并保留顺序
    - 单元格内换行替换为空格，避免破坏 Markdown 表格行结构
    - 各行列数不一致（gridSpan 合并）时按最大列数对齐补空
    - 完全为空的表格返回空串
    """
    rows: list[list[str]] = []
    for row in table.rows:
        seen: set[int] = set()
        deduped: list[str] = []
        for cell in row.cells:
            tc_id = id(cell._tc)
            if tc_id in seen:
                continue
            seen.add(tc_id)
            deduped.append(cell.text.strip().replace("\n", " "))
        if any(deduped):
            rows.append(deduped)
    if not rows:
        return ""
    ncols = max(len(r) for r in rows)
    for r in rows:
        while len(r) < ncols:
            r.append("")

    def _fmt(r: list[str]) -> str:
        return "| " + " | ".join(r) + " |"

    lines = [_fmt(rows[0]), "| " + " | ".join(["---"] * ncols) + " |"]
    lines.extend(_fmt(r) for r in rows[1:])
    return "\n".join(lines)


def extract_document_segments(
    file_path: str,
    file_type: str,
    max_chars: int | None = None,
) -> list[dict]:
    """Extract text while retaining page/sheet/heading metadata where available."""
    max_chars = max_chars or settings.MAX_EXTRACTED_TEXT_CHARS
    total_chars = 0

    def add_segment(segments: list[dict], text: str, page: int, section: str) -> None:
        nonlocal total_chars
        text = clean_document_text(text)
        if not text:
            return
        total_chars += len(text)
        if total_chars > max_chars:
            raise ValueError(f"文件解析文本超过限制（{max_chars} 字符）")
        segments.append({"text": text, "page": page, "section": section})

    ext = (file_type or "").lower().lstrip(".")
    p = Path(file_path)
    if not p.exists():
        return []
    try:
        if ext in ("txt", "md"):
            with p.open("r", encoding="utf-8", errors="ignore") as stream:
                text = stream.read(max_chars + 1).strip()
            if len(text) > max_chars:
                raise ValueError(f"文件解析文本超过限制（{max_chars} 字符）")
            text = clean_document_text(text)
            return [{"text": text, "page": 0, "section": ""}] if text else []
        if ext == "pdf":
            from pypdf import PdfReader

            reader = PdfReader(str(p))
            segments = []
            for index, page in enumerate(reader.pages):
                text = page.extract_text() or ""
                add_segment(segments, text, index + 1, "")
            return segments
        if ext == "docx":
            from docx.table import Table
            from docx.text.paragraph import Paragraph

            import docx

            document = docx.Document(str(p))
            sections: list[dict] = []
            heading = ""
            body: list[str] = []
            body_chars = 0
            # 按 body 原始顺序遍历段落与表格，保证「标题 → 正文 → 表格」相对位置不丢失
            for block in _iter_docx_blocks(document):
                if isinstance(block, Paragraph):
                    text = block.text.strip()
                    if not text:
                        continue
                    if block.style and block.style.name.startswith("Heading"):
                        if body:
                            add_segment(sections, "\n".join(body), 0, heading)
                            body = []
                            body_chars = 0
                        heading = text
                    else:
                        body.append(text)
                        body_chars += len(text)
                        if body_chars + total_chars > max_chars:
                            raise ValueError(f"文件解析文本超过限制（{max_chars} 字符）")
                elif isinstance(block, Table):
                    md = _table_to_markdown(block)
                    if md:
                        body.append(md)
                        body_chars += len(md)
                        if body_chars + total_chars > max_chars:
                            raise ValueError(f"文件解析文本超过限制（{max_chars} 字符）")
            if body:
                add_segment(sections, "\n".join(body), 0, heading)
            if not sections and heading:
                sections.append({"text": heading, "page": 0, "section": heading})
            return sections
        if ext == "xlsx":
            import openpyxl

            wb = openpyxl.load_workbook(str(p), read_only=True, data_only=True)
            try:
                sections = []
                for ws in wb.worksheets:
                    rows: list[str] = []
                    sheet_chars = 0
                    for row in ws.iter_rows(values_only=True):
                        row_text = "\t".join("" if cell is None else str(cell) for cell in row)
                        if row_text.strip():
                            rows.append(row_text)
                            sheet_chars += len(row_text)
                            if sheet_chars + total_chars > max_chars:
                                raise ValueError(f"文件解析文本超过限制（{max_chars} 字符）")
                    add_segment(sections, "\n".join(rows), 0, ws.title)
                return sections
            finally:
                wb.close()
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001
        logger.warning("提取文本失败 {}: {}", file_path, e)
        return []
    return []


def extract_text(file_path: str, file_type: str) -> str:
    """Extract plain text for validation and preview callers."""
    return "\n".join(
        segment["text"] for segment in extract_document_segments(file_path, file_type)
    )


def split_chunks(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    """按字符窗口切分文本，尽量在换行/句号等语义边界断开，支持重叠。"""
    text = (text or "").strip()
    if not text:
        return []
    chunk_size = max(50, int(chunk_size))
    overlap = max(0, min(int(overlap), chunk_size // 2))

    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + chunk_size, n)
        # 未到末尾时，尝试在语义边界处提前切分
        if end < n:
            cut = -1
            for sep in ("\n", "。", "！", "？", ". ", "! ", "? "):
                cut = text.rfind(sep, start + chunk_size // 2, end)
                if cut != -1:
                    end = cut + len(sep)
                    break
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


def preview_kind(file_type: str) -> str:
    """根据扩展名返回前端预览类型：pdf / image / text / other。"""
    ext = (file_type or "").lower().lstrip(".")
    if ext == "pdf":
        return "pdf"
    if ext in ("png", "jpg", "jpeg", "gif", "bmp", "webp"):
        return "image"
    if ext in ("txt", "md", "docx", "xlsx"):
        return "text"
    return "other"
