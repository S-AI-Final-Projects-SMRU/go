# R63-T005: `dnd-character` Complexity & Invariant Study

## Goal
Document and verify the fixed-domain complexity and operation bounds of [`exercises/practice/dnd-character/.meta/example.go`](../../exercises/practice/dnd-character/.meta/example.go), annotate the reference functions with precise `O(1)` complexity/invariant comments without changing learner files (`dnd_character.go`) or behavior, and record both operation counts and 5-repetition median timings on specification-valid inputs.

## Summary of Findings
- **Canonical baseline (`tests.toml`):** `20` canonical entries (`1` excluded: `2ca77b9b-c099-46c3-a02c-0d0f68ffa0fe`; `1` `reimplements`: `dca2b2ec-f729-4551-84b9-078876bb4808` → `2ca77b9b...`; `19` enabled entries). Header lines 4, 5, and 7 contain the three sync anchor phrases.
- **Fixed-domain cost:** `Modifier(score)` (`[3, 18]`, `0` rolls), `Ability()` (`4` d6 rolls, `slices.Min` over `4` ints), and `GenerateCharacter()` (`6` abilities = `24` d6 rolls + `1` `Modifier` call) are all strictly **`O(1)` time** and **`O(1)` space**.
- **Reference annotation & maintenance doc:** Added `O(1)` complexity/invariant comments in [`exercises/practice/dnd-character/.meta/example.go`](../../exercises/practice/dnd-character/.meta/example.go) (`gofmt` clean) and documented supported domain scales, branch/operation counts, 5-repetition medians, compilation/startup separation, and conclusion limits in [`docs/maintenance/dnd-character.md`](../../docs/maintenance/dnd-character.md).
- **Correctness before timing:** In a temporary copy, the unmodified learner stub failed non-zero (`rc=1`, panic detected), and the reference passed all `19` executed cases (`TestModifier` `16` subtests, `TestAbility`, `TestGenerateCharacter`, `0` failed, `0` skipped) before benchmark measurements ran.

## Inputs, Expected vs. Actual Results

| Check | Expected | Actual | Result |
| --- | --- | --- | --- |
| Paths resolved from `.meta/config.json` | `dnd_character.go`, `dnd_character_test.go`, `cases_test.go`, `.meta/example.go` | All resolved and present | Pass |
| `tests.toml` counts & `reimplements` | `20` entries, `1` exclusion (`2ca77b9b...`), `1` `reimplements` (`dca2b2ec...`), anchors intact | Exact match | Pass |
| `.meta/example.go` comments & `gofmt` | Complexity/invariant comments added; `gofmt -l` empty | Verified & `gofmt` clean | Pass |
| `docs/maintenance/dnd-character.md` | Exists, documents domain scales, medians, startup separation, and limits | Verified | Pass |
| Unmodified learner stub `go test` | Non-zero exit (`Please implement the Modifier() function`) | Exit `1`, panic detected | Pass |
| Reference correctness (temp copy) | Exit `0`, `3` top-level tests, `16` subtests (`19` executed `> 0`), `0` failed/skipped | Exit `0`, `19` executed, `0` failed/skipped | Pass |
| 5-repetition domain benchmarks (`[3,18]`, `4` dice, `24` dice) | Exit `0`, `5` samples per scale, all `median_ns_per_op > 0` | Exit `0`, `5` samples each (`0.23` / `31.7` / `194.8` ns/op; see `results.json`) | Pass |
| Learner, tests & `tests.toml` unchanged | Clean in git; `dnd-character/` unchanged during check | Clean & unchanged | Pass |
| Total deterministic assertions (Mac & CI) | `29` passed, `0` failed | `29` passed, `0` failed | Pass |

Full structured output (including all 5 samples per benchmark, operation table, and startup vs. algorithm timing breakdown) is saved in [`work/R63-T005/results.json`](./results.json) and check script in [`work/R63-T005/check.py`](./check.py).

## Tool Versions
- **Python:** `3.14.7 (v3.14.7:823f0323ee6, Aug  5 2026, 07:07:01) [Clang 21.0.0 (clang-2100.1.1.101)]`
- **Go:** `go version go1.27.4 darwin/arm64`
- **Configlet:** `4.0.3`
- **Git branch / commit:** `R63-T005` (`b66acde9076a566bd65fd004637432b939f09915`)
