# Research: how to render text in someone's own handwriting (with German in mind)

Status: 2026-11-16. Each source states **how deeply it was read**: full text, slides, README, or only an abstract/summary.
Numbers are only taken from sources that were actually read. Sources added since 2026-12-09 also carry a **grade** in code
style, `peer-reviewed`, `preprint/docs`, `student` or `informal`, defined in the
[evidence policy](decisions.md#5-evidence-policy) (#97); an entry without a grade has not been graded yet.

## 1. Glyph-based synthesis: “My Text in Your Handwriting” (Haines, Mac Aodha, Brostow, ACM TOG 2016)

Read: **full text** (author version, [UCL Discovery](https://discovery.ucl.ac.uk/10075697/7/Brostow_My%20Text%20in%20Your%20Handwriting_AAM2.pdf),
[project page](https://reality.tf.fau.de/projects/haines/haines16handwriting.html), DOI 10.1145/2886099).

The closest work to penclone: real glyphs from a writing sample, recombined.

| Topic | What the paper does | What penclone takes |
|---|---|---|
| Writing sample | about 4 A4 pages, every other line, 10–30 min. **Full sentences**, chosen automatically to cover frequent letters *and letter pairs* (a Scrabble-like cost plus a pair term). Unfamiliar text makes writers hesitate, which changes the writing. | New sample from **German** sentences, chosen by German letter and pair frequency. |
| Position in word | Glyphs are tagged start / middle / end of word, because first and last letters are written differently (citing Srihari et al. 2002). | Position tag per glyph. |
| Number of variants | Substitutes (wrong position, lower case for upper case) are only allowed with **fewer than 8** exact matches. | Target 6–8 variants for frequent characters. |
| Glyph choice | Dynamic programming over the word; cost = glyph fits + neighbours fit (stroke width, joins). **Pairs that were adjacent in the sample cost 0**, so short words are often copied whole. Repetition is avoided by Gumbel noise on the costs (λ = 10 η). | Prefer pairs from the sample; replace “never the same variant twice” with soft costs. |
| Horizontal spacing | Uniform draw from the range of offsets the neighbouring glyphs had in the sample. | Learn spacing from real text instead of a pure minimum distance. |
| Height / baseline | **Kalman smoothing** along the line: each glyph wants to sit on the rule (weakly, σ = 1 line height), neighbours want the vertical offset from the sample. Text drifts away and returns (“arcs, as the hand pivots”). | Line model instead of an independent random walk per word. |
| Punctuation | Fixed height above the baseline, otherwise the model confuses comma and apostrophe. | Already done this way. |
| Pen | Ink texture is taken from the scan; the pen can be replaced (ballpoint, HB pencil, fountain pen, gel, marker). Tablet samples have **no texture** and look unnatural. For printing, inkjet beats laser. | Pen texture has to be synthesised because penclone's samples come from an iPad. |

## 2. Varying movement instead of shape: the sigma-lognormal model

Read: **slides** (Martín-Albo, Plamondon, Vidal, ICFHR 2014,
[PDF](https://iapr.org/archives/icfhr2014/wp-content/uploads/2015/02/ICFHR2014-Albo.pdf)).

- A stroke is decomposed into sub-movements with 6 parameters each (D, t₀, µ, σ, θ_start, θ_end); speed follows a lognormal curve.
- Human-like variation = **perturb µ and σ uniformly by ±15 %**, then integrate the velocity again.
- Requires **timestamps** per point. The PDF export has none, so this needs capture on the iPad (see [decisions.md](decisions.md)).

## 3. Line-level distortion: Varga & Bunke

Read: **abstracts/summaries only** ([IJPRAI 2004](https://worldscientific.com/doi/abs/10.1142/S0218001404003666),
[calibration by Cheng & Lopresti 2010](https://engineering.lehigh.edu/sites/engineering.lehigh.edu/files/_DEPARTMENTS/cse/research/tech-reports/2010/LU-CSE-10-003.pdf)).

- Whole text lines are distorted with **slowly varying functions** (“CosineWave” = concatenated cosine half-waves of random length):
  shear, scale, baseline and stroke width change gradually along the line.
- No concrete parameter ranges found. The idea fits gap B3 (no line level) exactly.

## 4. Pen and paper

- **Ballpoint:** Franke & Rose, “Ink-Deposition Model” (IWFHR 2004; read: summary only,
  [PDF](https://rdg.ext.hitachi.co.jp/iwfhr9/AfterWS/IWFHR9-Proceedings/docs/029_x_franke-Ink-Dep.pdf)). Ink amount depends on
  force and speed; with position, speed and force, traces were hard to tell from genuine ones. Ballpoint paste shows typical inner
  trace patterns (striations, skips).
- **Pencil:** Sousa & Buchanan, “Observational Models of Graphite Pencil Materials” (Computer Graphics Forum 2000; read: abstract
  only, [EG Digital Library](https://diglib.eg.org/handle/10.2312/8605)). Result depends on lead composition, **paper texture**
  and pressure → pencil = grey value × paper grain noise × pressure.
- **Estimating speed without timestamps:** the two-thirds power law of motor control (Lacquaniti et al. 1983: speed ∝ curvature^(−1/3),
  i.e. slower in curves) is a standard result; **not re-read here**. It lets us estimate from shape where the pen was slow (more ink)
  and fast (thinner, lighter).
- **iPad look:** [perfect-freehand](https://github.com/steveruizok/perfect-freehand) (read: README). Stroke width from simulated
  pressure (point spacing), options `thinning`, `smoothing`, `streamline`, `taper` – the look of note-taking apps.
- **German paper formats:** Lineatur 22 = 5 mm squares without margin, 26 = 5 mm squares with margin, 28 = squares with double
  margin, 27 = lined with double margin (9 mm line spacing according to one retailer; not double-checked), e.g.
  [familie.de](https://www.familie.de/testberichte/lineaturen-so-findet-ihr-das-richtige-heft-fuer-euer-schulkind--01GZRDJNST98W54VMBMP8X9VGQ).

## 5. What makes German special

| Point | Consequence | Source |
|---|---|---|
| Characters: ä ö ü ß Ä Ö Ü, „ “ ‚ ‘, » «, €, § | The German character set is a superset of English; English costs almost nothing extra afterwards. | – |
| **All nouns are capitalised** | Far more capitals than in English → upper/lower ratio (A3) and capital variants matter more. | – |
| Most frequent pairs: ER, EN, CH, DE, EI, ND, TE, IN, IE, GE (SS most frequent double letter) | These pairs belong in the sample several times; record “ch”, “ck”, “sch”, “tz”, “st” as units. | [Uni Wuppertal](https://ddi.uni-wuppertal.de/fileadmin/informatikdidaktik/OER/Spioncamp/buchstabenhaeufigkeit-station.pdf), [HU Berlin](https://www2.informatik.hu-berlin.de/Forschung_Lehre/algorithmenII/Lehre/WS2005-2006/Kryptologie_1/tabellen.pdf) |
| **Long compound words** | Hyphenation is mandatory. Liang's algorithm with TeX patterns (`de-1996` = reformed spelling). German patterns ≈ 81 KB (English ≈ 27 KB). | [Hyphenopoly](https://github.com/mnater/Hyphenopoly), [hyphen (npm)](https://github.com/ytiurin/hyphen) |
| Pangram with umlauts and ß | e.g. “Victor jagt zwölf Boxkämpfer quer über den großen Sylter Deich” as the first sentence of the sample. | – |

### The English sample sheet (#68)

`pipeline/sentences_en.py` is chosen the same way as the German set: a pool of sentences written for penclone, then a greedy
selection until the targets for every letter, capital, digit, punctuation mark and frequent pair are met.

| Point | Consequence | Source |
|---|---|---|
| Letter order e t a o i n s r h l d c u m f p g w y b v k x j q z (counted over 3.56 trillion letters of the Google Books Ngrams, English version 20120701, words with at least 100,000 mentions, letters A–Z only) | The 13 most frequent letters get 8 variants each, the next seven (m f p g w y b) 6, the last six 3; the numbers are assumptions, like the German `enisratdhulcgmobwfkzpv`. | [Norvig, “English Letter Frequency Counts: Mayzner Revisited or ETAOIN SRHLDCU”](https://www.norvig.com/mayzner.html) |
| The 30 most frequent bigrams: TH, HE, IN, ER, AN, RE, ON, AT, EN, ND, TI, ES, OR, TE, OF, ED, IS, IT, AL, AR, ST, TO, NT, NG, SE, HA, AS, OU, IO, LE | Each belongs in the sample at least three times; the page ranks 50 bigrams, `PAIRS` takes the first 30. | same page (table of the 50 most frequent bigrams) |
| ING, THE, AND, ION, GHT, WH | The page has no table of three-letter sequences, so these six targets are assumptions (common word endings and beginnings). | – |
| Apostrophes in contractions (don't, it's, they're) and straight quotes | English text has far more apostrophes than German; ’ and ‘ are drawn with the glyph of the plain `'` (`engine/glyphs.js`). | – |
| No umlauts, no ß, no „ “ | The English set contains none of them. The German set stays a superset for characters, not for sentences. | – |

The counts per character are assumptions, not measurements (docs/rules.md). The coverage targets are checked with the synthetic
writer in `tests/test_sheet_v2.py` (`english_round_trip`); no real writer has written the English sheet yet.

## 6. Fonts instead of an engine? (OpenType)

Read: tutorials/forum posts ([High-Logic](https://www.high-logic.com/font-editor/fontcreator/tutorials/creating-handwritten-fonts-with-contextual-alternates),
[Type Network](https://typenetwork.com/articles/opentype-at-work-contextual-alternates), [TypeDrawers](https://typedrawers.com/discussion/comment/67455)).

- Pseudo-randomness in fonts practically only works via **`calt`** (variants in a cycle 1-2-3-1-2-3); `rand` is barely supported.
- 2–3 variants already remove most visible repetition, but context often breaks at word boundaries, identical words look
  identical, and there is no drift or deformation.
- **Conclusion:** useful as an extra export (use your handwriting in Word/Pages/note apps), too rigid as the main path.

## 7. Spacing like type designers: HT Letterspacer

Read: project page/README ([GitHub](https://github.com/huertatipografica/HTLetterspacer)). It sets side bearings from the
**white area** next to a glyph (within a height band, with a depth limit), not from the closest point. This is a metric
principle for type design, not evidence that the same method improves handwriting synthesis.

### Penclone spacing experiment (hypothesis; not yet evaluated)

- During profile building, measure the positive horizontal white space in shared ink-profile bands, normalised by x-height.
  Weight bands inside the x-height more strongly than ascender/descender bands, and require at least three shared bands so an
  isolated stroke intersection is not treated as an area estimate. The renderer solves for the same weighted mean after
  choosing the glyph variants; its existing ink-distance guard still prevents unintended contacts. With too few shared bands,
  retain the previous clearance-based fallback.
- Learn a global profile target, then character-side shifts, then ordered-pair targets. Pair and side summaries require at
  least three observations from two distinct word strings. Pair effects are shrunk toward the profile/side estimate by
  `n/(n+8)`. These thresholds and weights are pilot assumptions, not results from the cited work.
- For line layout, classify standalone operators (dash, division, multiplication, addition, relation) separately, then learn
  directional token-gap ratios and operator vertical offsets from at least three observations across two lines. Ordered
  punctuation clearance uses the same three-observation/two-word-context minimum. Matched delimiter pairs (quotes,
  parentheses, brackets) retain paired quantiles for both inner edges and baseline-relative top/bottom extents and widths.
  Robust 5th–95th percentile ranges also summarize the pairwise differences in top, bottom, total height, and width.
  Rendering samples both glyph variants and both inner edges from one paired profile point, then chooses the closest
  available variant combination. These paired shape measurements are x-height-normalized; sparse or unseen pairs keep the
  existing variant and spacing fallbacks. The percentile cutoff and nearest-combination score are implementation
  assumptions, not evidence of improved visual quality. Spacing targets shrink toward their ordered punctuation-pair targets by
  `n/(n+8)`. The renderer uses supported measurements only; sparse or unseen spacing cases retain the pooled
  gap/clearance and baseline fallbacks. Punctuation cut from sentences can enter v3 only after the existing structural and
  recognition checks, with its initial/medial/final/single tag preserved.
- Store only aggregate counts and measurements in the local profile; do not retain the words or raw strokes in spacing
  statistics. Duplicate occurrences of the same word do not add independent context evidence.
- The metric, side fallback, and shrinkage are implemented, but no controlled multi-writer or blinded writer evaluation has
  established a quality gain. The three models were compared on held-out lines of 16 IAM-OnDB writers ([paper §7.28](paper/realism.md)):
  area against clearance is open, and side and pair corrections make no measurable difference. A8 stays open for human evaluation.
- `tools/spacing_eval.py` runs a word-string-held-out comparison of clearance, global area, side-adjusted area, and pair-adjusted
  area using CharLoc contour annotations. It uses the engine's own placement function; the report contains aggregate offsets
  only. CharLoc is English, mixes block and cursive writers, and is restricted by its archive README to non-commercial
  research. The pilot measures reproduction of original horizontal offsets, not human preference, German handwriting, or
  word spacing or punctuation/operator placement; it does not by itself close A8. The new token and punctuation measures are
  also engineering hypotheses until writer-held-out and human evaluation is completed.

### CharLoc pilot (2026-12-01; preliminary)

Run on all 40 CharLoc writers (18 block and 22 cursive), with profiles calibrated on 80% of distinct word strings and tested
on the remaining 20%. The table reports macro-averaged per-writer absolute error and signed bias in x-heights; each model
uses median targets and the same original character contours. `A` is the clearance baseline, `B` the global area target, `C`
adds side estimates, and `D` adds pair estimates.

| Model | MAE (x-heights) | Signed bias (x-heights) |
|---|---:|---:|
| A: clearance | 0.1549 | -0.0031 |
| B: global area | 0.1714 | +0.0839 |
| C: area + sides | 0.1654 | +0.0816 |
| D: area + sides + pairs | 0.1621 | +0.0822 |

There were 36,156 held-out adjacent-letter pairs. The area model did not beat clearance: `A−B = −0.0166` x-heights
(writer-bootstrap 95% interval −0.0210 to −0.0127), and `A−D = −0.0072` (interval −0.0124 to −0.0024).
Side and pair adjustments improved the area-only result (`B−C = +0.0061`, `C−D = +0.0033`), but D still had higher error
than A. This is a preliminary English, mixed-style, word-held-out-within-writer geometry check, not a writer-held-out,
held-out-language, print-only, perception, or word-spacing evaluation; no default or quality claim should change from it
alone. Keep A8 open. See
[CharLoc v3](https://doi.org/10.5281/zenodo.21894406) and [Yasin & Zesch (2026)](https://doi.org/10.1007/s10032-026-00611-8).

## 8. Measure instead of guess

- **Legibility:** a German handwriting recogniser, e.g. [fhswf/TrOCR_german_handwritten](https://huggingface.co/fhswf/TrOCR_german_handwritten)
  (model card: 4.1 % character error rate on its test set). Recognise rendered lines → character error rate as a legibility score.
- **Style similarity:** HWD (Pippi et al., BMVC 2023, [arXiv](https://arxiv.org/abs/2310.20316), [code](https://github.com/aimagelab/hwd))
  compares real and generated handwriting in the feature space of a handwriting network; better than FID for this purpose.
- **Blind test:** show real and generated lines mixed and let people guess (this is how Haines validates as well).

## 9. Neural methods – why not (yet)

Pixel-image generators and an older sequence model (not re-read in #92; the entries are carried over, so treat them as
assumptions until checked):

| Method | Problem for penclone |
|---|---|
| Graves RNN ([sjvasquez/handwriting-synthesis](https://github.com/sjvasquez/handwriting-synthesis)) | English character set without umlauts/ß; no German weights found. |
| VATr (Pippi et al., CVPR 2023, [paper](https://openaccess.thecvf.com/content/CVPR2023/papers/Pippi_Handwritten_Text_Generation_From_Visual_Archetypes_CVPR_2023_paper.pdf)) | Can generate rare characters via Unifont “archetypes” (interesting for umlauts), but outputs **pixel images** of words, trained on English data. |
| DiffusionPen and other image diffusion models | Pixel images of words, heavy compute, hard to fit into a page layout. |

**Line-level pen-trajectory generators (checked 2026-12-11, #92).** Two recent models do not fit the one-liner “pixel images
or Chinese script”: they write a whole line or sentence as a pen trajectory. Both were read from the arXiv HTML and the
project repository; the PDFs were not fetched, and parts were only read through a machine summary (marked *summary*).

| | DiffInk | CASHG, renamed BoundInk |
|---|---|---|
| Source and grade | Paper, arXiv:2509.23624: `peer-reviewed` (arXiv comment “Accepted by ICLR 2026”; the OpenReview page could not be opened). [Repository](https://github.com/awei669/DiffInk) README and LICENSE: `preprint/docs` | arXiv:2604.02103 (J. Shin, S. Hong, J. Bak): `preprint/docs`, no venue stated. v1 (2 Apr 2026) is titled *CASHG: Context-Aware Stylized Online Handwriting Generation*; v3 (20 Sep 2026, “major revision”) is renamed *BoundInk: Boundary-Aware Online Handwriting Generation* |
| Read | Abstract page, README and LICENSE; about 60 % of the paper text verbatim, the rest (appendices on compute, IAM-OnDB and limits) as *summary* | v1: the first ~30 % verbatim, the rest *summary*; v3: about 80 % verbatim, the end (parts of appendices D–F) *summary*; repository page and README |
| Output | Pen **trajectory of a whole line**: points (x, y) plus a pen state: pen down, pen up or end of character | Pen **trajectory of a whole sentence**: point deltas (x, y) plus a pen state: PM, PU, EOC (end of character) and CursiveEOC (end of character with the pen still down, i.e. an explicit join) |
| Style input | Text plus **one reference trajectory** (with its text) | Reference **images** (binary, one channel) in the main model; a trajectory reference only in an exploratory variant. Number of references at inference not stated |
| Training data and script | Main experiments Chinese: CASIA-OLHWDB 2.0–2.2, 500 sampled writers (400 train, 100 test). English IAM-OnDB only in an appendix (*summary*); the paper says other languages need retraining (*summary*) | English: IAM-OnDB and BRUSH merged; Chinese CASIA-OLHWDB only for comparisons. The paper does not label the data as print or cursive; its method is about cursive joins and word spacing |
| German, umlauts, print | Not found in the text read verbatim; the summarised part reports none either | Not found in the text read; the summarised parts report none either |
| Compute | Training from scratch on 4 × RTX A6000: about 16 h (autoencoder) plus about 3 days (diffusion model) (*summary*). Inference: 5 DDIM steps (*summary*); the paper reports 17× the speed of SDT and gives no latency per line | One H100, about 10 days (the paper's wording: “approximately 10 days”). Autoregressive inference; no inference time stated |
| Licence and weights | Code MIT. Pretrained weights are released (Google Drive, Baidu), but “follow the original license” of CASIA-OLHWDB (the dataset terms were not read) | Repository public (`jinsu0000/cashg-official`), no LICENSE file found, so no licence is stated. No weights found |
| Stated limits | Latin scripts need retraining (*summary*); paragraph level and other languages are left to the appendix | Broader scripts, unseen character combinations and scarce or mismatched references are future work |

**Conclusion for penclone.** Both models stay off the default path: neither has been shown on German, umlauts or print
handwriting, each needs days of GPU training on such data first, and the CASHG repository states no licence and offers no
weights (an assumption from what the text and repositories say, not a test). They could later serve as a comparison baseline
for line-level tests (#62) and as a source of missing characters; that would change if weights trained on print German exist
under a licence that allows the use, or a model can be fitted to a few pages of the writer's samples at modest compute, and a
blind test shows it beating the glyph output. Check the CASIA terms before DiffInk's weights go into any test.

Because these models output trajectories, the old objection “pixel images, hard to fit into a page layout” does not apply to
them. What remains is control: notes with tables, boxes and formulas need every character placed, which the glyph approach
does (this is an inference, not a claim of the papers).

For notes with tables, boxes and formulas, the glyph approach is the right choice. Neural models might later help to fill
**missing characters** in the writer's style.

## 10. CLI, MCP or skill?

Read: Anthropic blog [“Extending Claude's capabilities with skills and MCP servers”](https://claude.com/blog/extending-claude-capabilities-with-skills-mcp-servers).

- **Skill** = procedural knowledge (“how to do X”): instructions + scripts + templates, loaded on demand.
- **MCP** = access to external systems and live data (“the AI needs to reach X”). Good setups combine both.
- **Both are open, not Claude-only:** Agent Skills were published as an open standard on 2025-12-18
  ([agentskills.io](https://agentskills.io/)); reportedly used by Codex, GitHub Copilot, Cursor, Gemini CLI and others.
  MCP servers run in Claude, ChatGPT, Cursor, VS Code/Copilot, Zed and others
  ([overview](https://contextbolt.com/blog/ai-tools-mcp-support/); support varies per client, e.g. remote servers only or developer mode only).

Decision: see [decisions.md](decisions.md#2-cli-mcp-server-or-skill).

## 11. Editable digital ink

Read: search summaries and project pages only (not the formats' full specs).

| Target | Fact | Source |
|---|---|---|
| GoodNotes | Notebook format is not published; users ask Goodnotes for an open data format so that editable notes could be generated; community reverse-engineering attempts (2020) did not finish. → penclone cannot write editable GoodNotes ink. GoodNotes' lasso copies/pastes handwriting only between its own pages. | [Goodnotes feedback: open data format](https://feedback.goodnotes.com/forums/191274-customer-suggestions-for-goodnotes/suggestions/40953457-open-data-format-for-goodnotes), [Goodnotes support: lasso](https://support.goodnotes.com/hc/en-us/articles/10779441732111-Edit-and-reflow-handwriting-with-the-Lasso-tool) |
| Notability | `.note` was reverse engineered (binary plist) – shows it is possible per app, but each app needs its own work. | [Julia Evans 2018](https://jvns.ca/blog/2018/03/31/reverse-engineering-notability-format/) |
| InkML | W3C Recommendation (2011) for exchanging digital ink between applications; basic unit is the trace. | [W3C InkML](https://www.w3.org/TR/2011/REC-InkML-20110920/) |
| OneNote | Ink beta API (2017) returns and accepts ink as InkML (integer coordinates in himetric units). Status today not verified. | [Microsoft 365 dev blog](https://devblogs.microsoft.com/microsoft365dev/onenote-ink-beta-apis/) |
| Xournal++ | `.xopp` = gzip-compressed XML; strokes stay editable. Native strokes support a `fill` opacity attribute (`-1` = none, `255` = opaque), which the native writer and reader preserve. penclone writes `fill="255"` for filled glyphs. | [Xournal++ Stroke.h](https://github.com/xournalpp/xournalpp/blob/master/src/core/model/Stroke.h), [SaveHandler.cpp](https://github.com/xournalpp/xournalpp/blob/master/src/core/control/xojfile/SaveHandler.cpp), [XmlParser.cpp](https://github.com/xournalpp/xournalpp/blob/master/src/core/control/xojfile/XmlParser.cpp) |
| Excalidraw | Scenes are JSON; hand-drawn lines are `freedraw` elements with point lists, editable in the web app (also on iPad Safari). Not re-checked here. | [excalidraw](https://github.com/excalidraw/excalidraw) |

## 12. Public handwriting data for a first check of the rules (P5, stage 1)

Read: dataset pages and search summaries only (checked 2026-11-16). Licences and file formats must be re-checked on the
official pages before use. Data from these sets is never committed to this repository; only analysis scripts are, and everyone
downloads the data themselves.

| Dataset | Content | Terms (as found) | Use for penclone |
|---|---|---|---|
| [IAM On-Line Handwriting DB (IAM-OnDB)](https://fki.tic.heia-fr.ch/databases/iam-on-line-handwriting-database) | English lines, pen trajectories, many writers | Free for non-commercial research; registration required ([download](https://fki.tic.heia-fr.ch/databases/download-the-iam-on-line-handwriting-database)) | Statistics on baseline, x-height, dots from real strokes |
| [DeepWriting](https://www.github.com/emreaksan/deepwriting) (Aksan et al., CHI 2018) | 294 writers, 85,181 word instances, segmented, `.npz` | Built on IAM-OnDB: IAM registration and citation required; project-page licence not verified | Word- and character-level strokes without own segmentation |
| [CVL Database](https://zenodo.org/records/1492267) | Scans (300 dpi), 310 writers, 1 German and 6 English texts; predominantly cursive | CC BY-NC 4.0; non-commercial research only | Useful for image-level robustness research, but cursive does not validate penclone's current print-handwriting segmentation |
| [IAM Handwriting DB](https://fki.tic.heia-fr.ch/databases/iam-handwriting-database) | English text lines as images | Registration, non-commercial | Images only; no strokes |

Limits:

- These sets contain copied text, not sample sheets. They test the **size and position statistics** of the rules (R1–R4), not
  the sheet layout. R5 (confusable variants) needs several variants per character from the same writer, which the sets give only
  for frequent letters.
- CVL is an available offline scan dataset, but its cursive writing and non-commercial terms make it unsuitable as a product
  quality benchmark for penclone's supported print writing. The first raster-import test is therefore synthetic and checks
  geometry, not quality across real writers.
- Writers copy a given text; users of penclone write sentences for the sample sheet. Differences between the two are expected.
- Stage 1 (public data) shows whether the rules are plausible. Stage 2 (volunteers, `penclone validate`) is still needed because
  only it measures the actual input path of penclone.

### Stage 1 result (IAM-OnDB, 2026-11-16, `tools/iam_validate.py`)

144 of 197 writers had enough usable words (the numbers are per writer, all relative to the writer's own x-height; characters
are not aligned to strokes, so words with known tallest/lowest letters are used, see `pipeline/validate_stats.py`):

| Statistic | Writers | 5 % / median / 95 % | Compare |
|---|---|---|---|
| Ascender height / x-height | 144 | 1.31 / 1.58 / 2.06 | penclone author: 1.5–1.6 (consistent) |
| Capital height / x-height | 48 | 1.44 / 1.81 / 2.43 | penclone author: about 1.5 (at the short end; only 48 writers had enough words) |
| Lowest point below the baseline, 95th percentile, words without descender (in x-heights) | 144 | 0.18 / 0.27 / 0.43 | R3 tolerates about 0.14 (0.06 em at x-height 0.42 em) |

Reading: capital and ascender proportions of the first writer fall inside the range of IAM writers, so sample sheet v2 should not
be expected to hit a different range. The R3 tolerance is **narrower** than the overshoot of most IAM writers; but the measure
includes errors from word splitting and the baseline fit, and IAM is largely cursive, so this is **not yet evidence against R3** –
it shows that R3 must be checked with character-level data before it is applied to writers with joined letters (planned, P5).

## 13. Line habits measured from the writer's own sample

How the line model of the engine (P2) gets its numbers – evidence type 2 of the evidence policy. `pipeline/measure_layout.py`
reads the written sample sheet v2 (one known sentence per ruled line) and writes `layout.json` into the profile; the engine uses
it as its defaults. All lengths are in x-heights of the writer.

| Quantity | Method | Note |
|---|---|---|
| Word gap | white space between the ink of neighbouring words; words found by the k−1 widest gaps of a line with k words. A line counts only if every word of 3+ letters has a plausible width per letter (0.5–2× the line median). | ink to ink, the same way the engine places words |
| Baseline offset and slope | bottom of every character cluster (≥ ½ x-height; descenders dropped when > 0.3 x-heights below the median of the 9 nearest clusters), compared with the ruled line; straight-line fit per line | |
| Drift | residuals after the line fit, split into **jitter per letter** and a **slow drift** with an exponential variogram γ(h) = nugget + sill·(1 − e^(−h/range)) fitted to Matheron's estimator pooled over all lines | the exponential covariance is the one of an Ornstein-Uhlenbeck process (a random walk pulled back to the line, the continuous counterpart of the Kalman model in Haines et al.). The glyphs keep the jitter of the letters they were cut from, so the engine adds only the drift. |

First writer (migl06, 34 lines, x-height 2.33 mm): word gap median 1.45 (quartiles 1.22–1.81, 159 gaps from 19 lines); writing
sits 0.23 above the line; slope −0.10° ± 0.25°; jitter sd 0.14, drift sd 0.15 with a correlation length of 4.2 x-heights.

Limits: the sheet fixes where a line starts and how far apart lines are, so line start, line spacing and margins cannot be
measured from it and stay assumptions. A first version smoothed the baseline with the 9-cluster median before measuring the
correlation length; that length (≈ 6 x-heights) was the width of the smoothing window, not the writer's – hence the variogram.

For direct tablet captures (`written.json`), `layout.json` also stores format-1 summaries of pressure, tilt and speed in
writer x-heights per second. PDF imports have no such metadata. These descriptive statistics stay in the local profile and
are not yet used by the renderer; their effect on generated writing needs separate validation.

To evaluate these signals before any rendering change (`tools/motion_eval.py`, `tools/motion_eval_engine.mjs`), penclone
characterizes:
1. **Missingness and fallback defaults:** malformed point rate, constant `0.5` fallback pressure rate (common on browsers or
   non-pressure pointers), zero-tilt rate, non-positive timestamp deltas (`dt <= 0`), zero-distance segments, and speed spikes
   above 100 x-heights/s.
2. **Within-writer reliability:** odd/even stroke split-half median differences relative to pooled IQR, stroke-median IQR, and
   Pearson correlation between timestamp-measured speed and the two-thirds power-law curvature prediction (`(k + 0.5)^(-1/3)`).
3. **Cross-writer variation:** between-writer SD and IQR of writer medians compared against median within-writer IQR.
4. **Held-out rendering comparison:** bounded single-signal candidates (pressure-scaled stroke width and speed-modulated iPad
   thinning) compared against the baseline renderer with geometric/legibility checks (`inspectDocument`, stroke width bounds).

**Current status and limitations:** All four capture motion signals (`speed_xheights_per_second`, `pressure`, `tilt_x_deg`,
`tilt_y_deg`) remain **descriptive-only (`enabled: false`)**. No multi-writer consented tablet-capture corpus is included in
the repository; synthetic fixtures verify pipeline behavior only, not visual quality gains, and human legibility/naturalness
ratings remain required before enabling any signal in production rendering.

### Glyph height and position evidence

Lin and Wan's handwriting synthesis paper describes normalizing by broad character zones and using per-character treatment
when a character has a distinct form ([paper, appendix](https://zhouchenlin.github.io/Publications/2007-PR-Handwriting_Synthesis.pdf)).
Haines et al. select writer samples with word-position tags and use neighboring glyph context
([paper](https://reality.cs.ucl.ac.uk/projects/haines/haines16handwriting-and-supplement.pdf)). These papers motivate
writer-specific measurements and context; they do not justify penclone's numeric cutoffs.

In penclone, the v3 height, width, depth and slant estimates of a character use only sentence cuts that pass structural, join,
ink-length and writer-template recognition checks. A character without enough accepted cuts keeps its v1 width, depth and slant
instead of inheriting them from unrelated letters, and `f`, `ß`, the umlauts and `g i j p q t y` also keep their v1 height. The other
heights are a deliberate exception, because letters written one by one differ in height far more than in sentences: capitals and
`b d h k l` go to the writer's class height and letters of x-height to the x-height (rule R7 in [rules.md](rules.md)). The two class
heights are medians over all sentence cuts that reach the build, not only the recognised ones. Digits share one height and width,
and brackets one height (R10). This conservative fallback and the four-cut minimum are implementation choices,
not thresholds established by those papers. Position tags are retained for accepted sentence forms and blends only forms with
the same tag. The initial/medial/final distinction is sample-derived; an untagged v1 glyph remains a fallback when a matching
position has no accepted sentence example.

For `f`, which may occupy different vertical zones in different handwriting, penclone does not treat the letter as a general
ascender-height proxy. For `ß` or any other character with rejected or sparse evidence, the renderer keeps the writer's direct
v1 shape and does not enlarge it from another lower-case character. v3 remains experimental until held-out text is compared
and reviewed by the writer.

For generation, v3 does not add a per-letter random rotation or shear: the old `jitter: 5` multiplied renderer defaults that
were not measured from this writer. Instead, the profile build records robust top-height ranges for each character and word
position, plus top-height differences for linked, accepted adjacent glyphs split by both positions. With at least five accepted
examples, it trims values beyond 3.5 scaled MAD and stores the 5th–95th percentile interval; the engine prefers candidates
inside the character range and, when supported, the observed pair interval. These cutoffs are engineering choices, and each
constraint is skipped when there is no supported sample or candidate. Lin and Wan describe preserving
relative character heights and applying a writer-wide slant after estimating glyph slant ([paper, §3](https://zhouchenlin.github.io/Publications/2007-PR-Handwriting_Synthesis.pdf)); the exact pair-conditioned filter is a penclone method that still needs writer review. At line level, isolated extreme slope estimates are also excluded with a median/MAD filter before the profile's mean and spread are saved.

Methods used, not re-read for this project (standard results): Liang's hyphenation algorithm (F. M. Liang, *Word Hy-phen-a-tion
by Com-put-er*, Stanford 1983) with the hyph-utf8 patterns `de-1996` (read: file header – MIT licence, version 2024-02-28,
36,709 patterns); Ramer–Douglas–Peucker line simplification (Ramer 1972; Douglas & Peucker 1973), tolerance 0.02 mm; the
Ornstein-Uhlenbeck process and Matheron's variogram estimator.

## 14. Current alternatives and a positioning hypothesis (checked 2026-11-30)

Read: current product pages, not an exhaustive competitor review or privacy audit. Features below are what the vendors
currently describe; market demand and comparative output quality have not been independently measured.

| Product | What its own product page says | What this means for penclone |
|---|---|---|
| [TypedHand](https://typedhand.com/) | A short paper/tablet template supplies the user's handwriting; it generates text and math in that hand and exports PDF or GoodNotes pages. | “Your own handwriting” and basic text-to-handwriting are not differentiators by themselves. |
| [HandwritingTool](https://www.handwritingtool.com/) | A free browser converter exports PDF/images, offers handwriting styles and session-local custom TTF/OTF fonts, and has worksheet/education tools. It says text rendering happens in the browser. | Free browser use, PDF export, worksheets, and some local processing are not unique claims. |
| penclone ([README](../README.md)) | The local CLI/MCP/Skill works from pen strokes, can place supplied text in fields on an existing worksheet PDF, and exports editable Xournal++, InkML, and Excalidraw output. Profiles stay on the user's computer. | A possible distinction is the combination of local automation, placement in an existing PDF, real-stroke profiles, and several editable ink formats—not any one feature alone. This is a product comparison, not proof competitors lack those features. |

**Primary-use-case hypothesis:** focus first on tutors and teachers preparing worked examples or annotated answer-key PDFs.
Their job is to put approved explanatory text into an existing worksheet, in their own print handwriting, then keep the ink
editable. This is narrower than a general “make any text look handwritten” promise and fits the existing `fill` workflow.
Do not market it as a way for students to disguise assessed work or to imitate someone else.

**Positioning to test:** “A local digital-ink tool for educators: place your own handwriting into existing worksheet PDFs and
keep the result editable.” This is not yet a proven unique selling point; competitors and user needs must be tested before
adopting it as the project's definitive positioning.

**Minimum workflow and proposed measures:** start from an existing worksheet PDF and teacher-approved text; specify answer
fields; preview and correct fit/visible defects; export a PDF plus editable ink. The product still needs a user-facing visible
quality check, lower-friction field setup, and broader writer/rater validation. A low-cost demand test is five short sessions
with tutors or teachers using synthetic profiles and a synthetic worksheet. Proposed thresholds (assumptions, not evidence):
at least four of five finish without maintainer help in 10 minutes, and at least three say they would reuse the workflow monthly.
Collect only task completion time, errors, and stated intent—no real handwriting, student documents, or profile data.

**Main unknowns:** whether educators need their own handwriting rather than ordinary typed answer keys; whether editable ink
matters across target apps; the burden of manually specifying fields; generated legibility on varied profiles; and whether this
narrow workflow is valuable enough to drive repeat use. Do not claim privacy or personal-handwriting generation as unique:
the comparison already shows adjacent products with browser-local rendering or user handwriting profiles.

## 15. A multi-writer validation protocol (proposal, checked 2026-11-30)

Issue [#6](https://github.com/migl06/penclone/issues/6) combines two questions that need separate evidence:

1. **Do the general measurement rules fit different writers?** `penclone validate` reports aggregate writer measurements.
   It does not evaluate whether generated output resembles or reads like that writer.
2. **Does a rendering change improve the output for different writers?** This needs held-out writing, controlled render
   comparisons, and human ratings. It is not answered by `validate`, `check`, HWD, or more random seeds alone.

The five-session demand test proposed in §14 can identify onboarding friction and task failures. It is not a sample-size
justification for claims about handwriting fidelity or demand across educators. Faulkner's usability study found that
random groups of five users detected between 55% and 99% of the observed usability problems; that result is a warning
against treating five sessions as a stable estimate, not a universal sample-size formula ([Faulkner 2003](https://doi.org/10.3758/BF03195514)).

### Proposed output study

- Recruit volunteer writers with varied print styles and a separate pool of raters. State eligibility, language, capture
  method, and exclusions before collection. Use each writer's permitted training material to build a profile and reserve
  different phrases as held-out test text.
- Compare the current renderer with **one** defined change at a time. Keep text, page size, layout, and rendering setup
  matched; randomize left/right order and hide condition labels. Ask writers which version better matches their own hand,
  with a “no preference” option. Ask independent raters separately to transcribe the text for legibility and judge
  naturalness. Do not collapse these into one score.
- Keep original samples, profiles, and test images local and access-controlled. If other raters must view images, obtain
  explicit consent for that review and use a controlled local session; publish only consented, non-identifying aggregates.
  Do not put samples in issues, pull requests, or repository history.
- Pilot the protocol to estimate missingness and variability, then choose the confirmatory writer count from a predeclared
  meaningful effect and power target. There is no defensible universal “five writers” or “20 pairs” threshold. Repeated
  phrases, seeds, and ratings increase observations, not the number of independent writers.
- Analyze the paired outcomes with writer, phrase, and rater dependence accounted for (for example, a mixed-effects
  model with crossed effects when the assignment supports it). Report writer and rater counts, completed comparisons,
  exclusions, uncertainty intervals, ties, and null or negative results. Do not present an aggregate rating count as the
  participant count.

This separation follows handwriting-synthesis evaluations that distinguish visual realism from similarity to a specified
writer ([Haines et al. 2016](https://doi.org/10.1145/2886099)); crossed subject/item effects are a standard way to avoid
pretending repeated observations are independent ([Baayen, Davidson & Bates 2008](https://doi.org/10.1016/j.jml.2007.12.005)).
For the usability part, define the actual users, task, and context, then report effectiveness, efficiency, and satisfaction
separately, consistent with [ISO 9241-11:2018](https://www.iso.org/standard/63500.html). These sources guide protocol
design; none supplies penclone-specific results or a ready-made participant count.

**Decision rule:** keep `check` advisory and report its hits, misses, and false alarms by defect class. A clean check is not
proof of legibility, naturalness, or personal-style similarity. Close issue #6 only after its recruitment, privacy,
evaluation, and limitations criteria have been met with real study results; this protocol alone does not meet them.

### Pilot session run sheet

1. **Before recruiting:** choose one renderer change and one primary question. For this pilot, the writer's preference for
   which coded output better matches their own hand is primary. Transcription accuracy and independent naturalness
   ratings are separate secondary outcomes; `check` warnings are logged separately.
2. **Scope and consent:** start with consenting adults who use supported, separate-letter print. Explain that a facilitator
   and, if applicable, raters will see generated previews. Do not use another person's profile, signatures, or student
   documents. Do not record the screen or send files to a cloud service. Allow withdrawal and agree locally on when
   temporary study copies will be removed; participants retain their own profiles.
3. **Prepare each pair locally:** use the same fixed, non-personal held-out prompt, page, layout, and render settings for
   both conditions. Keep the prompt out of profile construction. Randomize which output appears left/right, assign
   anonymous writer/text/pair codes, and keep the condition key separate from the rating sheet.
4. **Collect distinct judgments:** the writer chooses A, B, or tie for personal-style similarity. Independent raters see
   coded outputs without the target text, transcribe what they can read, then rate naturalness separately. They do not
   judge whose hand it is. Avoid free-text comments that could identify a person or document.
5. **Keep a local coded table only:** record writer code, rater code, prompt code, pair code, A/B/tie, transcription
   result, naturalness rating, and `check` warnings by category. Do not store names, contact details, handwriting images,
   profiles, original strokes, school documents, or the mapping from participant to code in the shared study table.
6. **After the session:** retain only the agreed local material needed for analysis. Compute transcription errors against
   the fixed prompt; summarize paired preferences per writer before aggregating. Report counts of writers, raters, prompts,
   missing ratings, and ties separately. Share only explicitly approved aggregates; never attach per-person rows or images
   to an issue.

Treat the first sessions as feasibility work: confirm the instructions, local handling, and rating task are understood,
and estimate variability for a later sample-size calculation. Do not use this pilot alone to claim that one renderer is
generally more faithful.

## 16. Sources that are not peer-reviewed: how others handle them (checked 2026-12-09)

Why: the evidence policy ([decisions.md §5](decisions.md#5-evidence-policy), #97) lets penclone cite theses, student work,
documentation and informal sources if they are marked by grade. This section records what the method and the other
projects it draws on say. Grades and reading depth as defined in §5.

| Source | Grade | Read | What it says that penclone uses |
|---|---|---|---|
| Garousi, Felderer, Mäntylä, *Guidelines for including grey literature and conducting multivocal literature reviews in software engineering*, Information and Software Technology 106, 2019 ([arXiv pre-print](https://arxiv.org/abs/1707.02553)) | `peer-reviewed` | The pre-print text: definition, tier model, Guideline 11 with Table 7, and the worked example. Not the whole paper | Grey literature is graded, not excluded. Two dimensions: expertise of the producer and outlet control, on a continuous range. 1st tier (high control and credibility): books, magazines, **theses**, government reports, white papers; 2nd tier: annual reports, news, presentations, videos, Q&A sites, wiki articles; 3rd tier: blogs, emails, tweets. The tier can differ from the type of source depending on content. Quality checklist (Table 7): authority of the producer, methodology, objectivity, date, position among related sources, novelty, impact, outlet type; scored yes = 1, partly = 0.5, no = 0; "there is no one-size-fits-all quality model". In their example a BSc thesis scores low on authority because the author published nothing else in the field |
| Adams, Smart, Huff, *Shades of Grey*, Int. J. Management Reviews 19, 2017 (DOI 10.1111/ijmr.12102) | `peer-reviewed` | **Not read**: four hosts refused the fetch (HTTP 403). Its tier model is known only through Garousi et al., who adopted it | – |
| AACODS checklist (Tyndall, Flinders University; origin a 2008 conference paper) as taught in university library guides, for example [Monash](https://guides.lib.monash.edu/grey-literature/evaluatinggeyliterature) and [UBC](https://guides.library.ubc.ca/greylitforhealth/eval) | `preprint/docs` | Search summaries of the library guides only; the original paper was not read | Six questions for any grey source: authority, accuracy, coverage, objectivity, date, significance. Guides advise cross-checking, because such sources are not peer-reviewed |
| [Wikipedia, *Reliable sources*](https://en.wikipedia.org/wiki/Wikipedia:Reliable_sources) | `preprint/docs` | About the first half of the page verbatim, the rest as a machine summary | Completed doctoral theses "can be used but care should be exercised"; prefer ones cited in the literature, supervised by recognised specialists or reviewed by independent parties. Unfinished ones are generally not reliable. Master's theses count only if they had significant scholarly influence. Bachelor's theses are not mentioned. A published version of a thesis is usually preferable. arXiv-type preprints are "seldom reliable" but can meet the rules for self-published expert sources. Reliability depends on the claim; a weaker source is attributed in the text ("according to …"), not stated as fact |
| Library guides to finding theses, for example [QUT](https://www.library.qut.edu.au/search/getstarted/howtofind/theses/) and [University of Duisburg-Essen](https://www.uni-due.de/ub/en/edissertationen_recherche.php) | `preprint/docs` | Search summaries only | Search engines for theses: BASE (with a "theses" filter), OATD (graduate level), NDLTD, CORE; OpenDOAR lists institutional repositories; German dissertations are in the catalogue of the German National Library. Bachelor theses are indexed less well than master and doctoral work. One guide says the DART-Europe portal closed on 1 February 2025; not checked |

**What penclone takes from this.**

1. Keep the type of source apart from its credibility. The tag says what a source is (`student`, `informal`, …); the
   checklist questions (authority, methodology, objectivity, date) decide whether it is usable. Garousi puts theses in the top
   grey tier by outlet control, Wikipedia is stricter about master's theses, and one thesis scores low on authority in
   Garousi's own example. A separate `student` tag keeps these views apart.
2. A weaker source is allowed but attributed in the text, and does not alone carry a default value.
3. If a thesis became a paper or book, cite that.
4. Where to look is listed in `AGENTS.md`.

Limits: the scoring of Garousi et al. is not adopted (no scores, only the questions); the tier model of Adams et al. was
not read at source; none of this was tested on handwriting topics.

## 17. What note apps write into a PDF, and what that says about pressure (#5, checked 2026-12-21)

Why: the pressure of the writer's pen could come from a PDF export as well as from the capture page. Grades and reading
depth as in §5.

| App | What is known | Grade | Read |
|---|---|---|---|
| Xournal++ | A stroke with pressure goes into a PDF as one path per segment, each stroked with the width of its start point (`StrokeViewHelper::drawWithPressure` in [xournalpp](https://github.com/xournalpp/xournalpp/blob/46f3688e6dfa3a8f4a0ba4f0bfa2857217feaf9a/src/core/view/StrokeViewHelper.cpp), called from `StrokeView.cpp` except for highlighters) | `preprint/docs` | The source file at commit 46f3688 (2026-12-20). No PDF exported by the app itself was checked |
| Goodnotes | Its help page has a "PDF Data Format" export setting; user posts say exports are vector on iPad and raster on Windows and Android. Nothing found on stroked paths against filled outlines | `informal` | Search summaries only; the help page refused the fetch (HTTP 403) |
| Samsung Notes | A developer forum post reports raster page images, with the strokes in a hidden stream for re-import | `informal` | Search summary only; the page came back without its text |
| Notability, Apple Notes, OneNote | Nothing usable found | – | Searched, not read |

**What penclone takes from this.**

1. Cairo writes every `cairo_stroke` call as a path of its own, with the end points shared exactly (checked with cairo
   1.18.4). Read as one stroke per path, a synthetic sheet gave 20654 strokes instead of 1712, about 11 per letter e. PDF
   reading now joins such pieces (#113).
2. In such an export the width of each segment is the pressure-dependent width, so a pressure-like signal could be read
   without capture. penclone does not read it yet, and §13 still applies: no signal changes rendering before it is evaluated.
3. For the other apps nothing is established. An outline export (filled paths) would give penclone no strokes; whether any
   of these apps does that is an **assumption** until an exported file has been inspected.

## 18. Slow changes along a line and down a page (#70, checked 2026-12-21)

**Findings from sources.** No source was found that measures how print handwriting changes along a line, towards the margin or down one page.
One web search per topic was made, so there may be some.

| Source | Grade | Read | What it says |
|---|---|---|---|
| *Influence of writing fatigue on handwriting characteristics in a selected population*, NCJRS abstract ([page](https://ojp.gov/ncjrs/virtual-library/abstracts/influence-writing-fatigue-handwriting-characteristics-selected)) | not graded, venue not confirmed | Search summary only: the page asks for a login | Under *extreme* fatigue: larger letters, wider spacing between letters and words, departure from the line, faster writing. Skilled writers finished without major changes |
| Sesa-Nogueras, Faundez-Zanuy, Garnacho-Castaño, *The effect of fatigue on the performance of online writer recognition*, Cognitive Computation 13, 2021 ([arXiv](https://arxiv.org/abs/2202.12694)) | `peer-reviewed` | Abstract and part of the introduction | Fatigue from *physical exercise* affects text more than signatures. Citing a forensic source: letters get higher and wider, punctuation is left out |
| Schomaker, lecture on within-writer variability, 1995 ([PDF](https://www.ai.rug.nl/~lambert/papers/igs7-1995-TR-lecture.pdf)) | `preprint/docs` | Searched for the topic, not read in full | Separates variation inside a writer from style between writers; nothing found on position in a line or on a page |

These concern exhausted writers, not an ordinary page, and predict *larger and wider* writing.

**Measurement** (`research/page_drift.py`): see [realism.md 7.13](paper/realism.md). On 65 writers of IAM-OnDB letters get slightly *smaller and narrower* down a
form, the opposite direction.

**Assumption that stays open:** changes over several pages of notes, with a real paper margin. IAM-OnDB was written standing at a whiteboard, about
8 lines per form, and the sample sheet has short sentences in a fixed order.

## 19. Vision-language models as handwriting judges (#75, checked 2027-01-01)

These sources motivate controls for an exploratory test. None tests penclone's print lines or establishes that a VLM should judge them.

| Source | Grade | Read | Claim used here |
|---|---|---|---|
| Gaur, Singh, Tapaswi, *Detect, Describe, Discriminate: Moving Beyond VQA for MLLM Evaluation*, [arXiv:2409.15125](https://arxiv.org/abs/2409.15125) | `preprint/docs` | Abstract and introduction; full results not read | The authors argue that selecting among supplied options can be easier than independently detecting and describing fine-grained image differences; their benchmark reports difficulty for open models on fine-grained visual patterns. The paper's workshop venue was not independently confirmed. |
| Wan, Zheng, Chang, *VDiff-Bench: A Challenging Benchmark for Fine-Grained Image Difference Identification*, [arXiv:2609.06245](https://arxiv.org/abs/2609.06245) | `preprint/docs` | Abstract only | The benchmark reports brittle performance for subtle changes, including noise and texture. This is a general image-comparison result, not a handwriting result. |
| Chauhan et al., *Vision-Language Model Based Handwriting Verification*, [arXiv:2407.21788](https://arxiv.org/abs/2407.21788) | `peer-reviewed` | Abstract only; the arXiv record says accepted as a short paper at IMVIP | On CEDAR AND, GPT-4o zero-shot reached 70 % and ResNet-18 reached 84 %. This is writer verification on a different dataset and task; it does not estimate accuracy on print-line realism. |
| Shi et al., *Judging the Judges: A Systematic Study of Position Bias in LLM-as-a-Judge*, [arXiv:2406.07791](https://arxiv.org/abs/2406.07791), v9 | `peer-reviewed` | Abstract only; the arXiv record names AACL-IJCNLP 2025 | The study reports position bias across 15 LLM judges on MTBench and DevBench, with its size varying by judge and task. The VLM protocol therefore reverses pair order and repeats calls. |
| Yang et al., *Idea2Img: Iterative Self-Refinement with GPT-4V for Automatic Image Design and Generation*, [arXiv:2310.08541](https://arxiv.org/abs/2310.08541), v2 | `peer-reviewed` | Abstract and introduction | The ECCV 2024 paper includes selecting draft images as one part of iterative multimodal refinement. This motivates testing reroll selection as a separate role; it does not establish that selection improves handwriting. |
| Hong et al., *Understanding Reward Hacking in Text-to-Image Reinforcement Learning*, [arXiv:2601.03468](https://arxiv.org/abs/2601.03468), v2 | `preprint/docs` | Abstract only | The authors report artifact-prone results despite higher learned rewards in text-to-image RL. This motivates keeping VLM scores out of renderer optimization and release gates. |

**Protocol consequence.** The VLM runner reverses pair order and repeats calls; includes real-against-real controls; reports defect precision/recall and false alarms on real lines; and compares reroll picks with a random baseline using the #62 counters. Prompts are versioned. All results remain exploratory until run and compared with writer and independent-rater judgments.
