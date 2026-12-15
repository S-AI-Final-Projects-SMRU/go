# `clock` Isolated Reference Runner

## Overview

[`tools/course_checks/r63-t009.py`](../../tools/course_checks/r63-t009.py) runs the `exercises/practice/clock` test suite against the maintained reference implementation in an isolated temporary directory without touching the unsolved learner starter files (`clock.go`, `clock_test.go`, `cases_test.go`, `go.mod`).

### Metadata-Driven Path Resolution

Rather than hardcoding filenames, the runner parses [`exercises/practice/clock/.meta/config.json`](../../exercises/practice/clock/.meta/config.json):
- `files.solution`: `["clock.go"]` (unsolved learner stub)
- `files.test`: `["clock_test.go", "cases_test.go"]` (`clock_test.go` test functions + generated `cases_test.go`)
- `files.example`: `[".meta/example.go"]` (reference implementation)

### Executed Test Breakdown

[`exercises/practice/clock/.meta/tests.toml`](../../exercises/practice/clock/.meta/tests.toml) tracks `52` canonical UUID cases (`0` exclusions), matching the slices in `cases_test.go`. Because `addTestCases` (`8`) and `subtractTestCases` (`8`) are each run under both formatted (`String()`) and stringless tests in `clock_test.go`, `go test -count=1 ./...` executes **`68` subtests** across **`6` top-level `Test*` functions**:

- `TestCreateClock`: `20` subtests (`timeTestCases`)
- `TestAddMinutes`: `8` subtests (`addTestCases`)
- `TestSubtractMinutes`: `8` subtests (`subtractTestCases`)
- `TestAddMinutesStringless`: `8` subtests (`addTestCases`)
- `TestSubtractMinutesStringless`: `8` subtests (`subtractTestCases`)
- `TestCompareClocks`: `16` subtests (`equalTestCases`)

### Isolation, Failure Propagation & Cleanup Guarantees

1. **Before/after hashing:** SHA-256 digests are computed across all files in `exercises/practice/clock` before creating the scratch copy and inside the `finally` block after execution completes (including failing, zero-test, or interrupted runs).
2. **Dotfile-preserving scratch copy & isolated `GOTMPDIR`:** The full exercise directory (including `.meta/`, `.docs/`, `.approaches/`, and `.articles/`) is copied to a fresh `tempfile.TemporaryDirectory`, `.meta/example.go` is copied over `clock.go` inside the temporary copy only, and `GOTMPDIR` is pointed inside that temporary root so Go's build/test artifacts are removed alongside the scratch module.
3. **Failure & zero-test propagation:** Non-zero `go test` exit codes fail immediately, and `go test -json -count=1 ./...` output is parsed so runs with `0` executed tests (e.g., `-run '^$'` where Go alone exits `0` with `[no tests to run]`) or skipped tests exit non-zero.
4. **Signal-safe cleanup:** Child `go test` processes run in a dedicated process group; on `SIGINT`/`SIGTERM`, child processes are terminated, the temporary directory is removed cleanly, and file hashes are re-verified.

## Tool Requirements

- **Go toolchain:** Go `1.27` matching [`exercises/practice/clock/go.mod`](../../exercises/practice/clock/go.mod) (and `gofumpt`/`gofmt` for repository formatting checks).
- **Python:** Python `3.11+` (`tomllib` stdlib used by `work/R63-T009/check.py`; standard library only in `tools/course_checks/r63-t009.py`).
- **Configlet (track metadata validation):** `./bin/configlet` fetched via `./bin/fetch-configlet` if missing.

## Commands

```bash
# Run isolated reference suite via tools/course_checks/r63-t009.py
python3 tools/course_checks/r63-t009.py

# Test zero-test rejection cleanly (must exit non-zero)
python3 tools/course_checks/r63-t009.py --run '^$'

# Run full R63-T009 verification harness (real ref, failing ref, empty selection, interrupted run)
python3 work/R63-T009/check.py

# Track configlet checks
./bin/configlet sync -e clock --offline
./bin/configlet lint
```
