"""`calc --window` with stray spaces prints the same output as the plain window.

`to_seconds` strips the value before parsing it, so `calc --window ' 30d '` computed the
right numbers, but the header echoed the raw string ("99.9% over  30d : ..."). The spec
window has been stripped since 0f4693e; `calc` now does the same.
"""

import re

import pytest
from typer.testing import CliRunner

from slo_toolkit.cli import app

runner = CliRunner()
# Strip colour codes: CI forces colour.
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _plain(output: str) -> str:
    return ANSI.sub("", output)


@pytest.mark.parametrize("window", [" 30d ", "30d ", "\t28d  "])
def test_calc_padded_window_matches_plain_window(window):
    padded = runner.invoke(app, ["calc", "--window", window])
    plain = runner.invoke(app, ["calc", "--window", window.strip()])
    assert padded.exit_code == 0
    assert f"over {window.strip()}:" in _plain(padded.output)
    assert padded.output == plain.output


def test_calc_plain_window_header_unchanged():
    result = runner.invoke(app, ["calc", "--objective", "99.9", "--window", "30d"])
    assert result.exit_code == 0
    assert "99.9% over 30d: error budget 0.1000% = 43.2 min of full outage" in _plain(result.output)
