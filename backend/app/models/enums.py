import enum


class OrgRole(enum.StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    DEVELOPER = "developer"
    MEMBER = "member"


class AgentStatus(enum.StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    DISABLED = "disabled"
    ARCHIVED = "archived"


class IntegrationProvider(enum.StrEnum):
    GITHUB = "github"
    GMAIL = "gmail"
    SLACK = "slack"
    GOOGLE_CALENDAR = "google_calendar"
    HTTP = "http"
    WEBHOOK = "webhook"
    # AI connections: the organization's own key with that provider
    GEMINI = "gemini"
    OPENROUTER = "openrouter"
    GROQ = "groq"
    MISTRAL = "mistral"
    DEEPSEEK = "deepseek"
    CUSTOM_AI = "custom_ai"  # any service with the same format, by address


class IntegrationStatus(enum.StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"
    ERROR = "error"


class CredentialKind(enum.StrEnum):
    API_KEY = "api_key"
    OAUTH_TOKEN = "oauth_token"  # noqa: S105 (enum label, not a secret)


class RunStatus(enum.StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class RunErrorCode(enum.StrEnum):
    """Why a run failed, where there is something a person can do about it at once."""

    MODEL_OVERLOADED = "model_overloaded"  # the provider was too busy: another model may work


class RunTrigger(enum.StrEnum):
    MANUAL = "manual"
    TEST = "test"
    API = "api"
    SCHEDULE = "schedule"
    WEBHOOK = "webhook"


class CatchUpPolicy(enum.StrEnum):
    SKIP = "skip"  # moments missed during downtime are recorded and not run
    RUN_ONCE = "run_once"  # after downtime, run once for the most recent missed moment


class FireOutcome(enum.StrEnum):
    STARTED = "started"  # a run was created
    MISSED = "missed"  # the moment passed while the scheduler was not running
    SKIPPED = "skipped"  # due, but no run could start (see the reason)
    FAILED = "failed"  # due, and something unexpected went wrong


class ApiKeyScope(enum.StrEnum):
    RUNS_CREATE = "runs:create"
    RUNS_READ = "runs:read"


class DeploymentStatus(enum.StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"  # refuses new runs from every trigger until resumed
    RETIRED = "retired"  # permanent; the slug stays reserved


class ReleaseAction(enum.StrEnum):
    PUBLISH = "publish"
    ROLLBACK = "rollback"


class StepType(enum.StrEnum):
    LLM_CALL = "llm_call"
    TOOL_CALL = "tool_call"
    APPROVAL = "approval"
    ERROR = "error"


class StepStatus(enum.StrEnum):
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"  # a tool call waiting for a person to decide
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


class ApprovalStatus(enum.StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"  # the run was cancelled or ended before anyone decided


class RunEventType(enum.StrEnum):
    """What changed on a run. Events say that something changed, never what the data was."""

    QUEUED = "run.queued"
    STARTED = "run.started"
    STEP_STARTED = "step.started"
    STEP_FINISHED = "step.finished"
    APPROVAL_REQUESTED = "approval.requested"
    APPROVAL_DECIDED = "approval.decided"  # also for expired and cancelled (decided by the system)
    AWAITING_APPROVAL = "run.awaiting_approval"
    RESUMED = "run.resumed"
    FINISHED = "run.finished"  # succeeded or failed (see data.status)
    CANCELLED = "run.cancelled"
    RECOVERED = "run.recovered"  # a new worker took the run over after its worker was lost


class MessageRole(enum.StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"
    SYSTEM = "system"


class LLMProvider(enum.StrEnum):
    GEMINI = "gemini"
    ANTHROPIC = "anthropic"
    OPENROUTER = "openrouter"
    GROQ = "groq"
    MISTRAL = "mistral"
    DEEPSEEK = "deepseek"
    CUSTOM = "custom"


# The kind of integration that holds an organization's own key for each AI provider.
AI_CONNECTIONS: dict[LLMProvider, IntegrationProvider] = {
    LLMProvider.GEMINI: IntegrationProvider.GEMINI,
    LLMProvider.OPENROUTER: IntegrationProvider.OPENROUTER,
    LLMProvider.GROQ: IntegrationProvider.GROQ,
    LLMProvider.MISTRAL: IntegrationProvider.MISTRAL,
    LLMProvider.DEEPSEEK: IntegrationProvider.DEEPSEEK,
    LLMProvider.CUSTOM: IntegrationProvider.CUSTOM_AI,
}
