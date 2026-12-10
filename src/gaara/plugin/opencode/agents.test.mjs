import test from "node:test";
import assert from "node:assert/strict";
import { gaaraAgents, modelLabel } from "./agents.mjs";

test("modelLabel formats provider/id or empty", () => {
  assert.equal(modelLabel({ providerID: "9router", id: "Alucom" }), "9router/Alucom");
  assert.equal(modelLabel(undefined), "");
  assert.equal(modelLabel({ providerID: "9router" }), "");
});

test("gaaraAgents keeps only gaara-* with model label; primary first, then sorted", () => {
  const input = [
    { id: "orchestrator", mode: "primary", model: { providerID: "9router", id: "Alucom" } },
    { id: "gaara-tester", mode: "subagent", model: { providerID: "9router", id: "Alucom" } },
    { id: "gaara-orchestrator", mode: "primary", model: { providerID: "9router", id: "Alucom" } },
    { id: "gaara-explorer", mode: "subagent", model: { providerID: "9router", id: "lite-models" } },
    { id: "gaara-local-x", mode: "subagent" },
  ];
  assert.deepEqual(gaaraAgents(input), [
    { id: "gaara-orchestrator", mode: "primary", model: "9router/Alucom" },
    { id: "gaara-explorer", mode: "subagent", model: "9router/lite-models" },
    { id: "gaara-local-x", mode: "subagent", model: "" },
    { id: "gaara-tester", mode: "subagent", model: "9router/Alucom" },
  ]);
});

test("gaaraAgents tolerates non-array / bad entries", () => {
  assert.deepEqual(gaaraAgents(undefined), []);
  assert.deepEqual(gaaraAgents([null, {}, { id: 42 }, { id: "gaara-a" }]), [
    { id: "gaara-a", mode: "", model: "" },
  ]);
});