from decimal import Decimal
from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.model_price import ModelPrice


class Settings(BaseSettings):
    """Application settings, loaded from environment variables (and .env in development)."""

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "info"

    # Runtime connection: non-superuser role, so Row Level Security is enforced.
    database_url: str = "postgresql+psycopg://agent_app:agent_app@localhost:5432/agentplatform"
    # Migrations connection: owner role, used only by Alembic.
    migration_database_url: str = "postgresql+psycopg://app:app@localhost:5432/agentplatform"
    # Connections each API process keeps open. Connections above the pool size are closed when
    # returned, so a pool smaller than a busy process's need reconnects all the time.
    db_pool_size: int = Field(default=10, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)
    redis_url: str = "redis://localhost:6379/0"

    cors_origins: list[str] = ["http://localhost:3000"]

    # Used to build invitation links, and how long an invitation stays valid.
    frontend_url: str = "http://localhost:3000"
    invitation_ttl_days: int = 7

    # Supabase Auth. The API only needs the project URL: tokens are verified against the
    # project's public keys (JWKS), so no secret is required here.
    supabase_url: str | None = None
    # Where this server itself reaches the sign-in service, if not at the public address above: on a
    # self-hosted server both run side by side (docs/self-hosting.md). Tokens must still name the
    # public address as their issuer.
    supabase_internal_url: str | None = None
    supabase_jwt_audience: str = "authenticated"
    # The publishable key is public by design (it ships in the browser). The API uses it only to
    # ask Supabase's Auth server whether a user's email is confirmed. The same value as the
    # frontend's NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY, so no second variable is needed.
    supabase_publishable_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "SUPABASE_PUBLISHABLE_KEY", "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY"
        ),
    )

    # LLM providers. Providers are swappable: each agent version names its provider and model.
    enabled_llm_providers: list[str] = [
        "gemini",
        "openrouter",
        "groq",
        "mistral",
        "deepseek",
        "custom",
    ]
    gemini_api_key: SecretStr | None = None
    # "free" means Google may use prompts to improve its products: development with fake data only.
    gemini_tier: Literal["free", "paid"] = "free"
    # Whether organizations without a connection of their own may use GEMINI_API_KEY. Unset means
    # yes in development and no in production, where open sign-up would spend the operator's key.
    share_platform_ai_key: bool | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    llm_timeout_seconds: float = 60.0
    # Estimated USD per million tokens, per model name. Empty by default because prices change
    # often: copy them from the provider's pricing page into MODEL_PRICES (JSON). A run whose
    # agent has a cost budget is refused for a model with no price here (see docs/engine.md).
    model_prices: dict[str, ModelPrice] = {}
    anthropic_api_key: SecretStr | None = None

    # Platform ceilings for per-agent run limits (agents may choose lower values).
    agent_max_iterations_ceiling: int = 25
    agent_max_tool_calls_ceiling: int = 100
    agent_timeout_ceiling_seconds: int = 300
    agent_token_budget_ceiling: int = 500_000
    agent_cost_budget_ceiling_usd: float = 5.0

    # How long a person has to approve or reject an action before it expires (Phase 4).
    approval_expiry_hours: int = Field(default=24, ge=1, le=168)

    # Run limits for an organization that has not set its own (Phase 5B). A run reserves its token
    # budget against the daily quota when it is created, so these also bound simultaneous starts.
    org_default_max_concurrent_runs: int = Field(default=5, ge=1)
    org_default_daily_token_quota: int = Field(default=500_000, ge=1_000)
    org_default_daily_cost_quota_usd: Decimal | None = Field(default=None, gt=0)

    # Crash recovery (Phase 5C). A worker writes a heartbeat every RUN_HEARTBEAT_SECONDS; a running
    # run whose heartbeat is older than RUN_STALE_SECONDS has lost its worker. The scheduler looks
    # for such runs every RUN_RECOVERY_INTERVAL_SECONDS and re-queues each from its last checkpoint,
    # at most RUN_MAX_ATTEMPTS times in all.
    run_heartbeat_seconds: float = Field(default=15.0, gt=0)
    run_stale_seconds: float = Field(default=60.0, gt=0)
    run_recovery_interval_seconds: int = Field(default=30, ge=5)
    run_max_attempts: int = Field(default=3, ge=1, le=10)

    # How hard the platform may lean on a model provider, across all workers (Phase 5B). Both are
    # per provider name; a provider that is not listed is unlimited. Calls wait up to
    # PROVIDER_WAIT_SECONDS for a free slot and then fail with a clear message.
    provider_max_concurrent_calls: dict[str, int] = {"gemini": 4}
    provider_calls_per_minute: dict[str, int] = {}
    provider_wait_seconds: float = Field(default=30.0, gt=0)

    # Live run streaming (Phase 5A): how often the stream looks for new events, how often it
    # sends a keep-alive when nothing happened, and how long one connection lives before the
    # client reconnects from the last sequence number it saw.
    run_stream_poll_seconds: float = Field(default=1.0, gt=0, le=10)
    run_stream_heartbeat_seconds: float = Field(default=15.0, gt=0)
    run_stream_max_seconds: float = Field(default=300.0, gt=0)

    # API keys (Phase 6B): requests per minute allowed per key unless the key sets its own, and the
    # most a key may ask for. Counted in Redis, shared by every API process.
    api_key_default_rate_limit_per_minute: int = Field(default=60, ge=1)
    api_key_max_rate_limit_per_minute: int = Field(default=1200, ge=1)

    # Requests per minute one signed-in person may make, counted in Redis by account, before the
    # database is touched. The web app makes a few per page and polls what is waiting, so a busy
    # person stays far below this; a script that loops does not.
    user_rate_limit_per_minute: int = Field(default=300, ge=60, le=6000)
    # The largest request body the API reads at all. The biggest real one, an agent version, is a
    # few tens of KB; webhooks have their own smaller limit.
    max_request_body_bytes: int = Field(default=1_048_576, ge=65_536, le=8_388_608)

    # Schedules (Phase 6C): how often the scheduler looks for schedules that are due, the shortest
    # allowed time between two runs of one schedule, and how many schedules an organization may
    # have.
    schedule_tick_seconds: int = Field(default=15, ge=1)
    schedule_min_interval_seconds: int = Field(default=300, ge=60)
    max_schedules_per_org: int = Field(default=50, ge=1)

    # Webhooks (Phase 6D). How far a delivery's signed time may be from the server's clock, the
    # largest body accepted (a run's whole message, instruction included, is capped at 20,000
    # characters, so this stays well under it), deliveries per minute per webhook unless it sets its
    # own, how many webhooks an organization may have, and how long delivered event ids are kept to
    # recognise a repeat (a repeat older than the tolerance fails the time check anyway).
    webhook_timestamp_tolerance_seconds: int = Field(default=300, ge=30, le=3600)
    webhook_max_body_bytes: int = Field(default=16_384, ge=1024, le=16_384)
    webhook_default_rate_limit_per_minute: int = Field(default=60, ge=1)
    webhook_max_rate_limit_per_minute: int = Field(default=600, ge=1)
    max_webhooks_per_org: int = Field(default=50, ge=1)
    webhook_event_retention_days: int = Field(default=7, ge=1, le=90)

    # Credential encryption (Phase 4)
    credential_encryption_key: SecretStr | None = None

    sentry_dsn: str | None = None
    # Send traces to Sentry too (through OpenTelemetry). Errors are always sent when a DSN is set;
    # traces only when this is on, because they are far more data.
    sentry_traces_enabled: bool = False
    # Shown on every Sentry event so a problem can be tied to a deploy (for example a git SHA).
    sentry_release: str | None = None
    # Where to send OpenTelemetry traces (an OTLP/HTTP endpoint such as http://jaeger:4318). Unset
    # means no traces are exported unless sentry_traces_enabled is on.
    otel_exporter_otlp_endpoint: str | None = None
    # The share of traces to keep (1 keeps all; a child span follows its parent's decision).
    otel_traces_sample_ratio: float = Field(default=1.0, ge=0, le=1)

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def platform_ai_key_shared(self) -> bool:
        if self.share_platform_ai_key is None:
            return not self.is_production
        return self.share_platform_ai_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
