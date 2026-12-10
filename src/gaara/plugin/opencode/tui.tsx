// GAARA sidebar panel — a TUI-only OpenCode V2 plugin (see docs/planning/2026-12-10-gaara-*).
// Registers a collapsible list of GAARA agents (`gaara-*`) in the native `sidebar.content`
// slot: click a row to expand its skills. The active session agent's caret turns blue.
// Reads only host data; never writes. If the API is missing, it registers nothing.
import { Plugin } from "@opencode/plugin/tui";
import { createSignal, For, Show } from "solid-js";
import { readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { gaaraAgents, shortName, toggleInSet } from "./agents.mjs";

const REFRESH_MS = 6000;
const ACTIVE_COLOR = "#4da3ff"; // blue caret for the agent in use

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
    const bump = () => setRevision((value) => value + 1);

    const refresh = async () => {
      try {
        await agentData.sync?.(location);
      } catch {
        // Keep the last good list; a transient sync failure must not blank the panel.
      }
      bump();
    };
    await refresh();
    const timer = setInterval(refresh, REFRESH_MS);

    // Repaint promptly when the session switches its active agent (best-effort; the
    // refresh tick also covers it if this event name is unavailable in a given host).
    let stopSwitch = () => {};
    try {
      stopSwitch = context.data.on?.("session.next.agent.switched", bump) ?? (() => {});
    } catch {
      stopSwitch = () => {};
    }

    const disposeSlot = context.ui.slot({
      append: "sidebar.content",
      render: ({ sessionID }) => {
        revision(); // subscribe so a refresh re-renders
        const open = expanded();
        let rows = [];
        let active = "";
        try {
          rows = gaaraAgents(agentData.list(location) ?? []);
        } catch {
          rows = [];
        }
        try {
          active = context.data.session.get?.(sessionID)?.agent ?? "";
        } catch {
          active = "";
        }
        if (process.env.GAARA_PANEL_DUMP) {
          try {
            writeFileSync(
              process.env.GAARA_PANEL_DUMP,
              JSON.stringify({ profile: profileName(), active, rows }, null, 2),
            );
          } catch {}
        }
        return (
          <box flexDirection="column">
            <text>Gaara</text>
            <For each={rows}>
              {(row) => (
                <box flexDirection="column" onMouseDown={() => toggle(row.id)}>
                  <box flexDirection="row">
                    {row.id === active ? (
                      <text fg={ACTIVE_COLOR}>{open.has(row.id) ? "▾" : "▸"}</text>
                    ) : (
                      <text>{open.has(row.id) ? "▾" : "▸"}</text>
                    )}
                    <text>{` ${shortName(row.id)}  ${row.model || "—"}`}</text>
                  </box>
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
      stopSwitch();
      if (typeof disposeSlot === "function") disposeSlot();
    };
  },
});
