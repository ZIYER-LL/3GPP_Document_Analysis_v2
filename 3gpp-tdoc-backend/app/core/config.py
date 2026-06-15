import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    # =========================
    # App 基础配置
    # =========================
    app_name: str = os.getenv(
        "APP_NAME",
        "3GPP Document Analysis Agent Platform",
    )
    app_version: str = os.getenv("APP_VERSION", "0.1.0")
    environment: str = os.getenv("ENVIRONMENT", "development")
    debug: bool = os.getenv("DEBUG", "true").lower() in {"1", "true", "yes", "on"}

    api_v1_prefix: str = os.getenv("API_V1_PREFIX", "/api/v1")

    # =========================
    # Database
    # =========================
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql://postgres:password@127.0.0.1:5432/3gpp_ai",
    )

    # =========================
    # Model Service
    # =========================
    model_service_url: str = os.getenv(
        "MODEL_SERVICE_URL",
        "http://127.0.0.1:9000",
    )

    # =========================
    # Qdrant
    # =========================
    qdrant_url: str = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")
    qdrant_api_key: str = os.getenv("QDRANT_API_KEY", "")
    qdrant_collection: str = os.getenv("QDRANT_COLLECTION", "knowledge_chunks")

    # =========================
    # Embedding
    # =========================
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
    embedding_dim: int = int(os.getenv("EMBEDDING_DIM", "1024"))

    # =========================
    # Redis / Working Memory
    # =========================
    redis_url: str = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    redis_prefix: str = os.getenv("REDIS_PREFIX", "3gpp_agent")
    working_memory_ttl_seconds: int = int(
        os.getenv("WORKING_MEMORY_TTL_SECONDS", "86400")
    )
    working_memory_max_turns: int = int(
        os.getenv("WORKING_MEMORY_MAX_TURNS", "12")
    )

    # =========================
    # File Paths
    # =========================
    upload_dir: str = os.getenv("UPLOAD_DIR", "./uploads")
    download_dir: str = os.getenv("DOWNLOAD_DIR", "./downloads")
    report_dir: str = os.getenv("REPORT_DIR", "./reports")

    # =========================
    # Request / Retry
    # =========================
    request_timeout_seconds: int = int(
        os.getenv("REQUEST_TIMEOUT_SECONDS", "240")
    )
    max_retry_times: int = int(os.getenv("MAX_RETRY_TIMES", "2"))


settings = Settings()