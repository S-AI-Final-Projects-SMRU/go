# R63-T004: `tournament` Reference Readability & Equivalence Audit

## Goal
Improve readability in [`exercises/practice/tournament/.meta/example.go`](../../exercises/practice/tournament/.meta/example.go) while keeping the public `Tally(r io.Reader, w io.Writer) error` interface, stdlib-only dependencies, error behavior, sorting order, and outputs identical across all enabled cases.

## Summary of Changes & Findings
- **Concrete readability improvement in `.meta/example.go`:**
  1. **Derived `played()` and `points()` (`pointsForWin = 3`, `pointsForDraw = 1`):** Replaced redundant stored `played` and `points` fields on `teamResult` with `(teamResult).played()` and `(teamResult).points()`, removing manual multi-branch point/counter bookkeeping in `tallyEntries` and making `MP = W + D + L` and `P = 3*W + D` a single source of truth.
  2. **Disambiguated local state:** Renamed `outcome` (which shadowed `type outcome int`) to `teamOutcome`, and renamed overloaded `entries` / `resultMap` names in `report` and `tallyEntries` to `standings` / `standingsByTeam` / `teamStats`.
- **Maintenance doc ([`docs/maintenance/tournament.md`](../../docs/maintenance/tournament.md)):** Documents the `tests.toml` anchor source (`12` canonical entries, `0` exclusions), traces local state across the `17` enabled test cases (`12` canonical + `1` extra + `4` error), and explains the readability refactor.
- **Verification:** `python3 work/R63-T004/check.py` verifies the untouched learner stub fails (`rc=1`), runs both [`work/R63-T004/inputs/example_before.go`](./inputs/example_before.go) and the refactored `.meta/example.go` in separate temporary copies, confirms all `17` subtests pass (`0` failed, `0` skipped), and confirms byte-for-byte identical outputs and error texts across all `17` cases.

## Inputs, Expected vs. Actual Results

| Check | Expected | Actual | Result |
| --- | --- | --- | --- |
| Paths resolved from `.meta/config.json` | `tournament.go`, `tournament_test.go`, `cases_test.go`, `.meta/example.go` | All resolved and present | Pass |
| `tests.toml` anchors & counts | `12` entries, `0` exclusions, 3 anchor rules in header | `12` entries, `0` exclusions, header verified | Pass |
| Imports, API & formatting | Same stdlib imports, only `Tally` exported, `gofmt` clean | `encoding/csv`, `fmt`, `io`, `sort`; only `Tally`; `gofmt` clean | Pass |
| Unmodified learner stub `go test` | Non-zero exit (`Please implement the Tally function`) | Exit `1`, panic detected | Pass |
| Before & after `go test` (temp copies) | Exit `0`, `3` top-level (`TestTallyCanonical`, `TestTallyExtra`, `TestTallyError`), `17` subtests (`> 0`), `0` failed/skipped | Both exit `0`, `3` top-level, `17` subtests, `0` failed/skipped | Pass |
| Output probe across all `17` cases | Before and after `Tally` output + error text match on all `17` cases | `17/17` cases match identically | Pass |
| Learner, tests & `tests.toml` unchanged | Clean in git; `tournament/` unchanged during check | Clean & unchanged | Pass |
| Total deterministic assertions (Mac & CI) | `36` passed, `0` failed | `36` passed, `0` failed | Pass |

Full structured output is saved in [`work/R63-T004/results.json`](./results.json), before snapshot in [`work/R63-T004/inputs/example_before.go`](./inputs/example_before.go), and check script in [`work/R63-T004/check.py`](./check.py).

## Tool Versions
- **Python:** `3.14.7 (v3.14.7:823f0323ee6, Aug  5 2026, 07:07:01) [Clang 21.0.0 (clang-2100.1.1.101)]`
- **Go:** `go version go1.27.4 darwin/arm64`
- **Configlet:** `4.0.3`
- **Git branch / commit:** `R63-T004` (`b66acde9076a566bd65fd004637432b939f09915`)
