"""Run the Rhythms weekly average regressions in PR CI."""

import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js required")
def test_rhythms_week_javascript():
    suite = Path(__file__).parent / "rhythms_week.test.cjs"
    result = subprocess.run(
        ["node", "--test", str(suite)], capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
