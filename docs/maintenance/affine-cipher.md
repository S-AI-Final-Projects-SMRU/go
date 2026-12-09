# `affine-cipher` Mutant Analysis & Contract Notes

## Source of the Named `tests.toml` Anchors
The three phrases cited in the task description:

- `- Recreate every description key/value pair`
- `- Recreate every reimplements key/value pair, where they exist in problem-specifications`
- `- Preserve any other key/value pair`

come from the header comment of [`exercises/practice/affine-cipher/.meta/tests.toml`](../../exercises/practice/affine-cipher/.meta/tests.toml) (lines 4, 5, and 7) documenting `configlet sync` behavior. All `16` canonical entries (`9` encode, `7` decode) are enabled (`0` exclusions).

## Deliberate Reference Mutant & Rejection Analysis
In `work/R63-T003/check.py`, a temporary scratch copy of [`exercises/practice/affine-cipher/.meta/example.go`](../../exercises/practice/affine-cipher/.meta/example.go) applies one semantic boundary mutation in `cipher`:

- **Original condition:** `if op == encode && accum != 0 && (accum%5) == 0`
- **Mutated condition:** `if op == encode && accum != 0 && (accum%6) == 0`

This violates the specification contract that ciphertext is output in groups of `5` letters separated by spaces (not `6`). It is a behavioral boundary mutation (not a formatting change).

### Rejecting Existing Suite Cases vs. Minimal Input Reduction
- **Existing tests that still pass under the mutant:** Short inputs with fewer than 6 valid characters (`TestEncode/encode_yes`, `TestEncode/encode_no`, `TestEncode/encode_OMG`, `TestEncode/encode_O_M_G`) never cross the 5-character group boundary and therefore pass even with `%6`.
- **Smallest existing test that rejects the mutant:** `TestEncode/encode_mindblowingly` (`"mindblowingly"`, `a = 11`, `b = 15`, 13 letters) fails because the original returns `"rzcwa gnxzc dgt"` whereas the mutant returns `"rzcwag nxzcdg t"`. (`encode_numbers`, `encode_deep_thought`, and `encode_all_the_letters` also reject it.)
- **Smallest input allowed by the specification that rejects the mutant:** `6` alphanumeric characters:
  - **Minimal rejecting input:** `Encode("aaaaaa", 1, 0)`
  - **Expected (original):** `"aaaaa a"`
  - **Mutant output:** `"aaaaaa"`
  - *(A 5-character input such as `Encode("aaaaa", 1, 0)` produces `"aaaaa"` on both original and mutant, proving 6 valid characters is the exact minimal threshold.)*

Because the existing suite already rejects this mutant via `TestEncode/encode_mindblowingly` (and three larger encode cases), no missing-coverage bug is claimed against `affine-cipher`.

## Commands to Reproduce
- Run full `R63-T003` check (verifies `tests.toml`, stub failure, original pass, mutant failure, and minimal `6`-character diagnostic vs. `5`-character boundary in temporary copies):
  ```bash
  python3 work/R63-T003/check.py
  ```
- Verify track configuration and sync state:
  ```bash
  ./bin/configlet lint
  ./bin/configlet sync -e affine-cipher --offline
  ```
