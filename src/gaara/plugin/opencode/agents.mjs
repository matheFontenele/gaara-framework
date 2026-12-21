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
 * Display name for a GAARA agent: drop the `gaara-` prefix (`gaara-orchestrator` →
 * `orchestrator`, `gaara-local-x` → `local-x`). Ids stay untouched for filtering.
 * @param {string} id
 * @returns {string}
 */
export function shortName(id) {
  return typeof id === "string" ? id.replace(/^gaara-/, "") : "";
}

/**
 * Extract the skills an agent may use, from the host's resolved permission list
 * (entries `{action:"skill", resource, effect}`). Keeps only allowed, concrete
 * resources (drops the `*` wildcard), de-duped and sorted.
 * @param {Array<{action?: string, resource?: string, effect?: string}> | undefined} permissions
 * @returns {string[]}
 */
export function skillNames(permissions) {
  if (!Array.isArray(permissions)) return [];
  const names = permissions
    .filter(
      (entry) =>
        entry &&
        entry.action === "skill" &&
        entry.effect === "allow" &&
        typeof entry.resource === "string" &&
        entry.resource !== "*",
    )
    .map((entry) => entry.resource);
  return [...new Set(names)].sort((left, right) => left.localeCompare(right));
}

/**
 * Return a new Set with `id` toggled in/out, immutably (Solid reads a fresh
 * reference as a change). Keeps the panel's expand/collapse state predictable.
 * @param {Set<string>} set
 * @param {string} id
 * @returns {Set<string>}
 */
export function toggleInSet(set, id) {
  const next = new Set(set);
  if (next.has(id)) next.delete(id);
  else next.add(id);
  return next;
}

/**
 * Filter host agents to GAARA-managed ones (`gaara-*`) and project them for the panel.
 * Primary agents sort first, then by id. Covers the collision fallback
 * `gaara-local-<slug>` because both start with the prefix.
 * @param {Array<{id?: string, mode?: string, model?: object, permissions?: object}>} agents
 * @returns {Array<{id: string, mode: string, model: string, skills: string[]}>}
 */
export function gaaraAgents(agents) {
  if (!Array.isArray(agents)) return [];
  return agents
    .filter((agent) => agent && typeof agent.id === "string" && agent.id.startsWith("gaara-"))
    .map((agent) => ({
      id: agent.id,
      mode: typeof agent.mode === "string" ? agent.mode : "",
      model: modelLabel(agent.model),
      skills: skillNames(agent.permissions),
    }))
    .sort((left, right) => {
      const rank = (agent) => (agent.mode === "primary" ? 0 : 1);
      return rank(left) - rank(right) || left.id.localeCompare(right.id);
    });
}

/**
 * Group host models (`{id, providerID, name}`) by provider for a two-step picker:
 * providers sorted by id, each with its models sorted by name and a ready-made
 * `provider/id` value. Entries missing a string `providerID`/`id` are dropped.
 * @param {Array<{id?: string, providerID?: string, name?: string}> | undefined} models
 * @returns {Array<{providerID: string, models: Array<{id: string, name: string, value: string}>}>}
 */
export function groupModelsByProvider(models) {
  if (!Array.isArray(models)) return [];
  const byProvider = new Map();
  for (const model of models) {
    if (!model || typeof model.providerID !== "string" || typeof model.id !== "string") continue;
    const list = byProvider.get(model.providerID) ?? [];
    list.push({
      id: model.id,
      name: typeof model.name === "string" ? model.name : model.id,
      value: `${model.providerID}/${model.id}`,
    });
    byProvider.set(model.providerID, list);
  }
  return [...byProvider.entries()]
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([providerID, list]) => ({
      providerID,
      models: list.sort((left, right) => left.name.localeCompare(right.name)),
    }));
}

/**
 * Merge host models with the full host catalog (`opencode models` output: one
 * `provider/id` per line). Host entries keep their friendly `name`; catalog entries
 * missing from the host list are added with `name = id`. Deduped by `provider/id`,
 * providers sorted by id, models sorted by name. Missing/non-string catalog yields
 * the host-only grouping.
 * @param {Array<{id?: string, providerID?: string, name?: string}> | undefined} hostModels
 * @param {string | undefined} catalogText
 * @returns {Array<{providerID: string, models: Array<{id: string, name: string, value: string}>}>}
 */
export function modelGroups(hostModels, catalogText) {
  const grouped = groupModelsByProvider(hostModels);
  const seen = new Set();
  const byProvider = new Map();
  for (const group of grouped) {
    const list = group.models.map((model) => {
      seen.add(`${group.providerID}/${model.id}`);
      return model;
    });
    byProvider.set(group.providerID, list);
  }
  if (typeof catalogText === "string") {
    for (const rawLine of catalogText.split("\n")) {
      const line = rawLine.trim();
      if (line === "") continue;
      const slash = line.indexOf("/");
      if (slash <= 0 || slash === line.length - 1) continue;
      const providerID = line.slice(0, slash);
      const id = line.slice(slash + 1);
      const key = `${providerID}/${id}`;
      if (seen.has(key)) continue;
      seen.add(key);
      const list = byProvider.get(providerID) ?? [];
      list.push({ id, name: id, value: key });
      byProvider.set(providerID, list);
    }
  }
  return [...byProvider.entries()]
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([providerID, list]) => ({
      providerID,
      models: list.sort((left, right) => left.name.localeCompare(right.name)),
    }));
}

/**
 * Parse `gaara list --json` into agent rows for the toggle picker. Keeps only
 * `kind === "agent"` entries, sorted by id. `category` is passed through (the CLI
 * already emits it, `"community"` fallback) as `entry.category ?? ""`. Bad/non-array
 * JSON yields `[]`.
 * @param {string | undefined} jsonText
 * @returns {Array<{id: string, enabled: boolean, category: string}>}
 */
export function agentRows(jsonText) {
  let data;
  try {
    data = JSON.parse(jsonText);
  } catch {
    return [];
  }
  if (!Array.isArray(data)) return [];
  return data
    .filter((entry) => entry && entry.kind === "agent" && typeof entry.id === "string")
    .map((entry) => ({
      id: entry.id,
      enabled: Boolean(entry.enabled),
      category: entry.category ?? "",
    }))
    .sort((left, right) => left.id.localeCompare(right.id));
}

/**
 * Parse `gaara profile list --json` into profile rows for the profile switcher:
 * `{name, active}`, sorted by name. Entries without a string `name` are dropped;
 * `active` is coerced to a boolean. Bad/non-array JSON yields `[]`.
 * @param {string | undefined} jsonText
 * @returns {Array<{name: string, active: boolean}>}
 */
export function profileRows(jsonText) {
  let data;
  try {
    data = JSON.parse(jsonText);
  } catch {
    return [];
  }
  if (!Array.isArray(data)) return [];
  return data
    .filter((entry) => entry && typeof entry.name === "string")
    .map((entry) => ({ name: entry.name, active: Boolean(entry.active) }))
    .sort((left, right) => left.name.localeCompare(right.name));
}

const CATEGORY_ORDER = [
  "coordination",
  "engineering",
  "quality",
  "security",
  "interface",
  "research",
  "operations",
  "community",
];

/**
 * Group agent rows by category for the sidebar. Rows with an empty/absent category
 * fall back to `"community"`. Categories sort by the fixed preference
 * `coordination, engineering, quality, security, interface, research, operations,
 * community`, then alphabetical for anything else. Items keep their input order.
 * @param {Array<{id: string, enabled: boolean, category: string}>} rows
 * @returns {Array<{category: string, items: Array<object>}>}
 */
export function groupByCategory(rows) {
  if (!Array.isArray(rows)) return [];
  const byCategory = new Map();
  for (const row of rows) {
    if (!row || typeof row.id !== "string") continue;
    const category = row.category || "community";
    const list = byCategory.get(category) ?? [];
    list.push(row);
    byCategory.set(category, list);
  }
  const rank = (category) => {
    const index = CATEGORY_ORDER.indexOf(category);
    return index === -1 ? CATEGORY_ORDER.length : index;
  };
  return [...byCategory.entries()]
    .sort(([left], [right]) => rank(left) - rank(right) || left.localeCompare(right))
    .map(([category, items]) => ({ category, items }));
}

/**
 * Ids of the enabled agents that delegate to `agentId`, from `gaara list --json`
 * entries (each may carry `delegates_to`; absent is treated as `[]`). Sorted and
 * de-duped; used to warn that disabling `agentId` breaks those delegations.
 * @param {Array<{id?: string, enabled?: boolean, delegates_to?: string[]}> | undefined} entries
 * @param {string} agentId
 * @returns {string[]}
 */
export function delegatedBy(entries, agentId) {
  if (!Array.isArray(entries) || typeof agentId !== "string" || agentId === "") return [];
  const ids = entries
    .filter(
      (entry) =>
        entry &&
        entry.enabled &&
        typeof entry.id === "string" &&
        Array.isArray(entry.delegates_to) &&
        entry.delegates_to.includes(agentId),
    )
    .map((entry) => entry.id);
  return [...new Set(ids)].sort((left, right) => left.localeCompare(right));
}

/**
 * CLI args for toggling an agent: `agent <verb> <id> --apply`, plus `--yes` only for
 * `enable` (the audit prompt). `disable` has no `--yes` option.
 * @param {"enable" | "disable"} verb
 * @param {string} id
 * @returns {string[]}
 */
export function agentToggleArgs(verb, id) {
  const args = ["agent", verb, id, "--apply"];
  if (verb === "enable") args.push("--yes");
  return args;
}

/**
 * Parse `gaara agent skills list <agent> --json` for the panel's skill picker.
 * `assigned`/`candidates` are `id` strings; `available` is already an id-string array.
 * Bad/absent JSON or a wrong shape yields all-empty arrays.
 * @param {string | undefined} jsonText
 * @returns {{assigned: string[], candidates: string[], available: string[]}}
 */
export function parseAgentSkillsJson(jsonText) {
  let data;
  try {
    data = JSON.parse(jsonText);
  } catch {
    return { assigned: [], candidates: [], available: [] };
  }
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    return { assigned: [], candidates: [], available: [] };
  }
  const idsOf = (list) =>
    Array.isArray(list)
      ? list.map((entry) => (entry && typeof entry.id === "string" ? entry.id : null)).filter(
          (id) => id !== null,
        )
      : [];
  const stringsOf = (list) => (Array.isArray(list) ? list.filter((id) => typeof id === "string") : []);
  return {
    assigned: idsOf(data.assigned),
    candidates: idsOf(data.candidates),
    available: stringsOf(data.available),
  };
}

/**
 * Reverse the host id back to a GAARA component id, so the panel can call the CLI.
 * ``opencode.host_id_for``: builtin/<slug> → ``gaara-<slug>``; local/<slug> →
 * ``gaara-local-<slug>``. Non-``gaara-`` ids pass through unchanged.
 * @param {string} hostId
 * @returns {string}
 */
export function gaaraIdFromHost(hostId) {
  if (typeof hostId !== "string" || !hostId.startsWith("gaara-")) return hostId;
  const rest = hostId.slice("gaara-".length);
  return rest.startsWith("local-") ? `local/${rest.slice("local-".length)}` : `builtin/${rest}`;
}

const normAgent = (x) => String(x ?? "").trim().replace(/^gaara-/, "");

/**
 * Whether a host agent row id refers to the same agent as `agentId`, ignoring an
 * optional leading `gaara-` on either side. Empty ids never match.
 * @param {string} rowId
 * @param {string} agentId
 * @returns {boolean}
 */
export function agentMatches(rowId, agentId) {
  const a = normAgent(rowId);
  const b = normAgent(agentId);
  return a !== "" && a === b;
}

/**
 * Subagent ids that are currently running, from a flat host `Part[]`: de-duped
 * agent id for running tool parts. The delegation tool names the agent via
 * `state.input.agent`; `state.input.subagent_type` is a legacy fallback. A blank
 * id never counts. Tolerates bad entries. Only reads the passed `parts`.
 * @param {Array<object> | undefined} parts
 * @returns {string[]}
 */
export function runningSubagents(parts) {
  if (!Array.isArray(parts)) return [];
  const ids = [];
  for (const part of parts) {
    if (!part || part.type !== "tool" || part.state?.status !== "running") continue;
    const input = part.state.input;
    const raw = input?.agent ?? input?.subagent_type;
    const id = typeof raw === "string" ? raw.trim() : "";
    if (id !== "") ids.push(id);
  }
  return [...new Set(ids)];
}

/**
 * Running subagent ids from OpenCode v2 projected messages. Assistant messages
 * carry inline `content`: tool entries are `{type:"tool", name, state:{status,input}}`
 * and the delegation tool names the agent in `state.input.agent`. Non-assistant
 * messages and those without `content` are skipped. Bad/non-array input yields `[]`.
 * @param {Array<object> | undefined} messages
 * @returns {string[]}
 */
export function runningSubagentsFromMessages(messages) {
  if (!Array.isArray(messages)) return [];
  const parts = [];
  for (const message of messages) {
    if (message && message.type === "assistant" && Array.isArray(message.content)) {
      for (const entry of message.content) parts.push(entry);
    }
  }
  return runningSubagents(parts);
}

/**
 * Rotating hollow-circle frames for the agent in use. Advanced one per tick.
 * @type {string[]}
 */
export const SPINNER_FRAMES = ["◜", "◝", "◞", "◟"];

/**
 * Pick a spinner frame for a monotonically-increasing tick, wrapping both ways so
 * negative ticks still map to a valid frame.
 * @param {number} tick
 * @returns {string}
 */
export function spinnerFrame(tick) {
  const n = SPINNER_FRAMES.length;
  return SPINNER_FRAMES[((Math.trunc(tick || 0) % n) + n) % n];
}
