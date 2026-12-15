"""``python -m gaara`` works (the panel plugin's runner fallback)."""

from __future__ import annotations

import subprocess
import sys


def test_python_m_gaara_help_runs() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "gaara", "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0, proc.stderr
    assert "GAARA" in (proc.stdout + proc.stderr)
