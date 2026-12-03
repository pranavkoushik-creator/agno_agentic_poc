"""Central configuration for AyurVaidya.

Everything tunable lives here and is overridable through environment variables
(prefix ``AYURVAIDYA_``) or a local ``.env`` file.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# The two strictly isolated knowledge bases (Dual Hybrid RAG).
COLLECTION_SAMHITAS = "ayurveda_samhitas"
COLLECTION_SAFETY = "herb_drug_safety"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AYURVAIDYA_",
        env_file=str(PROJECT_ROOT / ".env"),
        extra="ignore",
    )

    # LLM (provider-agnostic: swap with one env var)
    llm_provider: Literal["ollama", "openai", "anthropic", "gemini"] = "ollama"
    llm_model: str = "llama3.1:latest"
    judge_model: str = ""
    ollama_host: str = "http://localhost:11434"
    llm_temperature: float = 0.2
    ollama_num_ctx: int = 8192

    # Knowledge
    qdrant_path: str = "data/qdrant"
    embed_model: str = "BAAI/bge-small-en-v1.5"
    embed_dims: int = 384
    retrieval_top_k: int = 6

    # Persistence
    db_file: str = "data/ayurvaidya.db"

    # Security
    auth_enabled: bool = False
    jwt_secret: str = "dev-secret-change-me-dev-secret-change-me"
    jwt_algorithm: str = "HS256"

    # Server
    host: str = "127.0.0.1"
    port: int = 7777

    @property
    def qdrant_dir(self) -> Path:
        p = Path(self.qdrant_path)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def db_path(self) -> Path:
        p = Path(self.db_file)
        return p if p.is_absolute() else PROJECT_ROOT / p


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
CURATED_DIR = DATA_DIR / "curated"
PROCESSED_DIR = DATA_DIR / "processed"
