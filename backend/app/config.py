"""Konfigurasi aplikasi FastAPI berbasis environment variables."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Product Matcher API"
    app_version: str = "0.2.0"

    database_url: str = "postgresql://admin:admin123@postgres:5432/product_matcher_db"

    qdrant_host: str = "qdrant"
    qdrant_port: int = 6333
    qdrant_collection: str = "products_multilingual"

    embedding_model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    sparse_model_name: str = "Qdrant/bm25"
    fastembed_cache_path: str = "/models_cache"


@lru_cache
def get_settings() -> Settings:
    return Settings()
