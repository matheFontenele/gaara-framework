"""Agent prompts: role + skill preamble + output contract + non-goals."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
AGENTS_DIR = ROOT / "packages" / "agents"

AGENTS = [
    "explorer",
    "implementer",
    "researcher",
    "designer",
    "docs-writer",
    "orchestrator",
    "reviewer",
    "tester",
    "debugger",
    "security",
    "architect",
    "git-manager",
]

REQUIRED_SECTIONS = ("## Skill", "## Non-goals", "## Output contract")


def test_agent_prompts_shape() -> None:
    for agent in AGENTS:
        d = AGENTS_DIR / agent
        text = (d / "PROMPT.md").read_text(encoding="utf-8")
        assert text.startswith("# "), f"{agent}: PROMPT.md has no H1 title"
        for section in REQUIRED_SECTIONS:
            assert section in text, f"{agent}: PROMPT.md missing {section!r}"
        manifest = yaml.safe_load((d / "agent.yaml").read_text(encoding="utf-8"))
        assert manifest.get("description"), f"{agent}: agent.yaml description empty"
