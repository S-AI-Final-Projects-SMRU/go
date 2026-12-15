# R63-T008: `spiral-matrix` Maintained File Map & Metadata Verification

## Summary

This task documents and verifies the metadata in `exercises/practice/spiral-matrix/.meta/config.json`:

- Parses the `files` object (`solution`, `test`, `example`, optional `editor`) strictly from JSON without heuristic filename search.
- Resolves each declared path strictly inside `exercises/practice/spiral-matrix`, rejecting parent traversal (`..`), absolute paths, symlink escapes, and missing files.
- Explains how Exercism's Docker runner (`bin/verify-exercises-in-docker`), track CI script (`bin/run-tests`), and Go's test compiler locate generated `cases_test.go` and `.meta/example.go`.
- Confirms `exercises/practice/spiral-matrix/.meta/config.json` has zero mismatches and keeps all exercise files untouched.

## Deliverables Added

- `tools/course_checks/r63-t008.py` — reusable metadata path/configuration checker (`validate_exercise_metadata`, rejecting `..`, escapes, and missing declared files).
- `docs/maintenance/spiral-matrix.md` — exercise-specific file-role map, generated vs. hand-maintained artifact distinction, runner resolution explanation, and reproducible validation commands.
- `work/R63-T008/check.py` — full verification suite (real config pass, 3 invalid metadata fixtures + editor/symlink escape guards, `.meta/tests.toml` alignment, stub failure, reference `go test -count=1 ./...` pass, clean working tree check).
- `work/R63-T008/results.json` — recorded inputs, expected vs. actual results, assertion outcomes, and tool versions.
- `work/R63-T008/README.md` — this task summary.

## Expected vs. Actual Results

Run from the repository root:

```bash
python3 tools/course_checks/r63-t008.py
python3 work/R63-T008/check.py
```

| Check | Expected | Recorded Result |
| --- | --- | --- |
| Overall assertions (`work/R63-T008/check.py`) | `25/25` pass (`exit 0`) | `25/25` passed (`status: "pass"`) |
| Real metadata (`tools/course_checks/r63-t008.py`) | `exit 0`, resolves `spiral_matrix.go`, `spiral_matrix_test.go`, `cases_test.go`, `.meta/example.go`, `editor=[]` | Passed (`exit 0`), all declared paths verified inside `spiral-matrix` |
| Invalid fixture: missing reference | Non-zero exit (`missing_declared_file`, `role=example`) | Passed rejection check (`cli_returncode=1`, `missing_declared_file`) |
| Invalid fixture: missing test | Non-zero exit (`missing_declared_file`, `role=test`) | Passed rejection check (`cli_returncode=1`, `missing_declared_file`) |
| Invalid fixture: outside-exercise path (`../outside.go`) | Non-zero exit (`parent_traversal`, `role=solution`) | Passed rejection check (`cli_returncode=1`, `parent_traversal`) |
| Canonical `.meta/tests.toml` | `6` entries, `0` exclusions | `6` entries, `0` exclusions |
| Unmodified learner stub (`spiral_matrix.go`) | Non-zero exit (`panic`) | `returncode: 1`, `panic_detected: true` |
| Reference `.meta/example.go` (`go test -count=1 ./...`) | `exit 0`, `6` subtests pass (`0` failed, `0` skipped) | `plain_returncode: 0`, `executed_case_count: 6` (`TestSpiralMatrix/*`) |

## Tool Versions

Recorded in `work/R63-T008/results.json`:

- Python: `3.14.7`
- Go: `go1.27.4 darwin/arm64`
- Configlet: `configlet 4.0.3`
- Git branch / base commit: `R63-T008` at `b66acde9076a566bd65fd004637432b939f09915`
