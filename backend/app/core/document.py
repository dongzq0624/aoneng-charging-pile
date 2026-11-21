"""文档文本提取与分块工具（轻量实现，不依赖重型 AI 栈）。

支持：txt / md / pdf / docx / xlsx 的文本提取；基于字符窗口 + 语义边界的分块。
用于知识库上传后的自动分块与在线预览（文本类）。
"""
from __future__ import annotations

from pathlib import Path

from app.core.logging import get_logger

logger = get_logger(__name__)

# 可提取文本的扩展名（小写，不含点）
TEXT_EXTRACTABLE = {"txt", "md", "pdf", "docx", "xlsx"}
# 可在线预览的扩展名
PREVIEWABLE = TEXT_EXTRACTABLE | {"png", "jpg", "jpeg", "gif", "bmp", "webp"}


def extract_text(file_path: str, file_type: str) -> str:
    """从原始文件提取纯文本；失败返回空串（不抛异常，避免阻断上传流程）。"""
    ext = (file_type or "").lower().lstrip(".")
    p = Path(file_path)
    if not p.exists():
        return ""
    try:
        if ext in ("txt", "md"):
            return p.read_text(encoding="utf-8", errors="ignore")
        if ext == "pdf":
            from pypdf import PdfReader

            reader = PdfReader(str(p))
            return "\n".join((page.extract_text() or "") for page in reader.pages)
        if ext == "docx":
            import docx

            document = docx.Document(str(p))
            return "\n".join(par.text for par in document.paragraphs if par.text)
        if ext == "xlsx":
            import openpyxl

            wb = openpyxl.load_workbook(str(p), read_only=True, data_only=True)
            rows: list[str] = []
            for ws in wb.worksheets:
                for row in ws.iter_rows(values_only=True):
                    rows.append("\t".join("" if c is None else str(c) for c in row))
            wb.close()
            return "\n".join(rows)
    except Exception as e:  # noqa: BLE001
        logger.warning("提取文本失败 {}: {}", file_path, e)
        return ""
    return ""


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
