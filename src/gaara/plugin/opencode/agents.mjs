// Pure helpers for the GAARA OpenCode sidebar panel. No I/O, so it is unit-tested
// directly with node:test (see agents.test.mjs).

/**
 * Format a host agent `model` ({providerID,id}) as "provider/id", or "" when absent.
 * @param {{providerID?: string, id?: string} | undefined} model
 * @returns {string}
 */
export function modelLabel(model) {
  if (!model || typeof model.providerID !== "string" || typeof model.id !== "string") return "";
  return `${model.providerID}/${model.id}`;
}

/**
 * Filter host agents to GAARA-managed ones (`gaara-*`) and project them for the panel.
 * Covers the collision fallback `gaara-local-<slug>` because both start with the prefix.
 * @param {Array<{id?: string, mode?: string, model?: {providerID?: string, id?: string}}>} agents
 * @returns {Array<{id: string, mode: string, model: string}>} sorted by id
 */
export function gaaraAgents(agents) {
  if (!Array.isArray(agents)) return [];
  return agents
    .filter((agent) => agent && typeof agent.id === "string" && agent.id.startsWith("gaara-"))
    .map((agent) => ({
      id: agent.id,
      mode: typeof agent.mode === "string" ? agent.mode : "",
      model: modelLabel(agent.model),
    }))
    .sort((left, right) => {
      const rank = (agent) => (agent.mode === "primary" ? 0 : 1);
      return rank(left) - rank(right) || left.id.localeCompare(right.id);
    });
}