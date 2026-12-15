# `spiral-matrix` Maintained File-Role Map & Metadata Verification

## Metadata Baseline (`.meta/config.json`)

[`exercises/practice/spiral-matrix/.meta/config.json`](../../exercises/practice/spiral-matrix/.meta/config.json) defines the exercise's authoritative `files` object. All paths are declared relative to `exercises/practice/spiral-matrix` and resolve strictly inside that directory (no parent traversal, no missing files, and no mismatches requiring edits to `.meta/config.json`):

| Role in `.meta/config.json` | Declared Path(s) | Exercise-Relative Resolved Path | Artifact Kind | Notes |
| --- | --- | --- | --- | --- |
| `files.solution` | `["spiral_matrix.go"]` | [`exercises/practice/spiral-matrix/spiral_matrix.go`](../../exercises/practice/spiral-matrix/spiral_matrix.go) | Hand-maintained learner stub | Defines `SpiralMatrix(size int) [][]int` with an unimplemented `panic(...)`; replaced by CI/runner in temporary copies. |
| `files.test` | `["spiral_matrix_test.go", "cases_test.go"]` | [`exercises/practice/spiral-matrix/spiral_matrix_test.go`](../../exercises/practice/spiral-matrix/spiral_matrix_test.go) | Hand-maintained Go test suite | Runs `TestSpiralMatrix` (`6` table-driven subtests over `testCases`) and `BenchmarkSpiralMatrix`. |
| `files.test` *(cont.)* | *(see above)* | [`exercises/practice/spiral-matrix/cases_test.go`](../../exercises/practice/spiral-matrix/cases_test.go) | **Generated** Go test data | Generated from canonical data via `.meta/gen.go` + [`gen/gen.go`](../../gen/gen.go); defines `var testCases` (`6` cases matching `.meta/tests.toml`). |
| `files.example` | `[".meta/example.go"]` | [`exercises/practice/spiral-matrix/.meta/example.go`](../../exercises/practice/spiral-matrix/.meta/example.go) | Hand-maintained reference solution | Reference `SpiralMatrix` implementation hidden from `exercism download` (inside `.meta/`). |
| `files.editor` | *(omitted)* | `[]` *(none declared)* | Optional read-only helper role | `spiral-matrix` has no extra editor files; when present in `.meta/config.json`, entries must also resolve inside `exercises/practice/spiral-matrix`. |

### Additional Files in `exercises/practice/spiral-matrix` (Outside `files`)

| File | Artifact Kind | Role |
| --- | --- | --- |
| [`exercises/practice/spiral-matrix/go.mod`](../../exercises/practice/spiral-matrix/go.mod) | **Generated** (`gen.Gen` / `gotools`) | Declares `module spiralmatrix` and `go 1.27`. |
| [`exercises/practice/spiral-matrix/.meta/gen.go`](../../exercises/practice/spiral-matrix/.meta/gen.go) | Hand-maintained generator | Invokes `gen.Gen("spiral-matrix", ...)` to render `cases_test.go` and update `go.mod`. |
| [`exercises/practice/spiral-matrix/.meta/tests.toml`](../../exercises/practice/spiral-matrix/.meta/tests.toml) | **`configlet`-maintained** (`sync`) | Lists the `6` canonical UUIDs (`empty spiral`, `trivial spiral`, `spiral of size 2`..`5`), with `0` exclusions. |
| [`exercises/practice/spiral-matrix/.docs/instructions.md`](../../exercises/practice/spiral-matrix/.docs/instructions.md), [`introduction.md`](../../exercises/practice/spiral-matrix/.docs/introduction.md) | **`configlet`-synced** docs | Track-synced prose from `exercism/problem-specifications`. |

## How Runners Locate `cases_test.go` and `.meta/example.go`

1. **Docker test runner wrapper ([`bin/verify-exercises-in-docker`](../../bin/verify-exercises-in-docker)):**
   - Parses `.meta/config.json` with `jq`: `solution` reads `.files.solution[0]` (`spiral_matrix.go`) and `example` reads `.files|(.example//.exemplar)[0]` (`.meta/example.go`).
   - Copies the exercise directory (including dotfiles) to a temporary directory, copies `.meta/example.go` over `spiral_matrix.go`, and invokes the test runner on that scratch directory.
2. **Track CI test script ([`bin/run-tests`](../../bin/run-tests)) & Go test compilation:**
   - Computes stub name `spiral_matrix` from slug `spiral-matrix`, checks `.meta/example.go` (or `.meta/exemplar.go`), copies `*.go` (`spiral_matrix.go`, `spiral_matrix_test.go`, `cases_test.go`) and `go.mod` into `tmp/practice/spiral_matrix`, overwrites `spiral_matrix.go` with `.meta/example.go` (except in `test-stubs` mode), and runs `go test`.
   - Go discovers `cases_test.go` automatically because it ends in `_test.go` and belongs to `package spiralmatrix` inside the exercise directory (`spiral_matrix_test.go` references `testCases` declared in `cases_test.go`). Declaring both files in `files.test` ensures `exercism` CLI downloads both test files and `configlet sync` / `configlet lint` verify they exist.
   - Because `.meta/` starts with `.`, `go test ./...` skips `.meta/example.go` in the working tree; it is executed only when a runner explicitly resolves and copies it over `spiral_matrix.go` in a temporary directory.

## Reproducible Validation Commands

```bash
# Validate .meta/config.json files mappings (no heuristic globbing, rejects '..' / escapes)
python3 tools/course_checks/r63-t008.py

# Run full verification suite (real metadata, 3 invalid metadata fixtures, stub failure, reference go test)
python3 work/R63-T008/check.py

# Track configlet checks
./bin/configlet sync -e spiral-matrix --offline
./bin/configlet lint
```
