import test from "node:test";
import assert from "node:assert/strict";
import { agentMatches, agentRows, agentToggleArgs, delegatedBy, gaaraAgents, gaaraIdFromHost, groupByCategory, groupModelsByProvider, modelGroups, modelLabel, parseAgentSkillsJson, profileRows, runningSubagents, runningSubagentsFromMessages, shortName, skillNames, SPINNER_FRAMES, spinnerFrame, toggleInSet } from "./agents.mjs";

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
  const catalog = "openai/gpt-4o\n9router/claude\n9router/gemini\n";
  assert.deepEqual(modelGroups(host, catalog), [
    {
      providerID: "9router",
      models: [
        { id: "claude", name: "claude", value: "9router/claude" },
        { id: "gemini", name: "gemini", value: "9router/gemini" },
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

test("runningSubagents includes running tools that name an agent via input.agent", () => {
  const parts = [
    { type: "tool", state: { status: "running", input: { agent: "explorer" } } },
    { type: "tool", state: { status: "running", input: { agent: "gaara-reviewer" } } },
    { type: "tool", state: { status: "running", input: { agent: "explorer" } } },
  ];
  assert.deepEqual(runningSubagents(parts), ["explorer", "gaara-reviewer"]);
});

test("runningSubagents falls back to legacy input.subagent_type", () => {
  const parts = [
    { type: "tool", state: { status: "running", input: { subagent_type: "reviewer" } } },
  ];
  assert.deepEqual(runningSubagents(parts), ["reviewer"]);
});

test("runningSubagents prefers input.agent over input.subagent_type", () => {
  const parts = [
    {
      type: "tool",
      state: { status: "running", input: { agent: "explorer", subagent_type: "legacy" } },
    },
  ];
  assert.deepEqual(runningSubagents(parts), ["explorer"]);
});

test("runningSubagents excludes running tools with no agent, completed tools, non-tools", () => {
  const parts = [
    { type: "tool", state: { status: "running", input: { command: "ls" } } },
    { type: "tool", state: { status: "running", input: {} } },
    { type: "tool", state: { status: "running" } },
    { type: "tool", state: { status: "running", input: { agent: "" } } },
    { type: "tool", state: { status: "running", input: { agent: "   " } } },
    { type: "tool", state: { status: "completed", input: { agent: "reviewer" } } },
    { type: "text", state: { status: "running", input: { agent: "ignored" } } },
    null,
  ];
  assert.deepEqual(runningSubagents(parts), []);
});

test("runningSubagents de-dupes and tolerates undefined / non-array", () => {
  const parts = [
    { type: "tool", state: { status: "running", input: { agent: "explorer" } } },
    { type: "tool", state: { status: "running", input: { agent: "  explorer  " } } },
    { type: "tool", state: { status: "running", input: { agent: "reviewer" } } },
  ];
  assert.deepEqual(runningSubagents(parts), ["explorer", "reviewer"]);
  assert.deepEqual(runningSubagents(undefined), []);
  assert.deepEqual(runningSubagents(null), []);
});

test("runningSubagentsFromMessages reads running subagent from assistant inline content", () => {
  const messages = [
    {
      type: "assistant",
      content: [
        { type: "tool", name: "subagent", state: { status: "running", input: { agent: "gaara-explorer" } } },
      ],
    },
  ];
  assert.deepEqual(runningSubagentsFromMessages(messages), ["gaara-explorer"]);
});

test("runningSubagentsFromMessages ignores completed subagent tools", () => {
  const messages = [
    {
      type: "assistant",
      content: [
        { type: "tool", name: "subagent", state: { status: "completed", input: { agent: "gaara-explorer" } } },
      ],
    },
  ];
  assert.deepEqual(runningSubagentsFromMessages(messages), []);
});

test("runningSubagentsFromMessages ignores user messages", () => {
  const messages = [
    { type: "user", content: [{ type: "tool", state: { status: "running", input: { agent: "x" } } }] },
  ];
  assert.deepEqual(runningSubagentsFromMessages(messages), []);
});

test("runningSubagentsFromMessages ignores messages without content", () => {
  assert.deepEqual(runningSubagentsFromMessages([{ type: "assistant" }]), []);
});

test("runningSubagentsFromMessages tolerates empty / non-array", () => {
  assert.deepEqual(runningSubagentsFromMessages([]), []);
  assert.deepEqual(runningSubagentsFromMessages(undefined), []);
  assert.deepEqual(runningSubagentsFromMessages(null), []);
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

test("parseAgentSkillsJson yields empty arrays on bad or absent JSON", () => {
  const empty = { assigned: [], candidates: [], available: [] };
  assert.deepEqual(parseAgentSkillsJson("[]"), empty);
  assert.deepEqual(parseAgentSkillsJson("{}"), empty);
  assert.deepEqual(parseAgentSkillsJson("not json"), empty);
  assert.deepEqual(parseAgentSkillsJson(undefined), empty);
});
