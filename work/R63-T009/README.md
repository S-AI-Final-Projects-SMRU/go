# R63-T009: `clock` Isolated Reference Runner

## Summary

This task introduces [`tools/course_checks/r63-t009.py`](../../tools/course_checks/r63-t009.py), a focused isolated runner for `exercises/practice/clock` that:

- Resolves `solution` (`clock.go`), `test` (`clock_test.go`, `cases_test.go`), and `example` (`.meta/example.go`) strictly from `exercises/practice/clock/.meta/config.json`.
- Copies `exercises/practice/clock` including dotfiles into a fresh `tempfile.TemporaryDirectory` with `GOTMPDIR` scoped inside that directory, substituting `.meta/example.go` over `clock.go` inside the temporary copy only.
- Runs `go test -count=1 ./...` and `go test -json -count=1 ./...`, reports the real test/subtest count (`68` subtests across `6` top-level tests), propagates test failures (`exit != 0`), rejects zero-test selections (`--run '^$'`), and guarantees temporary directory cleanup + identical SHA-256 hashes before and after every run (including failing, zero-test, and `SIGINT`-interrupted runs).

## Deliverables Added

- `tools/course_checks/r63-t009.py` — isolated reference test runner for `exercises/practice/clock`.
- `docs/maintenance/clock.md` — documents the runner commands, `.meta/config.json` resolution, `52`-case canonical / `68`-subtest breakdown, cleanup/signal handling, and Go/Python/`configlet` tool requirements.
- `work/R63-T009/check.py` — automated verification suite testing the runner across real reference, learner stub, deliberately failing reference, empty test selection, and interrupted `SIGINT` scenarios, verifying SHA-256 hashes before and after every run.
- `work/R63-T009/results.json` — recorded inputs, expected vs. actual outcomes, SHA-256 hashes, assertions, and tool versions.
- `work/R63-T009/README.md` — this task summary.

## Expected vs. Actual Results

Run from the repository root:

```bash
python3 tools/course_checks/r63-t009.py
python3 work/R63-T009/check.py
```

| Scenario / Check | Expected | Recorded Result |
| --- | --- | --- |
| Overall assertions (`work/R63-T009/check.py`) | `27/27` pass (`exit 0`) | `27/27` passed (`status: "pass"`) |
| Unmodified learner stub (`--stub`) | Non-zero exit (`tests_failed`), temp cleaned, hashes identical | `returncode: 1`, `temp_dir_cleaned: true`, `hashes_identical: true` |
| Real `.meta/example.go` | `exit 0`, `68` subtests (`6` top-level `Test*`), `0` failed/`0` skipped, temp cleaned, hashes identical | `returncode: 0`, `executed_case_count: 68`, `hashes_identical: true` |
| Deliberately failing reference (`--reference <bad>`) | Non-zero exit (`tests_failed`), temp cleaned, hashes identical | `returncode: 1`, `failed_test_count: 42`, `hashes_identical: true` |
| Empty test selection (`--run '^$'`) | Non-zero exit (`zero_tests_executed` despite raw `go test` exit `0`), temp cleaned, hashes identical | `returncode: 1`, `raw_go_returncode: 0`, `executed_case_count: 0`, `hashes_identical: true` |
| Interrupted run (`SIGINT`) | Non-zero exit, scratch & `go-tmp` cleaned, hashes identical | `returncode: 130`, `saw_scratch_dir: true`, `temp_dir_cleaned: true`, `hashes_identical: true` |
| Canonical `.meta/tests.toml` | `52` entries, `0` exclusions | `52` entries, `0` exclusions |

## Tool Versions

Recorded in `work/R63-T009/results.json`:

- Python: `3.14.7`
- Go: `go1.27.4 darwin/arm64`
- Configlet: `configlet 4.0.3`
- Git branch / base commit: `R63-T009` at `b66acde9076a566bd65fd004637432b939f09915`
