import json

import pytest
from typer.testing import CliRunner

from slo_toolkit.cli import app

from .conftest import ROOT

runner = CliRunner()
SPEC = str(ROOT / "examples/http-api/checkout-api.slo.yaml")


def test_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0 and "0.1.0" in result.output


def test_calc():
    result = runner.invoke(app, ["calc", "--objective", "99.9", "--window", "30d"])
    assert result.exit_code == 0
    assert "43.2 min" in result.output and "14.4x" in result.output


def test_calc_bad_profile():
    assert runner.invoke(app, ["calc", "--profile", "nope"]).exit_code == 2


def test_validate_ok_and_bad(tmp_path):
    assert runner.invoke(app, ["validate", SPEC]).exit_code == 0
    bad = tmp_path / "bad.slo.yaml"
    bad.write_text("apiVersion: slo-toolkit/v1\nservice: Bad Name\nslos: []\n")
    result = runner.invoke(app, ["validate", str(bad)])
    assert result.exit_code == 1


def test_generate_writes_files(tmp_path):
    result = runner.invoke(app, ["generate", SPEC, "-o", str(tmp_path), "--helm-values"])
    assert result.exit_code == 0, result.output
    assert {p.name for p in tmp_path.iterdir()} == {
        "checkout-api.rules.yaml",
        "checkout-api.dashboard.json",
        "checkout-api.values.yaml",
    }


def test_simulate_then_report_json_and_markdown(tmp_path):
    csv_path = tmp_path / "s.csv"
    assert runner.invoke(app, ["simulate", SPEC, "-o", str(csv_path), "--days", "30"]).exit_code == 0
    result = runner.invoke(app, ["report", SPEC, "--data", str(csv_path), "--format", "json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert [s["slo"] for s in payload["slos"]] == ["availability", "latency"]
    md = runner.invoke(app, ["report", SPEC, "--data", str(csv_path), "--format", "markdown"])
    assert "| availability |" in md.output and "replayed alerts" in md.output


def test_report_needs_one_source():
    assert runner.invoke(app, ["report", SPEC]).exit_code == 2


def test_report_slo_filter(tmp_path):
    csv_path = tmp_path / "s.csv"
    runner.invoke(app, ["simulate", SPEC, "-o", str(csv_path), "--days", "3"])
    result = runner.invoke(app, ["report", SPEC, "--data", str(csv_path), "--slo", "latency", "-f", "json"])
    assert [s["slo"] for s in json.loads(result.output)["slos"]] == ["latency"]
    assert runner.invoke(app, ["report", SPEC, "--data", str(csv_path), "--slo", "nope"]).exit_code == 2


def _report_csv(path, *bounds):
    return runner.invoke(
        app,
        [
            "report",
            SPEC,
            "--data",
            str(path),
            "--slo",
            "availability",
            "-f",
            "json",
            *bounds,
        ],
    )


def _window_fixture(tmp_path):
    header = "timestamp,slo,good,total\n"
    rows = [
        "2026-09-06T23:59:00Z,availability,0,100\n",
        "2026-09-07T00:00:00Z,availability,80,100\n",
        "2026-09-07T00:01:00Z,availability,100,100\n",
        "2026-09-07T00:02:00Z,availability,0,100\n",
    ]
    full = tmp_path / "full.csv"
    full.write_text(header + "".join(rows), encoding="utf-8")
    sliced = tmp_path / "sliced.csv"
    sliced.write_text(header + "".join(rows[1:3]), encoding="utf-8")
    return full, sliced


def test_report_window_matches_manually_sliced_csv(tmp_path):
    full, sliced = _window_fixture(tmp_path)
    unfiltered = _report_csv(full)
    bounded = _report_csv(full, "--since", "2026-09-07T00:00:00Z", "--until", "2026-09-07T00:02:00Z")
    reference = _report_csv(sliced)
    assert unfiltered.exit_code == bounded.exit_code == reference.exit_code == 3, bounded.output
    whole = json.loads(unfiltered.output)["slos"][0]
    actual = json.loads(bounded.output)["slos"][0]
    expected = json.loads(reference.output)["slos"][0]
    assert whole["error_ratio"] == 0.55
    assert actual["error_ratio"] == 0.1
    assert actual["coverage_s"] == 120
    assert actual["episodes"]
    assert {event["start"] for event in actual["episodes"]} == {"2026-09-07 00:00Z"}
    assert all(event["start"] == "2026-09-06 23:59Z" for event in whole["episodes"])
    assert {**actual, "source": expected["source"]} == expected


def test_report_supports_one_bound(tmp_path):
    full, _ = _window_fixture(tmp_path)
    since = _report_csv(full, "--since", "2026-09-07")
    until = _report_csv(full, "--until", "2026-09-07T00:00:00+00:00")
    assert since.exit_code == until.exit_code == 3
    assert json.loads(since.output)["slos"][0]["error_ratio"] == 0.4
    assert json.loads(until.output)["slos"][0]["error_ratio"] == 1.0


@pytest.mark.parametrize(
    ("bounds", "message"),
    [
        (("--since", "2026-09-09"), "no rows in the requested CSV window for SLO 'availability'"),
        (("--since", "2026-09-07", "--until", "2026-09-07"), "no rows in the requested CSV window"),
        (("--until", "not-a-timestamp"), "--until must be an ISO timestamp"),
        (("--since", "2026-09-08", "--until", "2026-09-07"), "--since must be at or before --until"),
    ],
)
def test_report_window_errors(tmp_path, bounds, message):
    full, _ = _window_fixture(tmp_path)
    result = _report_csv(full, *bounds)
    assert result.exit_code == 1
    assert message in " ".join(result.output.split())


def test_csv_bounds_use_exact_instants_and_clip_active_replay(tmp_path):
    path = tmp_path / "seconds.csv"
    path.write_text(
        "timestamp,slo,good,total\n"
        "2026-09-07T00:00:59.499Z,availability,100,100\n"
        "2026-09-07T00:00:59.500,availability,0,100\n"
        "2026-09-07T00:01:05.500Z,availability,100,100\n",
        encoding="utf-8",
    )
    result = _report_csv(path, "--since", "2026-09-07T01:00:59.500+01:00", "--until", "2026-09-07T00:01:05.500Z")
    assert result.exit_code == 3
    selected = json.loads(result.output)["slos"][0]
    assert selected["error_ratio"] == 1.0
    assert selected["coverage_s"] == 6
    assert selected["episodes"]
    assert {event["start"] for event in selected["episodes"]} == {"2026-09-07 00:00:59.500000Z"}
    assert {event["duration_s"] for event in selected["episodes"]} == {6}


def test_report_rejects_csv_bounds_with_prometheus(monkeypatch):
    def unexpected(*args):
        raise AssertionError("the CSV-only flags must not start a request")

    monkeypatch.setattr("slo_toolkit.cli.report_from_prometheus", unexpected)
    result = runner.invoke(
        app, ["report", SPEC, "--prometheus-url", "http://prometheus.invalid", "--until", "2026-09-07"]
    )
    assert result.exit_code == 2
    assert "--since and --until require --data" in result.output


@pytest.mark.parametrize("fmt", ["json", "text", "markdown"])
def test_bounded_replay_orders_minute_and_subminute_starts(tmp_path, fmt):
    path = tmp_path / "same-minute.csv"
    path.write_text(
        "timestamp,slo,good,total\n"
        "2026-09-07T00:00:00Z,availability,996,1000\n"
        "2026-09-07T00:00:30Z,availability,0,1000\n",
        encoding="utf-8",
    )
    args = ["report", SPEC, "--data", str(path), "--slo", "availability", "--format", fmt]
    result = runner.invoke(app, [*args, "--since", "2026-09-07", "--until", "2026-09-08"])
    assert result.exit_code == 3, result.output
    if fmt == "json":
        actual = json.loads(result.output)["slos"][0]["episodes"]
        assert [(row["severity"], row["start"]) for row in actual] == [
            ("ticket", "2026-09-07 00:00Z"),
            ("page", "2026-09-07 00:00:30Z"),
        ]
    else:
        assert result.output.index("2026-09-07 00:00Z") < result.output.index("2026-09-07 00:00:30Z")

    unbounded = runner.invoke(app, args)
    assert unbounded.exit_code == 3, unbounded.output
    if fmt == "json":
        episodes = json.loads(unbounded.output)["slos"][0]["episodes"]
        assert [(row["severity"], row["start"]) for row in episodes] == [
            ("page", "2026-09-07 00:00Z"),
            ("ticket", "2026-09-07 00:00Z"),
        ]
    elif fmt == "markdown":
        assert unbounded.output.index("| page |") < unbounded.output.index("| ticket |")
    else:
        assert unbounded.output.index("page ") < unbounded.output.index("ticket ")
