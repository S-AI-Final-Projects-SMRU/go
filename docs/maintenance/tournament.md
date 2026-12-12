# `tournament` Reference Readability & Baseline Verification

## Behavioral Baseline (`tests.toml` & Test Cases)
The three anchor phrases cited in the task description:

- `- Recreate every description key/value pair`
- `- Recreate every reimplements key/value pair, where they exist in problem-specifications`
- `- Preserve any other key/value pair`

come from the header comment of [`exercises/practice/tournament/.meta/tests.toml`](../../exercises/practice/tournament/.meta/tests.toml) (lines 4, 5, and 7) documenting `configlet sync`. All `12` canonical entries are enabled (`0` exclusions), and [`exercises/practice/tournament/tournament_test.go`](../../exercises/practice/tournament/tournament_test.go) runs `17` subtests total:
- `TestTallyCanonical`: `12` cases from `cases_test.go`
- `TestTallyExtra`: `1` case (`ignore comments and newlines`)
- `TestTallyError`: `4` invalid-record/outcome cases

## Local State Trace
In [`exercises/practice/tournament/.meta/example.go`](../../exercises/practice/tournament/.meta/example.go), `Tally(r io.Reader, w io.Writer) error` flows through three stages:
1. `readInput(r)` parses `;`-delimited records (`#` comments, 3 fields required), mapping `"win"`/`"loss"`/`"draw"` into symmetric `[2]outcome` pairs on `inputEntry`.
2. `tallyEntries(entries)` folds each `inputEntry` into `standingsByTeam` (`map[string]teamResult`), incrementing `wins`, `draws`, or `losses` for each team.
3. `report(w, standingsByTeam)` builds a `standings` slice, sorts by `points()` descending, `wins` descending, and `team` alphabetically, then formats `Team | MP | W | D | L | P`.

## Concrete Readability Improvement
- **Derived `played()` and `points()` calculations:** Replaced stored `played` and `points` fields on `teamResult` (which previously had to be manually kept in sync alongside `wins`, `draws`, and `losses` in `tallyEntries`) with `(teamResult).played()` and `(teamResult).points()` using named constants `pointsForWin = 3` and `pointsForDraw = 1`. This guarantees `MP = W + D + L` and `P = 3*W + D` by construction and makes the scoring contract immediately visible.
- **Disambiguated local state names:** Renamed `outcome` (which shadowed `type outcome int`) to `teamOutcome`, and renamed `entries`/`resultMap` in `report` (which overloaded `entries []inputEntry`) to `standings`/`standingsByTeam`/`teamStats`.
- **Preserved contract:** Public signature `Tally(r io.Reader, w io.Writer) error`, sorting order, error messages, stdlib-only imports, and outputs across all `17` enabled test cases are unchanged.

## Verification Command
```bash
python3 work/R63-T004/check.py
```
