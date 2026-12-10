"""Tests for the CivicPulse pipeline entry point."""

import subprocess
import sys


def test_pipeline_execution():
    """Verify that the pipeline executes successfully."""
    result = subprocess.run(
        [sys.executable, "-m", "pipeline"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert result.stdout.strip()