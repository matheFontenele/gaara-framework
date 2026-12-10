"""Component discovery (docs/SPEC.md §2–§3, docs/SECURITY_MODEL.md §4).

Global roots are always readable. A project's ``.gaara/`` directory is *not* enumerated
until the project is explicitly trusted; before that, only its existence is observed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from gaara import builtin, trust
from gaara.manifest import ComponentMeta, ManifestError, load_agent, load_skill
from gaara.models import Kind, Provenance, Scope
from gaara.paths import Paths


@dataclass(frozen=True, slots=True)
class Candidate:
    id: str
    meta: ComponentMeta
    origin: str
    scope: Scope
    source_path: Path
    provenance: Provenance

    @property
    def kind(self) -> Kind:
        return self.meta.kind

    @property
    def name(self) -> str:
        return self.meta.name

    @property
    def description(self) -> str | None:
        return self.meta.description


@dataclass(frozen=True, slots=True)
class Issue:
    code: str
    path: str
    message: str


@dataclass(slots=True)
class DiscoveryResult:
    candidates: list[Candidate] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)

    def for_kind(self, kind: Kind) -> list[Candidate]:
        return [candidate for candidate in self.candidates if candidate.kind is kind]

    def get(self, component_id: str) -> Candidate | None:
        for candidate in self.candidates:
            if candidate.id == component_id:
                return candidate
        return None


def detect_provenance(directory: Path, stop: Path | None = None) -> Provenance:
    """Walk up (optionally bounded by ``stop``) looking for a VCS checkout.

    A component is ``git_checkout`` only when it lives inside a directory that has
    both ``.git`` and a configured remote; everything else is ``user_authored``.
    """
    current = directory.resolve()
    boundary = stop.resolve() if stop is not None else None
    while True:
        if (current / ".git").is_dir() and trust.git_remote(current):
            return Provenance.git_checkout
        if (boundary is not None and current == boundary) or current.parent == current:
            return Provenance.user_authored
        current = current.parent


def _scan_root(
    root: Path,
    kind: Kind,
    origin: str,
    scope: Scope,
    result: DiscoveryResult,
    seen: dict[str, Candidate],
    provenance: Provenance | None = None,
) -> None:
    if not root.is_dir():
        return
    loader = load_skill if kind is Kind.skill else load_agent
    for entry in sorted(root.iterdir()):
        if entry.is_symlink():
            result.issues.append(
                Issue("symlink_source", str(entry), "symlinked component directories are rejected")
            )
            continue
        if not entry.is_dir():
            continue

        try:
            meta = loader(entry)
        except ManifestError as error:
            if error.code in {"skill_entrypoint_missing"}:
                continue  # not a component directory
            result.issues.append(Issue(error.code, str(entry), str(error)))
            continue

        component_id = f"{origin}/{meta.slug}"
        if component_id in seen:
            previous = seen[component_id]
            result.issues.append(
                Issue(
                    "id_collision",
                    str(entry),
                    f"{component_id} already discovered at {previous.source_path}; "
                    "rename one of them",
                )
            )
            continue

        if provenance is not None:
            resolved = provenance
        elif scope is Scope.project:
            resolved = Provenance.unknown
        else:
            resolved = detect_provenance(entry)
        candidate = Candidate(
            id=component_id,
            meta=meta,
            origin=origin,
            scope=scope,
            source_path=entry,
            provenance=resolved,
        )
        result.candidates.append(candidate)
        seen[component_id] = candidate


def discover(
    paths: Paths,
    project_root: Path | str | None = None,
    *,
    builtin_root: Path | None = None,
) -> DiscoveryResult:
    """Discover global components, plus project components only when trusted.

    Builtin ``packages/`` components are added only when a builtin root is available
    (explicit argument, else ``GAARA_PACKAGES_HOME``). They never shadow or collide
    with ``local/*`` (different ids) and are always ``user_authored``.
    """
    result = DiscoveryResult()
    seen: dict[str, Candidate] = {}

    if builtin_root is None:
        builtin_root = builtin.package_root()
    if builtin_root is not None:
        _scan_root(
            builtin_root / "skills",
            Kind.skill,
            "builtin",
            Scope.global_,
            result,
            seen,
            provenance=Provenance.user_authored,
        )
        _scan_root(
            builtin_root / "agents",
            Kind.agent,
            "builtin",
            Scope.global_,
            result,
            seen,
            provenance=Provenance.user_authored,
        )

    _scan_root(paths.skills_dir, Kind.skill, "local", Scope.global_, result, seen)
    _scan_root(paths.agents_dir, Kind.agent, "local", Scope.global_, result, seen)

    if project_root is None:
        return result

    project = Path(project_root).expanduser().resolve()
    gaara_dir = project / ".gaara"

    # lstat only: never follow a symlinked project config directory.
    if gaara_dir.is_symlink():
        result.issues.append(
            Issue(
                "project_config_symlink",
                str(gaara_dir),
                "project .gaara must be a real directory",
            )
        )
        return result
    if not gaara_dir.is_dir():
        return result

    if not trust.is_trusted(paths, project):
        result.issues.append(
            Issue(
                "project_untrusted",
                str(gaara_dir),
                "project not trusted; run `gaara project trust <path>` to read .gaara/",
            )
        )
        return result

    _scan_root(gaara_dir / "skills", Kind.skill, "local", Scope.project, result, seen)
    _scan_root(gaara_dir / "agents", Kind.agent, "local", Scope.project, result, seen)
    return result
