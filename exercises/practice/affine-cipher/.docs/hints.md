# Hints

## General

- Both `Encode` and `Decode` must validate that `a` and `m = 26` are coprime (`gcd(a, 26) == 1`) before transforming characters, returning a non-nil `error` otherwise.
- Input letters are lowercased and mapped to `0..25`; spaces and punctuation are ignored, while digits are kept as-is.
- Keep modular arithmetic in `[0, 25]`: when decrypting `D(y) = a^-1 * (y - b) mod 26`, note that Go's `%` operator can produce negative remainders if `y - b < 0`, so normalize negative values back into `0..25`.
- When encoding, output characters are grouped into blocks of `5` separated by single spaces — insert a space only when starting a new 5-character group (so there is no leading or trailing space).
  - **Diagnostic check:** `Encode("aaaaaa", 1, 0)` (6 valid characters) should return `"aaaaa a"`, whereas `Encode("aaaaa", 1, 0)` (5 valid characters) should return `"aaaaa"` with no trailing space.
