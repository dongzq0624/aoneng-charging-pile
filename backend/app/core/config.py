"""应用配置加载（环境变量）。

经验教训：字段名必须与环境变量名精确对齐；SettingsConfigDict 只定义一次，
避免重复赋值导致前一次配置被静默覆盖。
"""
from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import field_validator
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
    # 默认分块参数（前端可手动调整）
    DEFAULT_CHUNK_SIZE: int = 500
    DEFAULT_CHUNK_OVERLAP: int = 50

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

    # ---- Embedding / Rerank ----
    EMBEDDING_MODEL: str = "bge-large-zh-v1.5"
    RERANKER_MODEL: str = "bge-reranker-large"

    # ---- Milvus ----
    MILVUS_HOST: str = "127.0.0.1"
    MILVUS_PORT: int = 19530
    MILVUS_COLLECTION: str = "aoneng_chunks"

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

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    """单例配置，避免重复读取环境变量。"""
    return Settings()


settings = get_settings()
