from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SKA_", env_file=".env", extra="ignore")

    corpus_dir: Path = Path("data/corpus")
    qdrant_url: str | None = None
    qdrant_path: Path = Path("var/qdrant")
    collection: str = "ska_chunks"
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen3:8b"
    embed_model: str = "nomic-embed-text"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    key_db_path: Path = Path("var/keys.sqlite")
    key_pepper: str
    audit_log_path: Path = Path("var/log/audit.jsonl")
    test_keys_path: Path = Path("var/secrets/test_keys.env")
    min_latency_ms: int = 150
    retrieval_k: int = 5
    candidate_k: int = 20
    relevance_threshold: float = 0.30
    mcp_allowed_hosts: str = "localhost,localhost:*,127.0.0.1,127.0.0.1:*,[::1]:*,api,api:*,host.docker.internal:*"
    chunk_strategy: Literal["section", "chapter"] = "section"


@lru_cache
def get_settings() -> Settings:
    return Settings()
