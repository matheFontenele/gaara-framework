"""``gaara usage`` — real token/cost aggregation from the OpenCode DB (read-only).

Hermetic: a temp SQLite DB is built per test; the owner's real DB is never touched.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from typer.testing import CliRunner

from gaara.cli import app
from gaara.usage import opencode_db_path

runner = CliRunner()

DAY1 = int(datetime(2026, 1, 1, 12, 0).timestamp() * 1000)
DAY2 = int(datetime(2026, 1, 2, 12, 0).timestamp() * 1000)


def _make_db(path: Path, rows: list[tuple[str, object]]) -> Path:
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE session_message (id TEXT, type TEXT, data TEXT)")
    conn.executemany("INSERT INTO session_message VALUES (?, ?, ?)", rows)
    conn.commit()
    conn.close()
    return path


def _assistant(agent: str, model_id: str, created: int, tokens: dict, cost: float) -> tuple:
    data = {
        "agent": agent,
        "model": {"id": model_id, "providerID": "acme"},
        "tokens": tokens,
        "cost": cost,
        "time": {"created": created},
    }
    return ("m", "assistant", json.dumps(data))


def _seed(path: Path) -> Path:
    rows = [
        _assistant(
            "build",
            "one",
            DAY1,
            {"input": 1000, "output": 2000, "reasoning": 0, "cache": {"read": 500, "write": 100}},
            0.5,
        ),
        _assistant("build", "one", DAY1, {"input": 500, "output": 500}, 0.25),
        _assistant("plan", "two", DAY2, {"input": 100, "output": 100}, 0.1),
        ("m", "assistant", "{ not json"),  # bad JSON → skipped
        ("m", "user", json.dumps({"tokens": {"input": 99}})),  # non-assistant → skipped
        ("m", "assistant", json.dumps({"agent": "build"})),  # no tokens → skipped
    ]
    return _make_db(path, rows)


def test_by_agent_aggregates_sums_and_sorting(tmp_path: Path) -> None:
    db = _seed(tmp_path / "opencode.db")
    result = runner.invoke(app, ["usage", "--by", "agent", "--json", "--db", str(db)])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)

    assert payload["by"] == "agent"
    assert payload["db"] == str(db)
    assert [g["key"] for g in payload["groups"]] == ["build", "plan"]  # total desc

    build = payload["groups"][0]
    assert build["msgs"] == 2
    assert build["input"] == 1500 and build["output"] == 2500
    assert build["cache_read"] == 500 and build["cache_write"] == 100
    assert build["new"] == 4000 and build["total"] == 4600
    assert build["cost"] == 0.75

    total = payload["total"]
    assert total["msgs"] == 3
    assert total["input"] == 1600 and total["output"] == 2600
    assert total["new"] == 4200 and total["total"] == 4800
    assert total["cost"] == 0.85


def test_by_model_buckets(tmp_path: Path) -> None:
    db = _seed(tmp_path / "opencode.db")
    result = runner.invoke(app, ["usage", "--by", "model", "--json", "--db", str(db)])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    assert [g["key"] for g in payload["groups"]] == ["acme/one", "acme/two"]
    assert payload["groups"][0]["total"] == 4600


def test_by_day_buckets_local(tmp_path: Path) -> None:
    db = _seed(tmp_path / "opencode.db")
    result = runner.invoke(app, ["usage", "--by", "day", "--json", "--db", str(db)])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    assert [g["key"] for g in payload["groups"]] == ["2026-01-01", "2026-01-02"]
    assert payload["groups"][0]["msgs"] == 2


def test_missing_db_is_friendly_and_zero(tmp_path: Path) -> None:
    missing = tmp_path / "nope.db"
    result = runner.invoke(app, ["usage", "--db", str(missing)])
    assert result.exit_code == 0, result.stdout
    assert "no OpenCode usage data" in result.stdout


def test_bad_schema_exits_nonzero(tmp_path: Path) -> None:
    db = tmp_path / "empty.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE other (id TEXT)")  # no session_message → unsupported schema
    conn.commit()
    conn.close()
    result = runner.invoke(app, ["usage", "--db", str(db)])
    assert result.exit_code != 0
    assert "unsupported_schema" in result.stdout


def test_db_path_env_override(monkeypatch) -> None:
    monkeypatch.setenv("GAARA_OPENCODE_DB", "~/custom/opencode.db")
    assert opencode_db_path() == Path("~/custom/opencode.db").expanduser()
