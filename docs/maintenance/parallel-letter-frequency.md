# `parallel-letter-frequency` Implementation Comparison

## Scope & Named Baseline
All `13` canonical cases in [`exercises/practice/parallel-letter-frequency/.meta/tests.toml`](../../exercises/practice/parallel-letter-frequency/.meta/tests.toml) are enabled (`0` exclusions), including the `"large texts"` case containing `"s the result of forty years underground! Allow me to indulge my fancy. You see, gentlemen, reason is an excellent thing,\nthere"` and `"many small texts"` (`50` short `"abbccc"` strings).

Both the maintained reference and the alternative implementation live outside the learner stub ([`parallel_letter_frequency.go`](../../exercises/practice/parallel-letter-frequency/parallel_letter_frequency.go)), which stays unsolved.

## Reference vs. Alternative Design

| Aspect | Reference ([`.meta/example.go`](../../exercises/practice/parallel-letter-frequency/.meta/example.go)) | Alternative ([`work/R63-T006/inputs/alternative.go`](../../work/R63-T006/inputs/alternative.go)) |
| --- | --- | --- |
| Concurrency structure | Unbounded fan-out: `1` goroutine per string (`len(texts)`) + `1` closer goroutine | Bounded worker pool: `min(len(texts), runtime.GOMAXPROCS(0))` workers + `atomic.Int64` index dispatch |
| Coordination & merging | Buffered `chan FreqMap` (cap `10`) + `sync.WaitGroup` + streaming `range ch` merge | Pre-sized `[]FreqMap` (`locals[workerID]`), `sync.WaitGroup` only, post-wait merge of `<= GOMAXPROCS` maps |
| Case folding | `strings.ToLower(text)` allocates a lowercased copy of each string | `unicode.ToLower(r)` folds per rune with zero full-string copy |
| Map allocations for `ConcurrentFrequency` | `1` final map + `len(texts)` temporary `FreqMap`s (`50` temporary maps on `many small texts`) | `1` final map + `min(len(texts), GOMAXPROCS)` worker-local `FreqMap`s (reused across small texts) |

## When Each Is Clearer & Resource Trade-offs
- **When the reference is clearer:** When `len(texts)` is modest and each text is large (such as `"large texts"` with 3 Dostoevsky excerpts), launching one goroutine per string that calls `Frequency(t)` and sends on `chan FreqMap` maps directly to Go's canonical fan-out/fan-in pattern with minimal boilerplate.
- **Extra memory/work in the reference:**
  - `strings.ToLower(text)` allocates a new `string` copy for each text (noticeable on multi-kilobyte excerpts).
  - Each text in `"many small texts"` spawns its own goroutine, allocates its own `FreqMap`, and sends over `ch` (buffered at `10`, so producers block once 10 maps wait in `ch` if the consumer lags).
- **When the alternative is stronger (and its cost):**
  - On `"many small texts"` (`50` short inputs) and combined benchmark inputs, reusing one `FreqMap` per `GOMAXPROCS` worker and folding runes with `unicode.ToLower` eliminates `chan FreqMap`, the closer goroutine, per-text `FreqMap` allocations, and `strings.ToLower` string copies — cutting benchmark allocations on `BenchmarkConcurrentFrequency` (`darwin/arm64`) from `~39.5 KB/op` (`363` allocs) down to `~9.2 KB/op` (`68` allocs).
  - **Cost of the alternative:** Adds worker-count clamping, `atomic.Int64` work distribution, and an explicit `locals` slice merge, which is unnecessary complexity when inputs are just a few large texts. (Also note `unicode.ToLower` performs 1-to-1 rune folding rather than multi-rune locale folding; both agree identically on all `13` canonical cases, including `"Unicode letters"` and `"large texts"`.)

## Verification
```bash
python3 work/R63-T006/check.py
```
Both implementations pass `go test -count=1 ./...` across all `13` subtests (and `go test -race` on the alternative) and return identical `FreqMap` counts on every case, including `"large texts"` (`forty years underground`).
