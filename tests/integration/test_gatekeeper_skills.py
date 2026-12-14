"""Gatekeeper skills: the slim ``SKILL.md`` + ``references/`` structural contract.

``g-reviewer``, ``g-tester`` and ``g-debugger`` follow the ``g-security`` shape: a
short SKILL.md with numbered rules, an intent router and an output contract, plus the
depth in ``references/`` opened on demand. This pins the shared headings, that a
numbered rule exists, and that every routed reference file is present. Hermetic:
reads the repo tree, touches no host state.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILLS_DIR = ROOT / "packages" / "skills"

SKILLS = ["g-reviewer", "g-tester", "g-debugger"]

EXPECTED_REFS = {
    "g-reviewer": ["severity.md", "checklists.md"],
    "g-tester": ["levels.md", "flaky.md"],
    "g-debugger": ["method.md", "taxonomy.md"],
}

# Exact heading lines every gatekeeper SKILL.md must carry, so the shape is pinned.
SHARED_HEADINGS = (
    "## 1. Scope and limits",
    "## 2. Rules",
    "## 3. Intent router",
    "## 4. Output contract",
    "## 5. Action rule",
)


def _frontmatter(text: str) -> str:
    """Text between the first two ``---`` fences (the YAML block)."""
    start = text.index("---") + 3
    end = text.index("---", start)
    return text[start:end]


def test_shared_headings_and_frontmatter() -> None:
    for skill_id in SKILLS:
        text = (SKILLS_DIR / skill_id / "SKILL.md").read_text(encoding="utf-8")

        frontmatter = _frontmatter(text)
        assert "name:" in frontmatter, f"{skill_id}: frontmatter lacks name:"
        assert "description:" in frontmatter, f"{skill_id}: frontmatter lacks description:"

        for heading in SHARED_HEADINGS:
            assert heading in text, f"{skill_id}: missing heading {heading!r}"

        assert re.search(r"\bR1\b", text), f"{skill_id}: no numbered rule R1"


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
