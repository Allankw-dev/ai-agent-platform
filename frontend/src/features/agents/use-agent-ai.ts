import {
  modelFor,
  offeredModels,
  providerOf,
  resolveConnection,
  type AgentFormValues,
} from "@/features/agents/agent-form-model";
import { isAiProvider } from "@/features/integrations/integration-form-model";
import { useAiStatus, useConnectionModels, useIntegrations } from "@/lib/api/queries";

/**
 * Which AI account and model an agent's form stands at: what the person chose, or the only sensible
 * choice while they have not chosen. `modelChosen` is false until somebody picks or types a model.
 */
export function useAgentAi(orgId: string, values: AgentFormValues, modelChosen: boolean) {
  const integrations = useIntegrations(orgId, 100);
  const status = useAiStatus(orgId);
  const items = integrations.data?.items;
  const platformKey = status.data?.platform_key;
  const connectionId = resolveConnection(values.connectionId, items, platformKey);
  const provider = providerOf(values, connectionId, items);
  const models = useConnectionModels(orgId, connectionId);
  // Until both answers are in, "no connection" may only mean "not known yet".
  const settling = connectionId === null && (integrations.isPending || status.isPending);
  const offered = settling
    ? []
    : offeredModels(provider, connectionId, models.data?.models, models.error);
  return {
    connections: items?.filter((item) => isAiProvider(item.provider)),
    connection: items?.find((item) => item.id === connectionId),
    platformKey,
    connectionId,
    provider,
    offered,
    model: modelFor(values, provider, offered, modelChosen),
    loading: settling || models.isLoading,
    error: integrations.error ?? status.error,
    modelsProblem: models.error?.message,
  };
}
