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

    # Database
    database_url: str  # postgresql+asyncpg://user:pass@localhost:5432/yoga
    db_pool_size: int = 5
    db_max_overflow: int = 5
    db_echo: bool = False

    # Files
    data_dir: Path = BACKEND_DIR / "data"
    storage_dir: Path = BACKEND_DIR / "storage"
    figure_dpi: int = 300

    # Phase 1: simple admin token; real user auth comes with the agent phase
    admin_token: SecretStr

    # Embedding. When enabled, the API loads the model once at startup (lifespan).
    # The tag is stored with every vector: change it whenever model or dtype change,
    # so vectors from different models never get compared.
    embedding_enabled: bool = False
    embedding_model: str = "BAAI/bge-m3"
    embedding_model_tag: str = "bge-m3-bf16"
    embedding_dtype: Literal["float32", "bfloat16"] = "bfloat16"
    embedding_dim: int = 1024
    embedding_max_length: int = 1024  # tokens; longest chunk is ~700 real tokens
    embedding_batch_size: int = 8

    # Glossary query bridge (Turkish pose names -> English/Sanskrit), loaded at startup
    glossary_enabled: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
