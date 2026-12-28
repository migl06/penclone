# Known issues

Status: 2026-12-22 (0.2.0). Found while building the first glyph library with sample sheet v1 and rendering full pages with it.

## Feature status: what is on by default (#67)

The default path (`help`, the MCP tool list, the skill, the README “Working” list) contains only features that have an
end-to-end test and a stated limit. Features without evidence are **opt-in**: off unless you set `PENCLONE_EXPERIMENTAL=1`
(or add `--experimental` to a command; for the MCP server put the variable in its environment). Their code and tests stay.
`penclone help` lists them separately, with their limits, once the switch is on.

| Feature | State | Evidence or limit |
|---|---|---|
| Profiles from vector PDF or tablet capture, sample sheets (German, English), layout, papers, pens, PDF/SVG/PNG and editable ink, `check`, MCP server and skill | **graduated** | Installed-package test on Linux and macOS (`installed-package` job, #59); synthetic round trips; human comparisons are still small ([realism note](paper/realism.md)) |
| Combined glyph set (letters of your sentences, filled up from separate sheets, #65) | **default, human evidence open** | Closer to one writer's held-out lines than the old defaults ([decisions.md §17](decisions.md#17-one-default-glyph-library-65)); the blind test with several raters is open. Without an alphabet sheet a build takes about 45 s longer per sheet. Profiles built by an older version need `penclone profile build NAME` once |
| Glyph sets v1 and v2 (`--glyph-set v1`, `v2`) | **for comparisons** | The defaults of 0.1 |
| Optical and contextual spacing (#23) | **default, not yet graduated** | Used in every render; no measured gain yet. The default changes only with the measures of #62: keep it if they do not get worse, otherwise fall back to clearance |
| Glyph set v3 (`--glyph-set v3`) | **opt-in** | Curated letters of the old alphabet sheet; small human comparisons still tell it from your own writing |
| Habit review (`penclone habit …`, MCP `list_habits`, `discover_habits`, `decide_habit`, `set_habits_enabled`, #43) | **opt-in** | Advisory only, never changes rendering, not validated with other writers; `habit discover` finds no occurrences in profiles imported from PDF (works with capture JSON or occurrence files) |
| Scanned sample import (image or raster PDF, #4) | **opt-in** | Print handwriting only, approximate centre lines, no timing, pressure or tilt; not validated with real print handwriting. Scanned *paper* (templates, `fill`) is a separate, working feature |
| Own notes with a text of what they say (`penclone import NAME NOTES.pdf --text NOTES.txt`, #93) | **opt-in** | Print handwriting as vector strokes or capture, lines about level, after a first written sheet; no scans or photos. A line is skipped as a whole if another word fits its ink clearly better, if something is crossed out or underlined, and if it is a formula or a drawing. A word that looks much like the one in the text, a typing error in one letter or a space inside a word can pass unnoticed; letters that look like another letter are then dropped one by one. The limits come from half a sheet of one writer; on the other half 70 % of the right lines were used, and real notes have not been measured ([realism note 7.23](paper/realism.md)) |
| Capture motion statistics (#5) | **internal research** | Stored as aggregates in `layout.json` and read by `tools/motion_eval.py`; not used in rendering, not shown anywhere else |
| Word edit (#26) | **API only** | JavaScript API ([guide §9](guide.md)); no CLI or MCP command, so there is nothing to switch |

## Fixed after 0.2.0: the hyphen on the German sample sheet (#170)

In a test with letters from a public data set, every `-` learned from the German sheet came out as an M. **fixed** – a profile
built with 0.2.0 or older keeps the wrong hyphen until you rebuild it once: `penclone profile build NAME`. Not checked with a
sheet written by hand.

## A. Glyph library (sample sheet v1)

| # | Problem | Cause | Status |
|---|---|---|---|
| A1 | Small marks (colon, i-dots) were only partly replaced by synthetic dots, giving mixed shapes – e.g. a colon that reads as “°”. | Replacement only below a fixed size (0.14 em). | **fixed** – rule R1 ([rules.md](rules.md)) |
| A2 | A capital whose first stroke overshoots below the baseline reads as a different letter (e.g. N as “V”); ! and ? sat at inconsistent heights. | Row baseline taken from the 97th percentile of the row. | **fixed** – R3, R4 |
| A3 | Capitals are hardly taller than ascenders, so pairs like K/k and I/l are hard to tell apart. | Upper and lower case are written in separate rows; their size ratio cannot be measured. | open – sample sheet v2 |
| A4 | Lower-case umlauts come out clearly larger than their base letters and read as capitals. | The umlaut row is only aligned across pages, not to the x-height. | **fixed** – R2 |
| A5 | Single letters can end up smaller than the x-height. | Same cause as A3. | open – sample sheet v2 |
| A6 | A variant can look like another letter (e.g. a k with a loop reads as h). | – | **fixed** – R5 (thresholds still an assumption) |
| A7 | Tiny pen-down strokes were turned into visible dots. | Dot replacement applied to every small stroke. | **fixed** – R1 |
| A8 | Uneven gaps and misplaced punctuation/operators. | Pooled clearance and word-gap defaults ignore ordered glyph pairs and symbol baselines. | open – measured letter/punctuation pairs and operator contexts implemented; preliminary mixed-style CharLoc pilot did not beat clearance. On held-out lines of 16 print-like IAM-OnDB writers no letter-spacing rule is clearly closer to the writer, and pair corrections add nothing measurable ([paper §7.28](paper/realism.md)); the default stays. Pending: German text, writers with a sample sheet, punctuation and operators, human evaluation |

## B. Naturalness

1. **Few variants per character** (3 with sample sheet v1). Repetition shows in frequent letters. Haines et al. only allow
   substitutes below 8 exact matches → target 6–8 variants for frequent characters.
2. **Variants from alphabet rows, not words.** Letters in a row are written more carefully than in words, and first/last letters
   of a word are written differently (Srihari et al. 2002, cited by Haines). Glyphs carry no word position yet.
3. ~~**No line level.**~~ – **fixed** (P2): every line gets a slow baseline drift that returns to the line (Ornstein-Uhlenbeck
   process), a small slope and a slightly varying start; word gaps vary. All of these are **measured from the writer's own sample
   sheet v2** (`pipeline/measure_layout.py` → `layout.json` in the profile), see [research.md §13](research.md#13-line-habits-measured-from-the-writers-own-sample).
4. **Deformation without a motor basis.** ~~Two sine waves bend all strokes of a glyph alike.~~ – **fixed** (round 7): the sine wobble is off by default; it made strokes shaky that the writer draws smooth (paper §7.8). What replaces it is variation of size, width and slant per use (jitter). Still open: research varies the movement
   (sigma-lognormal, ±15 % on µ and σ). PDF exports have no timestamps; tablet capture records time, pressure and tilt. The layout builder now stores aggregate capture statistics in `layout.json`, and `tools/motion_eval.py` evaluates missingness, reliability, cross-writer variation and bounded held-out candidates, but all motion signals remain descriptive-only (`enabled: false`) pending multi-writer consented human evaluation.
5. **Strokes look digital** – *partly fixed* (P3): pens set colour, width and opacity; the iPad look varies the width along the
   stroke (simulated pressure, tapered ends); pencil grain in SVG. Capture pressure is recorded and evaluated descriptively (`tools/motion_eval.py`), but remains disabled for rendering until multi-writer evaluation shows a benefit. Still open: ink model for ballpoints (darker where slow), pencil
   grain in PDF, bold as retracing.
6. **Highlighter** – not built yet in the new engine.

## C. Engineering

1. ~~Page-specific row thresholds and a special case for swapped rows~~ – **fixed**: rows and their order are detected
   automatically (`pipeline/rows.py`).
2. ~~**The renderer depends on a host HTML page.**~~ – **fixed** (P2): `engine/` lays out text and writes SVG and PDF itself, in
   Node and in the browser, without DOM or dependencies (`penclone render`). The old injected renderer `engine/handwriting.js`
   is kept only for existing HTML pages.
3. ~~**One `<span>` + one `<svg>` per character**~~ – **fixed** (P2): one path per line and stroke width; strokes simplified to
   0.02 mm and written as straight segments. A test page of 14 lines: 55 KB PDF (before: several MB per page).
4. ~~**No hyphenation.**~~ – **fixed** (P2): Liang's algorithm with the TeX patterns `de-1996`. A word is split only if it would
   otherwise leave a large gap at the end of the line (6 x-heights, assumption) or does not fit on a line of its own.
5. ~~**One global random stream.**~~ – **fixed** (P2): every decision has its own stream keyed by what it decides (word text and
   occurrence, line); editing a word leaves the other lines unchanged (tested).
6. **Missing characters** – *partly fixed* (P2): typographic look-alikes (’ → ', — → –) and the base letter of accented letters
   (é → e) are used and reported; anything else is left out and reported instead of falling back to a font. The AI asks the user
   whether to write them on a small character sheet (`penclone sample-sheet --chars`), leave them out or replace them (P3). Still
   open: compose new characters from existing strokes.
7. **Partial user-facing quality check.** `penclone check` and JSON render/fill results locally flag missing or substituted
   characters, words wider than their line, and ink extending past a page edge, with page/line and a next action. These
   geometric checks neither judge legibility nor detect all overlaps or suspicious punctuation. Research runs report OCR
   character error rate, HWD/C2ST and forced-choice comparisons ([realism note](paper/realism.md)), but human comparisons so
   far use one rater. Broader validation is still needed before treating a glyph set as generally reliable.
8. **Local handwriting habit review is unvalidated and advisory-only, and opt-in** (`PENCLONE_EXPERIMENTAL=1`). `penclone habit` (`list`, `discover`, `inspect`,
   `correct`, `adopt`, `ignore`, `enable`, `disable`) and the MCP tools (`list_habits`, `discover_habits`, `decide_habit`,
   `set_habits_enabled`) can surface candidate habits from local known-text/occurrence files or sample-v2 captures.
   Findings never change rendering, are not validated for accuracy with real writers, MCP returns aggregate counts only
   (never strokes, images, or occurrence crops), and `inspect`/`correct` are local CLI-only.

## Roadmap

| Step | What | Result |
|---|---|---|
| **P0** ✓ | A1, A2, A4, A6, A7 as general rules R1–R5; automatic row detection | done |
| P1 | Sample sheet v2: given German sentences, mixed case, word positions; iPad capture page | fixes A3, A5, A8, B1, B2 at the root. **Done so far:** sheet generator, import and glyph build (`make_sheet.py`, `segment_v2.py`, `build_glyphs_v2.py`), tested with synthetic handwriting; **tested on one real sheet:** with a first glyph library as templates (`--templates`) 159 of 335 words aligned, lower-case letters mostly clean, i/Ä/ß still weak and the run takes ~100 s; **profile integration done** (`profiles.py add-sample`; `build` writes `glyphs-v2.json` and, when v1 glyphs exist, curated `glyphs-v3.json`; `auto` still selects v1 when `glyphs.json` exists. Keep v2/v3 experimental pending broader human evaluation); **iPad capture page done** (`penclone capture`); **open:** rules R3/R5 for v2, dot of the i, speed, using time and pressure |
| **P2** ✓ | DOM-free engine: own layout + hyphenation, line model measured from the sample, per-position seeds, one path per line; `penclone render` | C2–C5, B3 fixed, C6 partly |
| **P3** ✓ | Paper (built-in + own scans), pens, iPad output; CLI, MCP server and skill; worksheet filling; character sheets | [decisions.md §14](decisions.md#14-paper-pens-worksheets-mcp-server-and-skill-p3); open: detect-fields, highlighter, ink model |
| P4 | User-facing quality checks and broader validation | local glyph/overflow/page-edge warnings done; improve visual-defect detection and evaluate with more writers and raters; research OCR/HWD/blind-test runs are not product checks |
| P5 | **Validate the general rules with other writers**, privacy-preserving: `penclone validate` computes only anonymous statistics (no strokes, no images) that volunteers post in an issue | tool + issue form done; collecting answers open |
| P6 | **Packaging and user guide**: one npm package (CLI + MCP server; pipeline ported to TypeScript or shipped via pipx so users need no manual Python setup) + end-user guide (EN/DE) | done: published since `0.1.0-beta.1`; `penclone setup` provides the Python environment and, where needed, Python itself (#60, #79), and poppler is no longer needed (#78, [decisions.md §15](decisions.md#15-pdfs-and-png-without-poppler-78)) |
