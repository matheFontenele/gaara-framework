// GAARA sidebar panel — a TUI-only OpenCode V2 plugin (see docs/planning/2026-12-10-gaara-*).
// Shows GAARA agents (`gaara-*`) with collapsible skills in the native `sidebar.content`
// slot, and manages an agent's skills from the command palette (`alt+s`) and picks an
// official team or a profile (`alt+p`) by shelling out to the GAARA CLI. Reads host data;
// only writes through the CLI. Fail-safe if APIs missing.
import { Plugin } from "@opencode/plugin/tui";
import { createSignal, For, Show } from "solid-js";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { homedir } from "node:os";
import { join } from "node:path";
import { agentMatches, agentRows, agentToggleArgs, delegatedBy, gaaraAgents, gaaraIdFromHost, groupByCategory, legacyTeamNames, modelGroups, parseAgentSkillsJson, profileChoices, profileRows, runnerEnv, runningSubagentsFromSessions, shortName, spinnerFrame, toggleInSet } from "./agents.mjs";

const REFRESH_MS = 6000;
const SPIN_MS = 120;
const BUSY_MS = 1200;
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

// Written by `gaara plugin install`; without it the panel stays read-only.
function runnerCommand() {
  try {
    const raw = readFileSync(
      join(stateHome(), "host", "opencode", "plugins", "gaara-panel", "runner.json"),
      "utf8",
    );
    const data = JSON.parse(raw);
    if (Array.isArray(data.command) && data.command.length > 0) return data.command;
  } catch {
    // fall through
  }
  return null;
}

// Optional extra env persisted by `gaara plugin install` (e.g. GAARA_PACKAGES_HOME).
function runnerEnvFromFile() {
  try {
    const raw = readFileSync(
      join(stateHome(), "host", "opencode", "plugins", "gaara-panel", "runner.json"),
      "utf8",
    );
    return runnerEnv(raw);
  } catch {
    return {};
  }
}

function skillIdOf(skill) {
  return skill?.id ?? skill?.name ?? skill?.slug ?? "";
}

export default Plugin.define({
  id: "gaara-panel",
  async setup(context) {
    const location = context.location ?? context.data?.location?.default?.();
    const agentData = context.data?.location?.agent;
    if (!location || !agentData?.list || typeof context.ui?.slot !== "function") return;

    const [revision, setRevision] = createSignal(0);
    const [expanded, setExpanded] = createSignal(new Set());
    const [spinTick, setSpinTick] = createSignal(0);
    const [busy, setBusy] = createSignal(new Set());
    let currentSessionID = "";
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
    const spinTimer = setInterval(() => setSpinTick((value) => value + 1), SPIN_MS);

    // Light poller: ask the host session API for the session family (root + children)
    // and each id's status, the same source the host UI uses for its subagent count.
    // Projected tool parts cannot be used: the delegation tool runs in the background
    // and is already `completed` while the child session still works.
    const busyTimer = setInterval(() => {
      try {
        const sessions = context.data?.session;
        if (!currentSessionID) return;
        const family = sessions?.family;
        const statusOf = sessions?.status;
        const getSession = sessions?.get;
        if (
          typeof family !== "function" ||
          typeof statusOf !== "function" ||
          typeof getSession !== "function"
        )
          return;
        // Arrow wrappers keep each call on the host object (no lost receiver).
        const ids = runningSubagentsFromSessions(
          sessions.family(currentSessionID),
          (id) => statusOf(id),
          (id) => getSession(id),
        );
        setBusy(new Set(ids));
      } catch {
        // keep the last known busy set; never break the panel
      }
    }, BUSY_MS);

    const manageSkills = async (agentId) => {
      // GAARA is the source of truth: list the agent's assigned + available skills.
      let assigned = [];
      let available = [];
      const listed = runGaara(["agent", "skills", "list", gaaraIdFromHost(agentId), "--json"]);
      if (listed.ok) {
        const view = parseAgentSkillsJson(listed.out);
        if (view.assigned.length > 0 || view.available.length > 0) {
          assigned = view.assigned;
          available = view.available;
        }
      }
      if (assigned.length === 0 && available.length === 0) {
        // Fallback: host listing (unchanged) when GAARA/JSON is unavailable or empty.
        const rows = gaaraAgents(agentData.list(location) ?? []);
        const agent = rows.find((row) => row.id === agentId);
        assigned = agent?.skills ?? [];
        try {
          await context.data.location.skill.sync?.(location);
          available = (context.data.location.skill.list(location) ?? [])
            .map(skillIdOf)
            .filter((id) => id && !assigned.includes(id));
        } catch {
          available = [];
        }
      }
      const options = [
        ...assigned.map((skill) => ({ title: `remove  ${skill}`, value: `remove:${skill}` })),
        ...available.map((skill) => ({ title: `add     ${skill}`, value: `add:${skill}` })),
      ];
      if (options.length === 0) {
        context.ui.toast.show({ message: "Gaara: nothing to change", variant: "info" });
        return;
      }
      const choice = await context.ui.dialog.select({
        title: `Gaara — skills of ${agentId}`,
        options,
      });
      if (!choice) return;

      const runner = runnerCommand();
      if (!runner) {
        context.ui.toast.show({
          message: "Gaara runner missing — run `gaara plugin install`",
          variant: "error",
        });
        return;
      }
      const [verb, skill] = choice.split(/:(.+)/);
      const args = [
        ...runner.slice(1),
        "agent",
        "skills",
        verb === "add" ? "add" : "remove",
        gaaraIdFromHost(agentId),
        skill,
      ];
      args.push("--apply");
      if (verb === "add") args.push("--yes");
      const result = spawnSync(runner[0], args, {
        encoding: "utf8",
        env: { ...process.env, ...runnerEnvFromFile() },
      });
      const ok = result.status === 0;
      const detail = (ok ? result.stdout : result.stderr || result.stdout || "").trim();
      context.ui.toast.show({
        title: ok ? "Gaara" : "Gaara error",
        message: detail ? detail.split("\n").slice(-1)[0].slice(0, 160) : `${verb} ${skill}`,
        variant: ok ? "success" : "error",
      });
      if (ok) await refresh();
    };

    const manage = async () => {
      const rows = gaaraAgents(agentData.list(location) ?? []);
      if (rows.length === 0) {
        context.ui.toast.show({ message: "Gaara: no agents", variant: "warning" });
        return;
      }
      const agentId = await context.ui.dialog.select({
        title: "Gaara — pick an agent",
        options: rows.map((row) => ({ title: row.id, value: row.id, description: row.model })),
      });
      if (!agentId) return;
      await manageSkills(agentId);
    };

    const changeModel = async (agentId) => {
      const runner = runnerCommand();
      if (!runner) {
        context.ui.toast.show({
          message: "Gaara runner missing — run `gaara plugin install`",
          variant: "error",
        });
        return;
      }
      let models = [];
      try {
        await context.data.location.model.sync?.(location);
        models = context.data.location.model.list(location) ?? [];
      } catch {
        models = [];
      }
      // Full host catalog (`opencode models`), not just models the host currently
      // exposes via `location.model.list`. Try the current Node binary first, then PATH.
      let catalogText = "";
      for (const bin of [process.execPath, "opencode"]) {
        try {
          const result = spawnSync(bin, ["models"], { encoding: "utf8" });
          if (result.status === 0 && result.stdout && result.stdout.trim() !== "") {
            catalogText = result.stdout;
            break;
          }
        } catch {
          // try next binary
        }
      }
      const grouped = modelGroups(models, catalogText);
      if (grouped.length === 0) {
        context.ui.toast.show({ message: "Gaara: no models from host", variant: "info" });
        return;
      }
      const provider = await context.ui.dialog.select({
        title: `Gaara — provider for ${agentId}`,
        options: grouped.map((group) => ({ title: group.providerID, value: group.providerID })),
      });
      if (!provider) return;
      const group = grouped.find((entry) => entry.providerID === provider);
      const choice = await context.ui.dialog.select({
        title: `Gaara — model for ${agentId}`,
        options: [
          ...(group?.models ?? []).map((model) => ({
            title: model.name,
            value: model.value,
            description: model.id,
          })),
          { title: "reset (host/profile default)", value: "__reset__" },
        ],
      });
      if (!choice) return;
      const args =
        choice === "__reset__"
          ? [...runner.slice(1), "agent", "model", "reset", gaaraIdFromHost(agentId), "--apply"]
          : [
              ...runner.slice(1),
              "agent",
              "model",
              "set",
              gaaraIdFromHost(agentId),
              choice,
              "--apply",
            ];
      const result = spawnSync(runner[0], args, {
        encoding: "utf8",
        env: { ...process.env, ...runnerEnvFromFile() },
      });
      const ok = result.status === 0;
      const detail = (ok ? result.stdout : result.stderr || result.stdout || "").trim();
      context.ui.toast.show({
        title: ok ? "Gaara" : "Gaara error",
        message: detail ? detail.split("\n").slice(-1)[0].slice(0, 160) : "model",
        variant: ok ? "success" : "error",
      });
      if (ok) await refresh();
    };

    const manager = async () => {
      const rows = gaaraAgents(agentData.list(location) ?? []);
      if (rows.length === 0) {
        context.ui.toast.show({ message: "Gaara: no agents", variant: "warning" });
        return;
      }
      const agentId = await context.ui.dialog.select({
        title: "Gaara — pick an agent",
        options: rows.map((row) => ({ title: row.id, value: row.id, description: row.model })),
      });
      if (!agentId) return;
      const what = await context.ui.dialog.select({
        title: `Gaara — ${agentId}`,
        options: [
          { title: "Skills", value: "skills" },
          { title: "Models", value: "models" },
        ],
      });
      if (what === "skills") await manageSkills(agentId);
      else if (what === "models") await changeModel(agentId);
    };

    const listAgents = async () => {
      const { ok, out } = runGaara(["list", "--json"]);
      if (!ok) {
        context.ui.toast.show({ message: "Gaara: falha ao listar agentes", variant: "error" });
        return;
      }
      const rows = agentRows(out);
      if (rows.length === 0) {
        context.ui.toast.show({ message: "Gaara: nenhum agente", variant: "info" });
        return;
      }
      const id = await context.ui.dialog.select({
        title: "Gaara — agentes (on/off)",
        options: rows.map((row) => ({
          title: `${shortName(row.id)}  ${row.enabled ? "on" : "off"}`,
          value: row.id,
          description: row.id,
        })),
      });
      if (!id) return;
      const enabled = rows.find((row) => row.id === id)?.enabled ?? false;
      let message = `${enabled ? "Desabilitar" : "Habilitar"} ${id}?`;
      if (enabled) {
        let entries = [];
        try {
          const parsed = JSON.parse(out);
          if (Array.isArray(parsed)) entries = parsed;
        } catch {
          entries = [];
        }
        const delegators = delegatedBy(entries, id);
        if (delegators.length > 0) {
          message = `Desabilitar ${id}? Outros agentes delegam a ele: ${delegators.join(", ")} — eles não poderão delegar a ele.`;
        }
      }
      const confirmed = await context.ui.dialog.confirm({
        title: "Gaara",
        message,
      });
      if (!confirmed) return;
      const verb = enabled ? "disable" : "enable";
      const runner = runnerCommand();
      if (!runner) {
        context.ui.toast.show({
          message: "Gaara runner missing — run `gaara plugin install`",
          variant: "error",
        });
        return;
      }
      const args = [...runner.slice(1), ...agentToggleArgs(verb, id)];
      const result = spawnSync(runner[0], args, {
        encoding: "utf8",
        env: { ...process.env, ...runnerEnvFromFile() },
      });
      const good = result.status === 0;
      const lines = (good ? result.stdout : result.stderr || result.stdout || "")
        .trim()
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean);
      const detail = lines.length > 0 ? lines[lines.length - 1] : verb;
      context.ui.toast.show({
        title: good ? "Gaara" : "Gaara error",
        message: detail.slice(0, 160),
        variant: good ? "success" : "error",
      });
      if (good) await refresh();
    };

    const showList = () => {
      const rows = gaaraAgents(agentData.list(location) ?? []);
      try {
        context.ui.dialog.show(() => (
          <box flexDirection="column">
            <text>Gaara — agentes e skills</text>
            <For each={rows}>
              {(row) => (
                <box flexDirection="column">
                  <text>{`${shortName(row.id)}  ${row.model || "—"}`}</text>
                  <For each={row.skills} fallback={<text>    • —</text>}>
                    {(skill) => <text>{`    • ${skill}`}</text>}
                  </For>
                </box>
              )}
            </For>
          </box>
        ));
        context.ui.dialog.set({ size: "large", centered: true });
      } catch {
        context.ui.toast.show({ message: "Gaara: dialog unavailable", variant: "error" });
      }
    };

    // Category per GAARA component id, from `list --json`, fetched once at setup and
    // each refresh tick. On failure the map stays empty → the sidebar renders flat.
    let categoryById = new Map();
    const loadCategories = () => {
      const { ok, out } = runGaara(["list", "--json"]);
      if (!ok) return;
      categoryById = new Map(agentRows(out).map((row) => [row.id, row.category]));
    };

    const displayWidth = () => {
      const w = context.renderer?.width;
      const base = typeof w === "number" && w > 0 ? w : 80;
      return Math.min(72, Math.max(40, Math.floor(base)));
    };

    const runGaara = (args) => {
      const runner = runnerCommand();
      if (!runner) return { ok: false, out: "runner ausente — rode `gaara plugin install`" };
      try {
        const result = spawnSync(runner[0], [...runner.slice(1), ...args], {
          encoding: "utf8",
          env: { ...process.env, ...runnerEnvFromFile(), COLUMNS: String(displayWidth()) },
        });
        const out = `${result.stdout ?? ""}${result.stderr ?? ""}`.trim();
        return { ok: result.status === 0, out };
      } catch (error) {
        return { ok: false, out: String(error) };
      }
    };

    loadCategories();
    const categoryTimer = setInterval(loadCategories, REFRESH_MS);

    const showText = (title, body) => {
      const lines = (body || "(sem saída)").split("\n").slice(0, 200);
      try {
        context.ui.dialog.show(() => (
          <box flexDirection="column">
            <text>{title}</text>
            <For each={lines}>{(line) => <text>{line.length > 0 ? line : " "}</text>}</For>
          </box>
        ));
        context.ui.dialog.set({ size: "large", centered: true });
      } catch {
        context.ui.toast.show({
          message: `${title}: ${(lines[0] || "").slice(0, 120)}`,
          variant: "info",
        });
      }
    };

    const runAndShow = (title, args) => {
      const { ok, out } = runGaara(args);
      showText(`${title}${ok ? "" : " — erro"}`, out);
    };

    const usagePicker = async () => {
      const by = await context.ui.dialog.select({
        title: "Gaara — consumo (agrupar por)",
        options: [
          { title: "agent", value: "agent", description: "por agente (default)" },
          { title: "model", value: "model", description: "por modelo" },
          { title: "day", value: "day", description: "por dia" },
          { title: "session", value: "session", description: "por sessão" },
          {
            title: "agent + todos (--all)",
            value: "__all__",
            description: "inclui agentes não-GAARA",
          },
        ],
      });
      if (!by) return;
      const args = by === "__all__" ? ["usage", "--by", "agent", "--all"] : ["usage", "--by", by];
      runAndShow("Gaara — usage", args);
    };

    const runAndToast = async (title, args) => {
      const { ok, out } = runGaara(args);
      context.ui.toast.show({
        title: ok ? title : `${title} — erro`,
        message: out ? out.split("\n").slice(-1)[0].slice(0, 160) : "ok",
        variant: ok ? "success" : "error",
      });
      if (ok) await refresh();
    };

    const confirmThen = async (question, title, args) => {
      const ok = await context.ui.dialog.confirm({ title: "Gaara", message: question });
      if (ok) await runAndToast(title, args);
    };

    const teamPicker = async () => {
      const listed = runGaara(["team", "list", "--json"]);
      if (!listed.ok) {
        context.ui.toast.show({ message: "Gaara: falha ao listar times", variant: "error" });
        return;
      }
      let presets = [];
      try {
        presets = JSON.parse(listed.out);
      } catch {
        presets = [];
      }
      if (!Array.isArray(presets) || presets.length === 0) {
        context.ui.toast.show({ message: "Gaara: nenhum preset", variant: "info" });
        return;
      }
      const preset = await context.ui.dialog.select({
        title: "Gaara — time (preset)",
        options: presets.map((item) => ({
          title: item.name,
          description: item.description,
          value: item.name,
        })),
      });
      if (!preset) return;
      const action = await context.ui.dialog.select({
        title: `Gaara — ${preset}`,
        options: [
          { title: "Mostrar", value: "show" },
          { title: "Aplicar como novo perfil", value: "apply" },
        ],
      });
      if (!action) return;
      if (action === "show") {
        runAndShow("Gaara — time", ["team", "show", preset]);
        return;
      }
      if (typeof context.ui.dialog.prompt !== "function") {
        context.ui.toast.show({ message: "Gaara: prompt indisponível", variant: "error" });
        return;
      }
      const name = await context.ui.dialog.prompt({
        title: "Gaara — novo perfil",
        message: "Nome do perfil (ex: meu-dev):",
        placeholder: "meu-dev",
      });
      if (!name) return;
      if (!/^[a-z0-9-]+$/.test(name)) {
        context.ui.toast.show({ message: "Gaara: nome inválido", variant: "error" });
        return;
      }
      await runAndToast("Gaara — perfil criado", ["team", "apply", preset, "--name", name, "--yes"]);
    };

    // Activate a profile then rematerialize the host (`profile use` + `install`).
    const activateProfile = async (name) => {
      const { ok, out } = runGaara(["profile", "use", name]);
      if (!ok) {
        context.ui.toast.show({
          title: "Gaara error",
          message: (out.split("\n").slice(-1)[0] || `profile use ${name}`).slice(0, 160),
          variant: "error",
        });
        return;
      }
      await runAndToast(`Perfil: ${name}`, ["install", "--host", "opencode"]);
    };

    const switchProfile = async () => {
      const teams = runGaara(["team", "list", "--json"]);
      const listed = runGaara(["profile", "list", "--json"]);
      if (!teams.ok && !listed.ok) {
        context.ui.toast.show({ message: "Gaara: nenhum time ou perfil", variant: "error" });
        return;
      }
      const options = profileChoices(teams.ok ? teams.out : "[]", listed.ok ? listed.out : "[]");
      if (options.length === 0) {
        context.ui.toast.show({ message: "Gaara: nenhum time ou perfil", variant: "info" });
        return;
      }
      if (typeof context.ui.dialog?.select !== "function") {
        context.ui.toast.show({ message: "Gaara: dialog indisponível", variant: "error" });
        return;
      }
      const chosen = await context.ui.dialog.select({
        title: "Gaara — time ou perfil",
        options,
      });
      if (!chosen) return;
      if (typeof chosen !== "string") return;
      const [kind, name] = chosen.split(/:(.+)/);
      const rows = profileRows(listed.ok ? listed.out : "[]");
      const existing = rows.find((row) => row.name === name);
      if (kind === "team" && !existing) {
        if (legacyTeamNames(teams.ok ? teams.out : "[]").includes(name)) {
          context.ui.toast.show({
            message: `Gaara: ${name} é legado e não é criado aqui`,
            variant: "warning",
          });
          return;
        }
        if (typeof context.ui.dialog?.confirm !== "function") {
          context.ui.toast.show({ message: "Gaara: dialog indisponível", variant: "error" });
          return;
        }
        const ok = await context.ui.dialog.confirm({
          title: "Gaara",
          message: `Criar e ativar o time ${name}?`,
        });
        if (!ok) return;
        const created = runGaara(["team", "use", name]);
        if (!created.ok) {
          context.ui.toast.show({
            title: "Gaara error",
            message: (created.out.split("\n").slice(-1)[0] || "team use failed").slice(0, 160),
            variant: "error",
          });
          return;
        }
        await runAndToast(`Time: ${name}`, ["install", "--host", "opencode"]);
        return;
      }
      if (existing?.active) {
        context.ui.toast.show({ message: "perfil já ativo", variant: "info" });
        return;
      }
      await activateProfile(name);
    };

    try {
      context.keymap.layer(() => ({
        mode: "global",
        commands: [
          {
            id: "gaara.list",
            title: "Gaara: listar agentes e skills",
            group: "Gaara",
            slash: { name: "gaara_list" },
            palette: true,
            run: showList,
          },
          {
            id: "gaara.manage",
            title: "Gaara: gerenciar skills do agente",
            group: "Gaara",
            bind: "alt+s",
            palette: true,
            run: manage,
          },
          {
            id: "gaara.manager",
            title: "Gaara: gerenciar skills e modelos",
            group: "Gaara",
            slash: { name: "gaara_manager" },
            palette: true,
            run: manager,
          },
          {
            id: "gaara.agents",
            title: "Gaara: ligar/desligar agentes",
            group: "Gaara",
            slash: { name: "gaara_agents" },
            palette: true,
            run: listAgents,
          },
          {
            id: "gaara.team",
            title: "Gaara: time (presets)",
            group: "Gaara",
            slash: { name: "gaara_team" },
            palette: true,
            run: teamPicker,
          },
          {
            id: "gaara.profile",
            title: "Gaara: perfil ativo",
            group: "Gaara",
            slash: { name: "gaara_profile" },
            palette: true,
            run: () => runAndShow("Gaara — perfil", ["profile", "show", profileName()]),
          },
          {
            id: "gaara.profile.switch",
            title: "Gaara: time ou perfil",
            group: "Gaara",
            bind: "alt+p",
            slash: { name: "gaara_profiles" },
            palette: true,
            run: switchProfile,
          },
          {
            id: "gaara.doctor",
            title: "Gaara: doctor (drift do host)",
            group: "Gaara",
            slash: { name: "gaara_doctor" },
            palette: true,
            run: () => runAndShow("Gaara — doctor", ["doctor", "--host", "opencode"]),
          },
          {
            id: "gaara.usage",
            title: "Gaara: consumo de tokens — agentes GAARA",
            group: "Gaara",
            slash: { name: "gaara_usage" },
            palette: true,
            run: usagePicker,
          },
          {
            id: "gaara.install",
            title: "Gaara: instalar no host",
            group: "Gaara",
            slash: { name: "gaara_install" },
            palette: true,
            run: () =>
              confirmThen("Rodar `gaara install` no host OpenCode?", "Gaara instalado", [
                "install",
                "--host",
                "opencode",
              ]),
          },
          {
            id: "gaara.uninstall",
            title: "Gaara: desinstalar do host",
            group: "Gaara",
            slash: { name: "gaara_uninstall" },
            palette: true,
            run: () =>
              confirmThen(
                "Rodar `gaara uninstall` (remove os artefatos GAARA do OpenCode)?",
                "Gaara removido",
                ["uninstall", "--host", "opencode"],
              ),
          },
        ],
      }));
    } catch {
      // Keymap unavailable in this host: the panel stays read-only.
    }

    // Repaint promptly when the session switches its active agent (best-effort; the
    // refresh tick also covers it if this event name is unavailable in a given host).
    let stopSwitch = () => {};
    try {
      stopSwitch = context.data.on?.("session.agent.selected", bump) ?? (() => {});
    } catch {
      stopSwitch = () => {};
    }

    const disposeSlot = context.ui.slot({
      append: "sidebar.content",
      render: ({ sessionID }) => {
        currentSessionID = sessionID;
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
        const renderRow = (row) => {
          const inUse =
            agentMatches(row.id, active) ||
            [...busy()].some((id) => agentMatches(row.id, id));
          return (
            <box flexDirection="column" onMouseDown={() => toggle(row.id)}>
              <box flexDirection="row" justifyContent="space-between">
                <box flexDirection="row">
                  {inUse ? (
                    <text fg={ACTIVE_COLOR}>{spinnerFrame(spinTick())}</text>
                  ) : (
                    <text>{open.has(row.id) ? "▾" : "▸"}</text>
                  )}
                  <text>{` ${shortName(row.id)}`}</text>
                </box>
                <text>{row.model || "—"}</text>
              </box>
              <Show when={open.has(row.id)}>
                <For each={row.skills} fallback={<text>    • —</text>}>
                  {(skill) => <text>{`    • ${skill}`}</text>}
                </For>
              </Show>
            </box>
          );
        };
        let groups = [];
        if (categoryById.size > 0) {
          try {
            groups = groupByCategory(
              rows.map((row) => ({
                ...row,
                category: categoryById.get(gaaraIdFromHost(row.id)) ?? "",
              })),
            );
          } catch {
            groups = [];
          }
        }
        return (
          <box flexDirection="column">
            <text>{`Gaara · ${profileName()}`}</text>
            {groups.length > 0 ? (
              <For each={groups}>
                {(group) => (
                  <box flexDirection="column">
                    <text>{group.category}</text>
                    <For each={group.items}>{(row) => renderRow(row)}</For>
                  </box>
                )}
              </For>
            ) : (
              <For each={rows}>{(row) => renderRow(row)}</For>
            )}
          </box>
        );
      },
    });

    return () => {
      clearInterval(timer);
      clearInterval(spinTimer);
      clearInterval(busyTimer);
      clearInterval(categoryTimer);
      stopSwitch();
      if (typeof disposeSlot === "function") disposeSlot();
    };
  },
});
