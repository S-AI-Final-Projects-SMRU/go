# `relative-distance` Test Generation & Maintenance Route

This document records the route from `exercises/practice/relative-distance/.meta/tests.toml` to `exercises/practice/relative-distance/cases_test.go`, which files are generated versus hand-maintained, and the commands that reproduce the generated files.

## Source of the Three Quoted `tests.toml` Rules

The three phrases cited in the task description:

- `- Recreate every description key/value pair`
- `- Recreate every reimplements key/value pair, where they exist in problem-specifications`
- `- Preserve any other key/value pair`

come directly from the auto-generated header comments in [`exercises/practice/relative-distance/.meta/tests.toml`](../../exercises/practice/relative-distance/.meta/tests.toml) (lines 4, 5, and 7). They document how `configlet sync` updates `tests.toml` from `exercism/problem-specifications` — they are not Jinja templates and are not test cases in `cases_test.go`. Go's track uses Go `text/template` via `.meta/gen.go` and the shared `gen` package rather than per-exercise Jinja templates.

## Route from `tests.toml` to `cases_test.go`

1. **`configlet sync` (`exercises/practice/relative-distance/.meta/tests.toml`):**
   - Reads `exercises/relative-distance/canonical-data.json` from `problem-specifications`.
   - Recreates every `description` key/value pair (and `reimplements` where present in `problem-specifications`; none exist for `relative-distance`), drops redundant `include = true`, and preserves manually added keys such as `include = false` or `comment`.
   - Currently `relative-distance/.meta/tests.toml` tracks all `7` canonical UUIDs with `0` exclusions.
2. **Track Generator Entry Point (`exercises/practice/relative-distance/.meta/gen.go` + `gen/`):**
   - `exercises/practice/relative-distance/.meta/gen.go` calls `gen.Gen("relative-distance", j, t)` with `property = "degreeOfSeparation"` and its Go `text/template` (`tmpl`).
   - `gen/gen.go` fetches `canonical-data.json` (locally from sibling `../problem-specifications` via `gen/local.go`, or remotely from GitHub via `gen/remote.go` with optional `-github_token`), reads `.meta/tests.toml` via `gen/toml.go` to collect `include = false` exclusions, filters cases via `gen/filter.go`, formats the rendered source with `go/format.Source`, and writes `cases_test.go` (plus `go.mod`).
   - `gen.casesFileUnchanged` in `gen/gen.go` ignores differences on the `// Commit: ...` header line (Go's generated provenance line; `cases_test.go` contains no wall-clock timestamp).
3. **Test Execution (`exercises/practice/relative-distance/relative_distance_test.go`):**
   - `TestDegreeOfSeparation` iterates over the generated `testCases` slice from `cases_test.go`, running `7` subtests against `DegreeOfSeparation(tc.tree, tc.personA, tc.personB)`.

## Reproduction Commands

- **Check/sync `tests.toml`, docs, and metadata with `configlet`:**
  ```bash
  ./bin/configlet sync --update -e relative-distance
  ```
- **Regenerate `cases_test.go` (and `go.mod`) for `relative-distance`:**
  ```bash
  GO111MODULE=off go run exercises/practice/relative-distance/.meta/gen.go
  ```
- **Track-wide generator & CI wrapper (`bin/run-generators`):**
  ```bash
  ./bin/run-generators <github_token>
  ```
  *(Calls `configlet info`, `configlet sync --offline --update -e <exercise>`, and `GO111MODULE=off go run <exercise>/.meta/gen.go -github_token=...`.)*

## Generated vs. Hand-Maintained Files

| File | Maintained By | Purpose |
| --- | --- | --- |
| `exercises/practice/relative-distance/cases_test.go` | **Generated** (`GO111MODULE=off go run exercises/practice/relative-distance/.meta/gen.go`) | Go `testCases` slice rendered from `canonical-data.json` filtered by `.meta/tests.toml`. |
| `exercises/practice/relative-distance/go.mod` | **Generated / Tool-managed** (`gen.Gen` and `gotools`) | Module name (`relativedistance`) and Go version (`1.27` from `gotools/config.json`). |
| `exercises/practice/relative-distance/.meta/tests.toml` | **Synced** (`configlet sync`, preserving custom keys) | Canonical UUID index (`7` cases, `0` exclusions) and sync policy header. |
| `exercises/practice/relative-distance/.docs/instructions.md` | **Synced** (`configlet sync`) | Problem instructions synced from `problem-specifications`. |
| `exercises/practice/relative-distance/.meta/gen.go` | **By hand** | Go `testCase` struct, `ExpectedDegree()` helper, and `text/template` for `cases_test.go`. |
| `exercises/practice/relative-distance/relative_distance_test.go` | **By hand** | `TestDegreeOfSeparation` and `BenchmarkDegreeOfSeparation` consuming `testCases`. |
| `exercises/practice/relative-distance/relative_distance.go` | **By hand** | Learner starter stub (left unsolved with `panic`). |
| `exercises/practice/relative-distance/.meta/example.go` | **By hand** | Maintained BFS reference implementation of `DegreeOfSeparation`. |
| `exercises/practice/relative-distance/.meta/config.json` | **By hand** (`--filepaths` synced via `configlet`) | Exercise metadata and `solution` / `test` / `example` file mappings. |

## Canonical Cases Mapped to `cases_test.go`

| UUID | Description (`tests.toml` & `cases_test.go`) | `expectedDegree` / `expectedOk` | Go Subtest (`TestDegreeOfSeparation/...`) |
| --- | --- | --- | --- |
| `4a1ded74-5d32-47fb-8ae5-321f51d06b5b` | `Direct parent-child relation` | `1`, `true` | `TestDegreeOfSeparation/Direct_parent-child_relation` |
| `30d17269-83e9-4f82-a0d7-8ef9656d8dce` | `Sibling relationship` | `1`, `true` | `TestDegreeOfSeparation/Sibling_relationship` |
| `8dffa27d-a8ab-496d-80b3-2f21c77648b5` | `Two degrees of separation, grandchild` | `2`, `true` | `TestDegreeOfSeparation/Two_degrees_of_separation,_grandchild` |
| `34e56ec1-d528-4a42-908e-020a4606ee60` | `Unrelated individuals` | `0`, `false` | `TestDegreeOfSeparation/Unrelated_individuals` |
| `93ffe989-bad2-48c4-878f-3acb1ce2611b` | `Complex graph, cousins` | `9`, `true` | `TestDegreeOfSeparation/Complex_graph,_cousins` |
| `2cc2e76b-013a-433c-9486-1dbe29bf06e5` | `Complex graph, no shortcut, far removed nephew` | `14`, `true` | `TestDegreeOfSeparation/Complex_graph,_no_shortcut,_far_removed_nephew` |
| `46c9fbcb-e464-455f-a718-049ea3c7400a` | `Complex graph, some shortcuts, cross-down and cross-up, cousins several times removed, with unrelated family tree` | `12`, `true` | `TestDegreeOfSeparation/Complex_graph,_some_shortcuts,_cross-down_and_cross-up,_cousins_several_times_removed,_with_unrelated_family_tree` |
