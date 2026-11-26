"""RAG 评测历史记录模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, Float, Integer, String, Text

from app.core.database import Base


class RagEvalResult(Base):
    __tablename__ = "rag_eval_result"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trigger_by = Column(String(64), nullable=True, comment="触发人（用户名）")
    total_queries = Column(Integer, default=0)
    recall_at_1 = Column(Float, default=0)
    recall_at_3 = Column(Float, default=0)
    recall_at_5 = Column(Float, default=0)
    mrr = Column(Float, default=0)
    ndcg_at_5 = Column(Float, default=0)
    keyword_hit_rate = Column(Float, default=0)
    bad_case_count = Column(Integer, default=0)
    # 版本指纹 — 用于对比两次评测的配置差异
    config_fingerprint = Column(String(512), nullable=True, comment="PARENT/CHILD/RERANK_TOP_K 等关键配置 hash + 明细")
    # 完整结果 JSON（per_query + per_category + bad_cases）
    result_json = Column(JSON, nullable=True)
    remark = Column(Text, nullable=True, comment="手动备注，如 'PARENT 300 vs 1200 对比'")
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
