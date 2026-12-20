# Changelog

All notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- `slo-toolkit schema` writes the JSON Schema for a spec, so editors can autocomplete and validate a spec file with a `# yaml-language-server: $schema=...` header.

### Fixed
- `calc --window` now strips spaces around the window, so `calc --window ' 30d '` prints
  `over 30d:` like `--window 30d` instead of echoing the padding in the header. The numbers
  were already right; spec windows have been stripped since the previous fix.
- `slo:period_error:ratio` now divides the bad and total event counts over the SLO window
  (new `slo:sli_bad:rate5m` and `slo:sli_total:rate5m` recording rules) instead of averaging
  5m error ratios. The average over-weighted quiet periods, so uneven traffic could report an
  error ratio many times too high, and a 5m stretch with no traffic recorded NaN and blanked
  error budget remaining until it left the window. A `bad` query that matches nothing now
  reads as zero errors. Thanks to Mike Dabydeen for the report and repro.
- Spec `labels` can no longer set `slo_service`, `slo_name`, `slo_owner` or `slo_window`.
  A custom label with one of these names overrode the identity on the generated recording
  rules while the derived rules still selected on the real service and SLO name, so
  `slo:period_error:ratio` and budget remaining silently matched nothing. `validate` and
  `generate` now reject the spec with a readable error. Other custom labels are unchanged.
- `validate --promtool` now fails (exit 1) when `promtool` is not on PATH. It used to print
  a skip notice and exit 0, so a requested rule lint could pass without running. Without
  `--promtool`, `validate` does not need promtool and behaves as before.
- `report --data` now rejects CSV rows whose `good` or `total` is NaN, infinite, negative or
  not a number, or where `good` is greater than `total`, and names the file, line and SLO
  (exit 1). One such row used to pass through, and the report showed status OK with an SLI
  of NaN or several hundred percent and exited 0. Zero and fractional counts are still accepted.
- Spec `labels`, `page_labels` and `ticket_labels` now reject empty label names and names
  starting with `__`, which Prometheus reserves for internal use. `validate` and `generate`
  used to accept `__name__` or `""` and write rules that promtool rejects with "invalid label
  name", so the rule group would not load. Other names, including UTF-8 names that
  Prometheus 3 accepts, are unchanged.
- An objective so close to 100% that its error budget rounds to 0 (e.g. `99.99999999999`) is
  now rejected by `validate`, `generate` and `report`. It used to pass validation and generate
  rules that divide by zero for budget remaining and page on any error at all, and `report`
  crashed with a ZeroDivisionError. `99.99999999` (a 1e-10 budget) and every ordinary
  objective are unchanged.
- `calc` now reports an objective outside (0, 100), an objective so close to 100 that the
  error budget rounds to 0, or a malformed `--window` as a one-line error and exits 2, like an
  unknown `--profile`. It used to crash with a Python traceback (exit 1).
- A `good` query that matches nothing now reads as zero good events, the same fallback the
  `bad` form already had. A filtering `good` query, such as the Kafka lag (`lag < 5000`) and
  batch freshness examples, returns no series when every minute is bad, so the error ratio,
  `slo:sli_bad:rate5m` and the burn alerts went blank during a full outage, and
  `slo:period_error:ratio` counted the all-bad stretch as good. The error ratio is now 1 and the
  alerts fire. With no `total` series at all the ratio is still absent. This changes the
  generated rules for every `good`-form SLI; `bad`-form SLIs are unchanged.
- `simulate --days` now rejects values below 1 (exit 2). `--days 0` or `--days -1` used to
  write a header-only CSV, print "0 synthetic rows" as a success and exit 0, so the mistake
  only surfaced when `report` found no rows.
- `generate` and `simulate` now report an `-o` path they cannot write as a one-line error and
  exit 1. `generate -o` pointing at an existing file, `simulate -o` under an existing file, or
  `simulate -o` pointing at a directory used to crash with a Python traceback (also exit 1).
  Writing into a new or existing directory, and overwriting an existing CSV, are unchanged.
- A spec path that is a directory or a file that isn't UTF-8 text is now a one-line error
  naming the path (exit 1), like a missing spec, in `validate`, `generate`, `report` and
  `simulate`. It used to crash with an IsADirectoryError or UnicodeDecodeError traceback (also
  exit 1), and `validate a.yaml b.yaml` stopped there without checking the remaining specs.
- Square brackets in a spec path, an `-o` path, a CSV value or an option such as `--slo` or
  `--window` are now printed as typed. The CLI passed this text to Rich unescaped, so a
  closing tag like `[/x]` crashed the command with a MarkupError traceback (exit 1) and a
  tag-like part such as `[prod]` was dropped from the message. These cases now print the
  command's usual message and exit code.
- The `typer` requirement is now `typer>=0.15.4` (was `>=0.12`). With an older typer already
  installed, which pip keeps because it meets the old floor, the CLI crashed: typer 0.12.0 to
  0.12.3 cannot read the `Path | None` options, and typer 0.12.4 to 0.15.3 break with click 8.2
  or later (every command on 0.12.x, `--help` on 0.13 to 0.15.3). Found by installing the built
  wheel next to each typer release.
- The demo service's `POST /chaos` now answers 400 with an `error` message when `error_rate`,
  `latency_ms` or `seconds` is not a finite number. A value like `abc` raised inside the
  handler, so the client got an empty reply and the server printed a traceback; `nan` and
  `inf` were accepted, and `latency_ms=nan` left `http_request_duration_seconds_sum` at NaN
  until the service restarted (`reset=1` did not clear it). Valid requests behave as before.
- `report --data` now reads a CSV saved with a UTF-8 byte order mark (Excel "CSV UTF-8",
  Windows PowerShell `Export-Csv`). The mark stuck to the first header name, so the report
  failed with "missing CSV columns: timestamp" (exit 1) on a file that has that column.
  The CSV is now read as UTF-8 with or without the mark; UTF-8 files without it read as before.
- A quoted SLO `window` with surrounding spaces (`window: "30d "`) passed validation but was
  written unstripped into the generated rules (`[30d ]`, `slo_window: '30d '`, a different label
  value from `30d`) and dashboard titles. The window is now stored without the spaces, so the
  output matches `window: 30d`. Windows without spaces generate the same output as before.
- `report --prometheus-url` with a malformed URL (a port that is not a number, such as
  `http://localhost:abc`, or a space in the host) or a server that does not answer with HTTP
  printed a Python traceback (`InvalidURL`, `BadStatusLine`). It now prints one line naming the
  URL and the error and exits 1, like an unreachable Prometheus. Other errors are unchanged.

## [0.1.0] - 2026-10-11

First public release.

### Added
- `slo-toolkit/v1` spec: ratio SLIs (`good` or `bad` over `total`), per-SLO objective and window,
  alert labels and runbook links. Strict validation with readable errors.
- `calc`: error budget, allowed downtime and burn-rate thresholds for any objective and window.
- `generate`: Prometheus recording rules for every alert window, SLO metadata rules, and
  multiwindow, multi-burn-rate page/ticket alerts following the Google SRE Workbook (ch. 5).
  Burn rates are derived from budget share, so 28d and 7d windows scale correctly.
- `generate`: Grafana dashboard JSON (SLI, budget remaining, burn rate by window).
- `generate --helm-values` and the `charts/slo-rules` Helm chart (PrometheusRule + dashboard ConfigMap).
- `validate`: schema checks, warnings for objectives the policy can't defend, optional `promtool check rules`.
- `report`: budget and burn-rate report from a CSV or a live Prometheus; for CSV data, a replay of
  which alerts would have fired. Text, Markdown and JSON output.
- `simulate`: deterministic synthetic traffic with a blip, an outage and a slow burn.
- Four example specs (HTTP API, gRPC API, batch job, Kafka consumer) with committed outputs.
- Demo stack: synthetic service with failure injection, Prometheus and Grafana via Docker Compose.
- CI: ruff, mypy, pytest on Python 3.11 to 3.13, promtool rule tests, helm lint/template.

[0.1.0]: https://github.com/mahidhar-salla/slo-toolkit/releases/tag/v0.1.0
