from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
SEEDS_DIR = BACKEND_DIR / "seeds"
EVAL_DIR = BACKEND_DIR / "eval"  # datasets/ (gold sets) and reports/ (eval outputs)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_prefix="YOGA_",
        extra="ignore",
    )

    env: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"
    # Browser origins allowed to call the API (the web app). Empty = no CORS headers (same-origin only).
    # Credentials are allowed for these origins only (the refresh cookie, W1); never "*".
    cors_origins: list[str] = []
    log_json: bool = True  # one JSON object per line (src/observability.py); false = plain text for local reading

    # Database
    database_url: str  # postgresql+asyncpg://user:pass@localhost:5432/yoga
    db_pool_size: int = 5
    db_max_overflow: int = 5
    db_echo: bool = False

    # Files
    data_dir: Path = BACKEND_DIR / "data"
    storage_dir: Path = BACKEND_DIR / "storage"
    # User uploads (progress photos): never under a public URL; served to the owner by the API only.
    private_storage_dir: Path = BACKEND_DIR / "storage" / "private"
    photo_max_bytes: int = 8 * 1024 * 1024
    # Shorts studio (W9b): raw lesson videos, processed by a background job with ffmpeg
    shorts_max_bytes: int = 500 * 1024 * 1024
    shorts_max_seconds: int = 3 * 3600
    shorts_raw_retention_days: int = 30
    shorts_interval_seconds: float = 15
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    shorts_font_path: str | None = None  # drawtext font; a DejaVu Bold is searched when empty
    # Push notifications to the phones (M5). "expo" sends through Expo's push service (which hands over
    # to Apple / Google); "log" prints instead (dev); "off" sends nothing.
    push_backend: Literal["off", "log", "expo"] = "off"
    expo_access_token: SecretStr | None = None  # only if "enhanced push security" is on in Expo
    push_interval_seconds: float = 10
    # Trainer applications (W6a): ID images and certificates are encrypted at rest with this key
    # (Fernet: 32 url-safe base64 bytes). Required in prod; dev/test derive one from the JWT secret.
    document_encryption_key: SecretStr | None = None
    document_max_bytes: int = 10 * 1024 * 1024
    account_archive_days: int = 30  # a deleted account can be restored by signing in within this time
    id_document_retention_days: int = 30  # after the application decision

    # Live lessons (W7): LiveKit. The API only signs room tokens; media goes browser <-> LiveKit.
    # Dev: `docker run --rm -p 7880:7880 livekit/livekit-server --dev` (key devkey / secret "secret").
    livekit_url: str = ""  # wss://… as the browser reaches it; empty = live rooms disabled (503)
    livekit_api_key: str = ""
    livekit_api_secret: SecretStr | None = None
    livekit_token_minutes: int = 15

    # Payments (W8a). "fake" = an in-app simulated checkout (dev/test only, refused in prod);
    # "iyzico" = the hosted iyzico Checkout Form (card data never reaches us).
    payment_provider: Literal["fake", "iyzico"] = "fake"
    iyzico_base_url: str = "https://sandbox-api.iyzipay.com"
    iyzico_api_key: str = ""
    iyzico_secret_key: SecretStr | None = None
    # App store subscriptions (M8): RevenueCat calls /api/v1/billing/revenuecat with this value in the
    # Authorization header. Empty = store purchases are not accepted (503).
    revenuecat_webhook_secret: SecretStr | None = None
    # Where the provider sends the browser back after paying (this API, reachable by the browser).
    api_public_url: str = "http://localhost:8000"
    figure_dpi: int = 300

    # Phase 1: simple admin token; real user auth comes with the agent phase
    # Auth (Phase 13). The secret signs every JWT: required, at least 32 characters.
    jwt_secret_key: SecretStr = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    # Initial admin account, created by seed_admin.py only (registration always makes members).
    admin_email: str = ""
    admin_password: SecretStr | None = None

    # Web sessions (W1): the refresh token travels in an httpOnly cookie for clients that ask for it
    # (header X-Auth-Transport: cookie). Secure is fine on http://localhost (a secure context).
    refresh_cookie_secure: bool = True
    # Links in e-mails (password reset) point at the web app.
    app_base_url: str = "http://localhost:5173"
    # Outgoing mail: console (dev, logs codes), smtp (prod), memory (tests), file (browser tests).
    mail_backend: Literal["console", "smtp", "memory", "file"] = "console"
    mail_dir: Path = BACKEND_DIR / "storage" / "dev-mail"  # file backend only
    mail_from: str = "Forma <no-reply@localhost>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = True
    verify_code_minutes: int = 15
    reset_link_minutes: int = 30

    # Abuse limits (Phase 13). Per-client counters live in Postgres (db_services/rate_limit.py).
    rate_limit_enabled: bool = True
    llm_daily_request_limit: int = (
        10  # free plan, per user, rolling 24 h (/chat + /answer); paid plans: shared/plans.py
    )
    background_jobs: bool = True  # tests turn the loops off and call the jobs directly
    lifecycle_interval_minutes: float = 5  # lessons, classes, refunds (2-hour rules)
    housekeeping_interval_hours: float = 6  # expired tokens, old quota and limit rows, monitoring retention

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

    # LLM (Phase 8). Disabled by default; "fake" runs the answer pipeline without an API key.
    llm_enabled: bool = False
    llm_provider: Literal["anthropic", "fake"] = "anthropic"
    llm_strong_model: str = "claude-opus-5-5"
    llm_fast_model: str = "claude-haiku-5-5"
    llm_fallback_model: str | None = "claude-sonnet-5-5"  # used once after transient errors
    llm_timeout_s: float = 60.0
    llm_max_retries: int = 2  # SDK retries with backoff (429, 5xx, connection, timeout)
    # Optional: without it the SDK falls back to ANTHROPIC_API_KEY / `ant auth` profiles.
    anthropic_api_key: SecretStr | None = None

    # Agent (Phase 9-10): where chat threads are kept. "memory" loses them on restart.
    agent_checkpointer: Literal["postgres", "memory"] = "postgres"

    # Safety engine (Phase 11). Pending = not reviewed by an expert. NEVER true outside development.
    safety_use_pending_rules: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
