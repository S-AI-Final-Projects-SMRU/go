# `dnd-character` Reference Cost & Fixed-Domain Analysis

## Canonical Baseline (`tests.toml`)
The three anchor phrases cited in the task description:

- `- Recreate every description key/value pair`
- `- Recreate every reimplements key/value pair, where they exist in problem-specifications`
- `- Preserve any other key/value pair`

come from the header comment of [`exercises/practice/dnd-character/.meta/tests.toml`](../../exercises/practice/dnd-character/.meta/tests.toml) (lines 4, 5, and 7) documenting `configlet sync`. `tests.toml` contains `20` canonical entries (`1` excluded: `2ca77b9b-c099-46c3-a02c-0d0f68ffa0fe`; `1` `reimplements`: `dca2b2ec-f729-4551-84b9-078876bb4808` → `2ca77b9b-c099-46c3-a02c-0d0f68ffa0fe`; `19` enabled entries).

The test suite in [`exercises/practice/dnd-character/dnd_character_test.go`](../../exercises/practice/dnd-character/dnd_character_test.go) executes `19` passing test events (`3` top-level tests: `TestModifier` with `16` subtests for scores `3..18`, `TestAbility` with `1000` random draws, and `TestGenerateCharacter` with `1000` random character draws).

## Supported Domain Scales (Fixed-Size Domain)
`dnd-character` has a **strictly fixed-bound domain** rather than an unbounded input size `N`. The three valid domain units are:
1. **`Modifier(score)`** — `1` scalar ability score in `[3, 18]` (`0` die rolls).
2. **`Ability()`** — `1` ability generation (`4` d6 rolls via `RollDice()`, drop lowest, sum remaining `3`).
3. **`GenerateCharacter()`** — `1` full character (`6` `Ability()` calls = `24` d6 rolls + `1` `Modifier(Constitution)` call for `Hitpoints`).

## Fixed-Domain Branch & Operation Table

| Domain Unit | Size Metric | Loops / Branches | Executed Operations | Time / Space Bound |
| --- | --- | --- | --- | --- |
| `Modifier(score)` (`[3, 18]`) | `1` scalar score (`0` rolls) | `0` loops, `0` branches | `1` subtraction (`score - 10`), `1` float64 division (`/ 2.0`), `1` `math.Floor`, `1` `int` cast | `O(1)` time, `O(1)` space (`0` allocs) |
| `Ability()` | `4` dice → sum top `3` | `1` fixed `4`-step loop (`for range 4`) | `4` `RollDice()` (`rand.Intn(6)+1`), `4` `append`s, `4` additions, `1` `slices.Min` scan (`3` comparisons), `1` subtraction | `O(1)` time, `O(1)` bounded space (`4`-int slice) |
| `GenerateCharacter()` | `6` abilities = `24` dice + `1` modifier | `6` sequential `Ability()` calls (`24` rolls total) | `24` `RollDice()` calls, `24` `append`s, `6` `slices.Min` scans (`18` comparisons), `1` `Modifier` call, `1` addition (`10 + mod`) | `O(1)` time, `O(1)` space (`7`-field struct + `6` temporary `4`-int slices) |

## Measured Operations & Timings (5 Repetitions, Correctness First)
Correctness (`go test -count=1 ./...`) is asserted before any timing runs. Holding the valid specification inputs and environment constant across `5` repetitions (`go test -run=^$ -bench=^BenchmarkDomain(Modifier|Ability|Character)$ -benchmem -benchtime=50ms -count=5 ./...`) on Go `1.27.4` (`darwin/arm64`) yielded:

| Domain Unit | Measured Specification Input | Repetitions | Median `ns/op` | Median `B/op` | Median `allocs/op` |
| --- | --- | --- | --- | --- | --- |
| `BenchmarkDomainModifier` | Cycles `modifierTests` (`score` in `[3, 18]`) | `5` | `0.23` ns/op | `0` B/op | `0` allocs/op |
| `BenchmarkDomainAbility` | `Ability()` (`4` d6 rolls) | `5` | `31.7` ns/op | `32` B/op | `1` alloc/op |
| `BenchmarkDomainCharacter` | `GenerateCharacter()` (`6` abilities = `24` d6 rolls + `Hitpoints`) | `5` | `194.8` ns/op | `192` B/op | `6` allocs/op |

### Separating Algorithm Work from Startup & Compilation Time
- **In-process algorithm cost:** `0.23 ns` (`Modifier`), `31.7 ns` (`Ability`), and `194.8 ns` (`GenerateCharacter`) measured inside Go's `testing.B` loop after compilation (`GenerateCharacter` scales linearly across the fixed `6` abilities: `6 × 31.7 ns ≈ 190 ns`, `6 × 32 B = 192 B`, `6 × 1 = 6` allocs).
- **Compilation & process-startup time:** External wall time for `go test -count=1 ./...` was `0.168 s` while internal test execution took `0.034 s`; the full `15`-run benchmark command took `1.197 s` wall time (mostly `go` compilation + binary startup, not algorithm cost).

## Limits of the Conclusion
- **Fixed-bound domain:** Because specification inputs are fixed (`score ∈ [3, 18]`, `4` dice per ability, `6` abilities per character), there is no asymptotic `N → ∞` regime; inventing a huge synthetic loop does not change `O(1)` per-call work.
- **Environment & PRNG dependence:** Absolute `ns/op` depends on Go `1.27.4` (`darwin/arm64`), global `math/rand` synchronization, and heap escape of the `scores` slice in `Ability()`.
- **No unmeasured speedup claim:** No alternative implementation was benchmarked here, so no speedup is claimed.
