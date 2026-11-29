from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_prefix="YOGA_",
        extra="ignore",
    )

    env: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"

    # Veritabanı
    database_url: str  # postgresql+asyncpg://user:pass@localhost:5432/yoga
    db_pool_size: int = 5
    db_max_overflow: int = 5
    db_echo: bool = False

    # Dosyalar
    data_dir: Path = BACKEND_DIR / "data"
    storage_dir: Path = BACKEND_DIR / "storage"
    figure_dpi: int = 300

    # Faz 1: basit admin token; kullanıcı auth'u agent fazında
    admin_token: SecretStr

    # Embedding — Faz 1'de kapalı
    embedding_enabled: bool = False
    embedding_model: str = "BAAI/bge-m3"
    embedding_model_tag: str = "bge-m3@v1"
    embedding_dim: int = 1024
    embedding_batch_size: int = 8


@lru_cache
def get_settings() -> Settings:
    return Settings()
