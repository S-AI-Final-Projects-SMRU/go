# R63-T010: `binary-search` Contract Walkthrough & Decision Table

## Summary

This task expands learner and maintainer guidance for `exercises/practice/binary-search` around the `11` canonical cases in `exercises/practice/binary-search/.meta/tests.toml` (`0` exclusions; header anchor `# so comments can be added in a "comment" key.`):

- Clarifies Go's `SearchInts(list []int, key int) int` representation: returns the 0-based `int` index when found, or `-1` when absent (no `(int, error)` return or panic, even though generated `cases_test.go` renders canonical `err: "value not in array"` via `.meta/gen.go`).
- Documents the ascending-order precondition without adding any unrequired sorting, coercion, or extra error rules.
- Provides a complete decision table linking every canonical input condition and test case to its expected outcome, plus an explicit section on behaviors outside the contract (`unsorted slices`, `duplicate values`, `nil` vs. empty slice).

## Deliverables Added

- `exercises/practice/binary-search/.docs/hints.md` — learner-facing walkthrough covering the Go signature, ascending precondition, all `11` canonical cases mapped to a decision table, and unspecified inputs, without revealing the reference loop or modifying `.docs/instructions.md`.
- `docs/maintenance/binary-search.md` — maintainer analysis linking `.meta/tests.toml`, `.meta/gen.go`, `cases_test.go`, `binary_search_test.go`, and observed reference outcomes.
- `work/R63-T010/check.py` — automated verification script verifying `.meta/config.json` path resolution, `.meta/tests.toml` and `cases_test.go` decision-table alignment, learner stub failure, `.meta/example.go` `go test -count=1 ./...` pass (`11` cases), direct scratch reproduction of all `11` canonical rows and `3` outside-contract probes, and working-tree invariance.
- `work/R63-T010/results.json` — recorded inputs, expected vs. actual results, assertion outcomes, and tool versions.
- `work/R63-T010/README.md` — this task summary.

## Expected vs. Actual Results

Run from the repository root:

```bash
python3 work/R63-T010/check.py
```

| Check | Expected | Recorded Result |
| --- | --- | --- |
| Overall assertions | `23/23` pass (`exit 0`) | `23/23` passed (`status: "pass"`) |
| Canonical `.meta/tests.toml` | `11` entries, `0` exclusions | `11` entries, `0` exclusions |
| Decision table vs. `cases_test.go` | Exact match across all `11` rows | Matched `11/11` inputs, keys, and expected outputs |
| Unmodified learner stub (`binary_search.go`) | Non-zero exit (`panic`) | `returncode: 1`, `panic_detected: true` |
| Reference `.meta/example.go` (`go test -count=1 ./...`) | `exit 0`, `11` subtests pass (`0` failed, `0` skipped) | `plain_returncode: 0`, `executed_case_count: 11` (`TestSearchInts/*`) |
| Scratch Go probe reproduction | `11/11` canonical + `3/3` outside-contract probes match | `probe_returncode: 0`, `11/11` canonical (`0` mismatches), `unsorted_slice -> -1`, `duplicate_values -> 2`, `nil_slice -> -1` |

## Tool Versions

Recorded in `work/R63-T010/results.json`:

- Python: `3.14.7`
- Go: `go1.27.4 darwin/arm64`
- Configlet: `configlet 4.0.3`
- Git branch / base commit: `R63-T010` at `b66acde9076a566bd65fd004637432b939f09915`
