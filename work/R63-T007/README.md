# R63-T007: `series` Language Construct Study (`rune` vs. `byte` handling)

## Summary

This task examines `zero values`, `rune versus byte handling`, and `slice aliasing` against `exercises/practice/series/.meta/example.go`, selects **rune versus byte handling (`len(s)` and `s[i:n]` / `s[:n]` on UTF-8 bytes)** as the construct driving the reference implementation, and documents it with a working ASCII micro-example (`"49142"`) and a contrasting multi-byte UTF-8 pitfall (`"①②③"`).

Learner solution files (`exercises/practice/series/series.go`), test files (`series_test.go`, `first_test.go`, `asktoomuch_test.go`, `cases_test.go`), `.meta/example.go`, and `.meta/tests.toml` are kept unmodified.

## Files Added

- `exercises/practice/series/.docs/hints.md` — learner-facing hint explaining byte indexing (`len(s)`, `s[i:n]`) vs. rune conversion (`[]rune(u)`), the `"49142"` vs. `"①②③"` micro-examples, and bounds/zero-value behavior without revealing the solution loop.
- `docs/maintenance/series.md` — maintainer documentation covering `tests.toml` (`11` entries, `0` exclusions), test structure (`17` default subtests across `TestUnsafeFirst` and `TestAll`, plus build-tagged `asktoomuch_test.go` and `first_test.go`), evaluation of the three candidate Go constructs, and micro-example outputs.
- `work/R63-T007/check.py` — standalone Python 3 verification script resolving paths from `.meta/config.json`, running Go tests and micro-examples in temporary copies, verifying hint agreement, and saving `work/R63-T007/results.json`.
- `work/R63-T007/results.json` — recorded inputs, expected vs. actual outputs, subtest counts, and tool versions.
- `work/R63-T007/README.md` — this task summary.

## Expected vs. Actual Results

Run `python3 work/R63-T007/check.py` from the repository root:

| Check | Expected | Recorded Result |
| --- | --- | --- |
| Overall assertions | `29/29` pass (`exit 0`) | `29/29` passed (`status: "pass"`) |
| `tests.toml` canonical entries | `11` entries, `0` exclusions | `11` entries, `0` exclusions |
| Unmodified learner stub (`series.go`) | Non-zero exit (`panic`) | `stub_returncode: 1`, `stub_panic_detected: true` |
| Reference `.meta/example.go` (`go test -count=1 ./...`) | `exit 0`, all `17` subtests pass (`0` failed, `0` skipped) | `plain_returncode: 0`, `executed_case_count: 17` (`TestUnsafeFirst` `6` + `TestAll` `11`) |
| ASCII micro-example (`"49142"`) | `5 491 true` | `5 491 true` |
| Multi-byte UTF-8 pitfall (`"①②③"` bytes vs. runes) | `9 "\xe2\x91" false` and `3 ①② true` | `9 "\xe2\x91" false` and `3 ①② true` |
| Hint sync (`exercises/practice/series/.docs/hints.md`) | Exact match with Go micro-example output | Matched (`["5 491 true", "9 \"\\xe2\\x91\" false", "3 ①② true"]`) |

## Tool Versions

Recorded in `work/R63-T007/results.json`:

- Python: `3.14.7`
- Go: `go1.27.4 darwin/arm64`
- Configlet: `4.0.3`
- Git branch / base commit: `R63-T007` at `b66acde9076a566bd65fd004637432b939f09915`
