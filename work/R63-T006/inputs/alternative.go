package parallelletterfrequency

import (
	"runtime"
	"slices"
	"sync"
	"sync/atomic"
	"unicode"
)

// FreqMap records the frequency of each rune in a given text.
type FreqMap map[rune]int

var ignoredRunes = []rune{' ', '\t', '\n', '\r', '!', '?', '.', ',', ':', '-', ';', '"', '\'', '(', ')'}

func accumulateText(dst FreqMap, text string) {
	for _, r := range text {
		r = unicode.ToLower(r)
		if (r >= '0' && r <= '9') || slices.Contains(ignoredRunes, r) {
			continue
		}
		dst[r]++
	}
}

// Frequency sequentially counts letter frequencies in a single text.
func Frequency(text string) FreqMap {
	frequencies := make(FreqMap)
	accumulateText(frequencies, text)
	return frequencies
}

// ConcurrentFrequency distributes texts across a bounded worker pool so each
// worker reuses a single local FreqMap and avoids per-text channels or maps.
func ConcurrentFrequency(texts []string) FreqMap {
	if len(texts) == 0 {
		return FreqMap{}
	}

	workerCount := runtime.GOMAXPROCS(0)
	if len(texts) < workerCount {
		workerCount = len(texts)
	}

	locals := make([]FreqMap, workerCount)
	var nextIdx atomic.Int64
	var wg sync.WaitGroup
	wg.Add(workerCount)

	for w := range workerCount {
		go func(workerID int) {
			defer wg.Done()
			local := make(FreqMap)
			for {
				idx := int(nextIdx.Add(1) - 1)
				if idx >= len(texts) {
					break
				}
				accumulateText(local, texts[idx])
			}
			locals[workerID] = local
		}(w)
	}

	wg.Wait()

	total := make(FreqMap)
	for _, local := range locals {
		for letter, count := range local {
			total[letter] += count
		}
	}
	return total
}
