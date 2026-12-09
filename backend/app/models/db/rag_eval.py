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

 # ===== 检索侧指标（run_eval 产出）=====
    recall_at_1 = Column(Float, default=0)
    recall_at_3 = Column(Float, default=0)
    recall_at_5 = Column(Float, default=0)
    mrr = Column(Float, default=0)
    ndcg_at_5 = Column(Float, default=0)
    keyword_hit_rate = Column(Float, default=0)
    bad_case_count = Column(Integer, default=0, comment="检索侧 Bad Cases 数")

 # ===== 生成侧指标（gen_eval 产出，RAGAS 风格三指标）=====
    faithfulness = Column(Float, default=0, comment="忠实度：回答是否忠于检索上下文（防幻觉）")
    answer_relevance = Column(Float, default=0, comment="答案相关性：回答是否切题")
    answer_correctness = Column(Float, default=0, comment="答案正确性：回答 vs 参考答案语义一致性")
    gen_bad_case_count = Column(Integer, default=0, comment="生成侧 Bad Cases 数（faith 或 correctness < 0.6）")

 # 版本指纹 — 用于对比两次评测的配置差异
    config_fingerprint = Column(String(512), nullable=True, comment="PARENT/CHILD/RERANK_TOP_K 等关键配置 hash + 明细")
 # 完整结果 JSON（per_query + per_category + bad_cases，含检索和生成两侧数据）
    result_json = Column(JSON, nullable=True)
    remark = Column(Text, nullable=True, comment="手动备注，如 'PARENT 300 vs 1200 对比'")
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
