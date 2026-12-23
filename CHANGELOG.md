# Changelog

## Unreleased

- **A plain summary after a build (#163):** `penclone import` and `penclone profile build` now say in one or two sentences how many letters came out of how many words. The diagnostics of the pipeline, partly in German, are shown only when a build fails. The built files do not change.

- **Letter gaps that hold a word together (#161):** a word is now written narrow or wide as a whole, as one measured writer does, instead of drawing every gap on its own. The overall distribution of the gaps stays that of your samples. No rebuild is needed (`docs/paper/realism.md` 7.26).

- **Fewer broken letters (#159):** letters that are only a piece (an `n` that is one bar) or hold a stroke of the letter before are left out. On synthetic writers the wrong letters fall from 57 to 45 of about 6,300, without an alphabet sheet from 119 to 100 of about 6,700. Run `penclone profile build NAME` to apply it.

- **No more rings for colons (#156):** the dots of separately written `. : ; ! ?` are shrunk to the size of your periods in sentences if they are larger. Run `penclone profile build NAME` to apply it to an existing profile.

- **Chosen or random extra sentences (#91, research):** `research/sample_choice.py` compares random sentences, the coverage rule of the guided sheets and an uncertainty rule with the same writing time. On 32 writers of IAM-OnDB no choice brings the letters closer to the hand than random sentences do; coverage only leaves fewer characters missing. Nothing in the product changes (`docs/paper/realism.md` 7.25).

- **Line habits without a transcript (#94, research):** `research/line_habits.py` measures size, spacing, slant, slope, drift and gaps on pages whose text is not known, and skips dark photos and drawings with a reason. On IAM-OnDB slant and baseline drift can be read without the text; the gaps, line spacing and x-height cannot yet, because the letter size is misread. Nothing is used for rendering (`docs/paper/realism.md` 7.24).

- **Clear messages for ordinary mistakes (#152):** a wrong or missing file, a text that is empty or not plain text, an output folder that does not exist, the empty sheet imported instead of the written one, and a full disk during `penclone setup` now end with one sentence that names the cause and the next step instead of a Python or Node error. Profile names can no longer contain `/`, `\` or `..`, which wrote outside the data folder. A command that is used wrongly exits with status 2 instead of 0. `template add` uses the active handwriting when `--profile` is missing, and a text file may start with a byte order mark (Windows Notepad).

- **Your own notes as material (#93, experimental, off by default):** `penclone import NAME notes.pdf --text notes.txt --experimental` adds pages you have already written on a tablet, if you have a text of what they say. penclone finds the lines, matches them to the text and cuts letters only from lines whose ink no other word fits better; lines with extra, missing or crossed-out words, formulas and drawings are skipped and listed. The notes are one more source of the profile: `profile sources` lists them, `profile remove-source` removes them, and a failed import changes nothing. A written sample sheet is still the start. Print handwriting and vector strokes only. Tested with synthetic writers and one sheet of a real writer, not yet with real notes (`docs/paper/realism.md` 7.23).
- **Faster profile builds (#65):** comparing letter shapes no longer loops over single points. The built files are byte-identical.
- **One library for every profile (#65):** penclone now writes with the letters of your sentences, chosen word by word, with your real joins and without touching letters. Characters with fewer than 3 sentence letters are filled up from the character sheets and the alphabet sheet. On held-out lines of one writer this is closer to the writer than the old defaults, which stay available as `--glyph-set v1` and `v2`. **Existing profiles:** run `penclone profile build NAME` once; nothing has to be written. `penclone status` says so.

- **Calculations and units as narrow as you write them (#147):** `6 · 8 = 48` and `24 €` no longer get full word gaps. The build finds the words of a line by aligning it to its text, so lines with signs are measured too (301 instead of 159 gaps of one real sheet), and pools all signs next to a number. A sign from the alphabet sheet now stands at the measured height; before, that height was added to its own. Run `penclone profile build NAME` to measure an existing profile again.

- **No floating letters in the combined library (#145, off by default like the library):** a letter or digit that stands more than 0.35 x-heights off its usual height is left out. On held-out lines of one writer the share of such letters falls from 8.1 % to 6.3 % (writer 5.4 %). Run `penclone profile build NAME --experimental` to apply it.

- **One hand or two styles (#95, research):** `research/style_difference.py` compares the letters of two written sources of a writer with the variation inside each source and says *pool* or *separate*. On 65 writers of IAM-OnDB it separates one hand in 2 cases and two hands in all 65. Pooling stays the default, because no second style of one writer has been measured yet (`docs/paper/realism.md` 7.20).

- **How varied a profile's letters are (#72):** `penclone report` (MCP `glyph_report`) now says how many really different variants every letter has and how many look-alike pairs a page will show, next to what a hand does by itself (about 3 % of the pairs, measured on 63 writers of IAM-OnDB), and grades each letter *enough*, *thin* or *too few*. It needs a written sentence sheet. On one writer's held-out sentences the prediction is 1.3 to 2.8 points off per letter, a plain count of variants 2.3 to 18.5. The limits of the grades are assumptions. `status` and the guided sheets still use the count; `docs/paper/realism.md` 7.12 says why. Rendering is unchanged.

- **Blind test ready for several raters (#62, research):** `research/blind_test.py` makes one form for each of four raters, the last page saves the answers as a file, and `--score` compares the versions over all raters. Cached training results of `research/` are no longer reused after the handwriting or the code changed; before, a blind test could mix letter spacing measured by an old version with new letters. `docs/paper/realism.md` 7.19 checks the release gate for the defect counters: not met for every counter.

- **One library for every profile, prepared (#65, off by default):** `--glyph-set combined` writes with the letters of your sentences, filled up from the character sheets and the alphabet sheet where a character has fewer than 3. Profiles without an alphabet sheet are built the same way, with their own clean letters as templates. On one writer's held-out sentences it is closer to the writer than today's defaults (`docs/paper/realism.md` 7.18). It needs `penclone profile build NAME --experimental`. `auto` does not change before the blind test. The results of `render` and `fill` now name the glyph library (`glyphSet`).

- **Guided sheets (#64):** `penclone sample-sheet --next --profile NAME` (or `penclone capture NAME --next`, MCP `next: true`) makes a sheet of about 15 minutes with the German sentences that fill what the profile still lacks: capitals, rare letters, digits and punctuation in context. `penclone status` recommends it, and names characters whose cuts are nearly always rejected, for which a character sheet is the better way. Every sheet prints its estimated writing time. On synthetic writers two guided sheets bring 26 and 20 thin characters to 0 for the two clear styles; no real writer has written one yet. The first sheet is unchanged.

- **Real joins only (#66, research, off by default):** most joins that the experiments measured were misplaced letter cuts. A join now counts only if a pen lift does not explain the ink as well; for writer A the rate falls from 0.078 to 0.023, nearly all of it one letter pair. `style.units` no longer places half of a joined pair next to an unjoined letter, and the layout reports the joined letters of every word (`joins`). The new experiment K7 is the first version whose join rate, size, width and baseline variation all lie in the writer's range (one writer; no human rating yet; `docs/paper/realism.md` 7.16).

- **No piece of the next letter in a cut (#128):** where the cuts with and without templates hold different ink, the build now takes the border at the pen lift if the letters fit about as well there, and rejects the letters otherwise. On one real sheet 560 instead of 546 cuts are kept, and 2.5 % instead of 5.0 % have a counted defect; on synthetic writers wrong cuts drop from 105 to 35 of about 10,085. Existing profiles change when they are built again. The limits are assumptions; numbers: `docs/paper/realism.md` 7.15.

- **Balanced sides in the blind test (#129, research):** `research/blind_test.py` puts the real line on each side equally often per version and form, in random order. `--score` also shows the result per side and the share of A answers, and marks several forms of one rater as not independent. Old answer files can still be scored.

- **Wrong characters and stray dots in letter cuts (#124):** with v1 glyphs as templates, the build now finds the words of a written line by aligning the whole line to its text instead of by the widest gaps, which shifted in lines with many digits and signs. The end of a stroke that was cut off with the neighbouring letter goes back to its letter. On one real sheet 225 instead of 160 of 335 words are aligned and 546 instead of 376 cuts kept, with the same defect share. Existing profiles change when they are built again. Numbers and limits: `docs/paper/realism.md` 7.14.

- **Letter cuts are scored in CI (#126):** `tests/quality/` writes the sample sentences with synthetic writers whose ink is known, scores both segmentations and the agreement gate, and fails when a score drops below the stored baseline. The scores catch a loss of quality; they do not replace tests with real handwriting. Tolerances and writer styles are assumptions.

- **No empty line after an over-long word (#118):** a word wider than the line is still written past the margin and reported, but no longer leaves an empty line behind it.

- **Slow changes along a line and down a page (#70, research):** measured on 65 writers with `research/page_drift.py`; the trends are smaller than the variation inside a line, so rendering does not change (`docs/paper/realism.md` 7.13).

- **Coverage model (#72, research):** `research/coverage.py` computes how many really different variants a character has and predicts the repeats in a text; results in `docs/paper/realism.md` 7.12. `status` and `report` are unchanged.

- **Letters of a word chosen together (#66, research):** the engine style `units` picks the variants of a word with join costs, so that letter pairs and words from the writer's own sentences stay together. It is off by default and no command uses it yet; the measurements, including what did not improve (joins), are in `docs/paper/realism.md` 7.11.

- **Line-defect counters and blind-test kit (#62):** `research/line_defects.py` counts local defects on whole held-out lines, real and generated alike, and lets a classifier take the blind test; the baseline for 0.1.0-beta.2 is in `docs/paper/realism.md` 7.10. `research/blind_test.py` now compares several versions in one session with counterbalanced forms, extra answers and a result per rater. The blind test itself still needs raters. Letter alignment is about 3.7 times faster with identical results.

- **Pen strokes stored as PDF annotations are read again (#111):** many note apps export the pen as ink annotations. Since the move to PDFium (#78, not released) such a sheet looked empty and a profile could not be rebuilt from it. Visible annotations are now flattened in memory before the strokes are read; the file is not changed.

- **Pressure strokes from Xournal++ (#113):** a PDF with one path per segment is now read as whole pen strokes; before, each letter arrived as many two-point strokes. Checked with synthetic files and cairo, not with an export of the app itself.

- **Lengths are checked (#117):** zero or negative line spacing, grid, size, width, page or worksheet box, a negative margin and a fractional `--pages` now stop with one line that names the option. Before, they ended with `Invalid array length` or wrote a broken page.

- **Near-duplicate pages (#95):** an import now recognises a rescan or a second export of a page the profile already holds by comparing the ink (aligned by shift, scale and turn), leaves it out and says so; if every page is a repeat, nothing is imported. `penclone profile remove-source NAME ID --page N --confirm` stops using one page of a sheet and rebuilds the rest. The limits (1.5 pt, 90 % of the ink) are assumptions; on synthetic pages rescans match 99 % and the same text written again about 50 %.

- **Cut-defect counters (#108):** `pipeline/cut_defects.py` counts four kinds of defective letter cuts automatically: stubs, overlap with the neighbouring cut, size outliers and slant outliers (thresholds are assumptions; the slant limit widens for characters whose slant varies a lot in the writer's own cuts). The build writes the counts of the cuts that reach it into `report-v2.json` (`cut_defects`), and `research/cut_defect_share.py PROFILE` compares all, kept and rejected cuts of a local profile with the agreement gate of #63. Only aggregate counts are printed. The counters are not validated by eye yet.

- **Agreement gate for letter cuts (#63):** when a profile has v1 glyphs to use as templates, the sample-v2 build now keeps a letter cut of the template alignment only if cluster counting (no templates) cut the same letter of the same word at the same place (box overlap of at least 0.6, an assumption). Words that only the alignment could cut are rejected too: fewer letters, cleaner letters. It is on by default, deterministic and needs no review step; `build_glyphs_v2.py --no-gate` turns it off. `report-v2.json` and `penclone report` list per character how many letters were found, rejected by the gate and kept. The defect share of the kept cuts is not measured yet (target at most 5 %, assumption; needs the counters of #62).

- **Windows (#73):** the data folder is `%LOCALAPPDATA%\penclone`, the Python pipeline runs in UTF-8 mode (the console code page turned `§` into `?`), and `penclone status` no longer calls Windows untested. CI runs the whole user flow on `windows-latest`, with a system Python and with the private one.

- **No system Python needed (#79):** `penclone setup` builds the environment from a system Python 3.9 or newer when there is one, and otherwise (or when pip finds no wheels for it) downloads a pinned uv from its GitHub release, checks the SHA-256, and lets uv install a private Python 3.12 into penclone's data folder. `penclone setup --managed` always does this; `--python PATH` and `PYTHON` still win and never download. `penclone status` now answers a missing or too old Python with `penclone setup`. CI runs the whole user flow on Linux and macOS with no Python on the `PATH`. Every download is listed in [SECURITY.md](SECURITY.md#downloads); the decision is in [docs/decisions.md §16](docs/decisions.md#16-a-private-python-with-a-pinned-uv-79).

- **No more poppler (#78):** PDFs are read with PDFium through `pypdfium2` (a pip package, now in `pipeline/requirements.txt`) and PNG output and previews are made in Node.js with `@resvg/resvg-wasm` (npm). `pdftocairo` and `pdftoppm` are no longer called, `penclone status` no longer asks for poppler, and `penclone setup` installs `pypdfium2`. Stroke coordinates now equal the numbers in the PDF; the old route drew an A4 page 0.12 % smaller. Profiles already built keep working. Rationale, measurements and licences: [docs/decisions.md §15](docs/decisions.md#15-pdfs-and-png-without-poppler-78).

## 0.1.0-beta.2 — Spacing, habit review, motion evaluation & MCP Registry metadata

- **Optical & contextual spacing (experimental):** Add profile-measured letter/punctuation pair clearance, operator spacing, matched delimiter selection, and held-out spacing evaluation (`tools/spacing_eval.py`). No spacing gain has been shown across writers yet.
- **Writer-constrained v3 glyphs (experimental):** Constrain v3 rendering to writer-observed character and pair evidence; `auto` keeps v1 (`glyphs.json`) as the default renderer.
- **Word-level ink edits (prototype):** Add single-line in-memory `replaceWord` and `undoWordEdit` APIs for regenerating individual words without changing untouched ink.
- **Local handwriting habit review (unvalidated):** Add `penclone habit` (`list`, `discover`, `inspect`, `correct`, `adopt`, `ignore`, `enable`, `disable`) and MCP tools (`list_habits`, `discover_habits`, `decide_habit`, `set_habits_enabled`). Findings are not writer-validated, never change rendering, and MCP returns aggregate counts only.
- **Capture motion evaluation (descriptive-only):** Record aggregate capture motion summaries in `layout.json` and add `tools/motion_eval.py`; all motion signals remain disabled (`enabled: false`) for rendering pending multi-writer human evaluation.
- **Project site, MCP Registry metadata & docs:** Add bilingual static project site (`https://migl06.github.io/penclone/` and `/de/`), `mcpName` in `package.json` and `server.json`, README workflow and text-style boundary summaries, and automated GitHub pre-release creation after npm publish.

## 0.1.0-beta.1 — Beta preview

First packaged beta preview of penclone.

- Render typed German or English text in a profile built from the writer's own print handwriting.
- Export PDF, SVG, PNG, and editable ink for Xournal++, InkML, and Excalidraw.
- Create and manage local handwriting profiles from tablet strokes; sample-sheet scan import is experimental.
- Use the same core workflow through the CLI, MCP server, and Agent Skill.
- Check detectable missing glyphs, substitutions, line overflow, and page-edge clipping locally.
- Confirm before saving renders or worksheets that omit characters missing from the profile.

Known limits: generated writing can still be distinguished from the writer's own; quality evaluation across writers and raters
is incomplete. Joined cursive is unsupported. Scan import is experimental and expects a penclone sample sheet. Installation
requires Node.js, Python packages, and Poppler for scan and worksheet operations; see the [guide](docs/guide.md).
