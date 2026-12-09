"""应用配置加载（环境变量）。

经验教训：字段名必须与环境变量名精确对齐；SettingsConfigDict 只定义一次，
避免重复赋值导致前一次配置被静默覆盖。
"""
from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    """全局配置。字段名即环境变量名（不区分大小写）。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

 # ---- 应用 ----
    APP_NAME: str = "智能客服平台"
    APP_ENV: str = "dev"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    DEBUG: bool = False
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_cors(cls, v):
        if isinstance(v, str):
 # 支持 JSON 数组字符串或逗号分隔
            import json

            try:
                return json.loads(v)
            except Exception:
                return [x.strip() for x in v.split(",") if x.strip()]
        return v

    @model_validator(mode="after")
    def _prod_safety_checks(self) -> "Settings":
        """生产环境安全断言 — 启动时失败比上线后出事好。"""
        if self.APP_ENV == "prod":
            if self.DEBUG:
 # 不 raise，强制覆盖为 False 并打 log，避免部署脚本忘记改 .env
                self.DEBUG = False
                import sys
                print("[SECURITY] APP_ENV=prod 强制关闭 DEBUG（原 DEBUG=true 已被覆盖）", file=sys.stderr)
        return self

 # ---- 数据库（dev / 生产均使用 MySQL）----
    DATABASE_URL: str = "mysql+asyncmy://root:123456@127.0.0.1:3306/aoneng?charset=utf8mb4"

 # ---- 文件上传（知识库原始文件落盘目录，相对 backend/ 运行目录）----
    UPLOAD_DIR: str = "uploads"
    MAX_UPLOAD_SIZE_MB: int = 100
    MAX_EXTRACTED_TEXT_CHARS: int = 10_000_000
    UPLOAD_READ_CHUNK_SIZE: int = 1024 * 1024
    KNOWLEDGE_JOB_POLL_SECONDS: float = 2.0
    KNOWLEDGE_JOB_MAX_ATTEMPTS: int = 3
    KNOWLEDGE_JOB_STALE_MINUTES: int = 10
    KNOWLEDGE_JOB_HEARTBEAT_SECONDS: float = 30.0
    KNOWLEDGE_CLEANUP_MAX_ATTEMPTS: int = 20
 # 默认分块参数（前端可手动调整）—— 兼容旧单层分块接口
    DEFAULT_CHUNK_SIZE: int = 500
    DEFAULT_CHUNK_OVERLAP: int = 50

 # ---- RAG 父子分块（父块存 MySQL 供上下文展开，子块向量化存 Milvus 供检索）----
 # ---- MinerU 深度 PDF 解析（当前版本增强） ----
    MINERU_TOKEN: str = ""                       # MinerU API token，留空则跳过 MinerU 路径
    MINERU_ENABLED: bool = True                  # 全局开关（False 时一律走原生 pypdf）

    PARENT_CHUNK_TOKENS: int = 1200
    CHILD_CHUNK_TOKENS: int = 250
    CHILD_CHUNK_OVERLAP: float = 50
    EMBEDDING_BATCH_SIZE: int = 8
    EMBEDDING_MAX_CONCURRENCY: int = Field(default=1, ge=1, le=4)
 # Encoding can be tuned per machine; cap the wait so stalled inference does
 # not keep ingestion requests waiting indefinitely.
    EMBEDDING_ENCODE_TIMEOUT_SECONDS: float = Field(default=60.0, gt=0, le=120.0)
    MILVUS_INSERT_BATCH_SIZE: int = 32
    RAG_RELEVANCE_THRESHOLD: float = 0.5
    RAG_MIN_QUERY_TERM_COVERAGE: float = 0.25

 # ---- RAG 检索管线硬编码参数收敛 ----
    VECTOR_SEARCH_TOP_K: int = 20               # Milvus vector search 拉取量
    BM25_SEARCH_TOP_K: int = 20                 # ES BM25 拉取量（每路 query_rewrite）
    PRE_RERANK_TOP_K: int = 20                  # Cross-Encoder 预筛选候选量
    RERANK_TOP_K: int = 5                       # Cross-Encoder 重排后保留量（3 太严会漏"有哪些款式"枚举类 query）
    RRF_K: int = 60                             # Reciprocal Rank Fusion k 参数
    RRF_WEIGHT_MILVUS: float = 2.0              # RRF Milvus 路权重（向量为主）
    RRF_WEIGHT_BM25: float = 1.0                # RRF BM25 路权重
    SCORE_FLOOR_BASE: float = 0.25              # score_floor = max(BASE, top_score × RATIO)
    SCORE_FLOOR_RATIO: float = 0.3              # score_floor 比例项
    CONTEXT_MAX_CHARS: int = 12000              # generate 阶段 context 预算
    HISTORY_MAX_TURNS: int = 8                  # generate 阶段历史轮数注入
    QUERY_REWRITE_ENABLED: bool = True          # RAG query_rewrite 开关（关闭后评测稳定，正式开启质量好）
    SEMANTIC_CACHE_ENABLED: bool = True         # RAG Semantic Cache 开关（热 query 缓存）

 # ---- 引用来源（citations）分层阈值 + margin 门控 ----
 # context 给 LLM 用 top_k 全量（宽松不漏），citations 只显示高置信来源（严格不错）。
 # margin = top1 - top2，衡量 top1 是否有绝对优势。
    CITATION_MIN_SCORE: float = 0.50            # citations 绝对阈值（< 此值的 doc 不显示）
    CITATION_MARGIN_HIGH: float = 0.20          # margin > 此值 → 只显示 top1 doc
    CITATION_MARGIN_LOW: float = 0.10           # margin < 此值 → 前几个都相关，保留所有 ≥ MIN 的 doc
    CITATION_MAX_DOCS: int = 3                  # 最多显示几个来源 doc（防枚举类刷屏）

 # ---- LLM 生成参数 ----
    LLM_TEMPERATURE: float = 0.3                # RAG 场景低温度 → 确定性强、少幻觉（模型默认 0.7 太发散）
    LLM_MAX_TOKENS: int = 1024                  # 限制输出长度，防长文扯远

 # 中文按字符近似 token（1 token ≈ 1.5~2 字符），用于按 token 预算换算字符窗口
    CHARS_PER_TOKEN: float = 1.6

 # ---- Redis ----
    REDIS_URL: str = "redis://localhost:6379/0"

 # ---- JWT ----
    JWT_SECRET_KEY: str = "dev-secret-change-me"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 120

 # ---- 限流 ----
    RATE_LIMIT_PER_MINUTE: int = 60

 # ---- DeepSeek LLM ----
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com/v1"
    DEEPSEEK_CHAT_MODEL: str = "deepseek-chat"
    DEEPSEEK_REASONER_MODEL: str = "deepseek-reasoner"

 # ---- LLM 备源（阿里云百炼） ----
 # 主源（DeepSeek）超时/失败时自动切换到此备源；未配置则跳过备源
 # DASHSCOPE_BASE_URL 已在 Embedding 处配置（compatible-mode），复用同一 OpenAI 兼容端点
    LLM_FALLBACK_ENABLED: bool = True
    LLM_FALLBACK_MODEL: str = "qwen-plus"   # 或 qwen-turbo（更便宜）/ qwen-max（更强）
    LLM_FALLBACK_MAX_RETRIES: int = 1         # 主源失败后备源尝试次数

 # ---- Embedding / Rerank ----
 # 优先本地模型目录（ModelScope 下载，离线加载）；不存在时 FlagEmbedding 会回退到 HF repo id
    EMBEDDING_MODEL: str = "models/bge-large-zh-v1.5"
    EMBEDDING_MODEL_HF: str = "BAAI/bge-large-zh-v1.5"
    RERANKER_MODEL: str = "BAAI/bge-reranker-large"

 # ---- Embedding 提供方 ----
 # auto：配置了 DASHSCOPE_API_KEY 自动走阿里云（推荐，CPU 机器上比本地推理快数十倍）；
 # 未配置则回退本地 FlagModel（离线兜底，CPU 推理较慢）。
 # 也可显式设为 aliyun / local。
    EMBEDDING_PROVIDER: str = "auto"
 # 阿里云百炼（Model Studio）OpenAI 兼容模式。base_url 默认公共兼容端点；
 # 若使用业务空间，替换为 https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1
    DASHSCOPE_API_KEY: str = ""
    DASHSCOPE_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
 # 推荐 text-embedding-v4（默认 1024 维，与现有 Milvus 集合维度一致，无需重建集合）；
 # 更快更省可选 qwen3.7-text-embedding-flash（默认 1024 维）。
    ALIYUN_EMBED_MODEL: str = "text-embedding-v4"
    ALIYUN_EMBED_DIMENSIONS: int = 1024
 # text-embedding-v3/v4 单次最多 10 行；qwen3.7 系列最多 20 行。
    ALIYUN_EMBED_MAX_BATCH: int = 10
    EMBEDDING_API_TIMEOUT_SECONDS: float = 30.0
    EMBEDDING_API_MAX_RETRIES: int = 2

 # ---- Rerank 提供方 ----
 # auto：配置了 DASHSCOPE_API_KEY 自动走阿里云 qwen3.7-text-rerank；
 # 未配置则回退本地 bge-reranker-large（CPU 推理较慢）。
 # 也可显式设为 aliyun / local。
    RERANKER_PROVIDER: str = "auto"
 # qwen3.7-text-rerank：更强更准，支持 500 文档 / 次、30K token / 条
 # qwen3-rerank：更轻量，4K token / 条
    ALIYUN_RERANK_MODEL: str = "qwen3.7-text-rerank"

 # ---- Milvus ----
    MILVUS_HOST: str = "127.0.0.1"
    MILVUS_PORT: int = 19530
    MILVUS_COLLECTION: str = "aoneng_chunks"
    MILVUS_ALLOW_LITE_FALLBACK: bool = False

 # ---- Elasticsearch ----
    ES_HOSTS: List[str] = ["http://127.0.0.1:9200"]

    @field_validator("ES_HOSTS", mode="before")
    @classmethod
    def _parse_es(cls, v):
        if isinstance(v, str):
            import json

            try:
                return json.loads(v)
            except Exception:
                return [x.strip() for x in v.split(",") if x.strip()]
        return v

 # ---- MinIO ----
    MINIO_ENDPOINT: str = "127.0.0.1:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_BUCKET: str = "aoneng"
    MINIO_SECURE: bool = False

 # ---- RabbitMQ ----
    RABBITMQ_URL: str = "amqp://guest:guest@127.0.0.1:5672//"

 # ---- LangSmith（LangChain / LangGraph tracing）----
 # 官方托管平台：https://smith.langchain.com
 # LangChain 1.5+ 自动读 LANGSMITH_* 环境变量，无需手动初始化
    LANGSMITH_TRACING: bool = False
    LANGSMITH_API_KEY: str = ""
    LANGSMITH_PROJECT: str = "aoneng-charging-pile"
    LANGSMITH_ENDPOINT: str = "https://api.smith.langchain.com"

 # ---- LangGraph 编排器开关（阶段 D）----
 # true 时 run_agent_stream 走 LangGraph StateGraph + checkpoint，
 # false 时走手搓状态机（保留作 fallback）
    USE_LANGGRAPH: bool = True

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

@lru_cache
def get_settings() -> Settings:
    """单例配置，避免重复读取环境变量。"""
    return Settings()

settings = get_settings()

# ---- 同步关键环境变量到 os.environ ----
# pydantic-settings 的 Settings 类能读 .env，但不会写 os.environ。
# LangChain / LangGraph / LangSmith 的 SDK 直接读 os.environ，
# 所以把这些字段同步过去，确保 SDK 能正确生效。
import os as _os

_SYNC_TO_ENV = [
    ("LANGSMITH_TRACING", str(settings.LANGSMITH_TRACING).lower()),
    ("LANGSMITH_API_KEY", settings.LANGSMITH_API_KEY),
    ("LANGSMITH_PROJECT", settings.LANGSMITH_PROJECT),
    ("LANGSMITH_ENDPOINT", settings.LANGSMITH_ENDPOINT),
    ("USE_LANGGRAPH", str(settings.USE_LANGGRAPH).lower()),
]

for _key, _val in _SYNC_TO_ENV:
    if _val and _key not in _os.environ:
        _os.environ[_key] = _val
