# `binary-search` Contract Analysis & Decision Table

## Baseline (`.meta/tests.toml`, `.meta/gen.go`, and `binary_search_test.go`)

[`exercises/practice/binary-search/.meta/tests.toml`](../../exercises/practice/binary-search/.meta/tests.toml) lists `11` canonical entries with `0` exclusions (its generated header comment ends with `# so comments can be added in a "comment" key.`).

In [`exercises/practice/binary-search/.meta/gen.go`](../../exercises/practice/binary-search/.meta/gen.go), canonical error results (`{"error": "value not in array"}`) are translated into `expectedKey: -1` alongside `err: "value not in array"` in [`cases_test.go`](../../exercises/practice/binary-search/cases_test.go). [`binary_search_test.go`](../../exercises/practice/binary-search/binary_search_test.go) runs `11` subtests under `TestSearchInts`, comparing only `SearchInts(test.inputList, test.inputKey) != test.expectedKey`. Thus, the Go track contracts `SearchInts(list []int, key int) int` to return a 0-based index or `-1`, without an `error` return value or runtime panic.

## Decision Table (Verified Against `.meta/example.go`)

| Input Condition | Selected Canonical Case | `inputList` | `inputKey` | Expected | Reference Output |
| --- | --- | --- | --- | --- | --- |
| Single element match | `finds a value in an array with one element` | `[]int{6}` | `6` | `0` | `0` |
| Initial midpoint match | `finds a value in the middle of an array` | `[]int{1, 3, 4, 6, 8, 9, 11}` | `6` | `3` | `3` |
| Match at start (`index 0`) | `finds a value at the beginning of an array` | `[]int{1, 3, 4, 6, 8, 9, 11}` | `1` | `0` | `0` |
| Match at end (`index len-1`) | `finds a value at the end of an array` | `[]int{1, 3, 4, 6, 8, 9, 11}` | `11` | `6` | `6` |
| Odd-length ascending slice | `finds a value in an array of odd length` | `[]int{1, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 634}` | `144` | `9` | `9` |
| Even-length ascending slice | `finds a value in an array of even length` | `[]int{1, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377}` | `21` | `5` | `5` |
| Absent interior key | `identifies that a value is not included in the array` | `[]int{1, 3, 4, 6, 8, 9, 11}` | `7` | `-1` | `-1` |
| `key < list[0]` | `a value smaller than the array's smallest value is not found` | `[]int{1, 3, 4, 6, 8, 9, 11}` | `0` | `-1` | `-1` |
| `key > list[len-1]` | `a value larger than the array's largest value is not found` | `[]int{1, 3, 4, 6, 8, 9, 11}` | `13` | `-1` | `-1` |
| Empty slice (`len == 0`) | `nothing is found in an empty array` | `[]int{}` | `1` | `-1` | `-1` |
| Left and right bounds cross (`i > j`) | `nothing is found when the left and right bounds cross` | `[]int{1, 2}` | `0` | `-1` | `-1` |

## Behavior Outside the Contract (Explicitly Unspecified)

- **Unsorted input:** `.docs/instructions.md` requires a pre-sorted ascending slice. No sortedness check, automatic sort, coercion, or error return is specified; calling `.meta/example.go`'s `SearchInts([]int{3, 1, 2}, 3)` returns `-1` even though `3` is present.
- **Duplicate elements:** No canonical case contains duplicates, and the spec leaves tie-breaking (first vs. last vs. middle duplicate index) unspecified; `.meta/example.go`'s `SearchInts([]int{1, 2, 2, 2, 3}, 2)` returns `2`.
- **`nil` slice:** `[]int(nil)` has `len == 0` and evaluates identically to `[]int{}` (`-1`).

## Verification

```bash
python3 work/R63-T010/check.py
./bin/configlet sync -e binary-search --offline
```
