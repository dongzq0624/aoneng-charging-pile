"""应用配置加载（环境变量）。

经验教训：字段名必须与环境变量名精确对齐；SettingsConfigDict 只定义一次，
避免重复赋值导致前一次配置被静默覆盖。
"""
from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# 开发态默认 JWT 密钥：仅允许 APP_ENV != prod 时使用
DEV_DEFAULT_JWT_SECRET = "dev-secret-change-me"
# 生产环境 JWT 密钥最小长度（HS256 安全基线）
PROD_JWT_SECRET_MIN_LENGTH = 32


class Settings(BaseSettings):
    """全局配置。字段名即环境变量名（不区分大小写）。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---- 应用 ----
    APP_NAME: str = "充电桩 RAG+Agent 智能客服平台"
    APP_ENV: str = "dev"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    DEBUG: bool = True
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
    PARENT_CHUNK_TOKENS: int = 800
    CHILD_CHUNK_TOKENS: int = 200
    CHILD_CHUNK_OVERLAP: float = 0.2
    EMBEDDING_BATCH_SIZE: int = 8
    EMBEDDING_MAX_CONCURRENCY: int = Field(default=8, ge=1, le=8)
    # Encoding can be tuned per machine; cap the wait so stalled inference does
    # not keep ingestion requests waiting indefinitely.
    EMBEDDING_ENCODE_TIMEOUT_SECONDS: float = Field(default=180.0, gt=0, le=300.0)
    MILVUS_INSERT_BATCH_SIZE: int = 32
    RAG_RELEVANCE_THRESHOLD: float = 0.5
    RAG_MIN_QUERY_TERM_COVERAGE: float = 0.25
    # 中文按字符近似 token（1 token ≈ 1.5~2 字符），用于按 token 预算换算字符窗口
    CHARS_PER_TOKEN: float = 1.6

    # ---- 检索/排序 Top-K（所有 RAG pipeline 路径统一从此读取）----
    VECTOR_SEARCH_TOP_K: int = 20        # Milvus 向量路召回上限
    BM25_SEARCH_TOP_K: int = 20          # ES BM25 路召回上限
    PRE_RERANK_TOP_K: int = 12           # Cross-encoder 预筛选 candidates（向量+BM25 RRF 融合后精排前裁剪）
    RERANK_TOP_K: int = 5                # Cross-encoder 精排后最终保留的 chunks 数（喂给 generate）
    CONTEXT_MAX_CHARS: int = 4000        # generate prompt 拼 context 时的硬上限（超过截断，防 token 爆炸）
    HISTORY_MAX_TURNS: int = 8           # generate 时保留的最近对话轮数
    RRF_K: int = 60                      # Reciprocal Rank Fusion 平滑参数
    RRF_WEIGHT_MILVUS: float = 0.6       # RRF 融合 Milvus 路的权重（BM25 = 1 - 此值）
    RRF_WEIGHT_BM25: float = 0.4         # RRF 融合 BM25 路的权重
    SEMANTIC_CACHE_ENABLED: bool = True  # 语义缓存开关（Redis + Milvus）
    QUERY_REWRITE_ENABLED: bool = True   # 查询改写开关

    # ---- A+B 组合优化参数（QueryPlanner + 自适应早停）----
    # QueryPlanner：结构化检索计划生成
    QUERY_PLANNER_ENABLED: bool = True                # QueryPlanner 开关
    QUERY_PLANNER_MODEL: str = "qwen3.7-text-mini"    # QueryPlanner 用的轻量 LLM
    QUERY_PLANNER_TEMPERATURE: float = 0.1            # 低温度保证 JSON 输出稳定
    QUERY_PLANNER_USE_RULES_FIRST: bool = True        # 先规则提取 hard_tokens，LLM 只做 query_type 分类

    # 自适应早停：召回质量门控
    RECALL_EXPAND_TRIGGER_MILVUS_TOP5_GOOD: int = 3   # Milvus top5 中 ≥0.7 的数量不足 → 触发 rewrite 第二波
    RECALL_EXPAND_TRIGGER_BM25_TOP5_GOOD: int = 3     # BM25 top5 中命中数不足 → 触发 rewrite 第二波
    RECALL_EXPAND_MILVUS_GOOD_SCORE: float = 0.7      # Milvus "好"分数阈值
    RECALL_EXPAND_BM25_GOOD_SCORE: float = 0.5        # BM25 "好"分数阈值

    # 自适应去冗余：RRF 后 parent 级 cosine 去重
    DEDUP_PARENT_SIMILARITY_THRESHOLD: float = 0.8    # cosine > 此值的 parent 视为冗余，只留最高分一个

    # Cross-encoder 门控 + 早停
    MIN_TOP1_SCORE: float = 0.25                      # Cross-encoder 拒答门控阈值（原 0.3，下调 + hard_tokens 旁路）
    RERANK_EARLY_STOP_ENABLED: bool = True            # Cross-encoder 早停开关
    RERANK_EARLY_STOP_TOP3_SCORE: float = 0.75        # top3 都 > 此分数就停止 rerank
    RERANK_EARLY_STOP_MIN_PAIRS: int = 6              # 至少跑多少 pair 再考虑早停

    # RRF 动态权重（按 query_type）
    RRF_WEIGHT_VECTOR_PRECISION: float = 0.4          # precision_query：BM25 加重（0.4 vs 0.6）
    RRF_WEIGHT_VECTOR_COVERAGE: float = 0.7           # coverage_query：向量加重（0.7 vs 0.3）

    # ---- Redis ----
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0

    # ---- JWT ----
    JWT_SECRET_KEY: str = DEV_DEFAULT_JWT_SECRET
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 120

    # ---- 限流 ----
    RATE_LIMIT_PER_MINUTE: int = 60
    RATE_LIMIT_WINDOW_SECONDS: int = 60

    # ---- 安全 ----
    # 安全响应头中间件开关（N3）
    SECURITY_HEADERS_ENABLED: bool = True
    # 种子管理员密码（R1）：留空时开发环境回退 123456 并标记首登改密；
    # 生产环境（APP_ENV=prod）留空则跳过创建默认管理员，避免默认凭据上线
    SEED_ADMIN_PASSWORD: str = ""

    @model_validator(mode="after")
    def _prod_safety_checks(self) -> "Settings":
        """生产环境启动断言：拒绝默认 JWT 密钥、弱密钥与 DEBUG 模式。"""
        if self.APP_ENV.lower() != "prod":
            return self
        if self.DEBUG:
            raise ValueError("生产环境(APP_ENV=prod)不允许 DEBUG=True，请关闭调试模式")
        if not self.JWT_SECRET_KEY or self.JWT_SECRET_KEY == DEV_DEFAULT_JWT_SECRET:
            raise ValueError(
                "生产环境(APP_ENV=prod)必须通过 JWT_SECRET_KEY 环境变量注入非默认密钥"
            )
        if len(self.JWT_SECRET_KEY) < PROD_JWT_SECRET_MIN_LENGTH:
            raise ValueError(
                f"生产环境 JWT_SECRET_KEY 长度不能少于 {PROD_JWT_SECRET_MIN_LENGTH} 位"
            )
        return self

    # ---- DeepSeek LLM ----
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com/v1"
    DEEPSEEK_CHAT_MODEL: str = "deepseek-chat"
    DEEPSEEK_REASONER_MODEL: str = "deepseek-reasoner"

    # ---- LLM 通用参数 ----
    LLM_TEMPERATURE: float = 0.3
    LLM_MAX_TOKENS: int = 2048
    LLM_FALLBACK_ENABLED: bool = True
    LLM_FALLBACK_MODEL: str = "qwen-plus"

    # ---- 阿里云百炼（LLM 备源 / Embedding / Rerank）----
    DASHSCOPE_API_KEY: str = ""
    DASHSCOPE_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    EMBEDDING_PROVIDER: str = "auto"  # auto=有 key 走阿里云，否则本地
    RERANKER_PROVIDER: str = "auto"   # auto=有 key 走阿里云，否则本地
    ALIYUN_EMBED_MODEL: str = "qwen3.7-text-embedding-flash"
    ALIYUN_EMBED_DIMENSIONS: int = 1024
    ALIYUN_EMBED_MAX_BATCH: int = 20
    ALIYUN_RERANK_MODEL: str = "qwen3.7-text-rerank"

    # ---- Embedding / Rerank ----
    # 优先本地模型目录（ModelScope 下载，离线加载）；不存在时 FlagEmbedding 会回退到 HF repo id
    # 2026-12-11 从 bge-large-zh-v1.5 升级到 bge-m3：
    #   - 维度相同（1024），Milvus collection 不用重建，直接删旧向量插新向量即可
    #   - bge-m3 内置稀疏 Lexical 权重 + 多语言编码，对充电桩精确型号（ANDCE1-240-LC）
    #     和中英混合硬数字（240kW / GB/T 标准号）召回精度显著提升
    #   - 推理速度慢 ~20%（18ms → 22ms/条），可接受（Embedding 不阻塞用户主链路）
    EMBEDDING_MODEL: str = "models/bge-m3"
    EMBEDDING_MODEL_HF: str = "BAAI/bge-m3"
    RERANKER_MODEL: str = "models/bge-reranker-large"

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

    # ---- Langfuse ----
    LANGFUSE_ENABLED: bool = False
    LANGFUSE_HOST: str = "http://127.0.0.1:3000"
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""

    # ---- LangSmith ----
    LANGSMITH_TRACING: bool = False
    LANGSMITH_API_KEY: str = ""
    LANGSMITH_PROJECT: str = "aoneng-charging-pile"
    LANGSMITH_ENDPOINT: str = "https://api.smith.langchain.com"
    USE_LANGGRAPH: bool = True

    # ---- MinerU PDF 深度解析 ----
    MINERU_ENABLED: bool = False
    MINERU_TOKEN: str = ""

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    """单例配置，避免重复读取环境变量。"""
    return Settings()


settings = get_settings()
