import test from "node:test";
import assert from "node:assert/strict";
import { agentMatches, agentRows, agentToggleArgs, delegatedBy, gaaraAgents, gaaraIdFromHost, groupByCategory, groupModelsByProvider, legacyTeamNames, modelGroups, modelLabel, parseAgentSkillsJson, profileChoices, profileRows, runnerEnv, runningSubagentsFromSessions, shortName, skillNames, SPINNER_FRAMES, spinnerFrame, toggleInSet } from "./agents.mjs";

test("shortName drops the gaara- prefix", () => {
  assert.equal(shortName("gaara-orchestrator"), "orchestrator");
  assert.equal(shortName("gaara-local-x"), "local-x");
  assert.equal(shortName("other"), "other");
  assert.equal(shortName(undefined), "");
});

test("toggleInSet adds then removes an id without mutating the input", () => {
  const base = new Set(["a"]);
  const added = toggleInSet(base, "b");
  assert.deepEqual([...added].sort(), ["a", "b"]);
  assert.deepEqual([...base], ["a"]); // input untouched
  const removed = toggleInSet(added, "a");
  assert.deepEqual([...removed], ["b"]);
});

test("modelLabel formats provider/id or empty", () => {
  assert.equal(modelLabel({ providerID: "provider-a", id: "model-a" }), "provider-a/model-a");
  assert.equal(modelLabel(undefined), "");
  assert.equal(modelLabel({ providerID: "provider-a" }), "");
});

test("skillNames keeps allowed concrete skills, drops the wildcard, de-dupes, sorts", () => {
  const permissions = [
    { action: "skill", resource: "*", effect: "deny" },
    { action: "skill", resource: "writing-plans", effect: "allow" },
    { action: "skill", resource: "brainstorming", effect: "allow" },
    { action: "skill", resource: "brainstorming", effect: "allow" },
    { action: "skill", resource: "*", effect: "allow" },
    { action: "read", resource: "x", effect: "allow" },
  ];
  assert.deepEqual(skillNames(permissions), ["brainstorming", "writing-plans"]);
  assert.deepEqual(skillNames(undefined), []);
});

test("gaaraAgents keeps only gaara-*; primary first, then sorted; carries skills", () => {
  const input = [
    { id: "orchestrator", mode: "primary", model: { providerID: "provider-a", id: "model-a" } },
    {
      id: "gaara-tester",
      mode: "subagent",
      model: { providerID: "provider-a", id: "model-a" },
      permissions: [{ action: "skill", resource: "test-driven-development", effect: "allow" }],
    },
    {
      id: "gaara-orchestrator",
      mode: "primary",
      model: { providerID: "provider-a", id: "model-a" },
      permissions: [
        { action: "skill", resource: "*", effect: "deny" },
        { action: "skill", resource: "brainstorming", effect: "allow" },
      ],
    },
    { id: "gaara-explorer", mode: "subagent", model: { providerID: "provider-a", id: "model-lite" } },
    { id: "gaara-local-x", mode: "subagent" },
  ];
  assert.deepEqual(gaaraAgents(input), [
    { id: "gaara-orchestrator", mode: "primary", model: "provider-a/model-a", skills: ["brainstorming"] },
    { id: "gaara-explorer", mode: "subagent", model: "provider-a/model-lite", skills: [] },
    { id: "gaara-local-x", mode: "subagent", model: "", skills: [] },
    {
      id: "gaara-tester",
      mode: "subagent",
      model: "provider-a/model-a",
      skills: ["test-driven-development"],
    },
  ]);
});

test("gaaraAgents tolerates non-array / bad entries", () => {
  assert.deepEqual(gaaraAgents(undefined), []);
  assert.deepEqual(gaaraAgents([null, {}, { id: 42 }, { id: "gaara-a" }]), [
    { id: "gaara-a", mode: "", model: "", skills: [] },
  ]);
});

test("groupModelsByProvider groups, sorts and builds provider/id values", () => {
  const grouped = groupModelsByProvider([
    { providerID: "provider-a", id: "model-a", name: "model-a" },
    { providerID: "openai", id: "gpt-4o", name: "GPT-4o" },
    { providerID: "provider-a", id: "model-lite", name: "Lite" },
    { providerID: "provider-a" }, // missing id -> skipped
    null,
  ]);
  assert.deepEqual(
    grouped.map((group) => group.providerID),
    ["openai", "provider-a"],
  );
  assert.deepEqual(
    grouped[1].models.map((model) => model.value),
    ["provider-a/model-lite", "provider-a/model-a"],
  );
  assert.equal(grouped[0].models[0].value, "openai/gpt-4o");
});

test("groupModelsByProvider tolerates empty/non-array", () => {
  assert.deepEqual(groupModelsByProvider(undefined), []);
  assert.deepEqual(groupModelsByProvider([]), []);
});

test("modelGroups with empty catalog returns host-only grouping", () => {
  const host = [{ providerID: "openai", id: "gpt-4o", name: "GPT-4o" }];
  assert.deepEqual(modelGroups(host, ""), groupModelsByProvider(host));
  assert.deepEqual(modelGroups(host, undefined), groupModelsByProvider(host));
  assert.deepEqual(modelGroups(host, 42), groupModelsByProvider(host));
});

test("modelGroups adds providers and models from the catalog", () => {
  const host = [{ providerID: "openai", id: "gpt-4o", name: "GPT-4o" }];
  const catalog = "openai/gpt-4o\nacme/claude\nacme/gemini\n";
  assert.deepEqual(modelGroups(host, catalog), [
    {
      providerID: "acme",
      models: [
        { id: "claude", name: "claude", value: "acme/claude" },
        { id: "gemini", name: "gemini", value: "acme/gemini" },
      ],
    },
    {
      providerID: "openai",
      models: [{ id: "gpt-4o", name: "GPT-4o", value: "openai/gpt-4o" }],
    },
  ]);
});

test("modelGroups preserves host friendly name and dedupes by provider/id", () => {
  const host = [{ providerID: "openai", id: "gpt-4o", name: "GPT-4o" }];
  const catalog = "openai/gpt-4o\nopenai/gpt-4o\nopenai/gpt-4o-mini\n";
  const grouped = modelGroups(host, catalog);
  assert.deepEqual(grouped, [
    {
      providerID: "openai",
      models: [
        { id: "gpt-4o", name: "GPT-4o", value: "openai/gpt-4o" },
        { id: "gpt-4o-mini", name: "gpt-4o-mini", value: "openai/gpt-4o-mini" },
      ],
    },
  ]);
});

test("modelGroups skips malformed catalog lines", () => {
  const catalog = [
    "  openai/gpt-4o  ",
    "",
    "no-slash-line",
    "/missing-provider",
    "missing-model/",
    "   ",
    "provider/model/with/slash",
  ].join("\n");
  assert.deepEqual(modelGroups([], catalog), [
    {
      providerID: "openai",
      models: [{ id: "gpt-4o", name: "gpt-4o", value: "openai/gpt-4o" }],
    },
    {
      providerID: "provider",
      models: [{ id: "model/with/slash", name: "model/with/slash", value: "provider/model/with/slash" }],
    },
  ]);
});

test("agentRows parses list --json and keeps agents", () => {
  const text = JSON.stringify([
    { id: "local/a", kind: "agent", enabled: true, category: "engineering" },
    { id: "local/s", kind: "skill", enabled: true },
    { id: "local/b", kind: "agent", enabled: false },
  ]);
  assert.deepEqual(agentRows(text), [
    { id: "local/a", enabled: true, category: "engineering" },
    { id: "local/b", enabled: false, category: "" },
  ]);
});

test("agentRows tolerates bad/empty JSON", () => {
  assert.deepEqual(agentRows("not json"), []);
  assert.deepEqual(agentRows("{}"), []);
});

test("agentRows passes category through and falls back to empty string", () => {
  const text = JSON.stringify([
    { id: "local/x", kind: "agent", enabled: true, category: "security" },
    { id: "local/y", kind: "agent", enabled: true, category: null },
    { id: "local/z", kind: "agent", enabled: true },
  ]);
  assert.deepEqual(
    agentRows(text).map((row) => row.category),
    ["security", "", ""],
  );
});

test("profileRows parses profile list --json, sorted by name with active flags", () => {
  const text = JSON.stringify([
    { name: "team", active: false },
    { name: "default", active: true },
  ]);
  assert.deepEqual(profileRows(text), [
    { name: "default", active: true },
    { name: "team", active: false },
  ]);
});

test("profileRows tolerates bad JSON", () => {
  assert.deepEqual(profileRows("not json"), []);
  assert.deepEqual(profileRows(undefined), []);
});

test("profileRows tolerates non-array JSON", () => {
  assert.deepEqual(profileRows("{}"), []);
  assert.deepEqual(profileRows("null"), []);
});

test("profileRows filters entries without a string name and coerces active", () => {
  const text = JSON.stringify([
    { name: "a", active: 1 },
    { active: true },
    { name: 42 },
    null,
    { name: "b" },
  ]);
  assert.deepEqual(profileRows(text), [
    { name: "a", active: true },
    { name: "b", active: false },
  ]);
});

const TEAMS_JSON = JSON.stringify([
  {
    name: "alpha-team",
    description: "alpha",
    category: "essential",
    agents: ["builtin/a", "builtin/b"],
    skills: [],
    count: 2,
  },
  { name: "beta-team", description: "beta", category: null, agents: [], count: 0 },
  { name: "legacy-team", description: "(sem descrição)", category: null, agents: ["builtin/x"], legacy: true },
]);

const PROFILES_JSON = JSON.stringify([
  { name: "alpha-team", active: true },
  { name: "mine", active: false },
]);

test("profileChoices lists teams first then profiles with active markers and values", () => {
  assert.deepEqual(profileChoices(TEAMS_JSON, PROFILES_JSON), [
    {
      title: "alpha-team  (ativo)",
      description: "essential · 2 agentes",
      value: "team:alpha-team",
    },
    { title: "beta-team", description: "sem categoria · 0 agentes", value: "team:beta-team" },
    {
      title: "legacy-team",
      description: "sem categoria · 1 agentes · legado",
      value: "team:legacy-team",
    },
    { title: "alpha-team  (ativo)", description: "perfil", value: "profile:alpha-team" },
    { title: "mine", description: "perfil", value: "profile:mine" },
  ]);
});

test("profileChoices derives the agent count from agents when count is absent", () => {
  const teams = JSON.stringify([{ name: "t", agents: ["builtin/a"], category: "" }]);
  assert.deepEqual(profileChoices(teams, "[]"), [
    { title: "t", description: "sem categoria · 1 agentes", value: "team:t" },
  ]);
});

test("profileChoices tolerates bad/absent JSON on either side", () => {
  assert.deepEqual(profileChoices("not json", PROFILES_JSON).map((o) => o.value), [
    "profile:alpha-team",
    "profile:mine",
  ]);
  assert.deepEqual(profileChoices(TEAMS_JSON, "not json").map((o) => o.value), [
    "team:alpha-team",
    "team:beta-team",
    "team:legacy-team",
  ]);
  assert.deepEqual(profileChoices(undefined, undefined), []);
  assert.deepEqual(profileChoices("{}", "{}"), []);
});

test("profileChoices omits a legacy preset already listed as a profile", () => {
  const teams = JSON.stringify([
    { name: "legacy-team", category: "essential", agents: ["builtin/x"], legacy: true },
  ]);
  const profiles = JSON.stringify([{ name: "legacy-team", active: true }]);
  assert.deepEqual(profileChoices(teams, profiles), [
    { title: "legacy-team  (ativo)", description: "perfil", value: "profile:legacy-team" },
  ]);
});

test("profileChoices keeps a legacy preset that has no profile", () => {
  const teams = JSON.stringify([{ name: "legacy-team", agents: ["builtin/x"], legacy: true }]);
  assert.deepEqual(profileChoices(teams, "[]").map((o) => o.value), ["team:legacy-team"]);
});

test("profileChoices keeps a non-legacy preset even when a profile shares its name", () => {
  const teams = JSON.stringify([
    { name: "alpha-team", category: "essential", agents: ["builtin/a"], count: 1 },
  ]);
  const profiles = JSON.stringify([{ name: "alpha-team", active: true }]);
  assert.deepEqual(profileChoices(teams, profiles).map((o) => o.value), [
    "team:alpha-team",
    "profile:alpha-team",
  ]);
});

test("legacyTeamNames lists only presets flagged legacy", () => {
  assert.deepEqual(legacyTeamNames(TEAMS_JSON), ["legacy-team"]);
  assert.deepEqual(legacyTeamNames("not json"), []);
  assert.deepEqual(legacyTeamNames(undefined), []);
});

test("groupByCategory orders by fixed preference then alphabetical", () => {
  const rows = [
    { id: "b", enabled: true, category: "security" },
    { id: "d", enabled: true, category: "engineering" },
    { id: "f", enabled: true, category: "coordination" },
    { id: "h", enabled: true, category: "quality" },
    { id: "e", enabled: true, category: "zeta" },
    { id: "g", enabled: true, category: "alpha" },
  ];
  const grouped = groupByCategory(rows);
  assert.deepEqual(
    grouped.map((group) => group.category),
    ["coordination", "engineering", "quality", "security", "alpha", "zeta"],
  );
});

test("groupByCategory orders data and product after operations and before community", () => {
  const rows = [
    { id: "a", enabled: true, category: "community" },
    { id: "b", enabled: true, category: "product" },
    { id: "c", enabled: true, category: "operations" },
    { id: "d", enabled: true, category: "data" },
    { id: "e", enabled: true, category: "zzz" },
  ];
  assert.deepEqual(
    groupByCategory(rows).map((group) => group.category),
    ["operations", "data", "product", "community", "zzz"],
  );
});

test("groupByCategory falls back to community for empty or missing category", () => {
  const rows = [
    { id: "a", enabled: true, category: "community" },
    { id: "c", enabled: true, category: "" },
    { id: "b", enabled: true },
  ];
  const grouped = groupByCategory(rows);
  assert.deepEqual(
    grouped.map((group) => group.category),
    ["community"],
  );
  assert.deepEqual(grouped[0].items.map((row) => row.id), ["a", "c", "b"]);
});

test("delegatedBy lists enabled delegators that include the agent, tolerating absent fields", () => {
  const entries = [
    { id: "builtin/orchestrator", enabled: true, delegates_to: ["builtin/explorer", "builtin/tester"] },
    { id: "builtin/reviewer", enabled: true, delegates_to: ["builtin/tester"] },
    { id: "builtin/off", enabled: false, delegates_to: ["builtin/tester"] },
    { id: "builtin/skillish", enabled: true },
  ];
  assert.deepEqual(delegatedBy(entries, "builtin/tester"), ["builtin/orchestrator", "builtin/reviewer"]);
  assert.deepEqual(delegatedBy(entries, "builtin/explorer"), ["builtin/orchestrator"]);
  assert.deepEqual(delegatedBy(entries, "builtin/missing"), []);
  assert.deepEqual(delegatedBy(undefined, "builtin/tester"), []);
  assert.deepEqual(delegatedBy(entries, ""), []);
});

test("agentToggleArgs adds --yes only for enable", () => {
  assert.deepEqual(agentToggleArgs("enable", "builtin/x"), [
    "agent",
    "enable",
    "builtin/x",
    "--apply",
    "--yes",
  ]);
  assert.deepEqual(agentToggleArgs("disable", "builtin/x"), [
    "agent",
    "disable",
    "builtin/x",
    "--apply",
  ]);
});

test("gaaraIdFromHost reverses the host id to the GAARA id", () => {
  assert.equal(gaaraIdFromHost("gaara-security"), "builtin/security");
  assert.equal(gaaraIdFromHost("gaara-orchestrator"), "builtin/orchestrator");
  assert.equal(gaaraIdFromHost("gaara-local-brainstorming"), "local/brainstorming");
  assert.equal(gaaraIdFromHost("other"), "other");
});

test("agentMatches ignores a leading gaara- on either side", () => {
  assert.equal(agentMatches("gaara-explorer", "explorer"), true);
  assert.equal(agentMatches("gaara-explorer", "gaara-explorer"), true);
  assert.equal(agentMatches("gaara-reviewer", "explorer"), false);
  assert.equal(agentMatches("x", ""), false);
});

// Accessor doubles for the host session API: sessions maps id → {agent}, statuses
// maps id → "running" | "idle" (anything else yields "idle").
const accessorsOf = (sessions, statuses = {}) => [
  (id) => statuses[id] ?? "idle",
  (id) => sessions[id],
];

test("runningSubagentsFromSessions counts a running family member with an agent", () => {
  const [statusOf, getSession] = accessorsOf(
    { root: { agent: "" }, child: { agent: "gaara-implementer" } },
    { child: "running" },
  );
  assert.deepEqual(
    runningSubagentsFromSessions(["root", "child"], statusOf, getSession),
    ["gaara-implementer"],
  );
});

test("runningSubagentsFromSessions ignores idle family members", () => {
  const [statusOf, getSession] = accessorsOf(
    { root: { agent: "" }, child: { agent: "gaara-explorer" } },
    { root: "idle", child: "idle" },
  );
  assert.deepEqual(runningSubagentsFromSessions(["root", "child"], statusOf, getSession), []);
});

test("runningSubagentsFromSessions ignores running sessions with no agent", () => {
  const [statusOf, getSession] = accessorsOf(
    { plain: {}, blank: { agent: "   " }, named: { agent: "gaara-explorer" } },
    { plain: "running", blank: "running", named: "running" },
  );
  assert.deepEqual(runningSubagentsFromSessions(["plain", "blank", "named"], statusOf, getSession), [
    "gaara-explorer",
  ]);
});

test("runningSubagentsFromSessions de-dupes and skips blank ids", () => {
  const [statusOf, getSession] = accessorsOf(
    { one: { agent: "gaara-explorer" }, two: { agent: "gaara-explorer" } },
    { one: "running", two: "running" },
  );
  assert.deepEqual(runningSubagentsFromSessions(["one", "", "  ", "two"], statusOf, getSession), [
    "gaara-explorer",
  ]);
});

test("runningSubagentsFromSessions tolerates throwing / undefined accessors", () => {
  const getSession = (id) => {
    if (id === "boom") throw new Error("host gone");
    return id === "good" ? { agent: "gaara-implementer" } : undefined;
  };
  const statusOf = (id) => {
    if (id === "bad") throw new Error("status unavailable");
    return "running";
  };
  assert.deepEqual(runningSubagentsFromSessions(["bad", "boom", "missing", "good"], statusOf, getSession), [
    "gaara-implementer",
  ]);
  assert.deepEqual(runningSubagentsFromSessions(undefined, statusOf, getSession), []);
  assert.deepEqual(runningSubagentsFromSessions(null, statusOf, getSession), []);
});

test("spinnerFrame cycles frames in order and wraps", () => {
  assert.deepEqual(SPINNER_FRAMES, ["◜", "◝", "◞", "◟"]);
  assert.equal(spinnerFrame(0), "◜");
  assert.equal(spinnerFrame(1), "◝");
  assert.equal(spinnerFrame(2), "◞");
  assert.equal(spinnerFrame(3), "◟");
  assert.equal(spinnerFrame(SPINNER_FRAMES.length), "◜");
});

test("spinnerFrame maps negative and non-numeric ticks to a valid frame", () => {
  assert.equal(spinnerFrame(-1), "◟");
  assert.equal(spinnerFrame(-SPINNER_FRAMES.length - 1), "◟");
  assert.equal(spinnerFrame(undefined), "◜");
});

test("parseAgentSkillsJson extracts ids from a well-formed payload", () => {
  const text = JSON.stringify({
    agent: "gaara-explorer",
    assigned: [{ id: "builtin/g-explorer", enabled: true, installed: true }],
    candidates: [{ id: "local/x", tags: ["research"] }],
    available: ["local/brainstorming", "builtin/g-tester"],
  });
  assert.deepEqual(parseAgentSkillsJson(text), {
    assigned: ["builtin/g-explorer"],
    candidates: ["local/x"],
    available: ["local/brainstorming", "builtin/g-tester"],
  });
});

test("runnerEnv keeps string env values from a good runner.json", () => {
  assert.deepEqual(runnerEnv('{"env": {"GAARA_PACKAGES_HOME": "/opt/packs"}}'), {
    GAARA_PACKAGES_HOME: "/opt/packs",
  });
});

test("runnerEnv yields an empty object on bad or absent JSON", () => {
  assert.deepEqual(runnerEnv("not json"), {});
  assert.deepEqual(runnerEnv("[]"), {});
  assert.deepEqual(runnerEnv("{}"), {});
  assert.deepEqual(runnerEnv(undefined), {});
  assert.deepEqual(runnerEnv('{"env": []}'), {});
  assert.deepEqual(runnerEnv('{"env": {"A": 1, "B": "ok", "C": null}}'), { B: "ok" });
});

test("parseAgentSkillsJson yields empty arrays on bad or absent JSON", () => {
  const empty = { assigned: [], candidates: [], available: [] };
  assert.deepEqual(parseAgentSkillsJson("[]"), empty);
  assert.deepEqual(parseAgentSkillsJson("{}"), empty);
  assert.deepEqual(parseAgentSkillsJson("not json"), empty);
  assert.deepEqual(parseAgentSkillsJson(undefined), empty);
});
