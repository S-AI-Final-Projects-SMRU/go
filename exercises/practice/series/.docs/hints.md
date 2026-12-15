# Hints

## Byte Slicing vs. Rune Handling in Go Strings

In Go, `len(s)` returns the **number of UTF-8 bytes**, and string slicing `s[i:n]` slices **byte offsets**, not Unicode characters (runes).

Because `series` operates on strings of ASCII digits (`"0"`–`"9"`), each digit is 1 byte in UTF-8. That means byte length matches digit count, and `s[i:n]` extracts clean substrings directly without converting to `[]rune(s)`.

### Standalone Example (ASCII digits, like `series`)

```go
s := "49142"
fmt.Println(len(s), s[0:3], utf8.ValidString(s[0:3]))
// Output: 5 491 true
```

### Contrasting Pitfall (Multi-byte UTF-8 characters)

If an input contains multi-byte characters (such as `"①②③"`, where each character is 3 UTF-8 bytes), `len(u)` and `u[0:2]` operate on raw bytes and cut mid-character:

```go
u := "①②③"
fmt.Println(len(u), fmt.Sprintf("%q", u[0:2]), utf8.ValidString(u[0:2]))
// Output: 9 "\xe2\x91" false

runes := []rune(u)
fmt.Println(len(runes), string(runes[0:2]), utf8.ValidString(string(runes[0:2])))
// Output: 3 ①② true
```

**Why they differ:** `"①"` is encoded as 3 UTF-8 bytes (`0xe2 0x91 0xa0`), so `len("①②③")` is `9` bytes rather than `3` characters, and `u[0:2]` takes only the first two bytes (`"\xe2\x91"`), producing invalid UTF-8. Converting to `[]rune(u)` indexes whole Unicode code points (`len(runes) == 3`, `"①②"`).

## Bounds & Return Values

- In `All(n, s)`, when `n <= 0` or `n > len(s)`, returning `nil` (or an unmodified `[]string` zero value) satisfies `slices.Equal(got, []string(nil))`.
- In `UnsafeFirst(n, s)`, slicing `s[:n]` directly assumes `0 <= n <= len(s)` and panics when `n > len(s)` (demonstrated by the `asktoomuch` build tag).
