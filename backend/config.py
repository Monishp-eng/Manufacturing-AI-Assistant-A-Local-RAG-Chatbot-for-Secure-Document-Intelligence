"""Configuration for the localhost Manufacturing RAG chatbot."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = BACKEND_DIR / "data"


class Settings(BaseSettings):
    """Application settings loaded from backend/.env."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    API_HOST: str = "127.0.0.1"
    API_PORT: int = 8000
    DEBUG: bool = True

    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    FRONTEND_URL: str = "http://localhost:5173"

    DATA_DIR: Path = DEFAULT_DATA_DIR
    UPLOAD_DIR: Path = DEFAULT_DATA_DIR / "uploads"
    SESSION_DIR: Path = DEFAULT_DATA_DIR / "sessions"
    CHROMA_DB_PATH: Path = DEFAULT_DATA_DIR / "chroma"
    DOCUMENT_INDEX_PATH: Path = DEFAULT_DATA_DIR / "documents.json"
    TEMP_DIR: Path = DEFAULT_DATA_DIR / "temp"
    CACHE_DIR: Path = DEFAULT_DATA_DIR / "text_cache"
    DB_PATH: Path = DEFAULT_DATA_DIR / "metadata.db"

    CHROMA_COLLECTION_NAME: str = "manufacturing_documents"
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    EMBEDDING_BATCH_SIZE: int = 32
    RERANKER_MODEL: str = "BAAI/bge-reranker-large"
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 200
    TOP_K_INITIAL_RETRIEVAL: int = 20
    TOP_K_RETRIEVAL: int = 5
    SEMANTIC_WEIGHT: float = 0.6
    BM25_WEIGHT: float = 0.4
    RETRIEVAL_SCORE_THRESHOLD: float = 0.05
    MAX_UPLOAD_SIZE_MB: int = 500

    LLM_PROVIDER: Literal["gemini", "local"] = "local"
    # Ollama model name (default)
    LLM_MODEL_NAME: str = "llama3.2"
    LLM_TEMPERATURE: float = 0.2
    LLM_MAX_OUTPUT_TOKENS: int = 1024
    LLM_MAX_TOKENS: int = 1024
    GEMINI_TIMEOUT_SECONDS: int = 30
    GEMINI_MAX_RETRIES: int = 3
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-flash-latest"
    LLM_HEALTH_TIMEOUT: int = 2

    ENABLE_LOCAL_FALLBACK: bool = True
    ALLOWED_FILE_TYPES: str = "pdf"
    CHAT_HISTORY_LIMIT: int = 100
    SESSION_TIMEOUT_MINUTES: int = 60
    ENABLE_OCR: bool = False

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def allowed_extensions(self) -> set[str]:
        return {item.strip().lower() for item in self.ALLOWED_FILE_TYPES.split(",") if item.strip()}

    @model_validator(mode='after')
    def check_llm_settings(self) -> Settings:
        if self.LLM_PROVIDER == 'local' and not self.LLM_MODEL_NAME:
            raise ValueError('LLM_MODEL_NAME must be set when LLM_PROVIDER is local')
        return self

    @property
    def upload_path(self) -> Path:
        return Path(self.UPLOAD_DIR)

    def ensure_directories(self) -> None:
        for path in [self.DATA_DIR, self.UPLOAD_DIR, self.SESSION_DIR, self.CHROMA_DB_PATH, self.TEMP_DIR, self.CACHE_DIR]:
            Path(path).mkdir(parents=True, exist_ok=True)
        if not self.DOCUMENT_INDEX_PATH.parent.exists():
            self.DOCUMENT_INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_directories()
