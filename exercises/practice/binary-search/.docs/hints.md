# Hints

## Go Signature and Return Contract

The Go track declares:

```go
func SearchInts(list []int, key int) int
```

- **Found:** return the **0-based index** (`int`) where `list[idx] == key`.
- **Not found:** return **`-1`**.
- **No `error` return value:** In Exercism's shared specification, missing keys map to `"value not in array"` (which is why generated cases in `cases_test.go` carry `err: "value not in array"` alongside `expectedKey: -1`). In Go, `TestSearchInts` checks only the returned `int` against `expectedKey`; do not change the signature or `panic`.
- **Ascending order precondition:** `list` is assumed to be sorted in ascending order (`Binary search only works when a list has been sorted`).

## Decision Table for the Canonical Cases

| Condition | Canonical Case(s) | Exact Input (`list`, `key`) | Expected Result | Why the Spec Requires It |
| --- | --- | --- | --- | --- |
| Single element equals `key` | `finds a value in an array with one element` | `[]int{6}`, `6` | `0` | Only valid index `0` holds `6`. |
| Initial midpoint matches `key` | `finds a value in the middle of an array` | `[]int{1, 3, 4, 6, 8, 9, 11}`, `6` | `3` | Index `3` is `6` at the midpoint. |
| Leftmost element matches `key` | `finds a value at the beginning of an array` | `[]int{1, 3, 4, 6, 8, 9, 11}`, `1` | `0` | Repeatedly discarding larger right halves reaches index `0`. |
| Rightmost element matches `key` | `finds a value at the end of an array` | `[]int{1, 3, 4, 6, 8, 9, 11}`, `11` | `6` | Repeatedly discarding smaller left halves reaches index `6`. |
| Odd length (`13` items), key present | `finds a value in an array of odd length` | `[]int{1, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 634}`, `144` | `9` | Narrowing sorted bounds locates `144` at index `9`. |
| Even length (`12` items), key present | `finds a value in an array of even length` | `[]int{1, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377}`, `21` | `5` | Integer midpoint narrowing locates `21` at index `5`. |
| Interior gap (`list[0] < key < list[len-1]`, absent) | `identifies that a value is not included in the array` | `[]int{1, 3, 4, 6, 8, 9, 11}`, `7` | `-1` | Every candidate between `6` and `8` is eliminated. |
| `key` below smallest element | `a value smaller than the array's smallest value is not found` | `[]int{1, 3, 4, 6, 8, 9, 11}`, `0` | `-1` | Search moves left past index `0` and eliminates all elements. |
| `key` above largest element | `a value larger than the array's largest value is not found` | `[]int{1, 3, 4, 6, 8, 9, 11}`, `13` | `-1` | Search moves right past `len(list)-1` and eliminates all elements. |
| Empty slice (`len(list) == 0`) | `nothing is found in an empty array` | `[]int{}`, `1` | `-1` | Zero elements exist (`0 > len(list)-1`), so `key` cannot match. |
| Left and right bounds cross | `nothing is found when the left and right bounds cross` | `[]int{1, 2}`, `0` | `-1` | Checking `mid = 0` (`1 > 0`) sets right bound to `-1 < 0`, stopping when `left > right`. |

## Inputs Outside the Exercise Contract (Unspecified Behavior)

No extra validation, error type, coercion, or ordering rule is imposed unless required by the specification:

- **Unsorted slices** (e.g., `[]int{3, 1, 2}`, `key = 3`): Binary search requires a pre-sorted ascending slice. The Go contract does not require validating sortedness, sorting the slice in place, or panicking — behavior on unsorted input is unspecified.
- **Duplicate values** (e.g., `[]int{1, 2, 2, 2, 3}`, `key = 2`): None of the canonical cases contain duplicates, and the contract does not require returning the first or last occurrence; any valid index where `list[idx] == key` matches the specification.
- **`nil` vs. non-`nil` empty slice** (`[]int(nil)` vs. `[]int{}`): Both have `len(list) == 0` and follow the empty-array rule (`-1`).
