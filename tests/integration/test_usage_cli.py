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


def _make_db(path: Path, rows: list[tuple[str, str, str]]) -> Path:
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE session_message (session_id TEXT, type TEXT, data TEXT)")
    conn.executemany("INSERT INTO session_message VALUES (?, ?, ?)", rows)
    conn.commit()
    conn.close()
    return path


def _sessions(path: Path, rows: list[tuple]) -> Path:
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE session_v2 "
        "(id TEXT, title TEXT, agent TEXT, time_created INTEGER, parent_id TEXT)"
    )
    conn.executemany(
        "INSERT INTO session_v2 VALUES (?, ?, ?, ?, ?)",
        [(*row, None) if len(row) == 4 else row for row in rows],
    )
    conn.commit()
    conn.close()
    return path


def _assistant(
    session: str, agent: str, model_id: str, created: int, tokens: dict, cost: float
) -> tuple:
    data = {
        "agent": agent,
        "model": {"id": model_id, "providerID": "acme"},
        "tokens": tokens,
        "cost": cost,
        "time": {"created": created},
    }
    return (session, "assistant", json.dumps(data))


def _seed(path: Path) -> Path:
    rows = [
        _assistant(
            "ses-a",
            "gaara-orchestrator",
            "one",
            DAY1,
            {"input": 1000, "output": 2000, "cache": {"read": 500, "write": 100}},
            0.5,
        ),
        _assistant("ses-b", "build", "one", DAY1, {"input": 500, "output": 500}, 0.25),
        _assistant("ses-c", "gaara-tester", "two", DAY2, {"input": 100, "output": 100}, 0.1),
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
    assert [g["key"] for g in payload["groups"]] == ["gaara-orchestrator", "gaara-tester"]

    orchestrator = payload["groups"][0]
    assert orchestrator["msgs"] == 1
    assert orchestrator["input"] == 1000 and orchestrator["output"] == 2000
    assert orchestrator["cache_read"] == 500 and orchestrator["cache_write"] == 100
    assert orchestrator["new"] == 3000 and orchestrator["total"] == 3600
    assert orchestrator["cost"] == 0.5

    total = payload["total"]
    assert total["msgs"] == 2
    assert total["input"] == 1100 and total["output"] == 2100
    assert total["new"] == 3200 and total["total"] == 3800
    assert total["cost"] == 0.6


def test_by_model_buckets(tmp_path: Path) -> None:
    db = _seed(tmp_path / "opencode.db")
    result = runner.invoke(app, ["usage", "--by", "model", "--json", "--db", str(db)])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    assert [g["key"] for g in payload["groups"]] == ["acme/one", "acme/two"]
    assert payload["groups"][0]["total"] == 3600


def test_by_day_buckets_local(tmp_path: Path) -> None:
    db = _seed(tmp_path / "opencode.db")
    result = runner.invoke(app, ["usage", "--by", "day", "--json", "--db", str(db)])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    assert [g["key"] for g in payload["groups"]] == ["2026-01-01", "2026-01-02"]
    assert payload["groups"][0]["msgs"] == 1


def test_by_session_groups_by_id_with_labels(tmp_path: Path) -> None:
    db = _make_db(
        tmp_path / "opencode.db",
        [
            _assistant(
                "ses-1",
                "gaara-x",
                "one",
                DAY1,
                {"input": 1000, "output": 2000, "cache": {"read": 500, "write": 100}},
                0.5,
            ),
            _assistant("ses-1", "gaara-x", "one", DAY1, {"input": 500, "output": 2000}, 0.25),
            _assistant("ses-2", "gaara-y", "two", DAY2, {"input": 10, "output": 10}, 0.1),
            _assistant("ses-3", "gaara-y", "two", DAY2, {"input": 1, "output": 1}, 0.01),
        ],
    )
    _sessions(
        db,
        [
            ("ses-1", "Fix the bug", "gaara-x", DAY1),
            ("ses-2", "Ship the feature", "gaara-y", DAY2),
        ],
    )
    result = runner.invoke(app, ["usage", "--by", "session", "--all", "--json", "--db", str(db)])
    assert result.exit_code == 0, result.stdout
    groups = json.loads(result.stdout)["groups"]

    # grouped by session id, not merged, sorted by total desc
    assert [g["id"] for g in groups] == ["ses-1", "ses-2", "ses-3"]
    assert groups[0]["msgs"] == 2
    assert groups[0]["total"] > groups[1]["total"] > groups[2]["total"]
    # label leads with the title, then (prefix-stripped) agent and date
    assert groups[0]["key"].startswith("Fix the bug · x")
    assert "2026-01-01" in groups[0]["key"]
    # no session_v2 meta → fallback to session_id prefix
    assert groups[2]["key"] == "ses-3"


def test_by_session_rolls_children_into_root(tmp_path: Path) -> None:
    db = _make_db(
        tmp_path / "opencode.db",
        [
            _assistant("ses-root", "gaara-x", "one", DAY1, {"input": 100, "output": 10}, 0.1),
            _assistant("ses-root", "gaara-x", "one", DAY1, {"input": 100, "output": 10}, 0.1),
            _assistant("ses-child", "gaara-y", "two", DAY1, {"input": 50, "output": 5}, 0.05),
            _assistant("ses-grand", "gaara-y", "two", DAY1, {"input": 25, "output": 5}, 0.05),
        ],
    )
    _sessions(
        db,
        [
            ("ses-root", "Root title", "gaara-x", DAY1),
            ("ses-child", "Child", "gaara-y", DAY1, "ses-root"),
            ("ses-grand", "Grandchild", "gaara-y", DAY1, "ses-child"),
        ],
    )
    result = runner.invoke(app, ["usage", "--by", "session", "--json", "--db", str(db)])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    groups = payload["groups"]
    assert len(groups) == 1
    assert groups[0]["id"] == "ses-root"
    assert groups[0]["key"].startswith("Root title")
    assert groups[0]["msgs"] == 4
    assert groups[0]["total"] == 305
    assert payload["total"]["total"] == 305

    by_agent = runner.invoke(app, ["usage", "--by", "agent", "--json", "--db", str(db)])
    assert by_agent.exit_code == 0, by_agent.stdout
    agent_keys = [g["key"] for g in json.loads(by_agent.stdout)["groups"]]
    assert agent_keys == ["gaara-x", "gaara-y"]


def test_by_session_narrow_table_shows_title(tmp_path: Path, monkeypatch) -> None:
    db = _make_db(
        tmp_path / "opencode.db",
        [_assistant("ses-a", "gaara-x", "one", DAY1, {"input": 1000}, 0.1)],
    )
    _sessions(db, [("ses-a", "Fix login bug", "gaara-x", DAY1)])
    monkeypatch.setenv("COLUMNS", "72")
    result = runner.invoke(app, ["usage", "--by", "session", "--db", str(db)])
    assert result.exit_code == 0, result.stdout
    assert "Fix login bug" in result.stdout


def test_table_shows_split_token_columns(tmp_path: Path) -> None:
    db = _seed(tmp_path / "opencode.db")
    result = runner.invoke(app, ["usage", "--by", "agent", "--db", str(db)])
    assert result.exit_code == 0, result.stdout
    output = result.stdout
    for column in ("input", "output", "cache", "total", "cost$"):
        assert column in output
    assert "reason" not in output  # folded into output
    # gaara-orchestrator: input 1000, output 2000, cache 500+100=600, total 3600
    assert "1k" in output and "2k" in output and "600" in output and "3.6k" in output


def test_table_keeps_numbers_readable_at_narrow_width(tmp_path: Path, monkeypatch) -> None:
    # A group label much wider than the terminal must truncate, never the numbers.
    long_agent = "gaara-" + "x" * 60
    db = _make_db(
        tmp_path / "opencode.db",
        [
            _assistant(
                "ses-a",
                long_agent,
                "one",
                DAY1,
                {
                    "input": 1_234_567,
                    "output": 2_000_000,
                    "reasoning": 100_000,
                    "cache": {"read": 500, "write": 100},
                },
                0.5,
            ),
        ],
    )
    monkeypatch.setenv("COLUMNS", "64")
    result = runner.invoke(app, ["usage", "--by", "agent", "--db", str(db)])
    assert result.exit_code == 0, result.stdout
    output = result.stdout
    # numeric cells stay full at 64 cols: input, output(reasoning folded), cache, total, cost
    for value in ("1.2M", "2.1M", "600", "3.3M", "0.5000"):
        assert value in output
    assert "…" in output  # only the group label is ellipsized


def test_limit_truncates_table_but_not_json(tmp_path: Path) -> None:
    rows = []
    sessions = []
    for i in range(5):
        session = f"ses-{i}"
        rows.append(_assistant(session, "gaara-x", "one", DAY1, {"input": (i + 1) * 100}, 0.1))
        sessions.append((session, f"title-{i}", "gaara-x", DAY1))
    db = _make_db(tmp_path / "opencode.db", rows)
    _sessions(db, sessions)

    table = runner.invoke(app, ["usage", "--by", "session", "--limit", "2", "--db", str(db)])
    assert table.exit_code == 0, table.stdout
    assert "mais" in table.stdout
    # top 2 by total: title-4 (input 500) and title-3 (400); the rest are cut
    assert "500" in table.stdout and "400" in table.stdout
    assert "300" not in table.stdout  # title-2 row truncated
    assert (
        len(
            json.loads(
                runner.invoke(app, ["usage", "--by", "session", "--json", "--db", str(db)]).stdout
            )["groups"]
        )
        == 5
    )


def test_default_excludes_non_managed(tmp_path: Path) -> None:
    db = _seed(tmp_path / "opencode.db")
    result = runner.invoke(app, ["usage", "--by", "agent", "--json", "--db", str(db)])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    keys = [g["key"] for g in payload["groups"]]
    assert keys == ["gaara-orchestrator", "gaara-tester"]
    assert "build" not in keys
    assert payload["total"]["msgs"] == 2


def test_all_includes_every_agent(tmp_path: Path) -> None:
    db = _seed(tmp_path / "opencode.db")
    result = runner.invoke(app, ["usage", "--all", "--by", "agent", "--json", "--db", str(db)])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    assert [g["key"] for g in payload["groups"]] == ["gaara-orchestrator", "build", "gaara-tester"]
    assert payload["only_managed"] is False

    default = json.loads(
        runner.invoke(app, ["usage", "--by", "agent", "--json", "--db", str(db)]).stdout
    )
    assert default["only_managed"] is True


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
