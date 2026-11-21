"""报价 PDF 生成任务（异步）。"""
from __future__ import annotations

from app.core.logging import get_logger
from app.tasks.worker import task

logger = get_logger(__name__)


@task
def generate_quote_pdf(quote_id: int) -> dict:
    """根据报价单生成 PDF，上传 MinIO，回写 pdf_url。"""
    # TODO: 用 reportlab/weasyprint 渲染模板 → 上传 MinIO → 更新 biz_quote.pdf_url
    logger.info("报价 PDF 任务入队: quote_id={}", quote_id)
    return {"quote_id": quote_id, "status": "queued"}
