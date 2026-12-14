# Database ER diagram (MVP tables)

Every tenant table also has `org_id -> organizations.id`. Child tables reference parents with a
composite key `(parent_id, org_id)`, so a row can never point at another organization's data.
`tools` is a global catalog (no `org_id`). `audit_logs` is append-only for the runtime role; its
`org_id` is a plain id, not a foreign key, so the history survives deleting the organization.

```mermaid
erDiagram
    users ||--o{ organization_members : "joins"
    organizations ||--o{ organization_members : "has"
    organizations ||--o{ organization_invitations : "invites"
    organizations ||--o| org_limits : "may set"
    organizations ||--o{ agents : "owns"
    agents ||--o{ agent_versions : "has versions"
    agents ||--o| agent_versions : "current_version"
    agent_versions ||--o{ agent_tools : "allows"
    tools ||--o{ agent_tools : "granted via"
    organizations ||--o{ integrations : "connects"
    integrations ||--o{ credentials : "secured by"
    integrations |o--o{ agent_versions : "runs on"
    integrations ||--o| approval_alerts : "posts"
    agents ||--o{ deployments : "published as"
    deployments ||--o{ deployment_releases : "released as"
    agent_versions ||--o{ deployment_releases : "pinned by"
    deployments ||--o{ agent_runs : "started through"
    deployments ||--o{ schedules : "run on"
    schedules ||--o{ schedule_fires : "recorded as"
    schedules ||--o| schedule_due : "indexed by"
    deployments ||--o{ webhooks : "run on"
    webhooks ||--o{ webhook_events : "recorded as"
    webhook_events }o--|| agent_runs : "started"
    api_keys ||--o{ api_key_deployments : "may call"
    deployments ||--o{ api_key_deployments : "callable by"
    agents ||--o{ agent_runs : "executes"
    agent_versions ||--o{ agent_runs : "run with"
    agent_runs ||--o{ run_steps : "logs"
    agent_runs ||--o{ run_events : "announces"
    agent_runs ||--o{ approvals : "pauses for"
    run_steps ||--o{ approvals : "raised by"
    agents ||--o{ conversations : "chats"
    conversations ||--o{ messages : "contains"
    agent_runs ||--o{ messages : "produces"
    agent_runs ||--o{ usage_records : "costs"
    users ||--o{ audit_logs : "acts"

    users { uuid id PK; string email UK; bool is_super_admin }
    organizations { uuid id PK; string name; string slug UK; timestamptz runs_stopped_at; uuid runs_stopped_by_id FK; bool require_separate_approver }
    organization_members { uuid id PK; uuid org_id FK; uuid user_id FK; string role }
    organization_invitations { uuid id PK; uuid org_id FK; string email; string role; string token_hash UK; timestamp expires_at; timestamp accepted_at; timestamp revoked_at }
    agents { uuid id PK; uuid org_id FK; string name; string status; uuid current_version_id FK; timestamp deleted_at }
    agent_versions { uuid id PK; uuid agent_id FK; int version; string provider; bool uses_connection; uuid connection_id FK; string model; text system_instructions; jsonb limits }
    tools { uuid id PK; string key UK; jsonb input_schema; string provider; bool is_sensitive }
    agent_tools { uuid id PK; uuid agent_version_id FK; uuid tool_id FK; bool requires_approval; int max_attempts }
    integrations { uuid id PK; uuid org_id FK; string provider; string name }
    approval_alerts { uuid id PK; uuid integration_id FK; string channel; timestamptz last_attempt_at; string last_error }
    credentials { uuid id PK; uuid integration_id FK "UK"; bytes encrypted_payload; int key_version; uuid set_by_id FK }
    org_limits { uuid id PK; uuid org_id FK; int max_concurrent_runs; int daily_token_quota; numeric daily_cost_quota_usd }
    agent_runs { uuid id PK; uuid agent_id FK; uuid agent_version_id FK; string status; string idempotency_key; numeric cost_usd; int reserved_tokens; numeric reserved_cost_usd; int event_seq; int attempt; timestamptz heartbeat_at; jsonb checkpoint; timestamptz last_resumed_at }
    run_events { uuid id PK; uuid run_id FK; int seq; string type; json data }
    run_steps { uuid id PK; uuid run_id FK; int sequence; string step_type; string status; string call_key; int attempts }
    approvals { uuid id PK; uuid run_id FK; uuid run_step_id FK; string tool_key; jsonb proposed_input; string status; timestamptz expires_at; uuid decided_by_id FK }
    conversations { uuid id PK; uuid agent_id FK; uuid user_id FK }
    messages { uuid id PK; uuid conversation_id FK; string role; jsonb content }
    usage_records { uuid id PK; uuid run_id FK; string model; int input_tokens; int output_tokens; numeric cost_usd }
    audit_logs { uuid id PK; uuid org_id FK; uuid actor_user_id FK; string actor_name; string action }
```

Later phases add: `workflows`, `workflow_versions`, `triggers`,
`scheduled_jobs`, `knowledge_bases`, `documents`, `document_chunks`, `subscriptions`.
