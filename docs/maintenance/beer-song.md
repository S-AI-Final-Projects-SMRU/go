# `beer-song` Canonical Test Mapping

`exercises/practice/beer-song` uses handwritten Go tests (`Song() string`, `Verses(start, stop int) (string, error)`, `Verse(n int) (string, error)`) rather than a `.meta/gen.go` generator. All `8` entries in `exercises/practice/beer-song/.meta/tests.toml` remain included (`0` exclusions).

## UUID-to-Go Test & Reference Behavior

| UUID | Canonical Case | Go Test (`beer_song_test.go`) | Reference Behavior (`.meta/example.go`) |
| --- | --- | --- | --- |
| `5a02fd08-d336-4607-8006-246fe6fa9fb0` | `first generic verse` (`startBottles: 99, takeDown: 1`) | `TestBottlesVerse/a_typical_verse` (`Verse(8)`) for generic plural output; `TestEntireSong` (`Song()` / `Verses(99, 0)`) covers verse `99`. | `Song()` calls `Verses(99, 0)` which iterates down via `Verse(i)`; `n = 99` and `n = 8` take the `default:` `fmt.Sprintf` plural branch (`n` -> `n-1`). |
| `77299ca6-545e-4217-a9cc-606b342e0187` | `last generic verse` (`startBottles: 3, takeDown: 1`) | `TestBottlesVerse/another_typical_verse` (`Verse(3)`) | `Verse(3)` takes the `default:` `fmt.Sprintf` branch (`3 bottles` -> `2 bottles`). |
| `102cbca0-b197-40fd-b548-e99609b06428` | `verse with 2 bottles` (`startBottles: 2, takeDown: 1`) | `TestBottlesVerse/verse_2` (`Verse(2)`) | `Verse(2)` takes `case n == 2:` to emit singular `"1 bottle"` on the second line. |
| `b8ef9fce-960e-4d85-a0c9-980a04ec1972` | `verse with 1 bottle` (`startBottles: 1, takeDown: 1`) | `TestBottlesVerse/verse_1` (`Verse(1)`) | `Verse(1)` takes `case n == 1:` (`"1 bottle"`, `"Take it down"`, `"no more bottles"`). |
| `c59d4076-f671-4ee3-baaa-d4966801f90d` | `verse with 0 bottles` (`startBottles: 0, takeDown: 1`) | `TestBottlesVerse/verse_0` (`Verse(0)`) | `Verse(0)` takes `case n == 0:` (`"No more bottles"`, `"Go to the store and buy some more, 99 bottles"`). |
| `7e17c794-402d-4ca6-8f96-4d8f6ee1ec7e` | `first two verses` (`startBottles: 99, takeDown: 2`) | `TestSeveralVerses/multiple_verses` (`Verses(8, 6)`) and `TestEntireSong` (`Verses(99, 0)`) | `Verses(start, stop)` loops `for i := start; i >= stop; i--`, calling `Verse(i)` and appending `"\n"` after each verse in `bytes.Buffer`. |
| `949868e7-67e8-43d3-9bb4-69277fe020fb` | `last three verses` (`startBottles: 2, takeDown: 3`) | `TestEntireSong` (`Song()` / `Verses(99, 0)`); `TestBottlesVerse` checks verses `2`, `1`, `0` individually. | `Verses(start, stop)` joins `Verse(2)`, `Verse(1)`, and `Verse(0)` with `"\n"` separators. |
| `bc220626-126c-4e72-8df4-fddfc0c3e458` | `all verses` (`startBottles: 99, takeDown: 100`) | `TestEntireSong` (`Song()` vs `Verses(99, 0)`) | `Song()` delegates to `Verses(99, 0)`, generating verses `99` down through `0`. |

Go-specific error tests (`TestBottlesVerse/invalid_verse`, `TestSeveralVerses/invalid_start`, `TestSeveralVerses/invalid_stop`, `TestSeveralVerses/start_less_than_stop`) validate `Verse` and `Verses` bounds checking (`0..99`, `start >= stop`).
