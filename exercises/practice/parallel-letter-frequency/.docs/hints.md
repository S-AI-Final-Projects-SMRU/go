# Hints

## General

- You are given `Frequency(text string) FreqMap` as the single-text counting building block; `ConcurrentFrequency(texts []string) FreqMap` coordinates counting across all strings in `texts` without racing on a shared map.
- Go maps are **not safe for concurrent writes**, so each goroutine should write into its own `FreqMap` (or protect shared writes), then merge results into the final `FreqMap`.
- Empty slices (`[]string{}`) should return an empty `FreqMap{}` cleanly without blocking on an unclosed channel.

## Worked Example & Concurrency Trade-off

Consider the two contrasting workloads in the test suite:
- **`large texts` (3 multi-kilobyte excerpts, including `"...forty years underground! Allow me to indulge my fancy..."`):**
  Spawning one goroutine per input string and sending each result over a buffered channel lets all 3 excerpts run concurrently with minimal coordination code.
- **`many small texts` (50 short `"abbccc"` strings):**
  Spawning 50 goroutines, allocating 50 separate `FreqMap` instances, and sending 50 maps over a channel adds per-item scheduling and allocation overhead for only 6 characters each.

**Trade-off:**
- A **fan-out per text + buffered channel + `sync.WaitGroup` closer** is simpler to read and works well when `len(texts)` is small and each text is large.
- A **bounded worker pool (`GOMAXPROCS` workers)** where each worker keeps a single local `FreqMap` across multiple small texts reduces goroutine, channel, and map-allocation overhead on `many small texts`, at the cost of extra worker-clamping and task-distribution code.
- Run `go test -bench . -benchmem` locally to measure whether concurrency and allocation savings outweigh goroutine startup for your inputs.
