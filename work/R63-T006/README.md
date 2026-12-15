# R63-T006: `parallel-letter-frequency` Implementation Comparison

## Goal
Compare the reference concurrency technique in [`exercises/practice/parallel-letter-frequency/.meta/example.go`](../../exercises/practice/parallel-letter-frequency/.meta/example.go) against one independently written alternative ([`work/R63-T006/inputs/alternative.go`](./inputs/alternative.go)) across all `13` enabled canonical cases (specifically `"large texts"` containing `s the result of forty years underground! Allow me to indulge my fancy. You see, gentlemen, reason is an excellent thing,\nthere`), while keeping the learner stub (`parallel_letter_frequency.go`) unsolved.

## Summary of Findings
- **Reference technique (`.meta/example.go`):** Spawns `1` goroutine per input text + `1` closer goroutine, sending each per-text `FreqMap` over a `10`-buffered `chan FreqMap` synchronized by `sync.WaitGroup`, with `strings.ToLower(text)`.
- **Alternative technique (`work/R63-T006/inputs/alternative.go`):** Uses a `runtime.GOMAXPROCS(0)`-bounded worker pool pulling text indices via `atomic.Int64`, accumulating into `<= GOMAXPROCS` reused per-worker `FreqMap`s in a pre-sized slice (`locals`), folding runes with `unicode.ToLower`, and merging once after `wg.Wait()` (no channels or closer goroutine).
- **Trade-offs & clarity:**
  - The reference is clearer when `len(texts)` is small and strings are large (`"large texts"`), directly matching fan-out/fan-in with minimal coordination code.
  - The alternative eliminates per-text goroutines, `FreqMap` allocations, channel sends, and `strings.ToLower` copies — reducing benchmark memory/allocations on `BenchmarkConcurrentFrequency` (`~39.5 KB/op`, `364` allocs down to `~9.2 KB/op`, `68` allocs; see [`results.json`](./results.json)) at the cost of worker-clamping and atomic index dispatch boilerplate.
- **Docs & hints:** Created [`docs/maintenance/parallel-letter-frequency.md`](../../docs/maintenance/parallel-letter-frequency.md) and [`exercises/practice/parallel-letter-frequency/.docs/hints.md`](../../exercises/practice/parallel-letter-frequency/.docs/hints.md) with the worked example (`large texts` vs `many small texts`) and justified trade-off without leaking a full solution listing.

## Inputs, Expected vs. Actual Results

| Check | Expected | Actual | Result |
| --- | --- | --- | --- |
| Paths resolved from `.meta/config.json` | `parallel_letter_frequency.go`, `parallel_letter_frequency_test.go`, `cases_test.go`, `.meta/example.go` | All resolved and present | Pass |
| `tests.toml` & named excerpt | `13` entries, `0` exclusions; `forty years underground...` present in `cases_test.go` | `13` entries, `0` exclusions, excerpt present | Pass |
| Distinct alternative & `gofmt` | Uses `GOMAXPROCS` + `atomic.Int64` + `unicode.ToLower`, no `chan FreqMap`, `gofmt` clean | Distinct & `gofmt` clean | Pass |
| `hints.md` & maintenance doc | Worked example + trade-off, no solution leak | Verified | Pass |
| Unmodified learner stub `go test` | Non-zero exit (`Implement the ConcurrentFrequency function`) | Exit `1`, panic detected | Pass |
| Reference & alternative `go test` (`-race` on alt) | Exit `0`, `1` top-level `TestCalculateFrequencies`, `13` subtests (`> 0`), `large_texts` pass | Both exit `0`, `13/13` subtests pass (`-race` exit `0`) | Pass |
| Output probe across all `13` cases | Identical `FreqMap` outputs on all `13` cases (including `large texts`) | `13/13` identical | Pass |
| Learner, tests & `.meta/example.go` unchanged | Clean in git; `parallel-letter-frequency/` unchanged during check | Clean & unchanged | Pass |
| Total deterministic assertions (Mac & CI) | `38` passed, `0` failed | `38` passed, `0` failed | Pass |

Full structured output is saved in [`work/R63-T006/results.json`](./results.json), alternative code in [`work/R63-T006/inputs/alternative.go`](./inputs/alternative.go), and check script in [`work/R63-T006/check.py`](./check.py).

## Tool Versions
- **Python:** `3.14.7 (v3.14.7:823f0323ee6, Aug  5 2026, 07:07:01) [Clang 21.0.0 (clang-2100.1.1.101)]`
- **Go:** `go version go1.27.4 darwin/arm64`
- **Configlet:** `4.0.3`
- **Git branch / commit:** `R63-T006` (`b66acde9076a566bd65fd004637432b939f09915`)
