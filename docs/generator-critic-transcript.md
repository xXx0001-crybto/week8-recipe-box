# Generator–critic transcript: Task 3, ingredient scaling

Generator: one agent kept across all rounds (it remembers its own earlier work). Critic: a **fresh** agent every round, with a hostile brief ("you owe this code no loyalty; try to break it"), the rubric below, and the previous round's findings to verify. The critic could read and run code but not edit or commit. I passed each review to the generator and added short design direction where needed.

**Rubric** (scored 1–5): Correctness · Tests · Clarity. **Sign-off rule:** no Major findings and every score ≥ 4.

| Round | Generator commit | Tests | Critic verdict | Scores (C/T/Cl) | Main finding |
|---|---|---|---|---|---|
| 0 | `892e57c` | 21 | REVISE | 3/3/4 | Fractions became decimals ("1/3 cup" ×1 → "0.33 cup"); "½ cup" silently not scaled; "1e3 g" → "2e3 g" |
| 1 | `afb5b29` | 30 | REVISE | 3/4/4 | "2 to 3 cups" ×2 → "4 to 3 cups" (word ranges); partly scaled lines not flagged |
| 2 | `cc46a89` | 35 | REVISE | 2/3/4 | The round 2 fix introduced a crash: "0 cups" → ZeroDivisionError → HTTP 500 |
| 3 | `cf13d1a` | 38 | **SIGN-OFF** | 4/4/4 | Only minor follow-ups (overflow of 400-digit numbers) |

Three revision rounds before sign-off.

---

## Round 0 — generator

Task 3 (ingredient scaling) is implemented and committed on branch task-c. All 21 tests pass, recipes.db is deleted and the worktree is clean.

**Design decisions** (endpoint `GET /recipes/{id}/scaled?factor=N` in main.py, after `get_recipe`)
- **Parsing:** one regex matches a leading quantity at the start of the string. It accepts a mixed number ("1 1/2"), a fraction ("1/2"), a decimal ("1.5" or ".5") or an integer. Ranges such as "2-3" or "2–3" are also accepted, and both ends are scaled. After the quantity there must be whitespace, a letter or the end of the string, so "200g flour" works. The quantity is scaled and the rest of the text is left as it was.
- **Unparseable ingredients:** these come back unchanged, with no error. That covers "salt to taste", "a pinch of pepper", "" and "Juice of 2 lemons". Only a leading quantity is scaled. A zero denominator ("1/0 cup") is also returned unchanged.
- **Validation of factor:** `factor` is a required float query parameter with `gt=0` and `le=1000`. Missing, zero, negative, non-numeric, nan, inf and over-1000 values all return 422. An unknown recipe returns 404, because the endpoint reuses `get_recipe`.
- **Number formatting:** results are rounded to 2 decimals with trailing zeros stripped, so 4 gives "4", 0.5 gives "0.5" and 0.333 gives "0.33".
- **Response:** the recipe in its usual shape (id, title, tags, scaled ingredients) plus a `factor` field. The stored recipe is not modified.
- **Not handled:** ingredients with no leading number are never scaled, and there is no unicode-fraction support ("½").

**Tests** (test_scaling.py): basic_double, halve_and_decimals, fractions_and_mixed, no_space_unit, range, unparseable_unchanged, factor_one_identity, rounding, does_not_modify_stored_recipe, unknown_recipe_404, invalid_factor_422 (0, -1, abc, nan, inf, 100000), missing_factor_422, zero_denominator_unchanged.

**Result:** `21 passed in 0.50s` · **Commit:** 892e57c

---

## Round 0 — critic review 1

#### Verdict
REVISE

#### Scores
Correctness 3/5 — Tests 3/5 — Clarity 4/5

All 21 tests pass. Probed `scale_ingredient` directly with throwaway scripts (none left in the worktree).

#### Findings
1. [Major] Factor 1 is not an identity for fractions — "1/3 cup sugar" ×1 → "0.33 cup sugar", and "1/4 tsp" ×2 → "0.5 tsp". Expected "1/3 cup sugar" at ×1 and "1/2 tsp" at ×2. Output is always decimal, so "1/3" at ×1 gives "0.33" (lossy). The identity test only uses integer inputs, so it hides this. Fix: if factor == 1, return the text unchanged; better, render results as nice fractions when the input used fractions.
2. [Major] Unicode vulgar fractions are silently not scaled — "½ cup milk" ×2 → "½ cup milk" (unchanged). Expected "1 cup milk". Recipes pasted from the web use ½ ¼ ¾ ⅓ constantly, and also "1½". Fix: support ½ ⅓ ⅔ ¼ ¾ ⅛ etc., including "1½" and "1 ½".
3. [Major] Wrong output when a letter follows the digits — "1e3 g" ×2 → "2e3 g". The lookahead lets any letter follow the number, so "1e3" is read as 1 followed by "e3". "1,5 kg" (decimal comma) is returned unscaled with no warning. Fix: restrict what may follow, handle the decimal comma explicitly or document it.
4. [Minor] Tiny results collapse to zero or lose precision — "1 tsp salt" ×0.001 → "0 tsp salt"; "1 egg" ×0.5 → "0.5 egg". Fix: never round a nonzero value to 0; use fractions for countable and volume units.
5. [Minor] Pluralisation ignored — "3 eggs" ×1/3 → "1 eggs". "1 (400 g) can tomatoes" ×2 → "2 (400 g) can tomatoes" is arguably right. Fix: accept and document, or add a simple plural fix.
6. [Minor] Only the leading quantity is scaled, and this is not documented. "Juice of 2 lemons", "Zest of 1 orange" are never scaled; the test hard-codes the silent no-op. Fix: document it, and consider flagging unscaled lines in the response.
7. [Minor] Missing tests: fractions at factor 1; 1/3 ×1.5; unicode fractions; "3 x 100 g"; tiny factors; a range with a fraction ("1/2-1 tsp"); whitespace in a range ("1 - 2 cups" → "2-4 cups" drops the spaces); factor exactly 1000 and just above; the `factor` field in the response; the decimal comma.
8. [Minor] Clarity — `_parse_num` catches only ZeroDivisionError; `_fmt`'s round-then-strip trick needs a comment; the docstring doesn't mention ranges, the output format, or the leading-quantity-only limit; the en dash is normalised to "-" on output without mention.

---

## Supervisor direction sent with review 1

Design direction I added when passing critic review 1 to the generator (to keep it from over-engineering):
- Output fractions when the scaled value is close to a common kitchen fraction (1/8, 1/4, 1/3, 1/2, 2/3, 3/4, mixed numbers); otherwise decimals. Factor 1 returns the text unchanged.
- Support unicode fractions (½ ⅓ ⅔ ¼ ¾ ⅛ ⅜ ⅝ ⅞, "1½", "1 ½").
- A number may be followed only by whitespace, end of text, or letters starting a unit word ("200g", "2tbsp" OK; "1e3" unparseable). Decimal comma: support or document.
- Never round a nonzero result to 0.
- Add an `unscaled` list to the response for lines with no leading quantity. Pluralisation stays a documented limitation.
- Preserve the original spacing of ranges where reasonable.

---

## Round 1 — generator revision

Round 1 is done and committed. All 30 tests pass. I addressed every finding and skipped only pluralisation (5).

1. Fractions at factor 1 (Major): scaled values below 10 within 0.01 of 1/8, 1/4, 1/3, 3/8, 1/2, 5/8, 2/3, 3/4 or 7/8 print as a fraction or mixed number ("2/3", "1/2", "2 1/2"); others are decimals (max 2 places, no trailing zeros). Factor 1 returns the text unchanged. Values ≥ 10 stay decimal ("250 g" × 1.33 → "332.5 g"). The old rounding test now expects "1/3 cup rice".
2. Unicode fractions (Major): ½ ⅓ ⅔ ¼ ¾ ⅛ ⅜ ⅝ ⅞ parsed alone and as "1½" / "1 ½"; output uses ASCII fractions ("3 1/2").
3. Number boundary (Major): a negative lookahead rejects exponent notation ("1e3 g", "1E-3" unparseable); the quantity must be followed by whitespace, end of text, or letters not followed by a digit ("200g", "2tbsp" still work). Decimal comma ("1,5 kg") is deliberately left unscaled and listed in `unscaled`; documented.
4. Tiny results (Minor): a nonzero result that would round to 0 keeps 2 significant digits (0.001 × 1 tsp → "0.001 tsp"); never printed as "0".
5. Pluralisation (Minor): skipped as directed; documented; a test pins "3 eggs" × 1/3 → "1 eggs".
6. Unscaled lines (Minor): response has an `unscaled` list; leading-quantity-only limit documented; test for "3 x 100 g" → "6 x 100 g".
7. Missing tests (Minor): all added except decimal comma × 2 as its own case (covered by the identity test and the scientific/decimal-comma test).
8. Clarity (Minor): `_parse_num` catches ZeroDivisionError and ValueError; `_fmt` documented; docstring covers ranges, output format and the limit; ranges keep their separator and spacing as written; `scale_ingredient` returns None when there's no parseable quantity.

New tests: fraction_output, unicode_fractions, scientific_and_decimal_comma_unscaled, unit_attached, tiny_result_not_zero, x_multiplier_line, range_styles, factor_bounds_and_field, large_values_decimal.
Result: 30 passed in 0.56s · Commit: afb5b29

---

## Round 1 — critic review 2

#### Verdict
REVISE (the "4 to 3 cups" bug below is Major, the same silent-wrong-output class as the earlier findings; everything else is Minor)

#### Scores
Correctness 3/5 — all 30 tests pass and the earlier findings are largely fixed, but a common range syntax is silently scaled wrongly, and lines scaled only in part are not flagged.
Tests 4/5 — about 24 targeted tests. Missing: "to"/"or" ranges, a parenthetical secondary quantity, snapping-tolerance error, duplicate or empty entries in `unscaled`.
Clarity 4/5 — comments and docstrings are clear and the limits are stated; nothing says `unscaled` is matched by text, not by index.

#### Previous findings
#1 FIXED — "1/3 cup" ×1 → "1/3 cup"; "1/4 tsp" ×2 → "1/2 tsp"; factor 1 returns the text untouched.
#2 FIXED — "½ cup" ×2 → "1 cup"; "1½ cups" ×2 → "3 cups"; "½-1 cup" ×2 → "1-2 cup".
#3 FIXED — "1e3 g" ×2 and "1,5 kg" ×2 → unscaled, both listed in `unscaled`.
#4 FIXED — "1 tsp" ×0.001 → "0.001 tsp"; no collapse to "0".
#5 ACCEPTED limitation — "2 eggs" ×0.5 → "1 eggs", documented.
#6 PARTIAL — leading-only behaviour documented and `unscaled` exists, but lines scaled only in part are not flagged.
#7 FIXED — tests grew to 30, all pass.
#8 FIXED — docstrings and helpers are small and readable.

#### New findings
1. [Major] Word ranges ("to", "or") silently mis-scaled — "2 to 3 cups" ×2 → "4 to 3 cups" (expected "4 to 6 cups", or flagged). Not listed in `unscaled`. Fix: scale `<NUM> to|or <NUM>` as a range; otherwise flag the line. Add a test.
2. [Minor] Secondary quantity not scaled and not flagged — "1 cup (240 ml) milk" ×2 → "2 cup (240 ml) milk". Fix: flag lines that still contain digits after the leading quantity.
3. [Minor] `unscaled` is text-based — ["salt","salt","","2 eggs","Salt"] → ['salt','salt','','Salt']; duplicates and an empty string, can't map back to lines. Fix: return indices or per-line status.
4. [Minor] Fraction snapping at a flat ±0.01 distorts small values — "1 cup" ×0.12 → "1/8 cup" (±4% error); inconsistent style (×0.3 → "0.3 cup"). Fix: relative tolerance (~1–2%).
5. [Minor] Test gaps — "to"/"or" ranges, parenthetical quantity, snapping near 1/8, duplicate/empty `unscaled`, very long strings (probed 200k chars: 0.01s, no backtracking issue, but no regression test).
6. [Minor] Singular units after scaling ("2 cup") — same as accepted #5.

Passed checks: "2- cups" → unscaled; "" → unscaled; "2 1/2" ×0.5 → "1 1/4"; "3 cups" ×1.1 → "3.3 cups"; factor 1 over HTTP OK; response shape matches GET /recipes/{id} plus `unscaled` and `factor`; factors 1e400 and -0 → 422.

---

## Supervisor direction sent with review 2

Supervisor direction for round 2:
- #1: scale "<NUM> to <NUM>" and "<NUM> or <NUM>" as ranges, preserving the word and spacing.
- #2 + #3: replace `unscaled` with `notes`: `{"index", "ingredient", "status": "unscaled" | "partial"}` — "partial" when digits remain after the scaled leading quantity. Index-based, so duplicates and empty strings are unambiguous.
- #4: snap to a kitchen fraction only when the relative error is ≤ 2%.
- #5: add the missing tests. #6: no action. No unit conversion or pluralisation.

---

## Round 2 — generator revision

Round 2 is committed. All 35 tests pass.

1. Word ranges (Major): "2 to 3 cups" ×2 → "4 to 6 cups"; "or" works the same; the word and spacing are kept; "1/2 to 1 tsp" ×2 → "1 to 2 tsp".
2. Secondary quantities: `unscaled` replaced with `notes` = list of {"index", "ingredient", "status"}; fully scaled lines don't appear. "unscaled" = no parseable leading quantity (also decimal commas, scientific notation, zero denominator); "partial" = leading quantity scaled but digits or a unicode fraction remain ("1 cup (240 ml) milk", "3 x 100 g"). `scale_ingredient` now returns (text, status).
3. Duplicates/empty strings: `notes` is index-based; ["salt","salt","","2 eggs","Salt"] → indexes 0, 1, 2, 4.
4. Fraction snapping: a value below 10 snaps to a kitchen fraction or whole number only when the relative error is ≤ 2%; closest candidate wins; never snaps to "0". 0.12 → "0.12", 0.3 → "0.3", 0.125 and 0.124 → "1/8".
5. Test gaps: all covered; the long-string test uses a 200k-character line and a 200k-space line.
6. Singular units: no action, as directed.

Tests updated to `notes`: unparseable_unchanged, factor_one_identity, unicode_fractions.
Added: word_ranges, partial_notes, notes_duplicates_and_empty, relative_snapping, long_string_regression.
Result: 35 passed in 0.61s · Commit: cc46a89

---

## Round 2 — critic review 3

#### Verdict
REVISE

#### Scores
Correctness 2/5 — a leading zero quantity ("0 cups") crashes the endpoint with a 500. Everything else tried was correct or an accepted limitation.
Tests 3/5 — 35/35 pass, but nothing covers a zero quantity.
Clarity 4/5 — docstrings and comments are clear and match the behaviour; the notes schema is index-based and consistent.

#### Previous findings
#1 FIXED — "2 to 3 cups" ×2 → "4 to 6 cups"; "2 or 3 cups" → "4 or 6 cups"; "2 cups water or milk" → "4 cups water or milk"; "2 tomatoes to taste" → "4 tomatoes to taste"; no false ranges.
#2 FIXED — "1 cup (240 ml) milk" ×2 → "2 cup (240 ml) milk", status "partial"; "2 eggs, beaten" fully scaled and unflagged.
#3 FIXED — `notes` is index-based; duplicates and empty lines distinguished.
#4 PARTIAL — 2% relative tolerance works (0.124 → 1/8, 0.12 → 0.12), but the formula divides by x, so x = 0 crashes (finding 1).
#5 FIXED — tests added for all listed gaps.

#### New findings
1. [Major] Zero quantity → ZeroDivisionError → HTTP 500 for the whole recipe. `_fmt` computes `abs(x - target) / x`. "0 cups" ×2, "0-1 cups", "1 to 0 cups", "0.0 g salt", "0/5 cup" all raise. Via the API, "0 cups flour" at factor=2 → 500. The old flat-tolerance code didn't crash: the fix for #4 introduced this. Fix: handle x == 0 first; add tests.
2. [Minor] Descending ranges scaled without a flag ("5 to 3 cups" → "10 to 6 cups"). Garbage in, garbage out; not blocking.
3. [Minor] "1 to 2-inch piece ginger" ×2 → "2 to 2-inch piece ginger", flagged partial — acceptable under the documented limitation.
4. [Minor] No tests for a fractional range ("1/2 to 1 cup") or a range at factor 1 (behaviour is correct).

#### Follow-ups
Not signing off because finding 1 is Major. Would sign off once fixed with tests.

---

## Supervisor direction sent with review 3

Fix #1 by handling a zero value before any division (0 prints as "0"); add tests for "0 cups", "0-1 cups", "1 to 0 cups" and an API-level test that a recipe containing "0 cups flour" returns 200. Add the #4 tests. Leave #2 and #3 as documented follow-ups. Nothing else.

---

## Round 3 — generator revision

Round 3 is committed. All 38 tests pass.

- Finding 1 (Major, zero quantity → 500): `_fmt` returns "0" for a zero value before the relative-error division. A recipe with "0 cups flour" returns 200 at factor 2. "0-1 cups" ×2 → "0-2 cups", "1 to 0 cups" → "2 to 0 cups", "0/5 cup" → "0 cup".
- Findings 2 and 3 (minor): documented follow-ups above the "Known limitations" block (descending ranges scaled but not flagged; "1 to 2-inch piece" scales the second number even though it's a size).
- Finding 4 (minor, test gaps): added.

Tests added: zero_quantities ("0 cups", "0-1 cups", "1 to 0 cups", "0 to 2 eggs", "0.0 g", "0/5 cup"), zero_quantity_api_returns_200, fractional_range_and_factor_one ("1/2 to 1 cup" ×2 → "1 to 2 cup"; unchanged at factor 1).
Result: 38 passed in 0.72s · Commit: cf13d1a

---

## Round 3 — critic review 4 (sign-off)

#### Verdict
SIGN-OFF

#### Scores
Correctness 4/5 — the zero fix holds and no 500 path was found. Residual: pathological inputs give a silently wrong value (Minor 1, 2).
Tests 4/5 — 38 passed; zero quantities covered directly and through the API. No overflow/underflow tests.
Clarity 4/5 — comments and docstrings match the behaviour; `_fmt` documents its zero early-return and the 2-significant-digit rule.

#### Previous finding
#1 FIXED — "0 cups" → "0 cups"; "0-1 cups" ×2 → "0-2 cups"; "1 to 0 cups" ×2 → "2 to 0 cups"; "0/5 cup" → "0 cup". Via the API, a recipe with ["0 cups","0-1 cups","1 to 0 cups","0/5 cup","1/0 cup","-1 cup",…] at factors 2, 1000, 0.5, 1e-300 returned 200 every time. "1/0 cup" and "-1 cup" are unscaled and flagged. Factors nan, inf, 0 → 422.

#### New findings
1. [Minor] A ~400-digit number overflows float() to inf → "inf g" with no note. Fix: isfinite guard → "unscaled".
2. [Minor] A 400-decimal-place input underflows to "0 g" with no note; factor 1e-300 renders ~300-character decimals. Pathological. Fix: if result is 0 but input isn't, return unscaled; optionally raise the factor lower bound.

Also checked: "99999999999 g" ×1000 → "99999999999000 g"; unicode digits ("٣ cups") scale; tabs/newlines preserved; "2 cups\n3 eggs" flagged partial; "None", "nan", "inf", "1e-5 g" unscaled and flagged; snapping near 0 fine.

#### Follow-ups
- isfinite guard + test; optionally clamp the factor's lower bound.
- Accepted limitations remain documented.

