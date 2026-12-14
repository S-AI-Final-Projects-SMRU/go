# `series` Construct Analysis: Rune vs. Byte Handling

## Baseline (`tests.toml` & Test Suite)
The three sync rules (`- Recreate every description key/value pair`, `- Recreate every reimplements key/value pair, where they exist in problem-specifications`, `- Preserve any other key/value pair`) appear in the header of [`exercises/practice/series/.meta/tests.toml`](../../exercises/practice/series/.meta/tests.toml) (lines 4, 5, and 7). All `11` canonical entries are enabled (`0` exclusions).

[`exercises/practice/series/series_test.go`](../../exercises/practice/series/series_test.go) executes `17` default subtests across `2` top-level tests:
- `TestUnsafeFirst`: `6` positive cases from `simpleTestCases` in `cases_test.go`
- `TestAll`: `11` cases (`6` positive + `5` invalid/out-of-range cases expecting `[]string(nil)`) from `testCases` in `cases_test.go`

*(Additional build-tagged tests exist in `asktoomuch_test.go` with `//go:build asktoomuch` and `first_test.go` with `//go:build first`.)*

## Construct Selection (`zero values`, `rune vs. byte`, `slice aliasing`)
Reviewing [`exercises/practice/series/.meta/example.go`](../../exercises/practice/series/.meta/example.go):
- **Rune vs. byte handling (selected primary construct):** Lines 7–8 (`n <= len(s)`, `s[i:n]`) and line 15 (`s[:n]`) rely directly on Go `string` byte length and byte-index slicing.
- **Zero values (also present):** `All(n int, s string) (r []string)` uses the `nil` zero value of `r` when `n > len(s)` (loop runs `0` times and returns `nil`), and `append` grows `r` directly from `nil`.
- **Slice aliasing (not triggered):** Go `string` values are immutable, so `s[i:n]` slices an immutable string header rather than creating a mutable sub-slice alias.

## Micro-Examples & Pitfall (Matching `.docs/hints.md`)
1. **ASCII digit input (`"49142"`):**
   - `len("49142")` = `5`
   - `"49142"[0:3]` = `"491"` (`utf8.ValidString == true`)
   - Matches `.meta/example.go` because each ASCII digit `'0'..'9'` is 1 UTF-8 byte.
2. **Contrasting multi-byte UTF-8 input (`"①②③"`):**
   - Byte slicing: `len("①②③")` = `9`, `"①②③"[0:2]` = `"\xe2\x91"` (`utf8.ValidString == false`)
   - Rune slicing: `len([]rune("①②③"))` = `3`, `string([]rune("①②③")[0:2])` = `"①②"` (`utf8.ValidString == true`)
   - Demonstrates why byte slicing `s[i:n]` works for ASCII digits in `series` yet breaks mid-character on multi-byte UTF-8 inputs.

## Verification
```bash
python3 work/R63-T007/check.py
```
