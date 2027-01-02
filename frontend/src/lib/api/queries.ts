"use client";

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { useAuth } from "@/features/auth/auth-provider";
import { apiFetch } from "@/lib/api-client";
import { followRunEvents } from "@/lib/run-events";
import type {
  ActivityAbout,
  ActivityPage,
  AiStatus,
  ConnectionModels,
  AgentConfigInput,
  AgentListItem,
  AgentRead,
  AgentStatus,
  ApiKey,
  ApiKeyCreated,
  ApiKeyInput,
  Approval,
  ApprovalSettings,
  ApprovalSettingsInput,
  Deployment,
  DeploymentInput,
  DeploymentStatus,
  ApprovalStatus,
  Integration,
  IntegrationProvider,
  Invitation,
  InvitationAccepted,
  InvitationCreated,
  Member,
  OrgLimits,
  OrgLimitsInput,
  OrgRole,
  Organization,
  Page,
  Release,
  Schedule,
  ScheduleChanges,
  ScheduleFire,
  ScheduleInput,
  SchedulePreview,
  Webhook,
  WebhookChanges,
  WebhookDelivery,
  WebhookInput,
  WebhookWithSecret,
  RunControl,
  RunDetail,
  RunRead,
  RunStatus,
  RunStop,
  SetupStatus,
  ToolInfo,
  Usage,
  UserProfile,
  VersionRead,
  VersionSummary,
} from "@/lib/api/types";

export const keys = {
  me: ["me"] as const,
  orgs: ["orgs"] as const,
  org: (id: string) => ["org", id] as const,
  members: (id: string, limit: number) => ["members", id, limit] as const,
  invitations: (id: string, limit: number) => ["invitations", id, limit] as const,
  tools: ["tools"] as const,
  agents: (orgId: string) => ["agents", orgId] as const,
  agentList: (orgId: string, filters: AgentFilters) => ["agents", orgId, filters] as const,
  agent: (orgId: string, agentId: string) => ["agent", orgId, agentId] as const,
  versions: (orgId: string, agentId: string, limit: number) =>
    ["agent-versions", orgId, agentId, limit] as const,
  version: (orgId: string, agentId: string, number: number) =>
    ["agent-version", orgId, agentId, number] as const,
  runs: (orgId: string) => ["runs", orgId] as const,
  runList: (orgId: string, filters: RunFilters) => ["runs", orgId, filters] as const,
  run: (orgId: string, runId: string) => ["run", orgId, runId] as const,
  integrations: (orgId: string) => ["integrations", orgId] as const,
  integrationList: (orgId: string, limit: number) => ["integrations", orgId, limit] as const,
  // Under "integrations", so that changing a connection or its key refreshes these too.
  aiStatus: (orgId: string) => ["integrations", orgId, "ai-status"] as const,
  connectionModels: (orgId: string, id: string) => ["integrations", orgId, "models", id] as const,
  activity: (orgId: string, about: ActivityAbout | null) => ["activity", orgId, about] as const,
  setup: (orgId: string) => ["setup", orgId] as const,
  schedules: (orgId: string) => ["schedules", orgId] as const,
  scheduleList: (orgId: string, filters: unknown) => ["schedules", orgId, "list", filters] as const,
  schedule: (orgId: string, id: string) => ["schedules", orgId, "one", id] as const,
  scheduleFires: (orgId: string, id: string, limit: number) =>
    ["schedules", orgId, "fires", id, limit] as const,
  schedulePreview: (orgId: string, cron: string, timezone: string) =>
    ["schedules", orgId, "preview", cron, timezone] as const,
  webhooks: (orgId: string) => ["webhooks", orgId] as const,
  webhookList: (orgId: string, filters: unknown) => ["webhooks", orgId, "list", filters] as const,
  webhook: (orgId: string, id: string) => ["webhooks", orgId, "one", id] as const,
  webhookDeliveries: (orgId: string, id: string, limit: number) =>
    ["webhooks", orgId, "deliveries", id, limit] as const,
  apiKeys: (orgId: string) => ["api-keys", orgId] as const,
  apiKeyList: (orgId: string, limit: number) => ["api-keys", orgId, "list", limit] as const,
  deployments: (orgId: string) => ["deployments", orgId] as const,
  deploymentList: (orgId: string, filters: unknown) =>
    ["deployments", orgId, "list", filters] as const,
  deployment: (orgId: string, id: string) => ["deployments", orgId, "one", id] as const,
  releases: (orgId: string, id: string, limit: number) =>
    ["deployments", orgId, "releases", id, limit] as const,
  runControl: (orgId: string) => ["run-control", orgId] as const,
  usage: (orgId: string) => ["usage", orgId] as const,
  usageDays: (orgId: string, days: number) => ["usage", orgId, days] as const,
  approvals: (orgId: string) => ["approvals", orgId] as const,
  approvalSettings: (orgId: string) => ["approval-settings", orgId] as const,
  approvalList: (orgId: string, filters: ApprovalFilters) =>
    ["approvals", orgId, "list", filters] as const,
  approval: (orgId: string, approvalId: string) => ["approvals", orgId, "one", approvalId] as const,
  pendingApprovals: (orgId: string) => ["approvals", orgId, "pending-count"] as const,
};

export type ApprovalFilters = { status?: ApprovalStatus; limit: number };

export type RunFilters = { agentId?: string; status?: RunStatus; limit: number };

export type AgentFilters = { status?: AgentStatus; q?: string; limit: number };

/** Queries only run once there is a signed-in user to call the API as. */
function useEnabled() {
  return useAuth().status === "authenticated";
}

export function useMe() {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.me,
    queryFn: () => apiFetch<UserProfile>("/auth/me"),
    enabled,
  });
}

export function useOrganizations() {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.orgs,
    queryFn: () => apiFetch<Page<Organization>>("/organizations", { query: { limit: 100 } }),
    enabled,
  });
}

export function useOrganization(orgId: string) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.org(orgId),
    queryFn: () => apiFetch<Organization>(`/organizations/${orgId}`),
    enabled,
  });
}

export function useMembers(orgId: string, limit: number) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.members(orgId, limit),
    queryFn: () => apiFetch<Page<Member>>(`/organizations/${orgId}/members`, { query: { limit } }),
    enabled,
  });
}

export function useInvitations(orgId: string, limit: number, enabledByRole: boolean) {
  const enabled = useEnabled() && enabledByRole;
  return useQuery({
    queryKey: keys.invitations(orgId, limit),
    queryFn: () =>
      apiFetch<Page<Invitation>>(`/organizations/${orgId}/invitations`, { query: { limit } }),
    enabled,
  });
}

/** Deletes the signed-in person's account for good (DELETE /auth/me). */
export function useDeleteAccount() {
  return useMutation({
    mutationFn: (confirmEmail: string) =>
      apiFetch<void>("/auth/me", { method: "DELETE", body: { confirm_email: confirmEmail } }),
  });
}

export function useCreateOrganization() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { name: string; slug?: string }) =>
      apiFetch<Organization>("/organizations", { method: "POST", body: input }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.orgs }),
  });
}

export function useRenameOrganization(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (name: string) =>
      apiFetch<Organization>(`/organizations/${orgId}`, { method: "PATCH", body: { name } }),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: keys.org(orgId) }),
        client.invalidateQueries({ queryKey: keys.orgs }),
      ]);
    },
  });
}

export function useDeleteOrganization(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<void>(`/organizations/${orgId}`, { method: "DELETE" }),
    onSuccess: async () => {
      client.removeQueries({ queryKey: keys.org(orgId) });
      await client.invalidateQueries({ queryKey: keys.orgs });
    },
  });
}

export function useChangeRole(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { userId: string; role: OrgRole }) =>
      apiFetch<{ role: OrgRole }>(`/organizations/${orgId}/members/${input.userId}`, {
        method: "PATCH",
        body: { role: input.role },
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["members", orgId] }),
  });
}

export function useRemoveMember(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) =>
      apiFetch<void>(`/organizations/${orgId}/members/${userId}`, { method: "DELETE" }),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ["members", orgId] }),
        client.invalidateQueries({ queryKey: keys.orgs }),
      ]);
    },
  });
}

export function useCreateInvitation(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { email: string; role: OrgRole }) =>
      apiFetch<InvitationCreated>(`/organizations/${orgId}/invitations`, {
        method: "POST",
        body: input,
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["invitations", orgId] }),
  });
}

export function useRevokeInvitation(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (invitationId: string) =>
      apiFetch<void>(`/organizations/${orgId}/invitations/${invitationId}`, {
        method: "DELETE",
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["invitations", orgId] }),
  });
}

export function useAcceptInvitation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (token: string) =>
      apiFetch<InvitationAccepted>("/invitations/accept", { method: "POST", body: { token } }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.orgs }),
  });
}

// ---------- agents ----------

/** The global tool catalog. It only changes with a release, so it is cached for a while. */
export function useTools() {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.tools,
    queryFn: () => apiFetch<ToolInfo[]>("/tools"),
    enabled,
    staleTime: 5 * 60_000,
  });
}

export function useAgents(orgId: string, filters: AgentFilters) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.agentList(orgId, filters),
    queryFn: () =>
      apiFetch<Page<AgentListItem>>(`/organizations/${orgId}/agents`, {
        query: { limit: filters.limit, status: filters.status, q: filters.q || undefined },
      }),
    enabled,
  });
}

export function useAgent(orgId: string, agentId: string) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.agent(orgId, agentId),
    queryFn: () => apiFetch<AgentRead>(`/organizations/${orgId}/agents/${agentId}`),
    enabled,
  });
}

export function useAgentVersions(orgId: string, agentId: string, limit: number) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.versions(orgId, agentId, limit),
    queryFn: () =>
      apiFetch<Page<VersionSummary>>(`/organizations/${orgId}/agents/${agentId}/versions`, {
        query: { limit },
      }),
    enabled,
  });
}

/** One version in full, loaded only when `open` (for the history's "View" panel). */
export function useAgentVersion(orgId: string, agentId: string, number: number, open: boolean) {
  const enabled = useEnabled() && open;
  return useQuery({
    queryKey: keys.version(orgId, agentId, number),
    queryFn: () =>
      apiFetch<VersionRead>(`/organizations/${orgId}/agents/${agentId}/versions/${number}`),
    enabled,
    staleTime: Infinity, // versions are immutable
  });
}

export function useCreateAgent(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { name: string; description: string | null; config: AgentConfigInput }) =>
      apiFetch<AgentRead>(`/organizations/${orgId}/agents`, { method: "POST", body: input }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.agents(orgId) }),
  });
}

export function useUpdateAgent(orgId: string, agentId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: {
      name?: string;
      description?: string | null;
      status?: "active" | "disabled";
    }) =>
      apiFetch<AgentRead>(`/organizations/${orgId}/agents/${agentId}`, {
        method: "PATCH",
        body: input,
      }),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: keys.agents(orgId) }),
        client.invalidateQueries({ queryKey: keys.agent(orgId, agentId) }),
      ]);
    },
  });
}

export function useDeleteAgent(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (agentId: string) =>
      apiFetch<void>(`/organizations/${orgId}/agents/${agentId}`, { method: "DELETE" }),
    onSuccess: async (_data, agentId) => {
      client.removeQueries({ queryKey: keys.agent(orgId, agentId) });
      await client.invalidateQueries({ queryKey: keys.agents(orgId) });
    },
  });
}

export function useDuplicateAgent(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (agentId: string) =>
      apiFetch<AgentRead>(`/organizations/${orgId}/agents/${agentId}/duplicate`, {
        method: "POST",
        body: {},
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.agents(orgId) }),
  });
}

/** Saving changed behavior never edits a version: it adds a new one and makes it current. */
export function useCreateVersion(orgId: string, agentId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { config: AgentConfigInput; change_note: string | null }) =>
      apiFetch<VersionRead>(`/organizations/${orgId}/agents/${agentId}/versions`, {
        method: "POST",
        body: input,
      }),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: keys.agents(orgId) }),
        client.invalidateQueries({ queryKey: keys.agent(orgId, agentId) }),
        client.invalidateQueries({ queryKey: ["agent-versions", orgId, agentId] }),
      ]);
    },
  });
}

export function useRollbackAgent(orgId: string, agentId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (version: number) =>
      apiFetch<AgentRead>(`/organizations/${orgId}/agents/${agentId}/rollback`, {
        method: "POST",
        body: { version },
      }),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: keys.agents(orgId) }),
        client.invalidateQueries({ queryKey: keys.agent(orgId, agentId) }),
        client.invalidateQueries({ queryKey: ["agent-versions", orgId, agentId] }),
      ]);
    },
  });
}

// ---------- runs ----------

const ACTIVE: RunStatus[] = ["queued", "running", "awaiting_approval"];
/** A run that is still going: it will change without anyone touching it. */
export const isActiveRun = (status: RunStatus | undefined) =>
  status !== undefined && ACTIVE.includes(status);

export const RUN_POLL_MS = 2_000;
const LIST_POLL_MS = 5_000;

export function useRuns(orgId: string, filters: RunFilters) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.runList(orgId, filters),
    queryFn: () =>
      apiFetch<Page<RunRead>>(`/organizations/${orgId}/runs`, {
        query: { limit: filters.limit, agent_id: filters.agentId, status: filters.status },
      }),
    enabled,
    // Keep the list fresh while anything on it is still running.
    refetchInterval: (query) =>
      query.state.data?.items.some((run) => isActiveRun(run.status)) ? LIST_POLL_MS : false,
  });
}

/** While the live stream is connected the page is told what changes, so it only double-checks. */
export const RUN_SAFETY_POLL_MS = 30_000;
/** Events that arrive together (a step starting, finishing) cause one refresh, not several. */
const REFRESH_AFTER_EVENT_MS = 150;

/**
 * Follows a run live while it is still going: each event it receives refreshes the run, and
 * `onConnection` says whether the connection is open. It never throws and needs nothing else from
 * the caller; if live updates are not possible, regular polling (see useRun) keeps the page right.
 */
function useFollowRun(
  orgId: string,
  runId: string,
  following: boolean,
  onConnection: (connected: boolean) => void,
) {
  const client = useQueryClient();
  const refresh = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (!following) return;
    const controller = new AbortController();
    void followRunEvents({
      orgId,
      runId,
      signal: controller.signal,
      onConnection,
      onEvent: () => {
        if (refresh.current) return; // a refresh is already on its way
        refresh.current = setTimeout(() => {
          refresh.current = null;
          void client.invalidateQueries({ queryKey: keys.run(orgId, runId) });
        }, REFRESH_AFTER_EVENT_MS);
      },
    });
    return () => {
      controller.abort();
      if (refresh.current) clearTimeout(refresh.current);
      refresh.current = null;
      onConnection(false);
    };
  }, [client, orgId, runId, following, onConnection]);
}

/**
 * One run with its steps. It updates the moment something happens (live stream), and checks every
 * couple of seconds as a fallback while the stream is not connected, until the run has finished.
 */
/** `runId` is null where no run is shown yet: then nothing is asked. */
export function useRun(orgId: string, runId: string | null) {
  const enabled = useEnabled() && runId !== null;
  const [live, setLive] = useState(false);
  const query = useQuery({
    queryKey: keys.run(orgId, runId ?? ""),
    queryFn: () => apiFetch<RunDetail>(`/organizations/${orgId}/runs/${runId}`),
    enabled,
    refetchInterval: (q) =>
      isActiveRun(q.state.data?.status) ? (live ? RUN_SAFETY_POLL_MS : RUN_POLL_MS) : false,
  });
  useFollowRun(orgId, runId ?? "", enabled && isActiveRun(query.data?.status), setLive);
  return query;
}

/** `idempotencyKey` makes a double click return the same run instead of starting two. */
export function useStartRun(orgId: string, agentId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { message: string; idempotencyKey: string }) =>
      apiFetch<RunRead>(`/organizations/${orgId}/agents/${agentId}/runs`, {
        method: "POST",
        body: { message: input.message },
        headers: { "Idempotency-Key": input.idempotencyKey },
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.runs(orgId) }),
  });
}

export function useCancelRun(orgId: string, runId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<RunRead>(`/organizations/${orgId}/runs/${runId}/cancel`, { method: "POST" }),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: keys.run(orgId, runId) }),
        client.invalidateQueries({ queryKey: keys.runs(orgId) }),
      ]);
    },
  });
}

// ---------- integrations ----------

/**
 * Only call this for people who may view integrations (the API refuses members). Pass
 * `active = false` to skip the request when nothing on screen needs the list.
 */
export function useIntegrations(orgId: string, limit: number, active = true) {
  const enabled = useEnabled() && active;
  return useQuery({
    queryKey: keys.integrationList(orgId, limit),
    queryFn: () =>
      apiFetch<Page<Integration>>(`/organizations/${orgId}/integrations`, { query: { limit } }),
    enabled,
  });
}

/** Whether this organization's agents can reach an AI model. Anyone in it may ask. */
export function useAiStatus(orgId: string) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.aiStatus(orgId),
    queryFn: () => apiFetch<AiStatus>(`/organizations/${orgId}/ai-status`),
    enabled,
  });
}

/** How far the organization has come with its first agent. */
export function useSetupStatus(orgId: string) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.setup(orgId),
    queryFn: () => apiFetch<SetupStatus>(`/organizations/${orgId}/setup`),
    enabled,
    staleTime: 0, // it changes on other pages: coming back must show the step that was just done
  });
}

/** What the agents did and who allowed it, newest first, a page at a time. */
export function useActivity(orgId: string, about: ActivityAbout | null) {
  const enabled = useEnabled();
  return useInfiniteQuery({
    queryKey: keys.activity(orgId, about),
    queryFn: ({ pageParam }) =>
      apiFetch<ActivityPage>(`/organizations/${orgId}/activity`, {
        query: { about: about ?? undefined, before: pageParam },
      }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (page) => page.next,
    enabled,
    staleTime: 0, // everything done on other pages adds to it
  });
}

const fetchConnectionModels = (orgId: string, connectionId: string) =>
  apiFetch<ConnectionModels>(`/organizations/${orgId}/integrations/${connectionId}/models`);

/** The models a connection's key can use, for the agent form. The provider is asked, so cache it. */
export function useConnectionModels(orgId: string, connectionId: string | null) {
  const enabled = useEnabled() && Boolean(connectionId);
  return useQuery({
    queryKey: keys.connectionModels(orgId, connectionId ?? ""),
    queryFn: () => fetchConnectionModels(orgId, connectionId ?? ""),
    enabled,
    staleTime: 5 * 60_000,
    retry: false,
  });
}

/** The Test button: always asks the provider again. */
export function useTestConnection(orgId: string, connectionId: string) {
  return useMutation({ mutationFn: () => fetchConnectionModels(orgId, connectionId) });
}

export function useCreateIntegration(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: {
      provider: IntegrationProvider;
      name: string;
      config: Record<string, unknown>;
      /** Write-only, like `useSaveSecret`. Saved with the rest, or nothing is saved. */
      secret?: string;
    }) =>
      apiFetch<Integration>(`/organizations/${orgId}/integrations`, {
        method: "POST",
        body: input,
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.integrations(orgId) }),
  });
}

export function useUpdateIntegration(orgId: string, integrationId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: {
      name?: string;
      status?: "active" | "disabled";
      config?: Record<string, unknown>;
    }) =>
      apiFetch<Integration>(`/organizations/${orgId}/integrations/${integrationId}`, {
        method: "PATCH",
        body: input,
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.integrations(orgId) }),
  });
}

export function useDeleteIntegration(orgId: string, integrationId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<void>(`/organizations/${orgId}/integrations/${integrationId}`, {
        method: "DELETE",
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.integrations(orgId) }),
  });
}

/**
 * Saving a secret is write-only: the request carries it, no response ever does. The component
 * that calls this must clear the typed value as soon as the request ends.
 */
export function useSaveSecret(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { integrationId: string; secret: string }) =>
      apiFetch<Integration>(
        `/organizations/${orgId}/integrations/${input.integrationId}/credential`,
        { method: "PUT", body: { secret: input.secret } },
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.integrations(orgId) }),
  });
}

export function useRemoveSecret(orgId: string, integrationId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<void>(`/organizations/${orgId}/integrations/${integrationId}/credential`, {
        method: "DELETE",
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.integrations(orgId) }),
  });
}

// ---------- approvals ----------

/** How often a list of waiting approvals, a waiting approval and the tab count are re-checked. */
export const APPROVAL_LIST_POLL_MS = 10_000;
export const APPROVAL_POLL_MS = 5_000;
export const APPROVAL_COUNT_POLL_MS = 30_000;

/** Only call this for people who may view approvals (the API refuses members). */
export function useApprovals(orgId: string, filters: ApprovalFilters) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.approvalList(orgId, filters),
    queryFn: () =>
      apiFetch<Page<Approval>>(`/organizations/${orgId}/approvals`, {
        query: { limit: filters.limit, status: filters.status },
      }),
    enabled,
    // Someone else may decide a waiting request, or one may expire: keep the list honest.
    refetchInterval: (query) =>
      query.state.data?.items.some((item) => item.status === "pending")
        ? APPROVAL_LIST_POLL_MS
        : false,
  });
}

export function useApproval(orgId: string, approvalId: string) {
  const enabled = useEnabled();
  const client = useQueryClient();
  return useQuery({
    // Opened from the list: show what the list already has at once, while the latest is fetched.
    placeholderData: () =>
      client
        .getQueriesData<Partial<Page<Approval>>>({ queryKey: keys.approvals(orgId) })
        .flatMap(([, page]) => page?.items ?? [])
        .find((approval) => approval.id === approvalId),
    queryKey: keys.approval(orgId, approvalId),
    queryFn: () => apiFetch<Approval>(`/organizations/${orgId}/approvals/${approvalId}`),
    enabled,
    refetchInterval: (query) => (query.state.data?.status === "pending" ? APPROVAL_POLL_MS : false),
  });
}

/**
 * How many approvals are waiting, for the tab. `active` is false for people who may not view
 * approvals, so no request is made for them.
 */
export function usePendingApprovalCount(orgId: string, active: boolean) {
  const enabled = useEnabled() && active;
  return useQuery({
    queryKey: keys.pendingApprovals(orgId),
    queryFn: async () => {
      const page = await apiFetch<Page<Approval>>(`/organizations/${orgId}/approvals`, {
        query: { status: "pending", limit: 1 },
      });
      return page.total;
    },
    enabled,
    refetchInterval: APPROVAL_COUNT_POLL_MS,
  });
}

/**
 * Approve or reject one approval. The server decides once: a second click, or a late one, comes
 * back as an error with the reason, and the screen then refreshes to show what really happened.
 */
export function useDecideApproval(orgId: string, approvalId: string) {
  const client = useQueryClient();
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: keys.approvals(orgId) }),
      client.invalidateQueries({ queryKey: keys.runs(orgId) }),
      client.invalidateQueries({ queryKey: ["run", orgId] }),
    ]);
  return useMutation({
    mutationFn: (input: { decision: "approve" | "reject"; note?: string }) =>
      apiFetch<Approval>(`/organizations/${orgId}/approvals/${approvalId}/${input.decision}`, {
        method: "POST",
        body: input.note ? { note: input.note } : undefined,
      }),
    onSuccess: refresh,
    onError: refresh,
  });
}

/** Only call this for people who may view approvals (the API refuses members). */
export function useApprovalSettings(orgId: string) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.approvalSettings(orgId),
    queryFn: () => apiFetch<ApprovalSettings>(`/organizations/${orgId}/approval-settings`),
    enabled,
  });
}

export function useSaveApprovalSettings(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: ApprovalSettingsInput) =>
      apiFetch<ApprovalSettings>(`/organizations/${orgId}/approval-settings`, {
        method: "PUT",
        body: input,
      }),
    onSuccess: (result) => {
      client.setQueryData<ApprovalSettings>(keys.approvalSettings(orgId), result);
      // Whether the reader may approve a waiting request can change with the settings.
      return client.invalidateQueries({ queryKey: keys.approvals(orgId) });
    },
  });
}

/** Posts a test message to the saved channel. A failure is also remembered by the server. */
export function useTestApprovalAlert(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<ApprovalSettings>(`/organizations/${orgId}/approval-settings/test`, {
        method: "POST",
      }),
    onSettled: () => client.invalidateQueries({ queryKey: keys.approvalSettings(orgId) }),
  });
}

/** Today against the daily quota, the last `days` days, the heaviest agents and the limits. */
export function useUsage(orgId: string, days = 30) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.usageDays(orgId, days),
    queryFn: () => apiFetch<Usage>(`/organizations/${orgId}/usage`, { query: { days } }),
    enabled,
  });
}

export function useSaveOrgLimits(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: OrgLimitsInput) =>
      apiFetch<OrgLimits>(`/organizations/${orgId}/limits`, { method: "PUT", body: input }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.usage(orgId) }),
  });
}

export function useResetOrgLimits(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<void>(`/organizations/${orgId}/limits`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.usage(orgId) }),
  });
}

// ---------- emergency stop ----------

export const RUN_CONTROL_POLL_MS = 30_000;

/** Whether this organization's runs are stopped. Anyone in the organization may ask. */
export function useRunControl(orgId: string) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.runControl(orgId),
    queryFn: () => apiFetch<RunControl>(`/organizations/${orgId}/run-controls`),
    enabled,
    refetchInterval: RUN_CONTROL_POLL_MS,
  });
}

/** What changes when runs are stopped or resumed: the state itself, runs, approvals and usage. */
async function refreshAfterRunControl(client: ReturnType<typeof useQueryClient>, orgId: string) {
  await Promise.all([
    client.invalidateQueries({ queryKey: keys.runControl(orgId) }),
    client.invalidateQueries({ queryKey: keys.runs(orgId) }),
    client.invalidateQueries({ queryKey: keys.approvals(orgId) }),
    client.invalidateQueries({ queryKey: keys.usage(orgId) }),
  ]);
}

/** Stop every run of the organization. Owners and admins only; safe to repeat. */
export function useStopRuns(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<RunStop>(`/organizations/${orgId}/run-controls/stop`, { method: "POST" }),
    onSuccess: async (result) => {
      client.setQueryData<RunControl>(keys.runControl(orgId), {
        stopped: result.stopped,
        stopped_at: result.stopped_at,
        stopped_by_id: result.stopped_by_id,
        stopped_by_name: result.stopped_by_name,
      });
      await refreshAfterRunControl(client, orgId);
    },
  });
}

/** Let the organization start runs again. Runs the stop cancelled stay cancelled. */
export function useResumeRuns(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<RunControl>(`/organizations/${orgId}/run-controls/resume`, { method: "POST" }),
    onSuccess: async (result) => {
      client.setQueryData<RunControl>(keys.runControl(orgId), result);
      await refreshAfterRunControl(client, orgId);
    },
  });
}

// ---------- deployments ----------

export type DeploymentFilters = { status?: DeploymentStatus; limit: number };

export function useDeployments(orgId: string, filters: DeploymentFilters) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.deploymentList(orgId, filters),
    queryFn: () =>
      apiFetch<Page<Deployment>>(`/organizations/${orgId}/deployments`, {
        query: { limit: filters.limit, status: filters.status },
      }),
    enabled,
  });
}

export function useDeployment(orgId: string, deploymentId: string) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.deployment(orgId, deploymentId),
    queryFn: () => apiFetch<Deployment>(`/organizations/${orgId}/deployments/${deploymentId}`),
    enabled,
  });
}

export function useReleases(orgId: string, deploymentId: string, limit: number) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.releases(orgId, deploymentId, limit),
    queryFn: () =>
      apiFetch<Page<Release>>(`/organizations/${orgId}/deployments/${deploymentId}/releases`, {
        query: { limit },
      }),
    enabled,
  });
}

/** Everything about deployments is refetched after a change: lists, the page, its history. */
function useRefreshDeployments(orgId: string) {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: keys.deployments(orgId) });
}

export function useCreateDeployment(orgId: string) {
  const refresh = useRefreshDeployments(orgId);
  return useMutation({
    mutationFn: (input: DeploymentInput) =>
      apiFetch<Deployment>(`/organizations/${orgId}/deployments`, { method: "POST", body: input }),
    onSuccess: refresh,
  });
}

export function usePublishVersion(orgId: string, deploymentId: string) {
  const refresh = useRefreshDeployments(orgId);
  return useMutation({
    mutationFn: (input: { version_id: string; note?: string }) =>
      apiFetch<Deployment>(`/organizations/${orgId}/deployments/${deploymentId}/releases`, {
        method: "POST",
        body: input,
      }),
    onSuccess: refresh,
  });
}

export function useRollbackDeployment(orgId: string, deploymentId: string) {
  const refresh = useRefreshDeployments(orgId);
  return useMutation({
    mutationFn: (input: { release_id?: string; note?: string } = {}) =>
      apiFetch<Deployment>(`/organizations/${orgId}/deployments/${deploymentId}/rollback`, {
        method: "POST",
        body: input,
      }),
    onSuccess: refresh,
  });
}

export function useChangeDeploymentState(orgId: string, deploymentId: string) {
  const refresh = useRefreshDeployments(orgId);
  return useMutation({
    mutationFn: (change: "pause" | "resume" | "retire") =>
      apiFetch<Deployment>(`/organizations/${orgId}/deployments/${deploymentId}/${change}`, {
        method: "POST",
      }),
    onSuccess: refresh,
  });
}

export function useRunDeployment(orgId: string, deploymentId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { message: string; idempotencyKey: string }) =>
      apiFetch<RunRead>(`/organizations/${orgId}/deployments/${deploymentId}/runs`, {
        method: "POST",
        body: { message: input.message },
        headers: { "Idempotency-Key": input.idempotencyKey },
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.runs(orgId) }),
  });
}

// ---------- API keys ----------

export function useApiKeys(orgId: string, limit: number, enabledFor = true) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.apiKeyList(orgId, limit),
    queryFn: () => apiFetch<Page<ApiKey>>(`/organizations/${orgId}/api-keys`, { query: { limit } }),
    enabled: enabled && enabledFor,
  });
}

/** Creating returns the key itself once. It is not kept in the query cache. */
export function useCreateApiKey(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: ApiKeyInput) =>
      apiFetch<ApiKeyCreated>(`/organizations/${orgId}/api-keys`, { method: "POST", body: input }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.apiKeys(orgId) }),
  });
}

export function useRotateApiKey(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (keyId: string) =>
      apiFetch<ApiKeyCreated>(`/organizations/${orgId}/api-keys/${keyId}/rotate`, {
        method: "POST",
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.apiKeys(orgId) }),
  });
}

export function useRevokeApiKey(orgId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (keyId: string) =>
      apiFetch<ApiKey>(`/organizations/${orgId}/api-keys/${keyId}/revoke`, { method: "POST" }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.apiKeys(orgId) }),
  });
}

// ---------- schedules ----------

export function useSchedules(orgId: string, filters: { limit: number }) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.scheduleList(orgId, filters),
    queryFn: () =>
      apiFetch<Page<Schedule>>(`/organizations/${orgId}/schedules`, {
        query: { limit: filters.limit },
      }),
    enabled,
  });
}

export function useSchedule(orgId: string, scheduleId: string) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.schedule(orgId, scheduleId),
    queryFn: () => apiFetch<Schedule>(`/organizations/${orgId}/schedules/${scheduleId}`),
    enabled,
  });
}

export function useScheduleFires(orgId: string, scheduleId: string, limit: number) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.scheduleFires(orgId, scheduleId, limit),
    queryFn: () =>
      apiFetch<Page<ScheduleFire>>(`/organizations/${orgId}/schedules/${scheduleId}/fires`, {
        query: { limit },
      }),
    enabled,
  });
}

/** The next moments of an expression, before anything is saved. A bad expression is a 422. */
export function useSchedulePreview(orgId: string, cron: string, timezone: string, ready: boolean) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.schedulePreview(orgId, cron, timezone),
    queryFn: () =>
      apiFetch<SchedulePreview>(`/organizations/${orgId}/schedules/preview`, {
        query: { cron, timezone, count: 5 },
      }),
    enabled: enabled && ready,
    retry: false,
    staleTime: 60_000,
  });
}

function useRefreshSchedules(orgId: string) {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: keys.schedules(orgId) });
}

export function useCreateSchedule(orgId: string) {
  const refresh = useRefreshSchedules(orgId);
  return useMutation({
    mutationFn: (input: ScheduleInput) =>
      apiFetch<Schedule>(`/organizations/${orgId}/schedules`, { method: "POST", body: input }),
    onSuccess: refresh,
  });
}

export function useUpdateSchedule(orgId: string, scheduleId: string) {
  const refresh = useRefreshSchedules(orgId);
  return useMutation({
    mutationFn: (changes: ScheduleChanges) =>
      apiFetch<Schedule>(`/organizations/${orgId}/schedules/${scheduleId}`, {
        method: "PATCH",
        body: changes,
      }),
    onSuccess: refresh,
  });
}

export function useSetScheduleEnabled(orgId: string, scheduleId: string) {
  const refresh = useRefreshSchedules(orgId);
  return useMutation({
    mutationFn: (enable: boolean) =>
      apiFetch<Schedule>(
        `/organizations/${orgId}/schedules/${scheduleId}/${enable ? "enable" : "disable"}`,
        { method: "POST" },
      ),
    onSuccess: refresh,
  });
}

export function useDeleteSchedule(orgId: string, scheduleId: string) {
  const refresh = useRefreshSchedules(orgId);
  return useMutation({
    mutationFn: () =>
      apiFetch<void>(`/organizations/${orgId}/schedules/${scheduleId}`, { method: "DELETE" }),
    onSuccess: refresh,
  });
}

// ---------- webhooks ----------

export function useWebhooks(orgId: string, filters: { limit: number }) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.webhookList(orgId, filters),
    queryFn: () =>
      apiFetch<Page<Webhook>>(`/organizations/${orgId}/webhooks`, {
        query: { limit: filters.limit },
      }),
    enabled,
  });
}

export function useWebhook(orgId: string, webhookId: string) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.webhook(orgId, webhookId),
    queryFn: () => apiFetch<Webhook>(`/organizations/${orgId}/webhooks/${webhookId}`),
    enabled,
  });
}

export function useWebhookDeliveries(orgId: string, webhookId: string, limit: number) {
  const enabled = useEnabled();
  return useQuery({
    queryKey: keys.webhookDeliveries(orgId, webhookId, limit),
    queryFn: () =>
      apiFetch<Page<WebhookDelivery>>(`/organizations/${orgId}/webhooks/${webhookId}/deliveries`, {
        query: { limit },
      }),
    enabled,
  });
}

function useRefreshWebhooks(orgId: string) {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: keys.webhooks(orgId) });
}

/** The answer holds the secret. Callers keep it in component state only, never in the cache. */
export function useCreateWebhook(orgId: string) {
  const refresh = useRefreshWebhooks(orgId);
  return useMutation({
    mutationFn: (input: WebhookInput) =>
      apiFetch<WebhookWithSecret>(`/organizations/${orgId}/webhooks`, {
        method: "POST",
        body: input,
      }),
    onSuccess: refresh,
  });
}

export function useUpdateWebhook(orgId: string, webhookId: string) {
  const refresh = useRefreshWebhooks(orgId);
  return useMutation({
    mutationFn: (changes: WebhookChanges) =>
      apiFetch<Webhook>(`/organizations/${orgId}/webhooks/${webhookId}`, {
        method: "PATCH",
        body: changes,
      }),
    onSuccess: refresh,
  });
}

export function useRotateWebhookSecret(orgId: string, webhookId: string) {
  const refresh = useRefreshWebhooks(orgId);
  return useMutation({
    mutationFn: () =>
      apiFetch<WebhookWithSecret>(`/organizations/${orgId}/webhooks/${webhookId}/rotate-secret`, {
        method: "POST",
      }),
    onSuccess: refresh,
  });
}

export function useSetWebhookEnabled(orgId: string, webhookId: string) {
  const refresh = useRefreshWebhooks(orgId);
  return useMutation({
    mutationFn: (enable: boolean) =>
      apiFetch<Webhook>(
        `/organizations/${orgId}/webhooks/${webhookId}/${enable ? "enable" : "disable"}`,
        { method: "POST" },
      ),
    onSuccess: refresh,
  });
}

export function useDeleteWebhook(orgId: string, webhookId: string) {
  const refresh = useRefreshWebhooks(orgId);
  return useMutation({
    mutationFn: () =>
      apiFetch<void>(`/organizations/${orgId}/webhooks/${webhookId}`, { method: "DELETE" }),
    onSuccess: refresh,
  });
}
