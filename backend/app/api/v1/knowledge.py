"""知识库管理接口：文档 / 分块、上传落盘、自动分块、在线预览、删除（单/批）。

路径与前端 src/api/knowledge.ts 对齐：
  GET    /knowledge/docs                  文档列表
  POST   /knowledge/docs/upload           上传文档（落盘 + 后台自动分块）
  GET    /knowledge/docs/{doc_id}         单个文档（含实时分块状态）
  POST   /knowledge/docs/{doc_id}/chunk   手动触发/重新分块（可带参数）
  GET    /knowledge/docs/{doc_id}/chunks  分块列表
  GET    /knowledge/docs/{doc_id}/preview 预览数据（文本内容 / pdf / image 类型）
  GET    /knowledge/docs/{doc_id}/file    下载原始文件
  DELETE /knowledge/docs/{doc_id}         删除单个文档（含分块 + 文件）
  POST   /knowledge/docs/batch-delete     批量删除
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permissions
from app.core import formatters as fmt
from app.core.config import settings
from app.core.database import get_db
from app.core.document import extract_text, preview_kind, validate_uploaded_file
from app.core.exceptions import BizError, NotFoundError
from app.core.logging import get_logger
from app.core.response import success
from app.models.db.knowledge import (
    KnowledgeCategory,
    KnowledgeChunk,
    KnowledgeCleanupJob,
    KnowledgeDoc,
    KnowledgeIngestJob,
)
from app.models.db.user import User

logger = get_logger(__name__)
router = APIRouter(prefix="/knowledge", tags=["知识库管理"])
knowledge_access = require_permissions("knowledge:*")

# 允许上传的扩展名白名单（规避 python-magic 的 Windows DLL 依赖）
ALLOWED_EXT = {
    ".pdf", ".docx", ".txt", ".md", ".xlsx",
}
# 可分块（能提取文本）的扩展名
CHUNKABLE_EXT = {".txt", ".md", ".pdf", ".docx", ".xlsx"}

# 新建分类未指定颜色时的循环取色板
CATEGORY_PALETTE = [
    "#1677ff", "#00c48c", "#13c2c2", "#722ed1",
    "#fa8c16", "#eb2f96", "#fa541c", "#2f54eb",
]


def _pick_color(index: int) -> str:
    return CATEGORY_PALETTE[index % len(CATEGORY_PALETTE)]


def _upload_root() -> Path:
    root = Path(settings.UPLOAD_DIR)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _stored_file(rel: str) -> Path:
    return _upload_root().resolve() / Path(rel).name


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(settings.UPLOAD_READ_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_name(name: str) -> str:
    """清理文件名中的路径分隔符与非法字符，防止目录穿越。"""
    name = os.path.basename(name or "未命名文档").strip().strip(".")
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", name)
    return (name or "未命名文档")[:200]


def _remove_file(rel: str) -> None:
    if not rel:
        return
    try:
        fp = _stored_file(rel)
        if fp.exists():
            fp.unlink()
    except Exception as e:  # noqa: BLE001
        logger.warning("删除物理文件失败 {}: {}", rel, e)


async def _category_info(db: AsyncSession) -> tuple[dict[str, int], dict[str, str], list[str]]:
    """加载分类元信息：返回 (name->文档数, name->颜色, 展示顺序)。

    合并 kb_category 表与 kb_doc 中实际出现的分类，保证历史/孤儿分类也能在侧栏展示。
    """
    rows = (
        await db.scalars(
            select(KnowledgeCategory).order_by(KnowledgeCategory.sort, KnowledgeCategory.id)
        )
    ).all()
    color_map: dict[str, str] = {r.name: r.color for r in rows}
    id_map: dict[str, int] = {r.name: r.id for r in rows}
    order: list[str] = [r.name for r in rows]

    cnt = await db.execute(
        select(KnowledgeDoc.category, func.count(KnowledgeDoc.id)).group_by(KnowledgeDoc.category)
    )
    counts: dict[str, int] = {c: n for c, n in cnt.all() if c}
    for c in counts:
        if c not in color_map:
            color_map[c] = fmt.category_color(c)
            id_map[c] = 0  # 孤儿分类（未建表），无 id，不可删除
            order.append(c)
    return counts, color_map, order


def _doc_view(d: KnowledgeDoc, color_map: dict[str, str] | None = None) -> dict:
    color = color_map.get(d.category) if color_map else None
    if not color:
        color = fmt.category_color(d.category)
    return {
        "id": d.id,
        "name": d.name,
        "category": d.category,
        "file_type": d.file_type,
        "file_url": d.file_url,
        "chunks": d.chunk_count,
        "status": fmt.kb_status_label(d.status),
        "status_code": d.status,
        "updatedAt": fmt.format_datetime(d.updated_at),
        "color": color,
    }


# -------------------- 接口 --------------------

@router.get("/categories")
async def list_categories(
    _: User = Depends(knowledge_access),
    db: AsyncSession = Depends(get_db),
):
    """知识库分类列表（左侧分类栏），含每个分类的文档数。"""
    counts, color_map, order = await _category_info(db)
    id_map = {r.name: r.id for r in (await db.scalars(select(KnowledgeCategory))).all()}
    data = [
        {
            "id": id_map.get(c) or 0,
            "name": c,
            "color": color_map[c],
            "count": counts.get(c, 0),
        }
        for c in order
    ]
    return success(data=data)


class CategoryIn(BaseModel):
    name: str
    color: str | None = None


@router.post("/categories")
async def create_category(
    payload: CategoryIn,
    _: User = Depends(knowledge_access),
    db: AsyncSession = Depends(get_db),
):
    """新建知识库分类。"""
    name = (payload.name or "").strip()
    if not name:
        raise BizError("分类名称不能为空")
    if len(name) > 32:
        raise BizError("分类名称最长 32 个字符")
    exists = await db.scalar(select(KnowledgeCategory).where(KnowledgeCategory.name == name))
    if exists:
        raise BizError(f"分类「{name}」已存在")
    total = await db.scalar(select(func.count(KnowledgeCategory.id))) or 0
    color = (payload.color or "").strip() or _pick_color(total)
    max_sort = await db.scalar(select(func.max(KnowledgeCategory.sort))) or 0
    cat = KnowledgeCategory(name=name, color=color, sort=max_sort + 1)
    db.add(cat)
    await db.commit()
    await db.refresh(cat)
    return success(
        data={"id": cat.id, "name": cat.name, "color": cat.color, "count": 0},
        message="分类已创建",
    )


@router.delete("/categories/{cat_id}")
async def delete_category(
    cat_id: int,
    _: User = Depends(knowledge_access),
    db: AsyncSession = Depends(get_db),
):
    """删除分类：其下文档归入「未分类」。"""
    cat = await db.get(KnowledgeCategory, cat_id)
    if not cat:
        raise NotFoundError("分类不存在")
    if cat.name == "未分类":
        raise BizError("「未分类」为系统保留分类，不可删除")
    docs = (
        await db.scalars(select(KnowledgeDoc).where(KnowledgeDoc.category == cat.name))
    ).all()
    for d in docs:
        d.category = "未分类"
    await db.delete(cat)
    await db.commit()
    return success(message="分类已删除，关联文档已归入「未分类」")


@router.get("/docs")
async def list_docs(
    category: str | None = None,
    user: User = Depends(knowledge_access),
    db: AsyncSession = Depends(get_db),
):
    _, color_map, _ = await _category_info(db)
    stmt = select(KnowledgeDoc).order_by(KnowledgeDoc.created_at.desc())
    if category:
        stmt = stmt.where(KnowledgeDoc.category == category)
    rows = (await db.scalars(stmt)).all()
    return success(data=[_doc_view(d, color_map) for d in rows])


@router.post("/docs/upload")
async def upload_doc(
    file: UploadFile = File(...),
    category: str = Form("未分类"),
    user: User = Depends(knowledge_access),
    db: AsyncSession = Depends(get_db),
):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXT:
        raise BizError(f"不支持的文件类型：{ext}，支持 PDF / DOCX / XLSX / TXT / Markdown")
    safe = _safe_name(file.filename or "未命名文档")
    upload_root = _upload_root().resolve()
    temp_path = upload_root / f".upload-{uuid.uuid4().hex}.tmp"
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    total_bytes = 0
    digest = hashlib.sha256()
    final_path: Path | None = None

    try:
        with temp_path.open("xb") as output:
            while chunk := await file.read(settings.UPLOAD_READ_CHUNK_SIZE):
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise BizError(
                        f"文件大小不能超过 {settings.MAX_UPLOAD_SIZE_MB} MB",
                        code=413,
                        status_code=413,
                    )
                digest.update(chunk)
                output.write(chunk)

        try:
            await asyncio.to_thread(validate_uploaded_file, str(temp_path), ext)
        except ValueError as exc:
            raise BizError(str(exc)) from exc

        content_hash = digest.hexdigest()
        # 后端兜底：分类必须是已建分类或文档中已存在的分类，否则归为未分类
        valid_names = set((await db.scalars(select(KnowledgeCategory.name))).all())
        used_names = {
            c for (c,) in await db.execute(select(KnowledgeDoc.category).distinct())
        }
        if not category or category not in (valid_names | used_names):
            category = "未分类"

        content_hash = hashlib.sha256(
            f"{category}\0{content_hash}".encode("utf-8")
        ).hexdigest()

        duplicate = await db.scalar(
            select(KnowledgeIngestJob)
            .join(KnowledgeDoc, KnowledgeDoc.id == KnowledgeIngestJob.doc_id)
            .where(
                KnowledgeIngestJob.content_hash == content_hash,
                KnowledgeDoc.category == category,
            )
        )
        if duplicate:
            raise BizError("该分类中已存在内容相同的文件")

        chunkable = ext in CHUNKABLE_EXT
        doc = KnowledgeDoc(
            name=safe,
            category=category,
            file_type=ext.lstrip("."),
            file_url="",
            status="pending" if chunkable else "ready",
            chunk_count=0,
        )
        db.add(doc)
        await db.flush()

        rel_name = f"{doc.id}_{safe}"
        final_path = upload_root / rel_name
        os.replace(temp_path, final_path)
        doc.file_url = rel_name
        db.add(
            KnowledgeIngestJob(
                doc_id=doc.id,
                content_hash=content_hash,
                status="pending" if chunkable else "completed",
            )
        )
        await db.commit()
        await db.refresh(doc)
        message = "文档已上传，等待索引处理" if chunkable else "文档已上传"
        return success(data=_doc_view(doc), message=message)
    except IntegrityError as exc:
        await db.rollback()
        if final_path and final_path.exists():
            final_path.unlink(missing_ok=True)
        raise BizError("该分类中已存在内容相同的文件") from exc
    except Exception:
        await db.rollback()
        if final_path and final_path.exists():
            final_path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
        temp_path.unlink(missing_ok=True)


@router.get("/docs/{doc_id}")
async def get_doc(
    doc_id: int,
    user: User = Depends(knowledge_access),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(KnowledgeDoc, doc_id)
    if not doc:
        raise NotFoundError("文档不存在")
    _, color_map, _ = await _category_info(db)
    return success(data=_doc_view(doc, color_map))


class ChunkParams(BaseModel):
    chunk_size: int = 500
    chunk_overlap: int = 50


@router.post("/docs/{doc_id}/chunk")
async def trigger_chunk(
    doc_id: int,
    params: ChunkParams,
    user: User = Depends(knowledge_access),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(KnowledgeDoc, doc_id)
    if not doc:
        raise NotFoundError("文档不存在")
    if not doc.file_url:
        raise BizError("该文档无原始文件，无法分块")
    if doc.file_type not in {ext.lstrip(".") for ext in CHUNKABLE_EXT}:
        raise BizError("该文件类型不支持分块")
    job = await db.scalar(
        select(KnowledgeIngestJob).where(KnowledgeIngestJob.doc_id == doc_id)
    )
    if job and job.status == "processing":
        return success(message="分块任务正在执行")
    if not job:
        file_path = _stored_file(doc.file_url)
        raw_hash = await asyncio.to_thread(_sha256_file, file_path)
        digest = hashlib.sha256(
            f"{doc.category}\0{raw_hash}".encode("utf-8")
        ).hexdigest()
        job = KnowledgeIngestJob(doc_id=doc_id, content_hash=digest)
        db.add(job)
    job.status = "pending"
    job.attempts = 0
    job.error = None
    job.locked_at = None
    doc.status = "pending"
    doc.chunk_count = 0
    await db.commit()
    return success(message="分块任务已进入队列")


@router.get("/docs/{doc_id}/chunks")
async def list_chunks(
    doc_id: int,
    user: User = Depends(knowledge_access),
    db: AsyncSession = Depends(get_db),
):
    rows = await db.scalars(
        select(KnowledgeChunk).where(KnowledgeChunk.doc_id == doc_id).order_by(KnowledgeChunk.id)
    )
    data = [
        {
            "id": c.id,
            "doc_id": c.doc_id,
            "content": c.content,
            "section": c.section,
            "page": c.page,
            "tokens": c.token_count,
        }
        for c in rows
    ]
    return success(data=data)


@router.get("/docs/{doc_id}/preview")
async def preview_doc(
    doc_id: int,
    user: User = Depends(knowledge_access),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(KnowledgeDoc, doc_id)
    if not doc:
        raise NotFoundError("文档不存在")
    file_path = _stored_file(doc.file_url) if doc.file_url else None
    if not file_path or not file_path.exists():
        return success(data={"kind": "none", "name": doc.name, "msg": "该文档暂无原始文件，无法预览"})
    kind = preview_kind(doc.file_type)
    if kind == "text":
        content = extract_text(str(file_path), doc.file_type)
        return success(data={"kind": "text", "name": doc.name, "content": content})
    if kind in ("pdf", "image"):
        return success(data={"kind": kind, "name": doc.name})
    return success(
        data={"kind": "other", "name": doc.name, "msg": "该格式暂不支持在线预览，可下载查看"}
    )


@router.get("/docs/{doc_id}/file")
async def download_file(
    doc_id: int,
    user: User = Depends(knowledge_access),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(KnowledgeDoc, doc_id)
    if not doc:
        raise NotFoundError("文档不存在")
    if not doc.file_url:
        raise NotFoundError("文件不存在")
    fp = _stored_file(doc.file_url)
    if not fp.exists():
        raise NotFoundError("文件不存在")
    return FileResponse(str(fp), filename=doc.name)


@router.delete("/docs/{doc_id}")
async def delete_doc(
    doc_id: int,
    user: User = Depends(knowledge_access),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(KnowledgeDoc, doc_id)
    if not doc:
        raise NotFoundError("文档不存在")
    await db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.doc_id == doc_id))
    db.add(KnowledgeCleanupJob(doc_id=doc_id, file_url=doc.file_url, delete_file=True))
    await db.delete(doc)
    await db.commit()
    return success(message="文档已删除，文件与向量将在后台清理")


class BatchDeleteIn(BaseModel):
    ids: list[int]


@router.post("/docs/batch-delete")
async def batch_delete(
    payload: BatchDeleteIn,
    user: User = Depends(knowledge_access),
    db: AsyncSession = Depends(get_db),
):
    ids = [int(i) for i in (payload.ids or []) if i]
    if not ids:
        raise BizError("请选择要删除的文档")
    docs = (await db.scalars(select(KnowledgeDoc).where(KnowledgeDoc.id.in_(ids)))).all()
    for d in docs:
        await db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.doc_id == d.id))
        db.add(KnowledgeCleanupJob(doc_id=d.id, file_url=d.file_url, delete_file=True))
        await db.delete(d)
    await db.commit()
    return success(message=f"已删除 {len(docs)} 个文档，文件与向量将在后台清理")
