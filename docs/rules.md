# General glyph rules

These rules are built into the pipeline (`pipeline/build_glyphs.py`). They are **the same for everyone**, users cannot change
them, and they are changed only through reviewed pull requests. Each rule states its evidence type
([evidence policy](decisions.md#5-evidence-policy)): **S** = cited source, **M** = measured on the writer's own samples,
**A** = assumption (to be validated, see P4 in [known-issues.md](known-issues.md)).

`--no-fixes` switches all of them off and reproduces the raw pipeline output (used to check that nothing else changed).

| Rule | What it does | Why | Evidence |
|---|---|---|---|
| **R1 Marks stay as written** | Small strokes (i-dots, colon, period, …) are kept exactly as drawn; they are never replaced by synthetic dots (only R11 limits their size). | It is the writer's handwriting; glyph-based synthesis reuses the writer's own glyphs (Haines et al. 2016). Replacing only some marks produced mixed shapes (a colon that read as “°”). | S + user feedback |
| **R2 Umlaut size** | The body of ä ö ü Ä Ö Ü takes the median width and height of the writer's own a o u A O U; dots/dashes keep their size and gap. | Umlauts written in their own sample row can come out clearly larger than their base letters and then read as capitals. | M |
| **R3 Baseline for letters without descender** | Letters and digits that have no descender (all except g j p q y f ß J Q and the old-style figures 3 4 5 7 9) end at the baseline: a stroke that reaches further below than the tolerance is compressed from its top. Tolerance = max(0.06 em, 95th percentile of the writer's own overshoots). | A single stroke overshooting below the baseline (e.g. the first stroke of an N) can make a letter read as another one (N as “V”). Old-style figures 3 4 5 7 9 descend by typographic convention. | M (tolerance) + S (descender classes) |
| **R4 ! and ? on the baseline** | Their lowest point is placed on the baseline. | Punctuation is placed at fixed heights because the sample rows place it inconsistently (Haines et al. 2016 do the same). | S |
| **R5 Confusable variants are not used** | A variant is skipped if it is almost identical to a variant of a different character (chamfer distance < 0.25 px on a 0.025 em raster) **and** less than half as far from it as from its own variants. The most out-of-place variant of a pair is dropped, and at least 2 variants always remain. Upper/lower case of the same letter are not compared. | A variant can look like another letter (e.g. a k written with a loop reads as h). Legibility comes first. | A (thresholds, calibrated on one writer; to be validated with an OCR legibility check) |
| **R6 Width and depth as in sentences** | Every sheet-v1 letter gets the width, and every descender the depth below the baseline, that the writer's letters have in running text: the median over the sentence cuts of that character (cuts joined to a neighbour left out) against the same letter on the sheet, drawn towards "no change" with the weight of 3 cuts, and clipped (width 0.8 to 1.8, depth 0.7 to 2.2). Characters with fewer than 4 accepted cuts keep the width and depth of the sheet (#33). | Letters written one by one are narrower than in sentences, and by a different amount per letter. | **M**: first writer 27 % wider on average, 0 to 69 % by letter, g 2.5 times deeper; effect measured in [paper §7.6](paper/realism.md) |
| **R7 One height per capital class** | Capitals and the ascenders b d h k l go to the writer's height of their class (capitals 1.63, ascenders 1.63 x-heights on the first writer), drawn towards the letter's own measured height with the weight of 3 cuts; without cuts: the class height. f, whose height differs between writers, is left out (#33). | The single letters of the alphabet sheet differ among each other far more than the writer's capitals do (J 1.3 to Y 2.05 against 1.4 to 1.7 x-heights). | **M**; neutral on every image measure ([paper §7.8](paper/realism.md)) |
| **R8 Space before and after punctuation as the writer does** | Pairs with a comma, period, colon, quote, bracket, hyphen ... draw their clearance from the writer's own punctuation pairs (at least 8 measured), not from the letter pairs. | The writer leaves more white there (median 0.59 and 0.84 against 0.43 x-heights between letters). | **M**, small sample (21 pairs) |
| **R9 Slant as in sentences** | Every letter leans as much as the writer's letters of that character lean in sentences (median slant of the near-vertical stroke parts, from at least 4 accepted cuts; characters with fewer keep the slant of the sheet, #33), counted after the width of R6. | The sentence letters lean 16.1° on average, the single letters 10.5°. | **M**; [paper §7.9](paper/realism.md) |
| **R10 Digits and brackets** | Digits get the height and width of the writer's digits in sentences, pooled over all digits (at least 8 cuts); brackets reach from the ascender height to the depth below the baseline that the writer's own bracket has (0.09 em if there is none). | Single digits are written smaller and narrower, brackets float above the baseline on the sheet. | **M** (21 digit cuts, 1 bracket cut), the bracket depth otherwise **A** |
| **R11 Dots not larger than in sentences** | A dot of a separately written `. : ; ! ? … ·` that is larger than the 90th percentile of the writer's periods in sentences (at least 8) is shrunk to that size around its centre. Smaller dots, comma tails and stems stay as written (R1). | Written one by one, dots become slow rings: a colon in a time read as two small circles (#156). | **M** on one writer (0.25 em on the sheet, 0.15 em in sentences); the 8 cuts and the percentile are **A** |

## Personal overrides (optional)

A profile may contain **overrides** for exceptions the general rules do not cover. They are normally empty, are logged with
date and reason, and are meant as a last resort, not as the normal way to fix a handwriting:

```bash
python3 pipeline/profiles.py override NAME clean-dots ';!' --why "..."   # turn these marks into synthetic dots
python3 pipeline/profiles.py override NAME align-cap N --why "..."       # each stroke spans baseline..cap height
python3 pipeline/profiles.py block NAME k alphabet-v1:p3 --why "..."     # do not use one variant
```

If you need an override, please open an issue: it usually means a general rule is missing.
