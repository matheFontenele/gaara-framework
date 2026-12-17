"""Read-only token/cost usage from the local OpenCode SQLite DB.

``aggregate`` opens ``opencode.db`` read-only and sums assistant messages per
group. For ``--by session`` child sessions roll up into their root session.
Invalid JSON or rows without ``tokens`` are skipped; nothing is written.
The optional ``only_managed`` filter keeps just GAARA-installed host agents.
"""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

BY_CHOICES = ("agent", "model", "day", "session")
MANAGED_AGENT_PREFIX = "gaara-"


def is_managed_agent(name: object) -> bool:
    """True for GAARA-installed host agents (``gaara-`` / ``gaara-local-`` prefix)."""
    return isinstance(name, str) and name.startswith(MANAGED_AGENT_PREFIX)


class UsageError(Exception):
    """Usage read failed. ``code`` is a stable machine-readable reason."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class Aggregate:
    key: str
    id: str | None = None
    msgs: int = 0
    input: int = 0
    output: int = 0
    reasoning: int = 0
    cache_read: int = 0
    cache_write: int = 0
    cost: float = 0.0

    @property
    def new_tokens(self) -> int:
        return self.input + self.output + self.reasoning

    @property
    def cache_total(self) -> int:
        return self.cache_read + self.cache_write

    @property
    def total_tokens(self) -> int:
        return self.new_tokens + self.cache_read + self.cache_write


def opencode_db_path() -> Path:
    """Default ``opencode.db`` path (XDG on POSIX, LOCALAPPDATA on Windows)."""
    if value := os.environ.get("GAARA_OPENCODE_DB"):
        return Path(value).expanduser()
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return base / "opencode" / "opencode.db"


def _int(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _float(value: object) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def _day(created: object) -> str:
    if not isinstance(created, (int, float)) or isinstance(created, bool):
        return "unknown"
    return datetime.fromtimestamp(created / 1000).strftime("%Y-%m-%d")


def _group_key(data: dict, by: str) -> str:
    if by == "agent":
        return str(data.get("agent") or "unknown")
    if by == "model":
        model = data.get("model")
        if not isinstance(model, dict):
            return "unknown"
        model_id = model.get("id")
        provider = model.get("providerID")
        if model_id and provider:
            return f"{provider}/{model_id}"
        return str(model_id or "unknown")
    created = (
        (data.get("time") or {}).get("created") if isinstance(data.get("time"), dict) else None
    )
    return _day(created)


def _session_meta(conn: sqlite3.Connection) -> dict[str, tuple]:
    """Best-effort ``session_v2`` rows: ``id -> (title, agent, created, parent_id)``."""
    try:
        rows = conn.execute(
            "SELECT id, title, agent, time_created, parent_id FROM session_v2"
        ).fetchall()
    except sqlite3.Error:
        try:
            rows = conn.execute("SELECT id, title, agent, time_created FROM session_v2").fetchall()
        except sqlite3.Error:
            return {}
        rows = [(*row, None) for row in rows]
    return {
        str(session_id): (title, agent, created, parent)
        for session_id, title, agent, created, parent in rows
    }


def _session_root(session_id: str, meta: dict[str, tuple]) -> str:
    """Walk ``parent_id`` up to the top-level session; stop on missing parent or cycle."""
    seen = {session_id}
    current = session_id
    while current in meta:
        parent = meta[current][3]
        if parent is None:
            break
        parent = str(parent)
        if parent in seen:
            break
        seen.add(parent)
        current = parent
    return current


def _session_label(title: object, agent: object, created: object) -> str | None:
    """Session label: ``<title> · <agent> · <YYYY-MM-DD>`` (absent parts omitted)."""
    parts: list[str] = []
    if title:
        parts.append(str(title)[:48])
    if agent:
        name = str(agent)
        if is_managed_agent(name):
            name = name.removeprefix("gaara-local-").removeprefix("gaara-")
        parts.append(name)
    day = _day(created)
    if day != "unknown":
        parts.append(day)
    return " · ".join(parts) if parts else None


def aggregate(db_path: Path, by: str = "agent", *, only_managed: bool = False) -> list[Aggregate]:
    """Sum assistant messages in ``db_path`` grouped by ``by``, biggest first."""
    if by not in BY_CHOICES:
        raise UsageError(
            "bad_group_by", f"unsupported --by {by!r} (use one of {', '.join(BY_CHOICES)})"
        )
    if not db_path.is_file():
        raise UsageError("no_db", f"no OpenCode usage data at {db_path}")

    labels: dict[str, str] = {}
    meta: dict[str, tuple] = {}
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            rows = conn.execute(
                "SELECT session_id, data FROM session_message WHERE type = 'assistant'"
            ).fetchall()
            if by == "session":
                meta = _session_meta(conn)
                labels = {
                    session_id: label
                    for session_id, (title, agent, created, _parent) in meta.items()
                    if (label := _session_label(title, agent, created))
                }
        finally:
            conn.close()
    except sqlite3.Error as error:
        code = "unreadable" if "unable to open" in str(error).lower() else "unsupported_schema"
        raise UsageError(code, f"cannot read {db_path}: {error}") from error

    groups: dict[str, dict] = {}
    for session_id, raw in rows:
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        if only_managed and not is_managed_agent(data.get("agent")):
            continue
        tokens = data.get("tokens")
        if not isinstance(tokens, dict):
            continue
        cache = tokens.get("cache")
        if not isinstance(cache, dict):
            cache = {}

        group_key = (
            _session_root(str(session_id), meta) if by == "session" else _group_key(data, by)
        )
        acc = groups.setdefault(
            group_key,
            {
                "msgs": 0,
                "input": 0,
                "output": 0,
                "reasoning": 0,
                "cache_read": 0,
                "cache_write": 0,
                "cost": 0.0,
            },
        )
        acc["msgs"] += 1
        acc["input"] += _int(tokens.get("input"))
        acc["output"] += _int(tokens.get("output"))
        acc["reasoning"] += _int(tokens.get("reasoning"))
        acc["cache_read"] += _int(cache.get("read"))
        acc["cache_write"] += _int(cache.get("write"))
        acc["cost"] += _float(data.get("cost"))

    result = [
        Aggregate(key=labels.get(key, key[:12]), id=key, **values)
        if by == "session"
        else Aggregate(key=key, **values)
        for key, values in groups.items()
    ]
    result.sort(key=lambda item: (-item.total_tokens, item.key))
    return result
