# R63-T001: `beer-song` Canonical Test Case Audit

## Goal
Review the 8 canonical test case entries in [`exercises/practice/beer-song/.meta/tests.toml`](../../exercises/practice/beer-song/.meta/tests.toml) (including 0 exclusions), document the rationale for the three selected UUIDs in `tests.toml` and [`docs/maintenance/beer-song.md`](../../docs/maintenance/beer-song.md) against the maintained Go reference and existing test suite, and verify both the untouched learner stub and the reference solution without modifying learner solution files or `include` settings.

## Summary of Findings
- **Canonical entries in `tests.toml`:** `8` total, `0` excluded (`include = false`), with `comment` keys added for `5a02fd08-d336-4607-8006-246fe6fa9fb0`, `77299ca6-545e-4217-a9cc-606b342e0187`, and `102cbca0-b197-40fd-b548-e99609b06428`.
- **Maintenance doc:** Created [`docs/maintenance/beer-song.md`](../../docs/maintenance/beer-song.md) mapping each UUID to its Go test and reference behavior.
- **Contract note:** `exercises/practice/beer-song` has no `.meta/gen.go` generator and uses handwritten Go functions (`Song() string`, `Verses(start, stop int) (string, error)`, `Verse(n int) (string, error)`) rather than the canonical `recite(startBottles, takeDown)` signature. All `include` values in `tests.toml` remain unchanged.
- **Verification run:** `python3 work/R63-T001/check.py` copied `exercises/practice/beer-song` (including dotfiles) into a temporary directory, confirmed `go test -count=1 ./...` fails non-zero on the unmodified learner stub (`rc=1`), then substituted `.meta/example.go` into `beer_song.go` inside that temporary copy only and ran `go test -count=1 ./...` and `go test -json -count=1 ./...` — all **40/40** assertions passed across macOS and CI (`3` top-level tests, `11` subtests, `0` failures, `0` skipped), and learner/test/example files remained unmodified.

## UUID Rationales

| UUID | Canonical Description & Input | `tests.toml` Status | Go Test Mapping | Go Reference Behavior (`.meta/example.go`) |
| --- | --- | --- | --- | --- |
| `5a02fd08-d336-4607-8006-246fe6fa9fb0` | `"first generic verse"` (`startBottles: 99, takeDown: 1`) | Included (not excluded) | `TestBottlesVerse/a_typical_verse` checks generic plural behavior at `Verse(8)`, while `TestEntireSong` exercises verse `99` via `Song()` / `Verses(99, 0)`. | `Song()` calls `Verses(99, 0)`, which loops `for i := start; i >= stop; i--` calling `Verse(i)`. For `n = 99` (and `n = 8`), `Verse(n)` uses the `default:` `fmt.Sprintf` branch for plural bottles (`n` -> `n-1`). |
| `77299ca6-545e-4217-a9cc-606b342e0187` | `"last generic verse"` (`startBottles: 3, takeDown: 1`) | Included (not excluded) | Directly tested by `TestBottlesVerse/another_typical_verse` (`verse = 3`, `expectedVerse = verse3`). | `Verse(3)` takes the `default:` `fmt.Sprintf` branch (since `n > 2`), producing plural `"3 bottles"` and `"2 bottles"`. |
| `102cbca0-b197-40fd-b548-e99609b06428` | `"verse with 2 bottles"` (`startBottles: 2, takeDown: 1`) | Included (not excluded) | Directly tested by `TestBottlesVerse/verse_2` (`verse = 2`, `expectedVerse = verse2`). | `Verse(2)` takes the dedicated `case n == 2:` branch to switch the second line from plural `"bottles"` to singular `"1 bottle"`. |

## Inputs, Expected vs. Actual Results

| Check | Expected | Actual | Result |
| --- | --- | --- | --- |
| Paths resolved from `.meta/config.json` | `beer_song.go`, `beer_song_test.go`, `.meta/example.go` | `beer_song.go`, `beer_song_test.go`, `.meta/example.go` | Pass |
| `tests.toml` canonical entries & comments | `8` entries, `0` exclusions, `comment` keys on 3 target UUIDs | `8` entries, `0` exclusions, all 3 `comment` keys verified | Pass |
| `docs/maintenance/beer-song.md` | exists and maps all 3 target UUIDs to Go tests | exists and maps all 3 target UUIDs (plus full 8-UUID table) | Pass |
| Unmodified stub `go test -count=1 ./...` | non-zero exit with unimplemented stub panic | exit `1` (`Please implement the` detected) | Pass |
| Reference `go test -count=1 ./...` (temp copy) | exit `0` (`ok beer`) | exit `0` (`ok  	beer`, see `results.json`) | Pass |
| `go test -json -count=1 ./...` counts | `3` top-level tests, `11` subtests, `0` failed, `0` skipped | `3` top-level (`TestBottlesVerse`, `TestSeveralVerses`, `TestEntireSong`), `11` subtests, `0` failed, `0` skipped | Pass |
| Learner & test files unchanged | `beer_song.go`, `beer_song_test.go`, `.meta/example.go` clean; `exercises/practice/beer-song` SHA-256 unchanged during check | clean and unchanged | Pass |
| Total deterministic assertions (Mac & CI) | `40` passed, `0` failed | `40` passed, `0` failed | Pass |

Full structured output is recorded in [`work/R63-T001/results.json`](./results.json), and reproducible check code is in [`work/R63-T001/check.py`](./check.py).

## Tool Versions
- **Python:** `3.14.7 (v3.14.7:823f0323ee6, Aug  5 2026, 07:07:01) [Clang 21.0.0 (clang-2100.1.1.101)]`
- **Go:** `go version go1.27.4 darwin/arm64`
- **Configlet:** `4.0.3`
- **Git branch / commit:** `R63-T001` (`705305e983dbb26b16dbf26c34b3da20949dda75`)
