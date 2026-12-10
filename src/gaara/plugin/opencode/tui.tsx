// GAARA sidebar panel — a TUI-only OpenCode V2 plugin (see docs/planning/2026-12-10-gaara-*).
// Registers a collapsible list of GAARA agents (`gaara-*`) in the native `sidebar.content`
// slot: click a row to expand its skills. Reads only host data; never writes. If the API
// is missing, it registers nothing (fail-safe).
import { Plugin } from "@opencode/plugin/tui";
import { createSignal, For, Show } from "solid-js";
import { readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { gaaraAgents, toggleInSet } from "./agents.mjs";

const REFRESH_MS = 6000;

function stateHome() {
  return (
    process.env.GAARA_STATE_HOME ||
    join(process.env.XDG_STATE_HOME || join(homedir(), ".local", "state"), "gaara")
  );
}

function profileName() {
  try {
    return readFileSync(join(stateHome(), "active_profile"), "utf8").trim() || "default";
  } catch {
    return "default";
  }
}

export default Plugin.define({
  id: "gaara-panel",
  async setup(context) {
    const location = context.location ?? context.data?.location?.default?.();
    const agentData = context.data?.location?.agent;
    if (!location || !agentData?.list || typeof context.ui?.slot !== "function") return;

    const [revision, setRevision] = createSignal(0);
    const [expanded, setExpanded] = createSignal(new Set());
    const toggle = (id) => setExpanded((current) => toggleInSet(current, id));

    const refresh = async () => {
      try {
        await agentData.sync?.(location);
      } catch {
        // Keep the last good list; a transient sync failure must not blank the panel.
      }
      setRevision((value) => value + 1);
    };
    await refresh();
    const timer = setInterval(refresh, REFRESH_MS);

    const disposeSlot = context.ui.slot({
      append: "sidebar.content",
      render: () => {
        revision(); // subscribe so a refresh re-renders
        const open = expanded();
        let rows = [];
        try {
          rows = gaaraAgents(agentData.list(location) ?? []);
        } catch {
          rows = [];
        }
        if (process.env.GAARA_PANEL_DUMP) {
          try {
            writeFileSync(
              process.env.GAARA_PANEL_DUMP,
              JSON.stringify({ profile: profileName(), rows }, null, 2),
            );
          } catch {}
        }
        return (
          <box flexDirection="column">
            <text>Gaara</text>
            <For each={rows}>
              {(row) => (
                <box flexDirection="column" onMouseDown={() => toggle(row.id)}>
                  <text>{`${open.has(row.id) ? "▾" : "▸"} ${row.id}  ${row.model || "—"}`}</text>
                  <Show when={open.has(row.id)}>
                    <For each={row.skills} fallback={<text>    • —</text>}>
                      {(skill) => <text>{`    • ${skill}`}</text>}
                    </For>
                  </Show>
                </box>
              )}
            </For>
          </box>
        );
      },
    });

    return () => {
      clearInterval(timer);
      if (typeof disposeSlot === "function") disposeSlot();
    };
  },
});
