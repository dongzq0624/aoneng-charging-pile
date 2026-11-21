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

import os
import re
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core import formatters as fmt
from app.core.config import settings
from app.core.database import AsyncSessionLocal, get_db
from app.core.document import extract_text, preview_kind, split_chunks
from app.core.exceptions import BizError, NotFoundError
from app.core.logging import get_logger
from app.core.response import success
from app.models.db.knowledge import KnowledgeCategory, KnowledgeChunk, KnowledgeDoc
from app.models.db.user import User

logger = get_logger(__name__)
router = APIRouter(prefix="/knowledge", tags=["知识库管理"])

# 允许上传的扩展名白名单（规避 python-magic 的 Windows DLL 依赖）
ALLOWED_EXT = {
    ".pdf", ".docx", ".doc", ".txt", ".md",
    ".xlsx", ".xls", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp",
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


def _safe_name(name: str) -> str:
    """清理文件名中的路径分隔符与非法字符，防止目录穿越。"""
    name = os.path.basename(name or "未命名文档")
    return re.sub(r'[\\/:*?"<>|]+', "_", name)


def _remove_file(rel: str) -> None:
    if not rel:
        return
    try:
        fp = _upload_root() / rel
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


# -------------------- 后台分块任务 --------------------

async def run_chunking_task(doc_id: int, chunk_size: int, overlap: int) -> None:
    """后台任务：提取文本 → 清旧分块 → 写入新分块 → 更新文档状态。

    使用独立 DB 会话（请求会话已随响应关闭）。异常时将文档标记为 failed。
    """
    from sqlalchemy import delete as _delete

    async with AsyncSessionLocal() as db:
        doc = await db.get(KnowledgeDoc, doc_id)
        if not doc:
            return
        doc.status = "processing"
        doc.chunk_count = 0
        await db.commit()
        try:
            text = ""
            if doc.file_url:
                fp = _upload_root() / doc.file_url
                if fp.exists():
                    text = extract_text(str(fp), doc.file_type)
            # 清除该文档旧分块
            await db.execute(_delete(KnowledgeChunk).where(KnowledgeChunk.doc_id == doc_id))
            pieces = split_chunks(text, chunk_size, overlap)
            for i, piece in enumerate(pieces):
                db.add(
                    KnowledgeChunk(
                        doc_id=doc_id,
                        parent_id=f"{doc_id}-{i}",
                        content=piece,
                        section=f"片段 {i + 1}",
                        page=1,
                        token_count=max(1, len(piece) // 2),
                    )
                )
            doc.chunk_count = len(pieces)
            doc.status = "ready" if pieces else "failed"
            await db.commit()
            logger.info("分块完成 doc_id={} chunks={}", doc_id, len(pieces))
        except Exception as e:  # noqa: BLE001
            logger.exception("分块失败 doc_id={}: {}", doc_id, e)
            doc.status = "failed"
            await db.commit()


# -------------------- 接口 --------------------

@router.get("/categories")
async def list_categories(
    _: User = Depends(get_current_user),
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
    _: User = Depends(get_current_user),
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
    _: User = Depends(get_current_user),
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
    user: User = Depends(get_current_user),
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
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    category: str = Form("未分类"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXT:
        raise BizError(f"不支持的文件类型：{ext}，支持 PDF / Word / Excel / TXT / Markdown / 图片")
    # 后端兜底：分类必须是已建分类或文档中已存在的分类，否则归为未分类
    # 注意：select(单列) 经 scalars 返回标量值（字符串），不是 ORM 对象
    valid_names = set((await db.scalars(select(KnowledgeCategory.name))).all())
    used_names = {
        c for (c,) in await db.execute(select(KnowledgeDoc.category).distinct())
    }
    if not category or category not in (valid_names | used_names):
        category = "未分类"

    doc = KnowledgeDoc(
        name=file.filename or "未命名文档",
        category=category,
        file_type=ext.lstrip("."),
        file_url="",
        status="processing",
        chunk_count=0,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    # 落盘：uploads/{doc_id}_{安全文件名}
    safe = _safe_name(file.filename or f"doc_{doc.id}")
    rel_name = f"{doc.id}_{safe}"
    fp = _upload_root() / rel_name
    content = await file.read()
    fp.write_bytes(content)
    doc.file_url = rel_name
    await db.commit()

    # 可分块文件自动触发后台分块；图片等仅归档
    if ext in CHUNKABLE_EXT:
        background_tasks.add_task(
            run_chunking_task, doc.id, settings.DEFAULT_CHUNK_SIZE, settings.DEFAULT_CHUNK_OVERLAP
        )
    else:
        doc.status = "ready"
        await db.commit()
    # updated_at 含 onupdate，第二次 commit 后属性过期；异步下必须 refresh 主动加载，
    # 直接访问会触发 MissingGreenlet（db.get 会命中会话缓存的过期实例，同样不行）
    await db.refresh(doc)
    return success(data=_doc_view(doc), message="文档已上传，正在分块处理")


@router.get("/docs/{doc_id}")
async def get_doc(
    doc_id: int,
    user: User = Depends(get_current_user),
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
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(KnowledgeDoc, doc_id)
    if not doc:
        raise NotFoundError("文档不存在")
    if not doc.file_url:
        raise BizError("该文档无原始文件，无法分块")
    background_tasks.add_task(run_chunking_task, doc_id, params.chunk_size, params.chunk_overlap)
    return success(message="分块任务已启动")


@router.get("/docs/{doc_id}/chunks")
async def list_chunks(
    doc_id: int,
    user: User = Depends(get_current_user),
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
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(KnowledgeDoc, doc_id)
    if not doc:
        raise NotFoundError("文档不存在")
    if not doc.file_url or not (_upload_root() / doc.file_url).exists():
        return success(data={"kind": "none", "name": doc.name, "msg": "该文档暂无原始文件，无法预览"})
    kind = preview_kind(doc.file_type)
    if kind == "text":
        content = extract_text(str(_upload_root() / doc.file_url), doc.file_type)
        return success(data={"kind": "text", "name": doc.name, "content": content})
    if kind in ("pdf", "image"):
        return success(data={"kind": kind, "name": doc.name})
    return success(
        data={"kind": "other", "name": doc.name, "msg": "该格式暂不支持在线预览，可下载查看"}
    )


@router.get("/docs/{doc_id}/file")
async def download_file(
    doc_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(KnowledgeDoc, doc_id)
    if not doc:
        raise NotFoundError("文档不存在")
    if not doc.file_url:
        raise NotFoundError("文件不存在")
    fp = _upload_root() / doc.file_url
    if not fp.exists():
        raise NotFoundError("文件不存在")
    return FileResponse(str(fp), filename=doc.name)


@router.delete("/docs/{doc_id}")
async def delete_doc(
    doc_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(KnowledgeDoc, doc_id)
    if not doc:
        raise NotFoundError("文档不存在")
    await db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.doc_id == doc_id))
    await db.delete(doc)
    await db.commit()
    _remove_file(doc.file_url)
    return success(message="删除成功")


class BatchDeleteIn(BaseModel):
    ids: list[int]


@router.post("/docs/batch-delete")
async def batch_delete(
    payload: BatchDeleteIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ids = [int(i) for i in (payload.ids or []) if i]
    if not ids:
        raise BizError("请选择要删除的文档")
    docs = (await db.scalars(select(KnowledgeDoc).where(KnowledgeDoc.id.in_(ids)))).all()
    for d in docs:
        await db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.doc_id == d.id))
        await db.delete(d)
        _remove_file(d.file_url)
    await db.commit()
    return success(message=f"已删除 {len(docs)} 个文档")
