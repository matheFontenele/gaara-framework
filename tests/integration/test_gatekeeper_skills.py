"""Gatekeeper skills: the slim ``SKILL.md`` + ``references/`` structural contract.

Every skill listed in ``SKILLS`` is pinned to the gatekeeper shape — a short SKILL.md
with numbered rules, an intent router and an output contract, plus the depth in
``references/`` opened on demand. This pins the shared headings, that each numbered rule
carries one Anti-pattern marker, and that every routed reference file is present.
Hermetic: reads the repo tree, touches no host state.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SKILLS_DIR = ROOT / "packages" / "skills"

SKILLS = [
    "g-reviewer",
    "g-tester",
    "g-debugger",
    "g-explorer",
    "g-implementer",
    "g-researcher",
    "g-designer",
    "g-docs-writer",
    "g-orchestrator",
    "g-architect",
    "g-git-manager",
]

EXPECTED_REFS = {
    "g-reviewer": ["severity.md", "checklists.md", "report-templates.md", "tests-review.md"],
    "g-tester": ["levels.md", "flaky.md", "test-quality.md", "coverage.md"],
    "g-debugger": ["method.md", "taxonomy.md", "instrumentation.md", "regression-test.md"],
    "g-explorer": ["reading-strategy.md", "output-map.md"],
    "g-implementer": ["diff-minimization.md", "verify-before-done.md"],
    "g-researcher": ["source-quality.md", "citations.md"],
    "g-designer": ["heuristics.md", "accessibility.md"],
    "g-docs-writer": ["structure.md", "accuracy.md"],
    "g-orchestrator": ["decomposition.md", "routing.md"],
    "g-architect": ["options.md", "decision-record.md"],
    "g-git-manager": ["inspect-state.md", "approvals.md"],
}

# Exact heading lines every gatekeeper SKILL.md must carry, so the shape is pinned.
SHARED_HEADINGS = (
    "## 1. Scope and limits",
    "## 2. Rules",
    "## 3. Intent router",
    "## 4. Output contract",
    "## 5. Action rule",
)


def _frontmatter(text: str) -> dict:
    """The YAML block between the first two ``---`` fences, parsed."""
    start = text.index("---") + 3
    end = text.index("---", start)
    return yaml.safe_load(text[start:end])


def test_shared_headings_and_frontmatter() -> None:
    for skill_id in SKILLS:
        skill_dir = SKILLS_DIR / skill_id
        text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")

        frontmatter = _frontmatter(text)
        assert frontmatter.get("name"), f"{skill_id}: frontmatter lacks name:"
        assert frontmatter.get("description"), f"{skill_id}: frontmatter lacks description:"

        for heading in SHARED_HEADINGS:
            assert heading in text, f"{skill_id}: missing heading {heading!r}"

        rules = re.findall(r"\bR\d+\s+—", text)
        anti = text.count("Anti-pattern")
        assert rules, f"{skill_id}: no numbered rules (R<n> —)"
        assert anti == len(rules), f"{skill_id}: {len(rules)} rules but {anti} Anti-pattern markers"

        manifest = yaml.safe_load((skill_dir / "skill.yaml").read_text(encoding="utf-8"))
        assert manifest["description"] == frontmatter["description"], (
            f"{skill_id}: description differs between SKILL.md and skill.yaml"
        )


def test_references_are_routed_and_exist() -> None:
    for skill_id in SKILLS:
        skill_dir = SKILLS_DIR / skill_id
        text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")

        for filename in EXPECTED_REFS[skill_id]:
            assert f"references/{filename}" in text, (
                f"{skill_id}: SKILL.md does not route to references/{filename}"
            )
            assert (skill_dir / "references" / filename).is_file(), (
                f"{skill_id}: references/{filename} is missing"
            )

        refs_on_disk = {p.name for p in (skill_dir / "references").glob("*.md")}
        assert refs_on_disk == set(EXPECTED_REFS[skill_id]), (
            f"{skill_id}: orphan/unlisted references {refs_on_disk ^ set(EXPECTED_REFS[skill_id])}"
        )
