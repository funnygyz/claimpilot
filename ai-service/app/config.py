"""配置集中管理：全部走环境变量，禁止在代码里写死密钥。"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_env: str = "dev"
    service_name: str = "claimpilot-ai"
    log_level: str = "INFO"

    # ---- LLM（OpenAI 兼容协议，可指向 DeepSeek / 通义 / 本地 vLLM）----
    llm_base_url: str | None = None
    llm_api_key: str = ""
    llm_model: str = "qwen-plus"
    llm_temperature: float = 0.1
    embedding_model: str = "text-embedding-v3"
    embedding_base_url: str | None = None
    embedding_api_key: str = ""

    # ---- 向量化----
    # backend: api（OpenAI 兼容 /embeddings）| fastembed（本地 ONNX）| hash（仅测试，无语义）
    embedding_backend: str = "api"
    embedding_dim: int = 1024
    embedding_batch_size: int = 32
    embedding_normalize: bool = True
    embedding_cache_enabled: bool = True
    embedding_cache_ttl: int = 86400

    milvus_collection: str = "cp_rule_chunks"

    # ---- 精排（可选；默认复用 embedding 的 key/base）----
    rerank_enabled: bool = True
    rerank_model: str = "BAAI/bge-reranker-v2-m3"
    rerank_base_url: str | None = None
    rerank_api_key: str = ""
    rerank_top_n: int = 20

    # ---- 可观测 ----
    trace_enabled: bool = True
    trace_log_path: str = "logs/traces.jsonl"

    # ---- 存储 ----
    database_url: str = "postgresql+psycopg://claimpilot:claimpilot@127.0.0.1:5432/claimpilot"
    milvus_uri: str = "http://127.0.0.1:19530"
    milvus_token: str = ""
    neo4j_uri: str = "bolt://127.0.0.1:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "claimpilot"
    redis_url: str = "redis://127.0.0.1:6379/0"

    # ---- 可观测 ----
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "http://127.0.0.1:3000"

    # ---- 与工作台（Django）互通 ----
    internal_token: str = "dev-internal-token"
    backend_base_url: str = "http://127.0.0.1:8000"

    # ---- 业务阈值（三档分流）----
    auto_refund_limit: float = 50.0
    manual_refund_limit: float = 500.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
