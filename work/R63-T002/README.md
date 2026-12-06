# R63-T002: `relative-distance` Test Generation Audit

## Goal
Document and verify the route from [`exercises/practice/relative-distance/.meta/tests.toml`](../../exercises/practice/relative-distance/.meta/tests.toml) to [`exercises/practice/relative-distance/cases_test.go`](../../exercises/practice/relative-distance/cases_test.go), anchor the verification on the three `tests.toml` sync rules (`description`, `reimplements`, and preserving other keys), confirm two independent regenerations agree without silently dropping cases, and verify both the untouched learner stub and the reference solution.

## Summary of Findings
- **Source of the 3 named rules:** The phrases `- Recreate every description key/value pair`, `- Recreate every reimplements key/value pair, where they exist in problem-specifications`, and `- Preserve any other key/value pair` are lines 4, 5, and 7 of [`exercises/practice/relative-distance/.meta/tests.toml`](../../exercises/practice/relative-distance/.meta/tests.toml), describing `configlet sync` behavior (not test cases in `cases_test.go`).
- **Generator route (no Jinja):** Go uses a Go `text/template` in [`exercises/practice/relative-distance/.meta/gen.go`](../../exercises/practice/relative-distance/.meta/gen.go) together with [`gen/gen.go`](../../gen/gen.go) (`gen/toml.go`, `gen/filter.go`, `gen/local.go`, `gen/remote.go`), formatted by `go/format.Source`.
- **Maintenance doc:** Created [`docs/maintenance/relative-distance.md`](../../docs/maintenance/relative-distance.md) documenting the route, the source of the three `tests.toml` rules, the reproduction commands (`configlet sync` and `GO111MODULE=off go run exercises/practice/relative-distance/.meta/gen.go`), and generated vs. hand-maintained file ownership.
- **Two fresh regenerations:** Running `GO111MODULE=off go run exercises/practice/relative-distance/.meta/gen.go` in two separate temporary copies against [`work/R63-T002/inputs/canonical-data.json`](./inputs/canonical-data.json) produced identical `cases_test.go` outputs and matched the repository's `cases_test.go` with `0` differences after normalizing only the `// Commit: ...` provenance header line (no wall-clock timestamp exists in `cases_test.go`, and all `7` canonical cases are present).
- **Stub and reference tests:** Running `go test -count=1 ./...` in a temporary copy failed non-zero on the unmodified learner stub (`rc=1`, unimplemented panic) and passed all `7` cases (`1` top-level `TestDegreeOfSeparation`, `7` subtests, `0` failed, `0` skipped) when `.meta/example.go` was substituted only inside the scratch copy.

## Inputs, Expected vs. Actual Results

| Check | Expected | Actual | Result |
| --- | --- | --- | --- |
| Paths resolved from `.meta/config.json` | `relative_distance.go`, `relative_distance_test.go`, `cases_test.go`, `.meta/example.go` | All resolved and present | Pass |
| `tests.toml` vs. `canonical-data.json` | `7` cases, `0` exclusions, matching `description`/`reimplements`, rules header intact | `7` cases, `0` exclusions, `0` mismatches, rules header intact | Pass |
| `docs/maintenance/relative-distance.md` | Exists, identifies `tests.toml` anchor source, reproduction commands, and file ownership | All verified | Pass |
| Two temp regenerations (`gen.go`) | Both exit `0`, identical to each other & repo `cases_test.go` after `// Commit:` normalization, `0` dropped cases | Both exit `0`, `0` diff lines, `0` dropped cases | Pass |
| `gen/` package tests | `GO111MODULE=off go test -count=1 ./...` exits `0` | Exit `0` (`ok`) | Pass |
| Unmodified learner stub `go test` | Non-zero exit (`Please implement the DegreeOfSeparation function`) | Exit `1`, panic detected | Pass |
| Reference `.meta/example.go` `go test` | Exit `0`, `1` top-level test, `7` subtests (`> 0`), `0` failed, `0` skipped | Exit `0`, `TestDegreeOfSeparation`, `7` subtests, `0` failed, `0` skipped | Pass |
| Working tree under `relative-distance/` | Unchanged during check & clean in git | Unchanged & clean | Pass |
| Total deterministic assertions (Mac & CI) | `33` passed, `0` failed | `33` passed, `0` failed | Pass |

Full structured output is saved in [`work/R63-T002/results.json`](./results.json), canonical input snapshot in [`work/R63-T002/inputs/canonical-data.json`](./inputs/canonical-data.json), and reproducible checks in [`work/R63-T002/check.py`](./check.py).

## Tool Versions
- **Python:** `3.14.7 (v3.14.7:823f0323ee6, Aug  5 2026, 07:07:01) [Clang 21.0.0 (clang-2100.1.1.101)]`
- **Go:** `go version go1.27.4 darwin/arm64`
- **Configlet:** `4.0.3`
- **Git branch / commit:** `R63-T002` (`b66acde9076a566bd65fd004637432b939f09915`)
