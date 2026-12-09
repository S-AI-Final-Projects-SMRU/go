# R63-T003: `affine-cipher` Mutant & Contract Verification

## Goal
Create a small, deliberate semantic mutant of [`exercises/practice/affine-cipher/.meta/example.go`](../../exercises/practice/affine-cipher/.meta/example.go) in a scratch copy only, identify the existing test case that rejects it, reduce the rejecting input to the smallest input allowed by the specification, document the contract and hint without leaking the reference implementation, and verify everything cleanly without changing learner solution files.

## Summary of Findings
- **`tests.toml` anchors:** All `16` entries (`9` encode, `7` decode) in [`exercises/practice/affine-cipher/.meta/tests.toml`](../../exercises/practice/affine-cipher/.meta/tests.toml) are enabled (`0` exclusions); its header (lines 4, 5, 7) is the source of the three sync rules (`description`, `reimplements`, and preserving other keys).
- **Deliberate mutant (scratch copy only):**
  - Original: `if op == encode && accum != 0 && (accum%5) == 0 {`
  - Mutant: `if op == encode && accum != 0 && (accum%6) == 0 {`
  - Violates the ciphertext grouping contract (fixed `5`-character groups separated by single spaces).
- **Rejecting suite case & minimal reduction:**
  - Short existing cases (`encode_yes`, `encode_no`, `encode_OMG`, `encode_O_M_G`) and all `7` decode cases still pass under the mutant.
  - Smallest existing rejecting case: `TestEncode/encode_mindblowingly` (13 letters; `encode_numbers`, `encode_deep_thought`, and `encode_all_the_letters` also fail).
  - Smallest rejecting input allowed by the specification: **`6` characters**, `Encode("aaaaaa", 1, 0)` → `"aaaaa a"` (original passes; mutant outputs `"aaaaaa"`). A `5`-character input `Encode("aaaaa", 1, 0)` → `"aaaaa"` passes both, proving `6` characters is minimal.
- **Docs & hints:** Created [`docs/maintenance/affine-cipher.md`](../../docs/maintenance/affine-cipher.md) and [`exercises/practice/affine-cipher/.docs/hints.md`](../../exercises/practice/affine-cipher/.docs/hints.md) explaining the contract and small diagnostic input without publishing the reference solution.

## Inputs, Expected vs. Actual Results

| Check | Expected | Actual | Result |
| --- | --- | --- | --- |
| Paths resolved from `.meta/config.json` | `affine_cipher.go`, `affine_cipher_test.go`, `cases_test.go`, `.meta/example.go` | All resolved and present | Pass |
| `tests.toml` canonical entries | `16` (`9` encode, `7` decode), `0` exclusions | `16` (`9` encode, `7` decode), `0` exclusions | Pass |
| Unmodified learner stub `go test` | Non-zero exit (`Please implement the Encode function`) | Exit `1`, panic detected | Pass |
| Original `.meta/example.go` `go test` | Exit `0`, `2` top-level tests, `16` subtests (`> 0`), `0` failed/skipped | Exit `0`, `TestEncode` + `TestDecode`, `16` subtests, `0` failed/skipped | Pass |
| Mutated reference vs. existing suite | Non-zero exit; `TestEncode/encode_mindblowingly` fails; short encode + decode pass | Exit `1`; `4` encode subtests fail (including `encode_mindblowingly`); short encode + all decode pass | Pass |
| Minimal diagnostic (`5` vs `6` chars) | Original passes both; mutant passes `5`-char (`"aaaaa"`) and fails `6`-char (`"aaaaa a"`) | Original exit `0` (`2/2` pass); mutant exit `1` (`Boundary5` pass, `Rejecting6` fail) | Pass |
| Working tree under `affine-cipher/` | Learner stub, tests, reference, and `tests.toml` clean | Unchanged & clean | Pass |
| Total deterministic assertions (Mac & CI) | `30` passed, `0` failed | `30` passed, `0` failed | Pass |

Full structured output is saved in [`work/R63-T003/results.json`](./results.json) and check script in [`work/R63-T003/check.py`](./check.py).

## Tool Versions
- **Python:** `3.14.7 (v3.14.7:823f0323ee6, Aug  5 2026, 07:07:01) [Clang 21.0.0 (clang-2100.1.1.101)]`
- **Go:** `go version go1.27.4 darwin/arm64`
- **Configlet:** `4.0.3`
- **Git branch / commit:** `R63-T003` (`b66acde9076a566bd65fd004637432b939f09915`)
