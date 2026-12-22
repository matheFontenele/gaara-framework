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

/**
 * Parse `gaara team list --json` into preset rows. Entries without a string `name`
 * are dropped; `category` falls back to `""`, `count` to the `agents` length, and
 * `legacy` is true only when the CLI flagged it. Bad/non-array JSON yields `[]`.
 * @param {string | undefined} jsonText
 * @returns {Array<{name: string, category: string, count: number, legacy: boolean}>}
 */
function presetRows(jsonText) {
  let data;
  try {
    data = JSON.parse(jsonText);
  } catch {
    return [];
  }
  if (!Array.isArray(data)) return [];
  return data
    .filter((entry) => entry && typeof entry.name === "string")
    .map((entry) => ({
      name: entry.name,
      category: typeof entry.category === "string" ? entry.category : "",
      count: Number.isInteger(entry.count)
        ? entry.count
        : Array.isArray(entry.agents)
          ? entry.agents.length
          : 0,
      legacy: entry.legacy === true,
    }));
}

/**
 * Names of the presets the CLI flagged `legacy: true` (shown but never created by the
 * panel picker). Bad/non-array JSON yields `[]`.
 * @param {string | undefined} jsonText
 * @returns {string[]}
 */
export function legacyTeamNames(jsonText) {
  return presetRows(jsonText)
    .filter((row) => row.legacy)
    .map((row) => row.name);
}

/**
 * Ordered options for the `alt+p` picker: official team presets first, then the user
 * profiles. Values encode the kind (`team:<name>` / `profile:<name>`). The active
 * profile's name gets a `  (ativo)` suffix in both groups; team descriptions show
 * `<category or "sem categoria"> · <n> agentes` plus ` · legado` for legacy presets.
 * A legacy preset whose name already exists as a profile is dropped from the team
 * group (the profile row covers it); non-legacy presets always stay listed.
 * @param {string | undefined} presetsJson
 * @param {string | undefined} profilesJson
 * @returns {Array<{title: string, description: string, value: string}>}
 */
export function profileChoices(presetsJson, profilesJson) {
  const profiles = profileRows(profilesJson);
  const active = profiles.find((profile) => profile.active)?.name ?? "";
  const profileNames = new Set(profiles.map((profile) => profile.name));
  const teams = presetRows(presetsJson)
    .filter((row) => !(row.legacy && profileNames.has(row.name)))
    .map((row) => ({
      title: `${row.name}${row.name === active ? "  (ativo)" : ""}`,
      description: `${row.category || "sem categoria"} · ${row.count} agentes${row.legacy ? " · legado" : ""}`,
      value: `team:${row.name}`,
    }));
  const userProfiles = profiles.map((profile) => ({
    title: `${profile.name}${profile.active ? "  (ativo)" : ""}`,
    description: "perfil",
    value: `profile:${profile.name}`,
  }));
  return [...teams, ...userProfiles];
}

const CATEGORY_ORDER = [
  "coordination",
  "engineering",
  "quality",
  "security",
  "interface",
  "research",
  "operations",
  "data",
  "product",
  "community",
];

/**
 * Group agent rows by category for the sidebar. Rows with an empty/absent category
 * fall back to `"community"`. Categories sort by the fixed preference
 * `coordination, engineering, quality, security, interface, research, operations,
 * data, product, community`, then alphabetical for anything else. Items keep their input order.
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
 * Running subagent ids from the host session family (root + descendants), the same
 * source the OpenCode UI uses for its subagent count. An id counts when the host
 * reports it `"running"` and its session record carries a non-empty `agent`;
 * results are de-duped. Blank/non-string ids are skipped, and an accessor that
 * throws or returns nothing for one id is ignored (the rest still count).
 * Bad/non-array `family` yields `[]`.
 * @param {string[] | undefined} family
 * @param {(id: string) => string | undefined} statusOf
 * @param {(id: string) => {agent?: string} | undefined} getSession
 * @returns {string[]}
 */
export function runningSubagentsFromSessions(family, statusOf, getSession) {
  if (!Array.isArray(family)) return [];
  const ids = [];
  for (const id of family) {
    if (typeof id !== "string" || id.trim() === "") continue;
    try {
      if (statusOf(id) !== "running") continue;
      const agent = getSession(id)?.agent;
      if (typeof agent === "string" && agent.trim() !== "") ids.push(agent.trim());
    } catch {
      // a bad accessor for one id must not hide the others
    }
  }
  return [...new Set(ids)];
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

/**
 * Extract the string→string `env` map from a runner.json payload. Bad JSON,
 * non-objects and non-string values are ignored.
 * @param {string} jsonText
 * @returns {Record<string, string>}
 */
export function runnerEnv(jsonText) {
  try {
    const data = JSON.parse(jsonText);
    if (!data || typeof data !== "object" || Array.isArray(data)) return {};
    const raw = data.env;
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return {};
    const env = {};
    for (const [key, value] of Object.entries(raw)) {
      if (typeof value === "string") env[key] = value;
    }
    return env;
  } catch {
    return {};
  }
}
