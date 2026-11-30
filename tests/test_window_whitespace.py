"""A quoted SLO window with stray spaces must generate the same output as the plain one.

`window: "30d "` passed validation (to_seconds strips the value before parsing it), but
the unstripped string was kept and written into the PromQL range (`[30d ]`), the
`slo_window` label ('30d ', a different label value from '30d') and the dashboard titles.
"""

import pytest

from slo_toolkit.dashboard import render_dashboard
from slo_toolkit.rules import render_rules
from slo_toolkit.spec import SpecError, load_spec

from .conftest import ROOT

EXAMPLE = ROOT / "examples/http-api/checkout-api.slo.yaml"


def _with_window(write_spec, window: str):
    text = EXAMPLE.read_text().replace("    window: 30d\n", f'    window: "{window}"\n')
    assert text.count(f'window: "{window}"') == 2
    return load_spec(write_spec(text))


@pytest.mark.parametrize("window", ["30d ", " 30d", "\t30d  "])
def test_window_is_stored_stripped(write_spec, window):
    spec = _with_window(write_spec, window)
    assert [slo.window for slo in spec.slos] == ["30d", "30d"]


def test_padded_window_generates_same_rules_and_dashboard(write_spec, checkout):
    spec = _with_window(write_spec, "30d ")
    rules = render_rules(spec)
    assert "[30d ]" not in rules
    assert "slo_window: '30d '" not in rules
    assert rules == render_rules(checkout)
    assert render_dashboard(spec) == render_dashboard(checkout)


def test_blank_or_short_window_still_rejected(write_spec):
    for window in ("   ", "12h "):
        with pytest.raises(SpecError):
            _with_window(write_spec, window)
