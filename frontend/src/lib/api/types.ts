export type OrgRole = "owner" | "admin" | "developer" | "member";

export type Page<T> = { items: T[]; total: number; limit: number; offset: number };

export type UserProfile = {
  id: string;
  email: string;
  full_name: string | null;
  avatar_url: string | null;
  is_super_admin: boolean;
  created_at: string;
};

export type Organization = {
  id: string;
  name: string;
  slug: string;
  created_at: string;
  role: OrgRole;
};

export type Member = {
  user_id: string;
  email: string;
  full_name: string | null;
  role: OrgRole;
  joined_at: string;
};

export type InvitationStatus = "pending" | "expired" | "accepted" | "revoked";

export type Invitation = {
  id: string;
  email: string;
  role: OrgRole;
  status: InvitationStatus;
  expires_at: string;
  created_at: string;
};

export type InvitationCreated = Invitation & { invite_url: string };

export type InvitationAccepted = {
  organization: { id: string; name: string; slug: string; created_at: string };
  role: OrgRole;
};

// ---------- agents ----------

export type AgentStatus = "draft" | "active" | "disabled" | "archived";
export type LLMProvider =
  "gemini" | "anthropic" | "openrouter" | "groq" | "mistral" | "deepseek" | "custom";

export type MemoryConfig = { conversation_memory: boolean; max_history_messages: number };

export type Limits = {
  max_iterations: number;
  max_tool_calls: number;
  timeout_seconds: number;
  max_total_tokens: number;
  cost_budget_usd: number | null;
};

/** A tool in the global catalog that an agent can be given. */
export type ToolInfo = {
  key: string;
  name: string;
  description: string;
  input_schema: Record<string, unknown>;
  /** The integration type this tool needs, or null when it needs none. */
  provider: IntegrationProvider | null;
  is_sensitive: boolean;
  timeout_seconds: number;
};

/** The three parts of the Activity page. */
export type ActivityAbout = "approvals" | "runs" | "settings";

export type ActivityThing = {
  id: string;
  name: string | null;
  /** Whether there is still something to open. */
  exists: boolean;
};

/** One line of the Activity page. */
export type ActivityItem = {
  id: string;
  at: string;
  action: string;
  /** Who did it. Null when no person did, or when the log no longer knows who it was. */
  person: string | null;
  agent: ActivityThing | null;
  /** What else it is about: a connection, a deployment, a schedule, a webhook or a person. */
  subject: ActivityThing | null;
  tool_key: string | null;
  tool_name: string | null;
  run_id: string | null;
  approval_id: string | null;
  trigger: RunTrigger | null;
  version: number | null;
  role: OrgRole | null;
  /** An approval that still needs a decision. */
  waiting: boolean;
  has_note: boolean;
};

export type ActivityPage = {
  items: ActivityItem[];
  /** Send it back as `before` to read on. Null at the end. */
  next: string | null;
};

/** How far an organization has come with its first agent. */
export type SetupStatus = {
  ai_ready: boolean;
  /** The newest agent that can be run. */
  agent_id: string | null;
  /** An agent has finished a run successfully at least once. */
  answered: boolean;
};

export type ToolAssignmentRead = {
  tool_key: string;
  name: string;
  description: string;
  provider: IntegrationProvider | null;
  is_sensitive: boolean;
  requires_approval: boolean;
  max_attempts: number;
  config: Record<string, unknown>;
};

export type VersionSummary = {
  id: string;
  version: number;
  provider: LLMProvider;
  model: string;
  change_note: string | null;
  created_by_id: string | null;
  created_at: string;
};

export type VersionRead = VersionSummary & {
  system_instructions: string;
  objectives: string | null;
  // Stored as JSON, so older versions may lack newer keys.
  model_params: { max_output_tokens?: number | null };
  /** True with no connection_id means that the AI connection was deleted. */
  uses_connection: boolean;
  connection_id: string | null;
  connection_name: string | null;
  memory_config: Partial<MemoryConfig>;
  limits: Partial<Limits>;
  tools: ToolAssignmentRead[];
};

export type AgentListItem = {
  id: string;
  name: string;
  description: string | null;
  status: AgentStatus;
  created_at: string;
  updated_at: string;
  current_version: VersionSummary | null;
};

export type AgentRead = Omit<AgentListItem, "current_version"> & {
  current_version: VersionRead | null;
};

export type ToolAssignmentInput = {
  tool_key: string;
  requires_approval: boolean;
  /** How often one call may be attempted if it fails for a temporary reason (1: no retries). */
  max_attempts: number;
  config: Record<string, unknown>;
};

/** What the API accepts for one version of an agent. */
export type AgentConfigInput = {
  provider: LLMProvider;
  /** The organization's own AI connection, or null for this server's key. */
  connection_id: string | null;
  model: string;
  system_instructions: string;
  objectives: string | null;
  model_params: { max_output_tokens: number | null };
  memory_config: MemoryConfig;
  limits: Limits;
  tools: ToolAssignmentInput[];
};

// ---------- runs ----------

export type RunStatus =
  "queued" | "running" | "awaiting_approval" | "succeeded" | "failed" | "cancelled";
export type RunEventType =
  | "run.queued"
  | "run.started"
  | "step.started"
  | "step.finished"
  | "approval.requested"
  | "approval.decided"
  | "run.awaiting_approval"
  | "run.resumed"
  | "run.finished"
  | "run.cancelled"
  | "run.recovered";
/** One thing that happened to a run. `data` holds ids and statuses only, never step content. */
export type RunEvent = {
  seq: number;
  type: RunEventType;
  data: Record<string, unknown>;
  created_at: string;
};
export type StepType = "llm_call" | "tool_call" | "approval" | "error";
export type StepStatus = "running" | "awaiting_approval" | "succeeded" | "failed" | "skipped";

/** What started a run: a person, a test, an API key, a schedule or a webhook delivery. */
export type RunTrigger = "manual" | "test" | "api" | "schedule" | "webhook";

export type RunRead = {
  id: string;
  agent_id: string;
  agent_name: string;
  agent_version_id: string;
  agent_version: number;
  // Set when the run was started through a deployment.
  deployment_id: string | null;
  status: RunStatus;
  trigger: RunTrigger;
  input: { message?: string };
  output: { text?: string; iterations?: number } | null;
  error: string | null;
  /** Why it failed, where a person can do something about it at once. */
  error_code: "model_overloaded" | null;
  input_tokens: number;
  output_tokens: number;
  /** An estimate. 0 means "not estimated" when tokens were used (no prices configured). */
  cost_usd: number;
  /** 1 normally; 2 or more when the run was taken over after its worker was lost. */
  attempt: number;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
};

export type RunStepRead = {
  id: string;
  sequence: number;
  step_type: StepType;
  status: StepStatus;
  name: string | null;
  tool_key: string | null;
  input: Record<string, unknown> | null;
  output: Record<string, unknown> | null;
  error: string | null;
  input_tokens: number;
  output_tokens: number;
  /** How often the tool was tried within this step. */
  attempts: number;
  started_at: string;
  finished_at: string | null;
};

/** What a run page needs to say a run is waiting for a person, and for how long. */
export type ApprovalSummary = {
  id: string;
  tool_key: string;
  requested_at: string;
  expires_at: string | null;
  seconds_left: number | null;
};

export type RunDetail = RunRead & {
  steps: RunStepRead[];
  /** It started an approved action that changes something outside: running again may repeat it. */
  may_have_acted: boolean;
  /** Set while the run waits for a person to approve or reject an action. */
  pending_approval?: ApprovalSummary | null;
};

// ---------- integrations ----------

export type IntegrationProvider =
  | "http"
  | "slack"
  | "github"
  | "gmail"
  | "google_calendar"
  | "webhook"
  | "gemini"
  | "openrouter"
  | "groq"
  | "mistral"
  | "deepseek"
  | "custom_ai";
export type IntegrationStatus = "active" | "disabled" | "error";

/**
 * An integration as the API returns it. There is no field for the secret: the API only says
 * whether one is saved, by whom and when. A secret can be written but never read back.
 */
export type Integration = {
  id: string;
  provider: IntegrationProvider;
  name: string;
  status: IntegrationStatus;
  config: Record<string, unknown>;
  has_credential: boolean;
  credential_set_by_id: string | null;
  credential_set_by_name: string | null;
  credential_updated_at: string | null;
  created_at: string;
  updated_at: string;
};

/** Whether an organization's agents can reach an AI model at all. */
export type AiStatus = {
  /** This server shares a key of its own with organizations. */
  platform_key: boolean;
  /** At least one AI connection is enabled and has a key. */
  connected: boolean;
};

/** The models an AI connection's key can use. */
export type ConnectionModels = { models: ModelChoice[] };

/** A model an agent can use. The server sends recommended ones first and previews last. */
export type ModelChoice = {
  id: string;
  name: string;
  recommended: boolean;
  /** It may change or be busy without notice. */
  preview: boolean;
};

// ---------- approvals ----------

export type ApprovalStatus = "pending" | "approved" | "rejected" | "expired" | "cancelled";

/** An agent's action waiting for (or already given) a person's decision. */
export type Approval = {
  id: string;
  run_id: string;
  run_step_id: string | null;
  agent_id: string;
  agent_name: string;
  agent_version: number;
  tool_key: string;
  tool_name: string | null;
  /** Exactly what will run if this is approved: the checked, final form of the arguments. */
  proposed_input: Record<string, unknown>;
  /** What the model said when it asked. It is the model's own claim, not a verified fact. */
  reasoning_summary: string | null;
  status: ApprovalStatus;
  requested_at: string;
  expires_at: string | null;
  seconds_left: number | null;
  decided_by_id: string | null;
  decided_by_name: string | null;
  decided_at: string | null;
  decision_note: string | null;
  /** The organization requires a different approver, and the reader started this run. */
  needs_other_approver: boolean;
};

/** Where approval alerts go, and whether a different person must approve. */
export type ApprovalSettings = {
  require_separate_approver: boolean;
  slack: {
    integration_id: string;
    integration_name: string;
    channel: string;
    last_attempt_at: string | null;
    /** Why the latest alert did not arrive, or null if it did. */
    last_error: string | null;
  } | null;
};

export type ApprovalSettingsInput = {
  require_separate_approver: boolean;
  slack: { integration_id: string; channel: string } | null;
};

/** An organization's run limits. `customized` is false while the platform defaults apply. */
export type OrgLimits = {
  max_concurrent_runs: number;
  daily_token_quota: number;
  daily_cost_quota_usd: number | null;
  customized: boolean;
  updated_at: string | null;
};
export type OrgLimitsInput = {
  max_concurrent_runs: number;
  daily_token_quota: number;
  daily_cost_quota_usd: number | null;
};
export type UsageToday = {
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  /** Tokens of models this server has no price for, so cost_usd leaves them out. */
  unpriced_tokens: number;
  /** What runs still in progress may yet use (their reservation minus what they have spent). */
  reserved_tokens: number;
  /** Runs queued or running right now. */
  busy_runs: number;
  resets_at: string;
};
export type UsageDay = {
  day: string;
  runs: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  unpriced_tokens: number;
};
export type AgentUsage = {
  agent_id: string;
  agent_name: string;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  unpriced_tokens: number;
};
export type Usage = {
  limits: OrgLimits;
  today: UsageToday;
  days: UsageDay[];
  by_agent: AgentUsage[];
};

/** Whether an organization's runs are stopped (the emergency stop), and by whom. */
export type RunControl = {
  stopped: boolean;
  stopped_at: string | null;
  stopped_by_id: string | null;
  stopped_by_name: string | null;
};
/** The result of stopping: the state afterwards, and how many open runs it cancelled. */
export type RunStop = RunControl & { cancelled_runs: number };

export type DeploymentStatus = "active" | "paused" | "retired";
export type ReleaseAction = "publish" | "rollback";

/** A published agent: a stable name that runs one pinned version of an agent. */
export type Deployment = {
  id: string;
  agent_id: string;
  agent_name: string;
  slug: string;
  name: string;
  status: DeploymentStatus;
  /** What the deployment runs now (its newest release). */
  version_id: string;
  version: number;
  released_at: string;
  created_at: string;
  updated_at: string;
};

/** One publishing of a version to a deployment. The history is never rewritten. */
export type Release = {
  id: string;
  sequence: number;
  action: ReleaseAction;
  agent_version_id: string;
  agent_version: number;
  note: string | null;
  released_by_id: string | null;
  released_by_name: string | null;
  released_at: string;
  is_current: boolean;
};

export type DeploymentInput = {
  agent_id: string;
  name: string;
  slug?: string;
  version_id?: string;
  note?: string;
};

export type ApiKeyScope = "runs:create" | "runs:read";
export type ApiKeyStatus = "active" | "revoked" | "expired";

/** A secret that lets a program call the organization's deployments. Never carries the key. */
export type ApiKey = {
  id: string;
  name: string;
  /** The start of the key, to tell keys apart. */
  prefix: string;
  scopes: ApiKeyScope[];
  /** null means every deployment; otherwise the only ones this key may call. */
  deployment_ids: string[] | null;
  status: ApiKeyStatus;
  expires_at: string | null;
  revoked_at: string | null;
  last_used_at: string | null;
  rate_limit_per_minute: number | null;
  rotated_from_id: string | null;
  created_by_id: string | null;
  created_by_name: string | null;
  created_at: string;
};

/** Returned once, when a key is created or rotated. `secret` cannot be shown again. */
export type ApiKeyCreated = ApiKey & { secret: string };

export type ApiKeyInput = {
  name: string;
  scopes: ApiKeyScope[];
  deployment_ids?: string[];
  expires_at?: string;
  rate_limit_per_minute?: number;
};

export type CatchUpPolicy = "skip" | "run_once";
export type FireOutcome = "started" | "missed" | "skipped" | "failed";

export type FireSummary = { scheduled_for: string; outcome: FireOutcome; reason: string | null };

/** Run a deployment on a cron schedule, in a time zone. */
export type Schedule = {
  id: string;
  deployment_id: string;
  deployment_name: string;
  deployment_slug: string;
  name: string;
  cron: string;
  timezone: string;
  message: string;
  catch_up: CatchUpPolicy;
  enabled: boolean;
  /** The next moment it runs (UTC); null while switched off. */
  next_fire_at: string | null;
  /** The same moment on the schedule's own clock, with its offset. */
  next_fire_local: string | null;
  last_fire_at: string | null;
  missed_total: number;
  last_fire: FireSummary | null;
  created_at: string;
};

/** What happened at one moment of a schedule. */
export type ScheduleFire = {
  id: string;
  scheduled_for: string;
  outcome: FireOutcome;
  reason: string | null;
  message: string | null;
  run_id: string | null;
  recorded_at: string;
};

export type SchedulePreview = {
  cron: string;
  timezone: string;
  moments: { utc: string; local: string }[];
};

export type ScheduleInput = {
  deployment_id: string;
  name: string;
  cron: string;
  timezone: string;
  message: string;
  catch_up: CatchUpPolicy;
  enabled: boolean;
};

export type ScheduleChanges = Partial<
  Pick<ScheduleInput, "name" | "cron" | "timezone" | "message" | "catch_up">
>;

/** A public address that starts a run of a deployment for each signed delivery (Phase 6D). */
export type Webhook = {
  id: string;
  deployment_id: string;
  deployment_name: string;
  deployment_slug: string;
  name: string;
  /** What the agent is asked to do with each delivery. */
  instruction: string;
  enabled: boolean;
  /** Where to send deliveries, relative to the API's address. */
  path: string;
  secret_rotated_at: string;
  rate_limit_per_minute: number | null;
  effective_rate_limit_per_minute: number;
  accepted_total: number;
  rejected_total: number;
  refused_total: number;
  last_delivery_at: string | null;
  created_at: string;
};

/** The answer to creating a webhook or rotating its secret: the only time the secret is shown. */
export type WebhookWithSecret = Webhook & { secret: string };

export type WebhookInput = {
  deployment_id: string;
  name: string;
  instruction: string;
  enabled: boolean;
  rate_limit_per_minute: number | null;
};

export type WebhookChanges = Partial<
  Pick<WebhookInput, "name" | "instruction" | "rate_limit_per_minute">
>;

/** One event that started a run. Never its contents. */
export type WebhookDelivery = {
  id: string;
  event_id: string;
  run_id: string;
  run_status: RunStatus | null;
  received_at: string;
};
