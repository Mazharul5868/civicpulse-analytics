"""Tests for the CivicPulse pipeline entry point."""

import subprocess
import sys


def test_pipeline_execution():
    """Verify that the pipeline entry point executes successfully."""

    result = subprocess.run(
        [sys.executable, "-m", "pipeline"],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )

    assert result.returncode == 0, result.stderr

    assert (
        "CivicPulse pipeline initialised successfully."
        in result.stdout
    )