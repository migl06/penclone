# Writing like the writer: a held-out evaluation of glyph-based handwriting synthesis

*penclone research note 1 · November 2026 · code and raw numbers: [`research/`](../../research/)*

## Zusammenfassung (deutsch)

penclone schreibt Text in der eigenen Druckschrift einer Person. Wir messen, wie nah das Ergebnis an der echten Handschrift
liegt, indem penclone Sätze schreibt, die beim Bau der Buchstaben nicht benutzt wurden, und das Ergebnis mit den echten
Zeilen derselben Sätze vergleicht. Die Bewertung deckte einen Fehler auf (ein Buchstabenblatt mit zu ordentlichen Buchstaben)
und mehrere fehlende Gewohnheiten, vor allem den gemessenen Abstand zwischen Buchstaben. Mit den Änderungen sank der
Abstand zur echten Hand (HWD) für die Schreiberin bzw. den Schreiber, für den das System gebaut wurde, von 1,53 auf 0,32,
und ein Klassifikator erkennt erzeugte Wörter nur noch in 54 % der Fälle (vorher 88 %; 50 % wäre Zufall). Bei 12 weiteren
Schreibern einer öffentlichen Datenbank gilt dieselbe Reihenfolge der Effekte, der Rest-Abstand ist aber größer (HWD 0,50
gegen 0,34; Klassifikator 58 %). Es bleibt ein Unterschied: Der Schreiber selbst nannte nach einem Paartest Fehlerklassen ( sich überschneidende Buchstaben, unpassende Abstände, falsche Satzzeichen, falsche Buchstaben, Reste von
abgebrochenen Strichen). Die Bildmaße erfassen diese lokalen Fehler nicht.


## Abstract

We evaluate a glyph-based handwriting synthesiser (penclone) against the writer's own held-out sentences, with identical
code for real and generated lines. The evaluation exposed one defect (neat alphabet-sheet letters) and three missing habits.
Measured letter spacing is the largest single effect (HWD −0.57 for the writer the system was built for, −0.80 across 12
IAM-OnDB writers), followed by glyph material (every occurrence instead of 8 variants, unsqueezed glyphs). Overall, HWD fell
from 1.53 to 0.32 and the word-level classifier accuracy from 0.88 to 0.54 for the main writer. For the IAM writers, the
ordering of the effects holds but the remaining gap is larger (HWD 0.50 against 0.34, classifier 0.58). Joins and
centre-line word gaps remove defects that the image measures do not see. A later version (Section 7.5) removes the
defects the writer named (overlaps, wrong letters, stubs) at the price of worse image measures. More variation per use lowers repetition of
identical letters towards the writer's own rate, at a cost in HWD. Generated writing remains distinguishable by a
classifier, and in a valid forced-choice test the writer found the real line in 18 of 20 pairs (Section 7.7). In a first informal test the writer named local defects that give the generated lines away (overlapping
letters, wrong punctuation, wrong letters, stubs, cut-off words). The image measures do not capture them.


## 1 Introduction

penclone writes text in a person's own print handwriting (letters written one by one, some joined; cursive is out of
scope) from strokes they recorded on a tablet. It is a glyph-based
(concatenative) synthesiser: the writer's letters are cut out of sample sentences, varied slightly and set one after the
other. The goal is writing that is indistinguishable from the writer's own hand, including when it lies next to a page the
person really wrote.

That last condition is the hard one. In the largest perceptual study of glyph-based synthesis, Haines et al. [1] showed
170 people sentences that were either real or synthesised. When glyphs were simply chosen at random ("random selection"),
people spotted 60.7 % of sentences viewed on their own as fake, but 74.1 % when a real sentence by the same writer was shown
next to them. With learned spacing, ligatures and texture, these dropped to 53.8 % and 52.4 %, close to chance. Random
choice of glyphs is convincing in isolation and fails in a side-by-side comparison. What it gets wrong is the writer's
*habits*: how far apart letters stand, where they are joined, how often the same shape comes back.

This note asks which of these habits matter for penclone, measured rather than guessed. We (1) build an evaluation that
compares penclone's output with the writer's own held-out sentences, using the same code for both sides, (2) find and fix
defects that the evaluation exposes, and (3) quantify each change in an ablation, for the writer the system was built for
and for further writers from a public database.

## 2 Related work

**Glyph-based synthesis.** Guyon [2] concatenated handwritten glyphs. Lin and Wan [3] sampled glyphs from a user's
samples, varied their shape, aligned them on the baseline with "proper horizontal inter-character space and vertical offset",
trimmed letter heads and tails and connected neighbouring letters "by polynomial interpolation". Wang et al. [4] split
letters into head, body and tail and model the ligatures between them. Haines et al. [1] select glyphs by dynamic
programming with learned costs for character choice, spacing and ligatures. Their vertical offset between two joined
glyphs is drawn so that the ligature end points meet (their Eq. 7), and a regression forest predicts the spacing when no
ligature exists. They name joined-up writing the easiest case and print or partly joined writing the hardest, because the
pen leaves the paper there and the gap has to be inferred.

**Learned generators.** Sequence models [5] and, more recently, transformer and diffusion models for styled handwritten
text generation write in a style given by a few examples. They are evaluated with image statistics. FID was found
unsuitable for text images, and the Handwriting Distance (HWD) [6] compares sets of word images in the feature space of a
network trained on 10,400 synthetic handwriting fonts. It is stable with few samples, which matters for a single writer.
Sentence-level work points at the boundaries between characters: CASHG [7] (later renamed BoundInk) adds connectivity and spacing metrics because
"even minor boundary artifacts (e.g., spacing or unintended stroke breaks) become salient in long sentences".

**Variation.** Within-writer variation consists of allograph choice and motor noise [8]. Perturbing the parameters of the
sigma-lognormal model of handwriting movements by about ±15 % gives human-like variants of a word [9]. That needs pen
timing, which penclone's PDF exports do not have.

**Two-sample tests.** A classifier two-sample test (C2ST) [10] trains a classifier to separate two samples. Its held-out
accuracy stays at chance when the samples come from the same distribution, which makes it a direct, interpretable
measure of how far generated data is from real data.

## 3 System

penclone records the writer on two sheets. Sheet v1 is an alphabet: every character written three times, separately.
Sheet v2 has 34 German sentences. Strokes come as vectors from the iPad's PDF export (no timing, constant pen width). For
sheet v2, each word's strokes are cut into small pieces where the pen touches the baseline or turns sharply. Dynamic
programming then groups consecutive pieces into exactly one group per character, at the lowest shape cost against the
sheet-v1 templates. A word is accepted if no character costs more than 0.9.

The renderer chooses a variant per character, never the same variant twice in a row, preferring variants from the same
position in a word. It varies size and rotation in a damped random walk, adds small affine and sinusoidal deformations,
and places each letter so that its ink keeps a fixed minimum clearance from the previous letter. Word gaps, baseline
offset, line slope and a slow baseline drift (an Ornstein-Uhlenbeck process fitted to the variogram of the writer's
baselines) were already measured from the writer's sentences.

## 4 What we changed

The evaluation in §6 exposed one defect and three missing habits. Each change is a switch, so that it can be measured alone.

| | change | why |
|---|---|---|
| I1 | **Rejoin pieces.** Pieces of one pen stroke that end up in the same character are joined again. | Alignment cut strokes into pieces and never put them back together, so a letter written in one movement became several strokes. |
| I2 | **Every occurrence a variant.** All aligned occurrences that pass the outlier checks are used, not 8 per character chosen by farthest-point sampling. | Farthest-point sampling picks the most *different* shapes, so it over-represents unusual ones, and 8 variants repeat visibly on a page. |
| I3 | **Measured letter spacing.** The clearance between neighbouring letters is drawn from the writer's own distribution instead of a fixed minimum. | It is the same quantity the renderer uses: the smallest horizontal distance between the centre lines of two letters over bands of equal height, measured on non-joined letter pairs. |
| I4 | **Joins like the writer.** A stroke that runs from one letter into the next is stored as a join. When the previous letter's variant ends in a join, the next letter is chosen among variants that start with one, preferring entries at the same height. The two strokes are merged, their ends bent towards each other over 0.4 x-heights with a raised-cosine weight. Joins that would bridge more than 0.15 em vertically are not made. | The writer joins 7 % of letter pairs. Without joins, these pairs show a pen lift and the stubs of the cut strokes. |
| I5 | **Constant pen width.** Per-letter (±4.5 %) and per-word (±7 %) width variation is switched off. | The writer's pen in the notes app has constant width, and a real ballpoint does not change width from letter to letter. |
| I6 | **Leave out uncertain cuts.** Occurrences with an alignment cost above 0.6 are not used as variants. Characters with fewer than 3 remaining variants also get the sheet-v1 glyphs. | Inspection showed wrong cuts among accepted words, e.g. *i* with parts of the next letter, *E* without its bars. |

## 5 Data

**Writer A.** The writer the system was built for (German, print-like handwriting with occasional joins), 34 sentences
written on an iPad, 335 words. The alignment accepts 159 of them (47 %) with 670 characters.

**IAM-OnDB writers.** The IAM On-Line Handwriting Database [11] holds English text lines written on a whiteboard by 197
writers (median 55 lines). The pipeline cannot segment fully joined cursive yet, so we take the writers with the most
words written in separate letters and at least 40 lines. Lines are straightened and scaled to the x-height of writer A.
IAM writers have no alphabet sheet, so alignment templates and fallback glyphs come from the separately written letters of
their own training lines.

## 6 Evaluation protocol

**Held-out sentences.** The sentences are split into two folds (even and odd lines). For each fold, glyphs and every
measured habit are built from the other fold only. penclone then writes this fold's sentences, and the result is compared
with the writer's real lines for the same sentences. Using the lines that the glyphs came from as the reference would
reward copying.

**Same code for both sides.** Real and generated lines go through the same line assignment, word split, template
alignment, measurements and rasterisation. Word images use a fixed window anchored at the local baseline (2.2 x-heights
above, 1.0 below, 10 px per x-height) and the same pen width for both sides. Relative width changes of generated strokes are
kept, so I5 remains visible.

**Measures.**
- *HWD* [6] between generated and real test words (reference implementation, VGG-16 backbone). 95 % confidence intervals
  come from bootstrapping words.
- *C2ST* [10] on words (logistic regression on HWD features) and on letters (logistic regression on blurred 24×24 ink
  rasters, balanced per character). We report 5-fold cross-validated accuracy, where 0.5 means indistinguishable.
- *Twins*: share of letters that have a near-identical letter of the same character in the same text. The threshold per
  character is the 5th percentile of nearest-neighbour distances among the writer's *training* letters, and all sets are
  subsampled to equal counts, so no test set sets its own threshold.
- *Clearance W1*: Wasserstein distance between the distributions of letter clearance (in x-heights) of generated and real
  test lines.
- Habits measured in both: pen lifts per letter, join rate, size and width variation of the same letter (coefficient of
  variation), baseline spread, word gap.

**Human reference.** The writer's training lines against the test lines (same hand, other sentences) give the value that
real writing reaches. For HWD and word C2ST this reference compares *different* sentences, while generated and real test
words share the same sentences. The reference is therefore conservative, and real writing of the same sentences would score
at least as well.

**Repetitions and statistics.** 2 folds × 5 seeds per condition for writer A. All conditions use the same seeds, so they
are compared run by run: mean paired difference, 95 % bootstrap CI and Wilcoxon signed-rank test. For IAM, one version per
fold and writer, and conditions are compared across writers.

## 7 Results

### 7.1 Writer A

Table 1 lists every condition (mean over 2 folds × 5 seeds), Table 2 the paired differences that matter. *CER ratio* is the
character error rate of TrOCR on the generated test words divided by its error rate on the writer's real test words
(seed 1, both folds; §7.3).

**Table 1.** Writer A, held-out sentences. Reference row: the writer's own training lines against the test lines.

| | condition | HWD ↓ | C2ST words | C2ST letters | twins | spacing W1 ↓ | pen lifts / letter | join rate | word gap | CER ratio |
|---|---|---|---|---|---|---|---|---|---|---|
| | **writer A (reference)** | **0.423** | **0.47** | **0.49** | **0.10** | **0.029** | **1.31** | **0.079** | **1.43** | **1.00** |
| A0 | alphabet sheet, 3 variants (previous default) | 1.530 | 0.88 | 0.65 | 0.69 | 0.185 | 1.38 | 0.037 | 1.55 | 0.34 |
| A1 | sentence glyphs, 8 variants, cut pieces | 1.152 | 0.77 | 0.56 | 0.29 | 0.184 | 2.28 | 0.049 | 1.55 | |
| A2 | + I1 pieces rejoined | 1.172 | 0.77 | 0.57 | 0.29 | 0.169 | 1.35 | 0.097 | 1.55 | |
| A3 | + I2 every occurrence | 0.994 | 0.74 | 0.55 | 0.21 | 0.162 | 1.36 | 0.088 | 1.55 | |
| A4 | + I3 measured spacing | 0.420 | 0.58 | 0.54 | 0.19 | 0.040 | 1.36 | 0.071 | 1.56 | |
| A5 | + I4 joins | 0.437 | 0.58 | 0.54 | 0.19 | 0.037 | 1.32 | 0.093 | 1.56 | |
| A6 | + I5 constant pen width | 0.432 | 0.59 | 0.55 | 0.20 | 0.037 | 1.32 | 0.097 | 1.55 | 0.91 |
| A7 | + I6 uncertain cuts left out | 0.437 | 0.59 | 0.58 | 0.34 | 0.039 | 1.34 | 0.051 | 1.56 | |
| L1 | A6 without I2 (8 variants) | 0.603 | 0.63 | 0.57 | 0.34 | 0.042 | 1.32 | 0.086 | 1.55 | |
| L2 | A6 without I3 (fixed spacing) | 1.054 | 0.76 | 0.53 | 0.20 | 0.164 | 1.32 | 0.117 | 1.55 | |
| L3 | A6 without I4 (no joins) | 0.409 | 0.59 | 0.54 | 0.17 | 0.039 | 1.36 | 0.071 | 1.55 | |
| L4 | A6 without I1 (cut pieces, no joins) | 0.431 | 0.60 | 0.54 | 0.19 | 0.065 | 2.31 | 0.049 | 1.56 | |
| B1 | A6 + deck | 0.414 | 0.59 | 0.54 | 0.16 | 0.044 | 1.33 | 0.108 | 1.55 | |
| B2 | A6 + continuation | 0.410 | 0.57 | 0.54 | 0.23 | 0.030 | 1.32 | 0.100 | 1.55 | |
| B3 | A6 + glyphs not squeezed | 0.331 | 0.57 | 0.53 | 0.19 | 0.035 | 1.32 | 0.075 | 1.55 | |
| B4 | A6 + centre-line word gaps | 0.433 | 0.60 | 0.55 | 0.19 | 0.038 | 1.32 | 0.107 | 1.43 | |
| B5 | A6 + 1.5 × variation per use | 0.430 | 0.59 | 0.54 | 0.14 | 0.038 | 1.32 | 0.101 | 1.55 | |
| B6 | A6 + B1–B4 | 0.316 | 0.54 | 0.52 | 0.17 | 0.038 | 1.33 | 0.067 | 1.43 | 1.00 |
| B7 | B6 without joins | 0.319 | 0.54 | 0.52 | 0.17 | 0.035 | 1.36 | 0.055 | 1.45 | |
| B8 | B6 + 1.5 × variation per use | 0.321 | 0.55 | 0.53 | 0.14 | 0.036 | 1.33 | 0.078 | 1.44 | 1.00 |
| B9 | B6 + 2 × variation per use | 0.333 | 0.56 | 0.52 | 0.09 | 0.036 | 1.33 | 0.087 | 1.44 | 1.01 |

**Table 2.** Paired differences (10 pairs: same fold and seed), mean with 95 % bootstrap CI; Wilcoxon signed-rank p. With
10 pairs the smallest possible p is 0.002.

| comparison | HWD | C2ST words | C2ST letters | twins |
|---|---|---|---|---|
| A0 → A1 sentence glyphs instead of alphabet sheet | −0.378 [−0.409, −0.344] p=0.002 | −0.111 p=0.002 | −0.095 p=0.002 | −0.398 p=0.002 |
| A1 → A2 pieces rejoined | +0.020 [+0.014, +0.027] p=0.002 | +0.004 p=0.23 | +0.009 p=0.28 | −0.001 p=0.87 |
| A2 → A3 every occurrence | −0.179 [−0.198, −0.162] p=0.002 | −0.037 p=0.002 | −0.018 p=0.004 | −0.087 p=0.002 |
| A3 → A4 measured spacing | −0.573 [−0.607, −0.539] p=0.002 | −0.152 p=0.002 | −0.007 p=0.32 | −0.020 p=0.23 |
| A4 → A5 joins | +0.017 [+0.005, +0.029] p=0.049 | −0.003 p=0.77 | −0.002 p=0.77 | −0.000 p=1.00 |
| A6 → A7 uncertain cuts left out | +0.005 [−0.035, +0.047] p=0.77 | +0.002 p=0.70 | +0.025 p=0.004 | +0.141 p=0.002 |
| A6 → B1 deck | −0.019 [−0.039, +0.002] p=0.16 | −0.002 p=0.77 | −0.014 p=0.19 | −0.040 p=0.010 |
| A6 → B2 continuation | −0.022 [−0.036, −0.007] p=0.037 | −0.013 p=0.38 | −0.014 p=0.064 | +0.029 p=0.23 |
| A6 → B3 glyphs not squeezed | −0.101 [−0.150, −0.057] p=0.002 | −0.013 p=0.28 | −0.025 p=0.084 | −0.011 p=0.92 |
| A6 → B5 1.5 × variation | −0.002 [−0.008, +0.003] p=0.56 | +0.004 p=0.70 | −0.016 p=0.027 | −0.054 p=0.004 |
| A6 → B6 B1–B4 together | −0.116 [−0.165, −0.065] p=0.004 | −0.048 p=0.006 | −0.031 p=0.006 | −0.027 p=0.16 |
| B6 → B8 1.5 × variation | +0.004 [−0.002, +0.011] p=0.38 | +0.013 p=0.23 | +0.004 p=0.38 | −0.034 p=0.064 |
| B6 → B9 2 × variation | +0.016 [+0.006, +0.028] p=0.020 | +0.016 p=0.19 | −0.003 p=0.56 | −0.075 p=0.002 |
| A0 → B6 overall | −1.214 [−1.238, −1.187] p=0.002 | −0.340 p=0.002 | −0.132 p=0.002 | −0.522 p=0.002 |

**What the previous default got wrong.** Generated with the alphabet-sheet glyphs (A0), a linear classifier told generated
from real words 88 % of the time. 69 % of the letters had a near-identical twin in the same text, against 10 % in the
writer's own sentences. The text was also three times *more* legible to a recogniser than the writer's real hand (CER ratio
0.34). Letters written one by one on an alphabet sheet are neater than letters in sentences, and that neatness is itself a
tell.

**What matters most.** Measured letter spacing is the largest single effect: −0.57 HWD when added (A3 → A4) and +0.62 when
removed again (L2). With a fixed minimum clearance, letters stood 0.25 x-heights apart (median), against the writer's 0.41.
The next largest effects come from the glyph material: sentence occurrences instead of alphabet letters (−0.38), every
occurrence instead of 8 farthest-point variants (−0.18; removing it again: +0.17 and +0.15 twins), and unsqueezed glyphs
(−0.10). The undocumented horizontal squeeze of 10 % in both glyph builders made every letter narrower than the writer's.

**Defects that the image measures do not see.** Rejoining cut pieces (I1) brings the pen lifts per letter from 2.28 to 1.35,
close to the writer's 1.31. In word images it is neutral (+0.02 HWD). It matters for editable ink output and for pen models
that taper stroke ends, where every cut would show as a pinch. Centre-line word gaps (B4) fix a systematic error of one pen
width per gap (1.55 → 1.43 x-heights, the writer's value), also without a measurable effect on the image measures.

**What does not help.** Joins (I4) do not improve any image measure, and A4 → A5 is even slightly worse (+0.017 HWD).
Leaving out uncertain cuts (I6) makes things worse: fewer variants mean more twins (+0.14), and the cuts it removes do not
measurably hurt legibility.

**Repetition against faithfulness.** Drawing variants with replacement gives about 1 − 1/e ≈ 63 % of the letters a sibling
from the same source when a text needs as many letters as there are variants. The deck (B1) and more variation per use
(B5, B8, B9) both lower the twin rate. Twice the variation (B9) reaches the writer's own rate (0.09 against 0.10) but costs
+0.016 HWD (p = 0.02). The best compromise depends on what the reader compares: repeated shapes on a page, or the overall
look of words.

**Legibility.** At equal sentences, TrOCR reads B6, B8 and B9 exactly as well as the writer's real hand (CER ratio 1.00–1.01).
The absolute error rates are high (63 % for real writing), because the recogniser was trained on English handwriting and
reads German words. More variation per use does not make the writing harder to read.

### 7.2 Further writers (IAM-OnDB)

Does the ordering found for writer A hold for other hands? 12 IAM-OnDB writers (Section 5) went through the same
protocol with the conditions that apply without an alphabet sheet. A0 and the ablations that need one (L1–L4, A7, B1, B2,
B4, B5) were not run. Table 3 gives the mean over writers, each writer being the mean of both folds. The reference row is
the writers' own training lines against their test lines. Its twin rate is the share of twins among the writers' real
letters.

**Table 3.** IAM-OnDB, 12 writers, mean ± SD over writers.

| condition | HWD | C2ST words | C2ST letters | twins | clearance W1 | pen lifts / letter | join rate |
|---|---|---|---|---|---|---|---|
| writers (reference) | 0.335 | 0.49 | 0.49 | 0.12 | 0.043 | 1.26 | 0.121 |
| A1 sentence glyphs, 8 variants, cut pieces | 1.637 ± 0.461 | 0.85 ± 0.04 | 0.58 ± 0.03 | 0.21 ± 0.03 | 0.391 ± 0.219 | 2.53 ± 0.17 | 0.018 ± 0.010 |
| A3 + every occurrence | 1.505 ± 0.497 | 0.82 ± 0.06 | 0.55 ± 0.03 | 0.17 ± 0.04 | 0.343 ± 0.202 | 1.37 ± 0.07 | 0.128 ± 0.030 |
| A4 + measured letter spacing | 0.703 ± 0.098 | 0.64 ± 0.03 | 0.55 ± 0.02 | 0.17 ± 0.04 | 0.061 ± 0.033 | 1.37 ± 0.07 | 0.087 ± 0.017 |
| A6 + constant pen width | 0.668 ± 0.103 | 0.64 ± 0.02 | 0.55 ± 0.03 | 0.17 ± 0.03 | 0.062 ± 0.034 | 1.33 ± 0.06 | 0.115 ± 0.036 |
| B3 A6 + glyphs not squeezed | 0.552 ± 0.101 | 0.60 ± 0.02 | 0.53 ± 0.03 | 0.16 ± 0.05 | 0.062 ± 0.033 | 1.33 ± 0.06 | 0.097 ± 0.024 |
| B6 A6 + B1–B4 | 0.503 ± 0.093 | 0.58 ± 0.02 | 0.53 ± 0.03 | 0.13 ± 0.04 | 0.060 ± 0.031 | 1.33 ± 0.06 | 0.093 ± 0.023 |
| B8 B6 + 1.5 × variation | 0.527 ± 0.102 | 0.58 ± 0.03 | 0.54 ± 0.03 | 0.11 ± 0.03 | 0.058 ± 0.029 | 1.33 ± 0.06 | 0.093 ± 0.025 |
| B9 B6 + 2 × variation | 0.559 ± 0.111 | 0.60 ± 0.03 | 0.54 ± 0.02 | 0.08 ± 0.03 | 0.056 ± 0.026 | 1.33 ± 0.06 | 0.101 ± 0.021 |

**Table 4.** Paired differences over writers (n = 12), mean with 95 % bootstrap CI; Wilcoxon signed-rank p. With 12 pairs
the smallest possible p is 0.0005; "k/12" counts the writers for whom the value went down.

| comparison | HWD | C2ST words | C2ST letters | twins |
|---|---|---|---|---|
| A1 → A3 every occurrence | −0.132 [−0.167, −0.096] p<0.001 (12/12) | −0.033 p=0.001 (11/12) | −0.033 p=0.003 (10/12) | −0.041 p=0.009 (10/12) |
| A3 → A4 measured spacing | −0.802 [−1.069, −0.533] p<0.001 (12/12) | −0.184 p<0.001 (12/12) | +0.004 p=1.0 (7/12) | +0.002 p=0.85 (5/12) |
| A4 → A6 constant pen width | −0.035 [−0.045, −0.024] p<0.001 (12/12) | −0.001 p=1.0 (7/12) | −0.000 p=1.0 (6/12) | +0.001 p=0.85 (5/12) |
| A6 → B3 glyphs not squeezed | −0.116 [−0.141, −0.088] p<0.001 (12/12) | −0.036 p=0.001 (11/12) | −0.021 p=0.016 (10/12) | −0.016 p=0.20 (9/12) |
| A6 → B6 B1–B4 together | −0.166 [−0.203, −0.128] p<0.001 (12/12) | −0.059 p<0.001 (12/12) | −0.016 p=0.007 (10/12) | −0.038 p<0.001 (12/12) |
| B6 → B8 1.5 × variation | +0.024 [+0.016, +0.033] p<0.001 (0/12) | +0.004 p=0.30 (4/12) | +0.005 p=0.42 (4/12) | −0.025 p=0.042 (9/12) |
| B6 → B9 2 × variation | +0.056 [+0.042, +0.073] p<0.001 (0/12) | +0.021 p=0.016 (1/12) | +0.005 p=0.38 (4/12) | −0.049 p=0.001 (11/12) |
| A1 → B6 overall | −1.134 [−1.401, −0.875] p<0.001 (12/12) | −0.276 p<0.001 (12/12) | −0.045 p<0.001 (12/12) | −0.076 p<0.001 (12/12) |

**The ordering of the effects carries over.** Measured letter spacing is again the largest single effect (−0.80 HWD, lower
for all 12 writers), followed by unsqueezed glyphs (−0.12) and every occurrence instead of 8 variants (−0.13). The pen lifts
per letter fall from 2.53 to 1.37 as soon as cut pieces are rejoined, next to 1.26 for the writers. The effect sizes are
larger and vary more between writers than for writer A (SD of A1 HWD: 0.46). We did not test why. Candidate reasons are the smaller
training material per writer and the different degree of neatness between writers.

**The remaining gap is larger.** B6 reaches 0.503 HWD against 0.335 for the writers' own hand, and a linear classifier still
separates generated from real words in 58 % of the cases (writer A: 54 %). Word-level C2ST for the reference is 0.49 because
it compares two sets of real words. The gap is mostly in the word images, not in the habits: clearance (0.060 against 0.043),
pen lifts and twin rate (0.13 against 0.12) are close.

**More variation per use behaves as for writer A.** It lowers the twin rate towards the writers' (0.13 → 0.11 → 0.08 for B6,
B8, B9) and costs HWD for every writer (+0.024 and +0.056). B8 matches the reference twin rate (0.11 against 0.12) at a
small price, while B9 goes below it. This confirms the trade-off from Section 7.1 on a second population: how much
variation is right depends on whether repeated shapes or the overall look of words is compared.

**Joins.** The join rate of B6 (0.093) stays below the writers' 0.121. This run does not isolate joins (no L3 or B7
equivalent), so nothing is claimed about their effect on the image measures.

### 7.3 Legibility measurement

TrOCR (`microsoft/trocr-base-handwritten`, the recogniser of the HWD reference implementation) read each word image
rendered at 30 px per x-height. Comparison is case-insensitive and ignores accents and punctuation, because the recogniser
does not know German umlauts. The ratio to the writer's own error rate on the same sentences is the measure. The absolute
value describes the recogniser more than the writing.

### 7.4 Test with a human rater

20 held-out sentences, each shown twice in random order: the writer's real line and penclone's line, drawn by the same code
with the same pen width and scale, and with size and ink amount within a few percent between the two sides
(`research/blind_test.py`).

**Two tests were invalid.** The first two runs (condition B6 and condition C3, 20 of 20 correct in both) used a script
with an indexing error: in 16 of the 34 sentences the real line shown was another sentence than the generated one. These
results are not reported as evidence. The error was fixed (commit `6c81c23`), and the test was rebuilt and has to be
repeated.

Asked afterwards, the writer named these giveaways, and we found them in the generated lines:
1. Letters that overlap, and gaps that do not occur in the writer's hand.
2. Punctuation of the wrong size or position (commas that look like dots or sit at the wrong height).
3. Wrong letters, for example an *f* where a *t* belongs, a *2*-like shape in *zuletzt*, and *ß* missing in *Straße*.
4. Dots and stubs where the pen stopped in the original, put into the line as if they were part of the letter.
5. Words that end cut off (*Jahr* as *Jah*).

The word images of Section 6 hide all of these: at 10 px per x-height a stub or a comma is a few pixels, and the spacing
measure uses the median clearance, not its tail with overlaps. HWD and C2ST on word images are therefore necessary but not
sufficient. The next version needs measures for each defect class (share of overlapping letter pairs, stub count per line,
punctuation size and position against the writer's, letter recognition rate).

### 7.5 Removing the defects the writer named

The defects of Section 7.4 were fixed in the engine and in the glyph library (`pipeline/glyph_qa.py`), and checked by
counting instead of by a rater:

- **Wrong letters, stubs, cut-off letters.** Cutting letters out of sentences is done by an algorithm and sometimes goes
  wrong. Even letters that passed structural checks and a recogniser trained on the writer's own separately written letters
  were partly unclean when inspected (doubled dots, extra loops). The shapes now come from the letters the writer wrote one
  by one (sheet v1), which are right by construction. The sentences set the proportions: the writer's capitals and
  ascenders are 1.63 x-heights high in running text and were written smaller on the sheet, and each letter is scaled to
  that. Punctuation and symbols come from sheet v1 only (the sentence comma was a dot). Variants are made by blending
  pairs of the writer's letters (same stroke structure), plus the per-use variation of the engine.
- **Overlapping letters.** In the earlier conditions 73 of 1189 neighbouring letter pairs (6 %) overlapped in the ink,
  because measured clearances can be smaller than the pen width and the box overlap was only limited to 0.25 em. Now the ink
  of a letter keeps at least 0.025 em from the previous one and does not overlap the one before (`separate`). The very wide
  tail of the measured clearances is cut at the 85th percentile so that a word is not torn apart, and word gaps are not
  smaller than three quarters of the writer's lower quartile.

**Table 5.** Writer A, held-out sentences, 2 folds × 5 seeds. B6 is the best earlier condition, E3 the new default.

| | HWD ↓ | C2ST words | C2ST letters | twins | size CV | width CV | overlapping letter pairs |
|---|---|---|---|---|---|---|---|
| writer (reference) | 0.423 | 0.47 | 0.49 | 0.09 | 0.196 | 0.226 | – |
| B6 sentence letters, joins, deck, … | 0.316 | 0.54 | 0.52 | 0.17 | 0.209 | 0.210 | 73 of 1189 |
| E3 sheet-v1 letters at sentence proportions, blends, separated | 0.752 | 0.70 | 0.62 | 0.30 | 0.160 | 0.186 | **0 of 1223** |

The visible defects are gone (no overlaps, no stubs, no foreign shapes), but the image measures got **worse**: a classifier
now separates generated from real words in 70 % of the cases (B6: 54 %), HWD rises from 0.32 to 0.75, and 30 % of the
letters have a near-identical twin (writer: 9 %). Letters written one by one are neater and more uniform than the same
writer's letters in running text, and three letters per character give less variety than 30 or more cut-outs. More
variation per use (jitter 3, wide blends) brought the twin rate down from 0.73 to 0.30 and the size variation from 0.07 to
0.16 (writer 0.20). Whether this is the better trade for a human reader is not measured: the earlier test with the writer
was invalid (Section 7.4), and no valid one has been run on this version.

### 7.6 Width and depth of the letters as in sentences (round 6)

The letters of the checked library (E3) come from the alphabet sheet. They were scaled in height to the sentence proportions
(Section 7.5), but not in width. A comparison of the writer's sentence letters with the same letters on the alphabet sheet (median per
character, 6 or more cuts, cut errors hardly move a median) shows that this was missing: the sentence letters are 27 % wider on average
(x-height letters), and by a very different amount per letter (e, a, u, d: +39 to +45 %, i +52 %, b +54 %; r, h, t: 0 to −2 %), and the
descender of g is about 2.5 times as deep. Some letters are also higher in running text (t, l, k: +30 to +40 %).
Condition F1 gives every letter its measured width and every descender its measured depth (rule R6, `glyph_qa.habit_factors`, shrunk
towards the class median with the weight of 3 cuts), otherwise as E3.

**Table 6.** Writer A, held-out sentences, 2 folds × 5 seeds, mean ± SD (`research/results/migl06-round6.json`).

| | HWD ↓ | C2ST words | C2ST letters | twins | width CV | join rate |
|---|---|---|---|---|---|---|
| writer (reference) | 0.423 | 0.47 | 0.49 | 0.09 | 0.226 | 0.079 |
| E3 | 0.752 ± 0.058 | 0.70 ± 0.02 | 0.62 ± 0.02 | 0.30 ± 0.04 | 0.186 | 0.052 |
| F1 E3 + width and depth per character | 0.765 ± 0.137 | 0.68 ± 0.03 | 0.57 ± 0.01 | 0.21 ± 0.05 | 0.167 | 0.028 |

Paired differences E3 → F1 (10 pairs): C2ST words −0.023 [−0.035, −0.011] (p = 0.010), C2ST letters −0.049 [−0.067, −0.030] (p = 0.006),
twins −0.091 [−0.129, −0.054] (p = 0.004), HWD +0.013 [−0.045, +0.073] (p = 0.70). The letters are closer to the writer's in running text,
but the generated words are still told apart in 68 % of the cases (the earlier B6 version: 54 %). Size and width of the letters are therefore
not the main remaining difference; candidates are the shapes themselves (the writer's running letters are more simplified and slanted than
the careful ones from the alphabet sheet), which this change does not touch. The join rate is lower than before and than the writer's.
The numbers of E3 are those of round 5, so the cache fix in the experiment code (the curated library was keyed by `id(t)`, which can come
back for another job; now by fold and settings) did not change them. Not measured here: how people judge F1 (see 7.7).

### 7.7 Forced-choice test of F1 with the writer

The test of Section 7.4 was rebuilt (same sentence on both sides, random order, key kept outside the repository) and run for F1 with
20 held-out sentences. The rater is the writer. **18 of 20 pairs were answered correctly (90 %; chance 50 %, two-sided binomial p < 0.001).**
So F1 is not indistinguishable from the writer's hand for the writer. The two pairs that were answered wrongly were chosen with the generated
line taken for the real one, both with the sentence containing digits or quotation marks.

What gives the generated lines away was not asked; looking at six pairs next to each other the first author found: capitals and ascenders
that are larger than the writer's, spacing and baseline that are more regular, fewer letters written into each other (the writer joins 7.9 %
of the letter pairs, F1 2.8 %), comma and quotation marks of a different shape. This is a reading of a few pairs, not a measurement. The
measured variation agrees with the impression: size CV 0.156 (writer 0.196), width CV 0.167 (0.226), baseline SD 0.154 (0.186), all 15 to
26 % below the writer's (Table 6 and `research/results/migl06-round6.json`).

### 7.8 Round 7: shaky strokes, punctuation, capitals

After the test of Section 7.7 the writer named what gives the generated lines away: gaps that are "random" and never occur in the
writer's hand, strokes that are shaky ("verwackelt"), and the spacing of capitals against lower-case letters. Each was looked for in the data.

**Shaky strokes.** Every letter was bent by two sine waves (`SHAPE.wobble`, 0.011 em, an assumption of the earlier renderer), and the
variation factor `jitter` = 3 of the checked library tripled it to up to 0.046 em, about a tenth of the x-height. The writer's strokes are smooth.
The wobble is now off by default (`wobble: 0`); conditions up to F1 keep it in the experiments.

**Spacing.** Compared in the writer's own measures (generated: 5640 pairs, real: 451): the smallest horizontal gap between letters
(real 0.43 x-heights, generated 0.39; the generated tails are *narrower*), the white area in the x-height zone (0.65 and 0.63, robust SD 0.16 and
0.14), the difference between two neighbouring gaps of a word (median 0.13 both), the share of the variance that belongs to the word (ICC 0.08
real, 0.01 generated), and the variation of the word gaps within a line (largest to smallest: 2.15 real, 2.20 generated). No statistical
difference was found there. One was found for punctuation: the writer leaves more white before a comma or period (median 0.59 x-heights, n = 15)
and before and after colon, quotation marks and brackets (0.84, n = 6) than between letters (0.43); the engine used the letter distribution
(0.41 and 0.37). Spacing around punctuation now comes from the writer's own pairs when at least 8 were measured (rule R8; samples are small).
Capitals: after a capital the gap to the next letter is 0.25 against 0.20 x-heights on average (whole ink), but it differs by capital
(after A: 0.41 against 0.14; 3 to 9 cuts per capital), and the capitals of the alphabet-sheet library are between 1.3 (J) and 2.05 (Y) x-heights
high while the writer's are 1.4 to 1.7: capitals and ascenders now go to the writer's height of their class (rule R7; neutral on every
measure). The writer's wish for capital spacing could not be traced to a measurable difference beyond this.

**Table 7.** Writer A, held-out sentences, 2 folds × 5 seeds, mean (`research/results/migl06-round7.json`).

| | HWD ↓ | C2ST words | C2ST letters | twins | size CV | width CV |
|---|---|---|---|---|---|---|
| writer (reference) | 0.423 | 0.47 | 0.49 | 0.09 | 0.196 | 0.226 |
| F1 (with wobble) | 0.765 | 0.68 | 0.58 | 0.22 | 0.151 | 0.164 |
| G1 no wobble, jitter 3, R7, R8 | 0.964 | 0.71 | 0.60 | 0.37 | 0.140 | 0.160 |
| H1 G1 with jitter 4.5 | 0.944 | 0.70 | 0.59 | 0.24 | 0.189 | 0.197 |
| H3 G1 with jitter 5 (new default) | 0.939 | 0.70 | 0.58 | 0.21 | 0.205 | 0.209 |
| H2 G1 with jitter 6 | 0.944 | 0.70 | 0.58 | 0.17 | 0.236 | 0.228 |

Removing the wobble alone made the image measures worse (F1 to G1: HWD +0.198, twins +0.149, both p = 0.002): the wobble had produced much of
the difference between uses of the same letter. More variation of the kinds the writer really has (size, width, slant per use) brings the
twin rate and the variation back to the writer's (H3: twins 0.21, size CV 0.205 against 0.196, width CV 0.209 against 0.226). HWD stays at
0.94 against 0.77 with wobble, and why is not known; the image measures are not the target, the writer's eye is. Not measured: how the writer
judges H3 (blind test `research/blind_test.py --conditions H3`).

### 7.9 Round 8: second forced-choice test, slant, sizes, digits, inspector

**Second test.** Version H3 (no wobble, jitter 5, punctuation spacing, class heights): **19 of 20 pairs correct** (95 %, p < 0.001; F1: 18 of 20).
The changes of round 7 did not make the lines harder to tell apart for the writer; the difference between 18 and 19 of 20 is not meaningful.

**What the pairs showed** (the key was read after the test; six pairs examined, a reading and not a measurement): the writer's lines lean to the
right and the generated ones stand more upright; a capital is sometimes as small as a lower-case letter (D, Z, U) and a lower-case v as large
as a capital; digits are smaller and narrower than the writer's, brackets small and floating above the baseline.

**Measured.** (1) Slant: the lines of the writer lean 15.7° (middle half 14.4° to 16.7°, 34 lines), the generated ones of H3 12.9° (12.0° to 13.7°); no
overlap. The sentence letters lean 16.1° on average against 10.5° on the alphabet sheet, by letter very differently (c 7° to 26°, e 9° to 18°, n 16° to
10°). Every letter now leans as the writer's does after its width has been adjusted (`habit_factors`, rule R9); the generated lines then lean 14.4° (13.5° to 15.3°).
The other line features compared (width per letter, ink length per letter, strokes per letter, turning angles of the strokes, height of the line) lie
in the writer's range already. (2) Size: the mean heights were right, but every letter drew its size independently (jitter 5: height SD about
20 %), so a P ranged from 0.78 to 1.98 x-heights, a v up to 1.47, a bracket from 1.29 to 2.49. In the writer's hand a third of the size variation of a
letter belongs to the word (ICC 0.35; correlation of neighbouring letters 0.41). The inspector (`style.inspect`) draws a letter again, up to 8 times,
when its height is outside 0.7 to 1.4 times the typical height of its character (a capital: also below 0.85 times the typical capital). Narrower
limits (0.8 to 1.25) cut the size variation to CV 0.145 (writer 0.196) and were too strict. (3) Digits of the sentences are on average 1.12 times as high and
1.3 times as wide as those of the alphabet sheet (21 cuts pooled), brackets reach 0.21 x-heights below the baseline (one cut) while they float above it on the sheet: both are applied (rule R10).
(4) Word gaps next to numbers: number then word 0.80 of the word gap (n = 10); other kinds had too few reliable gaps.

**Table 8.** Writer A, held-out sentences, 2 folds × 5 seeds (`research/results/migl06-round8.json`).

| | HWD ↓ | C2ST words | C2ST letters | twins | size CV | width CV |
|---|---|---|---|---|---|---|
| writer (reference) | 0.423 | 0.47 | 0.49 | 0.10 | 0.196 | 0.226 |
| H3 | 0.939 | 0.70 | 0.58 | 0.21 | 0.205 | 0.209 |
| I1 H3 + slant per character | 0.913 | 0.69 | 0.58 | 0.22 | 0.212 | 0.214 |
| J1 / J2 I1 + inspector 0.7 to 1.4 | 0.927 | 0.69 | 0.58 | 0.24 | 0.180 | 0.219 |

Slant lowers HWD slightly (H3 to I1: −0.026, p = 0.010); the inspector changes no image measure significantly (twins +0.025, p = 0.13).

**Reroll.** A word can be drawn again alone (`--reroll`, MCP `reroll`), so that an AI or a person who looks at the result can ask for single words
again (skill, section 3). Tried on a sample text, only the named words changed; flaws that arise from chance can be mended this way, systematic ones
(a small gap after a comma, a bracket next to a digit) are not, as the sample showed.

**Third test.** Version J2 (slant per character, inspector, digit and bracket sizes): **17 of 20 pairs correct** (85 %, p = 0.003; H3: 19 of 20, F1: 18 of 20).
In all three wrong answers the generated line was taken for the real one (sentences with "Taxi", with digits and "€", with "Chemie und Cello").
With 20 pairs and one rater the three versions cannot be ordered (95 % interval of 17 of 20: about 62 % to 97 %); the writer still finds the real line
in most pairs and says the difference is still visible. The rounds so far have moved the measured features towards the writer's, not the writer's judgement.

### 7.10 Defects of whole lines, baseline for 0.1.0-beta.2

`research/line_defects.py` (#62) counts local defects on whole held-out lines in the strokes themselves, not in word images. Real and
generated lines go through the same segmentation and counters, and every range comes from the writer's train lines. The writer's
own rate is therefore not zero, and it is the value to reach. `beta2` is what 0.1.0-beta.2 writes by default (alphabet-sheet letters).

**Table 9.** Writer A, held-out sentences, 2 folds × 3 seeds, share of tested letters, pairs, gaps, lines or words
(`research/results/line-defects-beta2.json`). All thresholds are assumptions.

| | writer | beta2 | B6 | C3 | F1 | H3 | J2 |
|---|---|---|---|---|---|---|---|
| stub | 0.8 % | 0.1 % | 1.3 % | 0.4 % | 0.4 % | 0.6 % | 0.5 % |
| size | 4.1 % | 1.4 % | 4.2 % | 1.8 % | 2.1 % | 5.0 % | 3.0 % |
| slant | 13.1 % | 20.9 % | 11.1 % | 10.8 % | 23.3 % | 25.0 % | 21.7 % |
| height above the baseline | 5.4 % | 7.7 % | 8.9 % | 9.7 % | 8.5 % | 8.1 % | 7.3 % |
| letters touch, not joined | 8.9 % | 1.5 % | 2.4 % | 2.2 % | 2.7 % | 2.7 % | 3.5 % |
| letter gap outside the range | 6.3 % | 15.2 % | 7.9 % | 11.0 % | 4.1 % | 3.8 % | 5.1 % |
| word gap outside the range | 8.3 % | 5.9 % | 4.4 % | 4.2 % | 4.1 % | 4.1 % | 4.1 % |
| same drawing twice in a line | 2.9 % | 17.9 % | 1.2 % | 5.3 % | 4.9 % | 4.3 % | 5.0 % |
| line leans differently | 9.7 % | 16.9 % | 4.8 % | 7.8 % | 22.8 % | 17.4 % | 17.9 % |
| word not read by the alignment | 51.6 % | 38.4 % | 55.1 % | 45.8 % | 23.2 % | 34.9 % | 33.1 % |
| classifier finds the real line (34 pairs) | – | 100 % | 88 % | 94 % | 100 % | 97 % | 99 % |

**What gives beta.2 away.** Against the writer it repeats drawings (17.9 % against 2.9 %), leaves gaps outside the writer's range (15.2 %
against 6.3 %) and leans differently. It has *fewer* touching letters, stubs and size outliers than the writer: it is too clean.
The gaps next to digits and marks are in the results file only, because the writer's side has just 11.

**A classifier in the role of the rater.** Trained on the other sentences with 23 stroke features per line, it finds the real line in 88 to
100 % of the pairs, about as often as the writer did for F1, H3 and J2 (17 to 19 of 20). As a control it cannot tell two renders of
one version apart (38 to 68 %, mean 54 %, 34 pairs each). The single features that separate beta.2 best are the width of the pen
strokes and of the letters (median 0.32 em against the writer's 0.40) and the more upright slant (about 3°); without the features of stroke
smoothness the result is about the same. The versions built from sentence letters (B6, C3) are the hardest to tell apart. B6 is also the
version whose local defects the writer named, so this number does not replace a human rater either.

**Do the counters find what the writer named?** Partly. Found: stubs (highest in B6), letters at the wrong height (above the writer's rate in every version),
odd gaps (beta2, C3), upright slant (F1, H3), repeated letters (beta2). Not found: overlapping letters in B6, because the alignment
rejects such words before a letter can be counted; they show up as unread words (highest in B6), and `research/defects.py` counts them
from the renderer's own positions. Shaky strokes and wrong punctuation shapes have no counter. Uniform pen width cannot be compared,
since the strokes read from the sheet have no width.

### 7.11 Round 9: the letters of a word chosen together

Until now every letter was chosen almost independently of its neighbours. `style.units` (#66) chooses all letters of a word at once, by the
cheapest path through all variants (`planUnits` in `engine/shape.js`), as unit selection does in concatenative speech synthesis and as Haines
et al. [1] do for handwriting. Two letters that followed each other in the writer's own words cost nothing and keep their real distance and join;
every other pair pays for the break and for differences in height, slant and join. Pairs, syllables and whole words of the writer therefore
appear by themselves, and single letters are the fallback. A random part keeps equal words different. The weights are assumptions.

The letters come from the sentences, without the cuts in which the counters of #108 find a defect. K0 uses these letters but chooses them
one by one; K3 adds the joint choice; K4 also separates letters by 0.025 em unless they are joined or stood together in the source.

**Table 10.** Writer A, held-out sentences, 2 folds × 3 seeds (`research/results/units-66.json`). In brackets the writer's 95 % range (lines
drawn again with replacement).

| | writer | beta2 | B6 | K0 | K3 | K4 |
|---|---|---|---|---|---|---|
| stub | 0.8 % | 0.1 % | 1.3 % | 0.9 % | 0.9 % | 0.2 % |
| size | 4.1 % | 1.4 % | 4.2 % | 3.3 % | 2.7 % | 1.7 % |
| slant | 13.1 % | 20.9 % | 11.1 % | 8.2 % | 8.1 % | 4.8 % |
| height above the baseline | 5.4 % | 7.7 % | 8.9 % | 8.2 % | 8.7 % | 8.2 % |
| letter gap outside the range | 6.3 % | 15.2 % | 7.9 % | 10.9 % | 7.9 % | 4.9 % |
| same drawing twice in a line | 2.9 % | 17.9 % | 1.2 % | 2.3 % | 2.4 % | 2.6 % |
| line leans differently | 9.7 % | 16.9 % | 4.8 % | 2.4 % | 2.5 % | 1.1 % |
| word not read by the alignment | 51.6 % | 38.4 % | 55.1 % | 53.9 % | 48.9 % | 31.2 % |
| join rate, as measured | 0.078 (0.054 to 0.108) | 0.024 | 0.062 | 0.065 | 0.064 | 0.042 |
| size CV | 0.196 (0.163 to 0.212) | 0.084 | 0.219 | 0.221 | 0.199 | 0.187 |
| width CV | 0.226 (0.175 to 0.231) | 0.146 | 0.218 | 0.205 | 0.199 | 0.185 |
| baseline SD | 0.186 (0.163 to 0.194) | 0.149 | 0.202 | 0.196 | 0.192 | 0.189 |
| classifier finds the real line | – | 100 % | 88 % | 83 % | 83 % | 84 % |

Counted from the renderer's own positions (one seed, about 1220 pairs): overlapping letters beta2 84, K0 73, K3 70, **K4 12**, and all 12 stand at the
distance the writer gave them.

**What got better.** Size, width and baseline variation of K3 and K4 lie in the writer's range; beta2 misses all three. The classifier finds the
real line in 83 to 84 % of the pairs instead of 100 % (beta2) and 88 % (B6). Most of that comes from leaving out defective cuts: K0 reaches 83 % as well,
and with 34 pairs these three cannot be ordered. The joint choice brings fewer gaps outside the range than K0 (7.9 % against 10.9 %) and the
size variation into the range.

**What did not.** The writer joins about 7.8 % of the letter pairs. K3 and K4 really draw only 25 joins in 1223 pairs (2.0 %; K0: 22, beta2: none). The measured rate of K3 (0.064)
looks right only because overlapping letters are read as joins; K4 draws the same joins and measures 0.042. **The measured join rate is
therefore not a safe criterion for generated lines**, and this also holds for the join rates of the earlier rounds (corrected in 7.16). How a reader judges K4 is
not measured: `research/blind_test.py --conditions beta2,K4`.

### 7.12 How many different variants a library really has

`pipeline/variety.py` (#72) puts two numbers next to the count of cuts; `research/coverage.py` checks them. The *effective variant count* of a character is 1 / P(two random uses are
the same drawing): the order-2 diversity with similarity of Leinster and Cobbold [12] (`peer-reviewed`; summary only, the formula from a paper that cites it, arXiv:1509.02958), with "the same" as in the counter of
Section 7.10 and after the variation the renderer adds to every use. From the variants allowed at each word position it predicts how many
letter pairs of a line will be the same drawing, and compares this with the letters the engine draws for the held-out sentences.

**Table 11.** Writer A, 2 folds × 5 seeds, 29 character-fold pairs that occur twice in a line (`research/results/coverage-72.json`). *Count* is what
N variants predict when all are different: one pair in N. The last column is the 95 % interval of the difference between the two rank correlations.

| | variants (median) | effective | repeats drawn | predicted: model / count | mean error per character: model / count | rank correlation: model / count | difference |
|---|---|---|---|---|---|---|---|
| beta2 | 3 | 2.8 | 45.7 % | 46.8 / 33.6 % | 2.8 / 18.5 points | 0.89 / 0.00 | 0.64 to 1.05 |
| J2 | 39 | 14.6 | 14.6 % | 12.1 / 2.6 % | 2.7 / 12.2 points | 0.95 / −0.11 | 0.89 to 1.24 |
| K4 | 12 | 12.9 | 8.0 % | 6.6 / 5.1 % | 2.1 / 3.2 points | 0.58 / 0.58 | −0.16 to 0.16 |
| v2 | 15 | 14.1 | 6.3 % | 6.3 / 4.9 % | 1.3 / 2.3 points | 0.83 / 0.76 | −0.10 to 0.25 |
| M1 | 16 | 13.4 | 6.5 % | 5.8 / 3.9 % | 2.1 / 3.0 points | 0.65 / 0.75 | −0.33 to 0.11 |
| M2 | 23 | 18.1 | 5.2 % | 4.8 / 2.9 % | 1.3 / 2.5 points | 0.84 / 0.79 | −0.10 to 0.21 |

The 39 variants of J2, most of them blends of three drawings, are worth about 15. The model predicts the number of repeats better than the count for every
library. It *ranks* the characters better only for the libraries made from the alphabet sheet. For real sentence letters (K4, v2, M1, M2) the
count ranks them about as well: there almost every cut is different.

The first version of this section reported predictions that were 1.5 to 5 points too low, without a known reason. Part of the reason was an error in the model: it gave every
letter the full spread of the slow size and rotation walk, but in the engine the walk starts at zero with every word. With that corrected, the error for beta2 falls from 6.1 to 2.8 points,
and v2 and beta2 are predicted without a clear bias. J2, K4, M1 and M2 stay 0.5 to 2.5 points too low; a likely reason is that the rules by which they choose or redraw variants are not in the model.

**How often a hand repeats itself.** With the threshold from the train lines, 2.9 % of the same-character pairs in writer A's own held-out lines count as the same drawing
(11 of 377, 95 % interval 1.3 to 4.7 %). For 63 print-like writers of IAM-OnDB the median is 2.8 % (interval 2.3 to 3.2 %, middle half of the writers 2.0 to 3.6 %, 19,510 pairs).

**Thresholds.** The first proposal, at most one repeat of a character per page, fails for the writers themselves: `e` forms about 490 same-line pairs on a page of 25 German lines, so a
hand repeats about 15 of them. The grades now count only what goes beyond 3 % of the pairs: up to 1 per page is *enough*, up to 3 *thin*, else *too few*. The 3 % are measured;
the limits 1 and 3 are assumptions, because no study was found that says when readers notice repeated letters (the search was short and is not a proof that there is none).
On our German sentences *enough* then means about 31 effective variants for `e`, 28 for `n`, 25 for `r`, `i` and `t`, 16 to 22 for `a`, `s`, `u`, `h`, `d` and `l`, and 3 or 4 for rare letters.
The fixed targets of the guided sheets (6 and 3, Section 7.17) are far below that for the frequent letters and about right for the rare ones.

**Use.** `penclone report` prints these grades for the library that `auto` renders with and for the sentence letters. `status` and the guided sheets keep the count: for sentence letters, which
is what they count, the model ranks no better, and higher targets for frequent letters would mean many more sheets. Whether that is worth the writing time is a product decision.

### 7.13 Slow changes along a line and down a page

Section 8 names slow changes over a page as a possible remaining difference. `research/page_drift.py` (#70) measures them on the print-like writers
of IAM-OnDB (65 writers with at least half of their words in separate letters, 2897 lines, 16293 words). Each word is compared with
the size and width expected from its letters. A straight-line fit per writer gives the change from the start to the end of a line, and from the first to the
last line of a form; writers are the unit of the statistics. The rule was fixed before the first run: worth modelling only if the 95 % interval
excludes 0, at least 75 % of the writers go the same way, *and* the median change is at least one standard deviation of the words inside a line. After the
first run the size was corrected for the letters of the word, and a baseline measure that was zero by construction was removed; the rule stayed.

**Table 12.** Median change over 65 writers with 95 % bootstrap interval (`research/results/page-drift.json`); lengths in x-heights.

| | change | same direction | in SD of the words inside a line |
|---|---|---|---|
| along a line: size | −0.075 [−0.095, −0.051] | 91 % | −0.32 |
| along a line: slant | +1.2° [+0.5, +1.9] | 71 % | +0.31 |
| along a line: width | −1.5 % [−3.1, +0.3] | 60 % | −0.08 |
| along a line: word gap | −0.155 [−0.217, −0.077] | 77 % | −0.29 |
| down a form: size | −0.067 [−0.101, −0.031] | 74 % | −0.23 |
| down a form: slant | −1.6° [−2.2, −0.6] | 71 % | −0.33 |
| down a form: width | −12.7 % [−14.9, −7.9] | 91 % | −0.58 |
| down a form: word gap | −0.130 [−0.185, −0.075] | 72 % | −0.31 |

**No-go.** Most trends are real across writers, but every one is smaller than the ordinary variation between the words of one line. The
strongest is that words get narrower down a form (91 % of the writers). Writer A (229 words, 23 lines) does not show it: +6.6 % down a page. Rendering stays as it is, and
the hypothesis of Section 8 finds no support in these data. They cannot say anything about long texts on paper; writer A's own notes (#93, #94) could.

### 7.14 Wrong ink in the letters

Lines of K4 showed characters that were not in the text (`=` for `4`, `n` for `5`, `16` for `–`) and dots inside words. Both came from the
cutting of the sample sheet (#124), not from the choice of the letters.

**Words.** The words of a written line were found by its widest gaps. In lines full of digits and signs the groups shifted against the text, and
one-letter words passed the alignment with the wrong ink. The defect counters did not see it, because they need five cuts of a character. Now
the whole line is aligned to its text, with the gaps as one part of the cost (`fit_words` in `pipeline/cut_checks.py`).
**Dots.** They were not blips of the pen: a joined stroke was cut slightly beside the border of two letters, and the rest hung on the
neighbour. Such a piece (below 0.35 x-heights, an assumption) goes back to its stroke.

**Table 13.** Writer A, whole sheet, default build with the agreement gate.

| | words aligned (of 335) | cuts kept | with a counted defect | characters covered |
|---|---|---|---|---|
| before | 160 | 376 | 3.7 % | 71 |
| after | 225 | 546 | 3.8 % | 81 |

The characters covered include those whose cuts were all rejected. Of 201 cuts of rare characters, looked at once by eye, a few still hold a piece of
the next letter (`Te` for T, `wi` for w). **Tried and left out:** rejecting a cut whose ink fits another character better. Once the words were
right, all 8 cuts it rejected were correct.

**Held-out lines** (K5 = K4 with these cuts, 2 folds × 3 seeds, `research/results/cut-checks-124.json`): the classifier finds the real line in 76 % of the
pairs (95 % interval 64 to 86 %; K4 84 %, 75 to 93 %), which does not separate the two. Gaps outside the range are at 6.4 % (K4 4.9 %, writer 6.3 %).
Height above the baseline is slightly worse (9.4 %; K4 8.2 %, writer 5.4 %), and the baseline SD of 0.204 now lies above the writer's range (to 0.194).
The counters cannot see a wrong character at all. One writer, no human rating of K5 yet.

### 7.15 A piece of the next letter

Some cuts still held the start of the next letter (#128): `w` with half of the `a` in `warmen`. The alignment may cut anywhere inside a pen
stroke, and the agreement gate compares only boxes, so it accepted such cuts. In 21 of the 546 kept cuts of writer A the two segmentations hold
different ink. Those letters are now settled (`settle_borders` in `pipeline/cut_checks.py`): the cut at the pen lifts replaces the aligned one if it
fits the templates at most 0.1 worse per letter, else both letters are rejected. No median is needed, so it also works for rare characters.

**Table 14.** Writer A (default build), and 10 synthetic sheets whose seeds were not used to choose the limits (known ink).

| | A: cuts kept | A: with a counted defect | synthetic: kept | wrong | correct but rejected |
|---|---|---|---|---|---|
| before | 546 | 5.0 % | 10084 | 105 | 3038 |
| after | 560 | 2.5 % | 10085 | 35 | 3066 |

"With a counted defect" is judged against all aligned cuts (`research/cut_defect_share.py`). Every kept `T` and `w` of writer A was looked at once,
and none holds a piece of a neighbour. Most of the correct but rejected cuts have no matching cut without templates (joined letters); that is the
price of the gate. **Tried and left out:** a cost for borders inside a pen stroke in the alignment itself. It made the aligned cuts of the joined
synthetic writer worse (93.4 % to 92.6 % correct at the smallest cost). Both limits (0.95 shared ink, 0.1 cost) are assumptions, chosen on
synthetic writers and one real sheet. The held-out line test (K5) was not repeated, and sheets without v1 glyphs have no second cut to compare.

### 7.16 Joins that are real, and a baseline that moves once

**Most measured joins were misplaced cuts.** The alignment may cut inside a pen stroke; when a piece of one letter goes to its neighbour, the
two look joined. The renderer now records which letters it joins, and that record shows how little the measurement was worth: beta2 draws no
join, 2.9 % were read; of the joins that K4 really draws, about a third was found. Now both sides are cut as a build does it (whole-line
alignment, specks returned, 7.14), and a join counts only if a border at the pen lift fits the templates more than 0.1 per letter worse
(`pipeline/joins.py`; the limit is that of 7.15). On synthetic writers without joins nothing is read as a join; of 302 known joins 174 are found and
1 is false, so the test misses real joins. For writer A the join rate falls from 0.078 to 0.023. The remaining joins are almost all one
habit: 13 of 17 belong to one letter pair, which this writer joins in half of its occurrences. K4 drew its joins between other letters, where a cut had slipped.

**Kept joins (K6).** K6 uses the cuts of K5 with confirmed joins only. The defect filter compared the halves of a joined pair with letters that stand
alone and removed nearly all of them (K5 draws 2 joins in 1000 pairs); joined pairs now stay. A letter that begins or ends inside a pen stroke is
no longer placed next to an unjoined one unless there is nothing else.
**Baseline (K7).** The cuts stand on a straight line per written line, so they carry the baseline variation of their place. The renderer added the
whole measured drift once more. K7 adds only the variance that the cuts lack (`rest_drift` in `research/harness.py`, from the train lines).

**Table 15.** Writer A, 2 folds × 3 seeds, and K7 again with 10 fresh seeds (`research/results/joins-66.json`). Rows not shown are similar for K4 to K7.

| | writer (95 % range) | beta2 | K4 | K5 | K6 | K7 | K7, fresh seeds |
|---|---|---|---|---|---|---|---|
| join rate, read in the ink | 0.023 (0.011 to 0.035) | 0.000 | 0.011 | 0.007 | 0.016 | 0.014 | 0.016 |
| join rate, drawn | – | 0 | 0.019 | 0.002 | 0.010 | 0.010 | 0.011 |
| size CV | 0.196 (0.163 to 0.212) | 0.084 | 0.190 | 0.194 | 0.196 | 0.194 | 0.191 |
| width CV | 0.226 (0.175 to 0.231) | 0.146 | 0.194 | 0.182 | 0.199 | 0.194 | 0.193 |
| baseline SD | 0.186 (0.163 to 0.194) | 0.149 | 0.190 | 0.201 | 0.201 | 0.181 | 0.178 |
| stub | 0.8 % | 0.1 % | 0.3 % | 0.4 % | 0.6 % | 0.5 % | 0.6 % |
| size | 4.1 % | 1.4 % | 2.0 % | 2.5 % | 3.0 % | 2.9 % | 2.9 % |
| height above the baseline | 5.4 % | 7.7 % | 8.1 % | 9.4 % | 10.8 % | 7.8 % | 7.3 % |
| letter gap outside the range | 6.3 % | 15.2 % | 4.8 % | 6.3 % | 5.5 % | 5.1 % | 5.6 % |
| same drawing twice in a line | 2.9 % | 17.9 % | 2.7 % | 2.6 % | 2.5 % | 3.7 % | 3.5 % |
| classifier finds the real line | – | 100 % | 80 % | 79 % | 80 % | 80 % | 83 % |

K7 is the first version with all four habits inside the writer's range, and stays there with fresh seeds. **Limits.** One writer, and few joins: 15 pairs of
the held-out lines decide the writer's rate. Counted in the renderer instead of read in the ink, K7 joins 1.0 to 1.1 % of the pairs, at the lower end
of the range. Stub and size defects are more frequent than in beta2 but below the writer's own rate; repeated drawings are slightly more frequent than
in K4. The classifier does not separate K4 to K7. The version was chosen on the same held-out lines: **tried and left out** were two versions that
take the drift out of the cuts instead (baseline SD 0.201 and about 0.16, classifier 88 % and 94 %; the second was measured with partly older
training data). Whether readers prefer K7 is not measured: `research/blind_test.py --conditions beta2,K7`. The join rates of the earlier sections
use the old measurement.

### 7.17 Guided sheets: how much writing fills the gaps

`pipeline/guided_sheet.py` (#64) chooses the sentences of a further 15-minute sheet from the variants a profile has after the gate and from the share
of written letters that survive the cutting. A character is *thin* below 6 variants (22 frequent letters) or 3 (the other 68 common characters).

**Table 16.** Synthetic writers of `tests/quality` (with an added §), first sheet plus two further sheets of about 15 minutes: thin (of these missing)
characters of 90. *Random* takes unwritten sentences from the same pool; one run each, one seed.

| writer | first sheet | + 2 random | + 2 guided |
|---|---|---|---|
| clear | 26 (6) | 15 (2) | 0 (0) |
| slanted | 20 (6) | 12 (2) | 0 (0) |
| tight | 30 (11) | 20 (4) | 8 (1) |
| joined | 38 (13) | 22 (5) | 16 (2) |

For the two clear styles two sheets are enough. For the tight and the joined style they were not: after four guided sheets 1 and 7 characters
were still thin, because the gate rejected nearly every cut of them (w for example). More text does not help there; `status` then recommends a character sheet.

**Why the gate rejected them.** Table 16 was measured before #167, #170 and #173. Measured again after them, with every cut traced to the letter whose ink it holds, the limit of the gate
(`GATE_MIN_IOU`) rejected no cut at all in five sheets per writer, and wrong borders were rare. The cut without templates was missing. In the clear, slanted and tight style that had one cause:
white of a few hundredths of an x-height between the strokes of a `w`, `m` or `W` gave the word a part too many, and the whole word was left out, with all its sound letters (11, 6 and 14 % of the words of the
first sheet). `merge_to` in `pipeline/segment_v2.py` now joins such strokes if the white inside the letters is less than half of the least white between two characters of the word (assumption), else the word is still left out.

**Table 16b.** Before and after that change. Kept: share of the written characters that pass the gate, and share of correct cuts among them (`tests/quality/score_cuts.py`, German). Thin: characters after
two guided sheets, for three seeds each.

| writer | kept | correct | thin before | thin now |
|---|---|---|---|---|
| clear | 84.3 → 98.1 % | 100 → 100 % | 0, 3, 3 | 0, 0, 0 |
| slanted | 92.2 → 99.7 % | 100 → 100 % | 0, 0, 0 | 0, 0, 0 |
| tight | 75.5 → 89.7 % | 99.5 → 99.5 % | 2, 3, 1 | 0, 1, 0 |
| joined | 42.1 → 46.9 % | 99.9 → 99.9 % | 12, 17, 10 | 6, 9, 8 |

Over four seeds and both languages the correct share is 100 % for clear and slanted, 99.61 → 99.59 % for tight (30 of 7591 and 37 of 8961 cuts wrong) and 99.42 → 99.43 % for joined. All further wrong cuts hold a stray pen touch
of the synthetic writer; none has a new wrong border. The libraries of the twelve writers of 7.27 have the same eight faulty variants as before.

The joined style still needs more: after four guided sheets 1 character is thin (8 before). About half of its characters are lost, most of them in words where one pen stroke runs through two letters. The cut without templates
only cuts at pen lifts, so it has nothing to compare there, and the gate leaves such words out on purpose. The combined library (7.18) does not use the gate and keeps them.

**Writer A before any guided sheet** (first sheet only, built with the cutting of 7.15; numbers of characters):

| variants from sentences | 0 | 1–2 | 3–5 | 6–7 | 8 or more |
|---|---|---|---|---|---|
| characters (of 90) | 13 | 35 | 20 | 7 | 15 |

53 characters are thin, and about 35 % of the written characters become variants. If that share stays the same, eight guided sheets, about
two hours of writing, are needed until one character is left thin. That is a projection, not a measurement. The distribution after
real guided sheets is open. Limits, aims and the writing speed (62 characters per minute, from the 30 minutes stated for the first sheet) are assumptions.

### 7.18 One library for every profile

K7 was a set of experiment conditions. For #65 the build now makes such a library itself (`glyphs-combined.json`, `--glyph-set combined`, opt-in):
the aligned cuts without a counted defect plus both letters of every confirmed join, the letters of a word chosen together, and only the baseline
drift that the cuts lack. A character with fewer than 3 cuts also gets the separately written letters; those of the alphabet sheet are fitted
to the writer's heights, widths and slant where the sentences give enough evidence (#33). A profile **without an alphabet sheet** is built in the same
way: the letters that cluster counting cut without a defect (up to 8 per character) are the templates of the alignment.

**Table 17.** Writer A, 2 folds × 3 seeds (`research/results/library-65.json`). *beta2* and *v2* are what `auto` writes today with and without an
alphabet sheet, M1 and M2 the combined library for the same two profiles. M3 and M4 are M1 and M2 with the letters of today's
`glyphs-v2.json`: with the agreement gate (M3), and from cluster counting alone (M4). In v2, M2 and M4 the alphabet sheet stands in for character sheets.

| | writer (95 % range) | beta2 | v2 | M3 | M4 | M1 | M2 |
|---|---|---|---|---|---|---|---|
| join rate, read in the ink | 0.023 (0.011 to 0.035) | 0.000 | 0.015 | 0.006 | 0.010 | 0.009 | 0.012 |
| join rate, drawn | – | 0 | 0 | 0 | 0 | 0.007 | 0.005 |
| size CV | 0.196 (0.163 to 0.212) | 0.084 | 0.239 | 0.169 | 0.190 | 0.203 | 0.200 |
| width CV | 0.226 (0.175 to 0.231) | 0.146 | 0.206 | 0.163 | 0.195 | 0.198 | 0.206 |
| baseline SD | 0.186 (0.163 to 0.194) | 0.149 | 0.181 | 0.181 | 0.169 | 0.172 | 0.173 |
| stub | 0.8 % | 0.1 % | 2.4 % | 0.4 % | 1.1 % | 0.5 % | 0.7 % |
| size | 4.1 % | 1.4 % | 7.4 % | 2.4 % | 3.5 % | 3.1 % | 3.5 % |
| height above the baseline | 5.4 % | 7.7 % | 7.8 % | 7.4 % | 6.2 % | 7.7 % | 7.0 % |
| letter gap outside the range | 6.3 % | 15.2 % | 15.0 % | 7.2 % | 4.6 % | 6.1 % | 4.3 % |
| same drawing twice in a line | 2.9 % | 17.9 % | 2.9 % | 4.5 % | 4.6 % | 3.5 % | 3.2 % |
| classifier finds the real line | – | 100 % | 96 % | 93 % | 87 % | 87 % | 83 % |

In this run the join rate of M1 lies just below the writer's range. With 5 fresh seeds M1 and M2 have all four habits inside the writer's range (join rate 0.014 and 0.018); the classifier finds the real line in 88 % and
84 % of the pairs, against 95 % for v2. The two kinds of profile thus come out alike, and both better than what `auto` writes today.

**The gate costs more than it gives here.** M3 contains no join, and its letters vary too little in width. On the synthetic writers of `tests/quality`
(five sheets, 7,155 letters, ink known) the choice looks like this:

| letters of | kept | wrong |
|---|---|---|
| `glyphs-v2.json`, with an alphabet sheet (gate) | 5,084 | 15 (0.3 %) |
| M1 | 6,326 | 57 (0.9 %) |
| `glyphs-v2.json`, without an alphabet sheet (cluster counting) | 5,638 | 364 (6.5 %) |
| M2 | 6,709 | 119 (1.8 %) |

M1 accepts more wrong letters than the gate, most of them from the style with joined letters (31 of 1,143, gate 2 of 618). M2 has a third of the wrong letters of today's library
for new profiles and 19 % more letters.

**Limits.** One real writer, the one the system was built for, and the same held-out lines on which K7 was chosen. The classifier intervals (34 pairs) of M1 to M4
overlap. Joins are still too rare when counted in the renderer (0.5 to 0.9 %). The limits of 3 cuts and 8 templates are assumptions; filling up below 1, 3 or 6
cuts could not be told apart. No reader has compared the versions: `research/blind_test.py PROFILE --conditions beta2,M1`. `auto` changes only after that test
([decisions.md §17](../decisions.md#17-one-default-glyph-library-65)).

### 7.19 The release gate of 0.2.0 before the raters

#62 asks for two things before 0.2.0: the defect counters at least halved against beta.2, and raters who find the real line less often against the
new version. The second is open. The first can be read from the results of Section 7.18 (`research/results/library-65.json`; beta2 with 3 seeds, M1 with 5 fresh seeds).

**Table 18.** Writer A. The last column is M1's distance to the writer's own rate as a share of beta2's distance; 50 % or less means halved.

| | writer | beta2 | M1 | distance left |
|---|---|---|---|---|
| letter gap outside the range | 6.3 % | 15.2 % | 6.5 % | 2 % |
| same drawing twice in a line | 2.9 % | 17.9 % | 2.8 % | 1 % |
| size | 4.1 % | 1.4 % | 3.4 % | 24 % |
| stub | 0.8 % | 0.2 % | 0.6 % | 25 % |
| slant | 13.1 % | 20.9 % | 6.6 % | 84 % (now below the writer) |
| letters touch, not joined | 8.9 % | 1.5 % | 2.5 % | 85 % |
| word gap outside the range | 8.3 % | 5.9 % | 5.9 % | 98 % |
| height above the baseline | 5.4 % | 7.7 % | 7.9 % | 109 % |
| line leans differently | 9.7 % | 16.9 % | 1.4 % | 116 % (now below the writer) |

**Not met for every counter.** Four of the nine distances are halved. If only defects *above* the writer's rate count, beta2 has five (gap, repeated drawing, slant,
height, lean); M1 brings four of them to about the writer's rate or below it, and height above the baseline is unchanged. Which reading decides is a product decision. Gaps next to marks (11 real ones) and
unread words are left out here; neither is halved.

**What the blind test can show.** `--score` now compares the versions over all raters. The p value repeats the random draw of the test (which sentence got which version), because the
answers of one rater, and those about one sentence, are not independent. A simulation with 34 sentences (400 runs per case; sentences vary by ±15 points, an assumption):

| raters | beta2 found 74 %, new 62 % (as in the trial with K4) | beta2 85 %, new 60 % |
|---|---|---|
| 4 | shown (p < 0.05) in 29 % of the tests | 86 % |
| 8 | 49 % | 99 % |
| 14 | 78 % | 100 % |

Without any difference the new version still comes out lower in about half of the tests. Four raters therefore show a large improvement only, and a lower total alone is weak evidence.

**A short form.** 34 pairs were too many for one sitting; the maintainer stopped the test. `--short` makes forms of 12 pairs, 6 per version. At about 25 seconds per pair that is 5 minutes;
the time per pair is an assumption, nobody has been timed. The forms share out the sentences: three of them already show all 34, and a sentence that comes up again is written by the other
version. For the p value only sentences that appear on the same forms exchange their versions. The same simulation (`research/blind_power.py`, 400 runs per case, so about ±5 points):

| raters, short form | beta2 found 74 %, new 62 % | beta2 85 %, new 60 % |
|---|---|---|
| 4 | shown (p < 0.05) in 8 % of the tests | 38 % |
| 8 | 15 % | 68 % |
| 14 | 30 % | 92 % |
| 24 | 53 % | 99 % |
| 40 | 74 % | 100 % |

**The short form shows little with few raters.** With the four raters that #62 asks for, it misses even the large difference in most tests, and a difference as in the trial with K4 is almost never
shown. It needs nearly three times as many raters as the full form for the same evidence, because what counts is mostly the number of answers: 14 short forms (168 answers) are worth about
as much as four to five full ones (34 each). "Not shown" from a few short forms is therefore no sign that the versions are equal. Eight pairs per version instead of six would raise the
large difference to 47 % with 4 raters and 84 % with 8, but take about 7 minutes. Without any difference, p < 0.05 came up in 1 to 5 % of the tests in either direction. The simulated raters are all
equally good; real ones differ.

### 7.20 One hand or two styles

A profile pools all its sheets. If a writer's notes and careful cards differ, the pool is a mix that the writer never writes (#95). `research/style_difference.py` compares two
sources per character: height and width (in x-heights of the source, because a build scales every sheet to one x-height anyway), slant, and how often a letter
is joined to the next. The unit is the standard deviation of the same character *inside* the sources; *apart* is the root mean square over the characters, with chance taken off
by dealing the lines out again at random. Rule, fixed before the first run: separate if one measure has p ≤ 0.01, is at least 0.5 apart, and is further apart than the two halves of either
source. At 0.5 a letter varies about 3 % more in the pool than in one source, at 1.0 about 12 %. The limits are assumptions.

There is no second style to measure yet: writer A's profile has one sheet of sentences. So only the rule was checked, on 65 print-like writers of IAM-OnDB.

**Table 19.** First half of a writer's forms against a second half (`research/results/style-difference-iam.json`). *Apart* is the median over the pairs.

| second half | called separate | height apart | width apart | slant apart | joins apart |
|---|---|---|---|---|---|
| the same writer | 2 of 65 | 0.10 | 0.17 | 0.21 | 0.00 |
| the same writer, slant changed by 5° | 59 of 65 | | | 0.88 | |
| the same writer, slant changed by 10° | 65 of 65 | | | 1.82 | |
| the same writer, 10 % wider | 13 of 65 | | 0.41 | | |
| the same writer, 25 % wider | 62 of 65 | | 0.96 | | |
| another writer | 65 of 65 | 0.94 | 1.12 | 1.48 | 0.40 |

**The rule works as a detector, the question stays open.** It rarely separates one hand (3 %) and always separates two. The p value alone would not do: for slant it is below 0.01 in 11 of the 65
one-hand pairs, because a hand changes a little from form to form. Two limits: the forms of an IAM writer were probably written close together, so sheets from different days may
differ more than the first row shows; and two writers or a planted change are not two styles of one writer. Pooling therefore stays the default until a second source of the
same writer (#93) is measured. A verdict *separate* says that the letters differ, not that readers would notice it in the output.

### 7.21 Letters that float above the line

Height above the baseline was the one counter that Section 7.19 found unchanged. The filter of the combined library tested ink length, size, slant and
overlap, but not where a letter stands, so one of three `ä` stood half an x-height too high and appeared in about every third `ä`. A letter or digit
is now left out when its bottom is more than 0.35 x-heights (the limit of the counter, an assumption) from the median of its character, or of its base
letter when there are fewer than 5 cuts (#145). In the full sheet of writer A this drops 43 more of 865 cuts.

**Table 19.** Writer A, held-out lines, 2 folds × 5 fresh seeds, same seeds before and after (`research/results/floating-145.json`).

| | writer (95 % range) | M1 before | M1 after | M2 before | M2 after |
|---|---|---|---|---|---|
| height above the baseline | 5.4 % | 8.1 % | 6.3 % | 7.0 % | 5.7 % |
| size | 4.1 % | 3.2 % | 2.1 % | 3.1 % | 3.5 % |
| same drawing twice in a line | 2.9 % | 3.1 % | 3.6 % | 3.8 % | 3.4 % |
| join rate, read in the ink | 0.023 (0.011 to 0.035) | 0.011 | 0.011 | 0.016 | 0.016 |
| size CV | 0.196 (0.163 to 0.212) | 0.196 | 0.185 | 0.194 | 0.186 |
| width CV | 0.226 (0.175 to 0.231) | 0.189 | 0.188 | 0.204 | 0.193 |
| baseline SD | 0.186 (0.163 to 0.194) | 0.171 | 0.172 | 0.174 | 0.175 |
| classifier finds the real line | – | 88 % | 88 % | 85 % | 87 % |

The counter's distance to the writer falls to about a third of the one before for M1. The variation stays inside the writer's range; the join rate of M1 sits at its lower limit
in both runs. The classifier does not see the change. The counter uses the same limit as the filter, so it is not an independent judge.

**Pieces and foreign strokes (#159).** A few broken letters still passed: an `n` that was one bar, an `e` with a stem of the letter before. A letter or digit with at least 8 cuts is
now also left out when it is narrower than 0.35 of the median of its character, or has more strokes than usual and at most 10 % of the cuts have as many (assumptions). In
the library of writer A this picked 5 letters, all broken when looked at. On the five synthetic sheets of `tests/quality` the wrong letters fall from 57 of 6,326 to 45 of 6,311 (M1) and
from 119 of 6,709 to 100 of 6,684 (M2). A shape distance to the other cuts of the character was tried first; most of what it picked was sound. The limits were chosen on the
letters of writer A, and the held-out lines were not measured again. Pieces of the next letter written in one stroke with an `e` still pass.

### 7.22 Gaps around signs

The layout measurement split a line at its widest gaps. That fails where the gaps around signs are narrow, so whole lines were dropped and 159 of 301 word
gaps of writer A's sheet were measured. The words now come from the alignment that the letter cuts use (#147). Between a number and a sign (operators, `€`, `%`) the
writer leaves 0.53 x-heights (n = 14), between a sign and a number 0.60 (n = 10), against 1.5 between words. The renderer used the word gap for both,
because no single kind of sign had enough examples; it now uses the pool of all signs, shrunk towards the word gap by n/(n+5) (assumption).

On held-out lines (same seeds as Table 19, `research/results/sign-gaps-147.json`) the change is neutral for M1 and M2: size, width and baseline variation and join rate stay inside the writer's
range, the classifier finds the real line in 85 % and 86 %. The counters have too few gaps next to signs (11 real ones) to show the
gain itself, so that rests on the measured gaps and on synthetic tests.

### 7.23 Finding notes in a known text

`pipeline/notes.py` matches lines of ink to a text (#93) and has to notice when the text does not say what was written. The first version limited the cost of
every word. That failed on real ink: on a sheet of writer A, 9 of 18 lines with one changed word and 13 of 16 unchanged lines were used, and no limit separated them.
Three other checks were tried on one half of the sheet:

1. *Other words compete for the ink.* A line is dropped when replacing, adding or leaving out one word makes it clearly cheaper; the competitors are the words of the sample
   sentences. With the shape cost of the letter cuts (ink on a small grid) this does not work: a limit that stops nearly all wrong lines uses 1 or 2 of 17 lines.
2. *The same with stroke directions.* The letters are compared by blurred maps of the ink in four directions. Now the lines separate: 83 % of the unchanged and 2 % of the changed ones
   are used, and the changed ones that pass differ by one to four letters. This is the rule in the code.
3. *One other letter.* Letting single letters compete does not separate lines, but it does separate the letters that were cut: a letter whose ink is clearly more like another small
   letter is dropped. This is the rule against typing errors in the text; it costs 8 % of the right letters.

**Table 20.** Writer A, one sheet read as if it were notes (`research/notes_on_sheet.py`, 10 random texts per kind of error). The limits were set on half 0; half 1 was judged with them
fixed. A bug fix afterwards (characters without a template) did not change the numbers of half 1.

| | half 0, lines used | half 1, lines used | half 1, wrong letters |
|---|---|---|---|
| unchanged text | 154 of 175 | 121 of 172 | 0 of 1,965 |
| one word replaced, added or left out | 1 of 86 | 1 of 86 | 0 of 31 |
| one letter of a word changed | 46 of 79 | 50 of 82 | 0 of 794 |

On half 0 one of 3,317 letters was wrong. Letters are counted when the cuts of the sheet itself give a reference; 876 kept letters of half 1 have none and are unchecked.

*Synthetic writers* (`research/notes_alignment.py`, 4 styles, seeds not used for the limits, `research/results/notes-alignment-93.json`): 101 of 112 unchanged lines were used; of
132 lines with a planted mismatch (a word more or less, another word, crossed out, no text, a formula) none was; 5 of 3,806 kept letters had a wrong label. A space in the middle of a
written word is not noticed; its letters are still right.

*Limits.* One writer and one sheet: the many trials are different texts for the same 17 lines per half, not different lines. The sheet is written on ruled lines and more regular than
real notes, and the letters that are compared come from the same sheet. Real notes have not been measured, so the import stays experimental and off by default.

### 7.24 Line habits without a transcript

`pipeline/measure_layout.py` needs the sentence of every line. `research/line_habits.py` (#94) reads pages without a text: it finds the lines from the ink, tells gaps between words from
gaps inside words by their distribution alone (Otsu's threshold per page), and then measures with the same code. **No notes without a transcript were available**, so the comparison of notes
with the sheet is open. What could be tested is the step before it: does the blind reading give the same numbers as the reading with the text? The substitutes are whole forms of 65 print-like
writers of IAM-OnDB (written on a whiteboard, no ruling) and writer A's sheet with its text ignored.

Rule, fixed before the evaluation half and the sheet were read: a measure is *readable* if the blind value lies within 0.5 standard deviations (of the lines of that source) of the value with the
text for at least 90 % of the writers; otherwise it is dropped. The limits are assumptions. The way to read the x-height and the threshold for the gaps were chosen on 33 writers;
the other 32 were the evaluation. After this first look one fault was corrected (the dots of i, ä, ö and ü counted as letter height), so only the first column is a clean test.

**Table 21.** Share of the 32 evaluation writers within the limit, and the blind error on writer A's sheet in standard deviations of its lines (`research/results/line-habits-94.json`).

| | first look | dots left out | with the right x-height given | sheet: error, dots left out | sheet: error, right x-height |
|---|---|---|---|---|---|
| x-height | 84 % | 78 % | – | +1.5 (17 % too large) | – |
| line spacing (x-heights) | 72 % | 81 % | 94 % | −10 | +0.1 |
| slant | 97 % | 94 % | 94 % | 0.0 | 0.0 |
| slope of the line | 88 % | 91 % | 84 % | 0.0 | 0.0 |
| baseline drift | 94 % | 94 % | 97 % | −1.0 | 0.0 |
| word gap | 75 % | 78 % | 97 % | −1.1 | −0.6 |
| letter gap | 78 % | 84 % | 100 % | −0.5 | +0.2 |

*How often the word split fails.* Of the evaluation lines that were found (77 % of all lines; the forms are often not level), 73 % got the right number of words, 21 % too few and 7 % too many;
only 31 % of the writers have 80 % of their lines right. On writer A's sheet 16 of 34 lines were right. The assumption of #94, that print allows a reliable split, is
**not confirmed**. The median gaps suffer less than the lines, because `measure_layout.py` drops lines whose words have implausible widths.

*The size is the bottleneck.* Every length is divided by the x-height, and without a text a page rich in capitals, digits and umlauts looks larger than it is. With the right x-height, the same
lines and the same split give all measures but the slope for at least 94 % of the writers, and all but the word gap on the sheet. This is a diagnosis made afterwards, not a passed test.

**Decision per measure.** No measure is used from notes yet, and rendering does not change.

| measure | decision |
|---|---|
| slant | readable; keep per source until notes have been compared with the sheet (open) |
| baseline drift | readable on IAM-OnDB, but not on the sheet, where the x-height is wrong; keep per source (open) |
| slope of the line | drop: 28 of 32 writers in the clean test, one too few |
| x-height, line spacing, word gap, letter gap | drop, as long as the x-height cannot be read better |
| line spacing against the ruling, height above the rule | open: recovered on synthetic pages only, the export of the sheet holds no rules |

*Comparing two sources.* For notes against the sheet the script tests equivalence: *agree* if the 90 % interval of the difference lies inside ±0.5 standard deviations, *differ* if it lies outside,
else *open*. Two halves of one IAM writer (29 pairs, few lines each) are called different in 0 to 2 pairs per measure, two writers in 4 to 24. *Agree* is rare with so few lines. By a rough
calculation the sheet's 34 lines need about 150 lines of notes, and even then a true difference below about 0.2 standard deviations.

*Limits.* The reference for slant, slope and drift uses the same formulas on the known lines, so it tests the finding of lines and not the formulas; those are tested on synthetic pages with planted
values. A whiteboard is not paper. Photos were tested on synthetic images only.

### 7.25 Chosen or random extra sentences

The guided sheets (7.17) choose sentences by greedy character coverage. #91 asks whether choosing, by coverage or by what the profile is still unsure about, gives more fidelity
per minute of writing than random sentences. `research/sample_choice.py` tests this without new writing. The lines of each writer are split into held-out lines, a base profile (about 400
characters) and candidate lines (about 800); each strategy then adds 5 minutes of candidates (307 to 310 characters at 62 per minute) to the same base, and the profile is built again as in 7.18.

- *Random*: mean of five draws with fixed seeds.
- *Coverage*: the rule of the guided sheets, unchanged, applied to the candidate lines.
- *Uncertainty*: greedy by the expected reduction of three uncertainties per character: characters at word positions seen in few lines, characters with a low effective variant count (7.12), and letter
  pairs whose join frequency has a wide interval. *Variants only* is the second part alone.

The strategies see the candidate texts and counts from the base profile, never the ink of a line that is not written yet and no held-out text; a test checks this. The primary measure is the *error*: the mean
distance of a held-out letter to the most similar letter of the same character in the library (0 to 1.41; a missing character costs 1.41). Measures, settings and the rule were committed before the
evaluation half was read; seven settings of the uncertainty rule were compared on 33 development writers and could not be told apart (−3.8 to +1.0 %).
Rule: *adopt* if the interval lies above 0, the gain over random is at least 10 % of what random itself gains over the base, and no secondary measure is worse; *drop* if the interval ends below 10 %; else *open*.

**Table 22.** 32 evaluation writers of IAM-OnDB, 2 splits each, whole forms held out (`research/results/sample-choice-iam-91.json`). Lower is better. *Defects*: mean difference of eight rates of 7.10
between penclone's lines and the writer's. *All* adds every candidate line (about 13 minutes).

| | base | random | coverage | uncertainty | variants only | all |
|---|---|---|---|---|---|---|
| error | 0.663 | 0.604 | 0.603 | 0.604 | 0.601 | 0.558 |
| missing characters | 4.7 % | 3.2 % | 2.6 % | 3.1 % | 2.9 % | 2.1 % |
| error, characters of the base only | 0.628 | 0.574 | 0.576 | 0.575 | 0.573 | 0.532 |
| predicted repeats | 9.0 % | 5.1 % | 5.4 % | 5.1 % | 5.2 % | 3.4 % |
| join frequency (Brier score) | 0.049 | 0.045 | 0.045 | 0.044 | 0.045 | 0.043 |
| letter gaps (Wasserstein, x-heights) | 0.059 | 0.049 | 0.051 | 0.047 | 0.048 | 0.045 |
| defects, points | 3.8 | 3.5 | 3.7 | 3.5 | 3.5 | 3.5 |

**Table 23.** Gain on the error over the other strategy, as a share of what random sentences gain over the base; bootstrap over writers, intervals corrected for four comparisons.

| | gain | interval | better for | by the rule |
|---|---|---|---|---|
| coverage against random | +0.6 % | −3.9 to +4.9 % | 16 of 32 | drop |
| uncertainty against random | −0.5 % | −4.9 to +4.3 % | 13 of 32 | drop |
| variants only against random | +3.7 % | −0.1 to +7.4 % | 22 of 32 | drop |
| uncertainty against coverage | −1.1 % | −6.9 to +5.1 % | 14 of 32 | drop |

**How much is written counts, not which sentences.** Five more minutes lower the error by 0.060; no choice adds a tenth of that. Only one secondary difference between a strategy and random survives the correction
(Holm, 24 tests): coverage leaves fewer characters missing (−0.6 points, interval −0.7 to −0.5). Uncertainty leaves more missing than coverage (+0.6 points).

*Noise floor.* The same library scores 0.031 apart on two halves of a writer's held-out lines, and two random draws differ with a standard deviation of 0.008. No strategy differs from random by more than 0.0023.

*Writer A's sheet* (German, 4 splits, one writer, so no interval; `sample-choice-sheet-91.json`) agrees: base 0.681, random 0.625, coverage 0.628, uncertainty and variants only 0.625; missing characters 10.9, 7.8, 7.1, 7.5 and 7.7 %.

*Real writing time.* The strategies were given equal estimated time. By the pen's own clock in IAM-OnDB the lines took 229 s (random), 232 s (coverage), 231 s (uncertainty) and 230 s (variants only), so none was cheaper.

**Decision per strategy.**

| strategy | decision |
|---|---|
| uncertainty, variants only | drop; `status` gets no new rule |
| coverage | drop as a way to more fidelity per minute. As a way to fill missing characters, the purpose of the guided sheets (#64), it does what it should, and nothing here speaks against keeping it for that |

*Limits.* The candidates are ordinary lines of running text, and a strategy takes more than a third of them. The sentence pool of the guided sheets is larger and written to hold rare characters, so a choice can matter
more there. The base (about 6 minutes) is thinner than a real first sheet (30 minutes). IAM-OnDB is English, on a whiteboard, and the writers were selected for separate letters. The error is a distance of ink shapes, not a
reader's judgement. The budget, the split, the 10 % and the prior of the join frequencies are assumptions. The test with real writers, a separate session and two repetitions of the same sentences has not been done; #91 stays open for it.

### 7.26 Letter gaps belong to the word

The maintainer stopped the blind test of #62 early (no answers scored) and named one tell: gaps between letters inside a word that are too large or too small and never occur in
their writing. The form mixed beta2 and M1, so the remark does not say which version showed it. `research/gap_variation.py` measures the white between letters on held-out lines (#161).

**Table 24.** Writer A, 2 folds × 5 seeds, x-heights. *Word share*: part of the variance that belongs to the word (words with at least 3 gaps).

| | writer | beta2 | M1 before | M1 now |
|---|---|---|---|---|
| smallest white, middle 95 % | -0.02 to 0.85 | 0.21 to 1.10 | 0.17 to 0.92 | 0.16 to 0.93 |
| word share, smallest white | 8 % | 0 % | 0 % | 8 % |
| word share, white area | 13 % | 2 % | 5 % | 13 % |

beta2 leaves too many wide gaps; the combined library had mostly removed them, but drew every gap on its own. The writer writes a word narrow or wide as a whole: for the area the share is 13 %
(bootstrap 3 to 23 %, p < 0.001 against gaps dealt out at random), for the smallest white 8 % (-2 to 19 %, p = 0.02). The renderer now gives the gaps of a word a common part
(`wordSpacing` 0.3) and keeps their overall distribution. The strength was chosen on these same lines of one writer and is an assumption for others. The other counters and habits stay about the same
(4 fresh seeds: gaps outside the range 5.8 % instead of 6.5 %, repeated drawings 3.6 % instead of 3.2 %, classifier 82 % instead of 85 %, inside its interval). Nobody has compared the two versions.

### 7.27 Ink in the finished library, writer by writer

A `G` without its bar (#167) and a hyphen that was an `M` (#170) were found by chance, while looking at pages made with writers of UJI Pen Characters. `research/library_ink.py`
now looks for such faults (#173). Six writers of that data set, every tenth of the 60 and fixed before the first run, fill the German and the English sample sheet. The sheets are imported and built,
and every variant of the combined library is traced back to the pen strokes on the sheet, whose owners are known. A variant is faulty if a pen stroke of its character is missing, if it holds a stroke
of another character, or if more than 10 % of its ink is wrong (assumption). Pen touches below 0.15 x-heights in letters without dots are not counted as missing: the build removes them on purpose.

**Table 25.** Faulty variants / variants, 12 sheets. "Quotes" is the state after #177, "dots" has the dots as well, "now" also the split letters and short bars.

| | before | quotes (#177) | dots | now |
|---|---|---|---|---|
| `"` `„` `“` | 36 / 53 | 1 / 55 | 1 / 55 | 0 / 55 |
| other characters with the ink of a quote (`!` `?` `A` `Y`) | 14 / 154 | 0 / 155 | 0 / 155 | 0 / 155 |
| dots of `j` and of umlauts | 24 / 186 | 24 / 186 | 0 / 188 | 0 / 187 |
| other missing or foreign strokes (`A` `R` `E` `X` `x` `$`) | 8 / 240 | 8 / 240 | 7 / 240 | 5 / 243 |
| all | 82 / 15740 (0.5 %) | 33 / 15747 (0.2 %) | 8 / 15732 (0.1 %) | 5 / 15753 (0.03 %) |

The groups overlap in `A`. In the last run 87 of the 90 characters have no faulty variant (0 of 15587), and every character of the sheets has at least one variant for every writer.

**Quotes.** The two marks of a double quote are often further from each other than from the letter beside them. Small parts went to the nearest neighbour, so the letter got one mark and the quote
kept the other, for all six writers. `merge_to` in `pipeline/segment_v2.py` now looks for two marks side by side where the text has a double quote; a quote in one stroke is cut as before.

**Dots.** A lost dot went to the letter beside it in all 24 cuts, nearly always the next one, in two different steps. For W20, W30 (all but one `Ö`) and one `Ü` of W50 the dot hangs over to the right and is nearer to the next letter, so `merge_to` gave
it away as it did with the quotes. It now merges the parts of a word so that as few marks as possible are missing, for quotes, `i`, `j` and letters with accents alike. In the other cuts (W40, W50, W60) `merge_to` was right, but the
template alignment, which sorts the ink from left to right, gave the dot away. `settle_borders` in `pipeline/cut_checks.py` compares both cuts, but a dot is less than 5 % of the points of its letter,
so it took them for the same. It now compares whole pen strokes as well.

**Other writers.** Six more writers (W05, W15, W25, W35, W45, W55), were fixed before their first run. Their faults before the change were known when it was made, so this is a check on more hands, not a blind test. Faulty variants fell from 97 / 17749 to 16 / 17826: dots of `j` and umlauts
from 7 / 200 to 1 / 201, dots of `i` from 75 / 1058 to 0 / 1113. All 75 were from W25, whose dots stand to the left and went to the letter before. `:` `;` `!` `?` have no faulty variant for any of the 12 writers, before or after this change.

**Split letters, the last quote and short bars.** Three causes were behind most of the faults that were still left:

- *A shifted word.* An `R` or `X` with white between its two strokes counts as two parts. In a word that ends in `.` `,` `:` or `;` the sign then went to the letter before it, so the number of parts was
  right and the letters after the capital had the ink of their neighbour. Such cuts were also templates, so half an `R` became the model of an `R`. `merge_to` now treats a low sign that holds a letter as wrong and looks
  for another way, else it leaves the word out. On the 24 sheets of the twelve writers this changes the first cut of 11 words. All 11 were wrong before; now 3 are right, 6 are left out and 2 are still wrong.
- *A limit that depended on the wrong ink.* The last `“` was in `Abend?“,`: beside a very tall `?` an `n` looked as low as a dot, so the search for the two marks found no way at all. A part that is too large to be merged as a dot is no longer taken for one.
- *A bar near the limit.* The bar of a `z`, `Z` or `I` was removed as a speck where it was just short enough, because its slightly longer versions did not count as the same bar. They do now, up to twice the length (assumption).

Faulty variants fell from 8 / 15732 to 5 / 15753 for the six writers and from 16 / 17826 to 3 / 17781 for the six others. Four `R` of W05 were not looked at when the rule was made. On the synthetic writers of
`tests/quality/score_cuts.py` the cuts without templates are correct more often (95.6 to 99.6 % in the clear style, baseline to now), with as many letters found.

**What is left** are single cases, eight variants of the twelve writers. Each would need a rule for one writer or would cost other letters:

- `A` (W20 two, W35 two) without a very short bar. W20 has it in one of the two samples only; that of W35 is 0.16 x-heights long in one sample and 0.43 in the other. Such a stroke cannot be told from a stray one.
- `E` with a stroke of the `x`, and that `x` without it (W60, `Examen`). Here the template alignment was right and `settle_borders` took the other cut, which fits a little worse. Of 89 such choices on the 24 sheets, where no pen
  stroke is cut, 87 replaced a wrong cut with the right one, one a wrong cut with a wrong one, and only this one a right cut. So the rule stays.
- `x` without its first stroke (W60, `fix.`), new with this change. The word was shifted before; now the `i` gets that stroke, because the two halves of the `x` are about as far apart as the `x` and the `i`.
- `Ä` without its left dot (W45, `Äpfel,`): `fit_words`, which finds the words of a line, gives the dot to the word before.

The number of variants of single letters changes in both directions (`y` of W20 35 to 19 and `t` of W25 42 to 63 with the dots; `h` of W50 23 to 45 and `a` of W05 76 to 42 with the split letters),
because the filters after the cut compare with the median of each letter, and the data set has only two samples of each.

*Limits.* The writers wrote isolated characters, which a script sets into words with narrow gaps, so touching and joined letters do not occur, and neither does a dot that reaches over the next letter: `merge_to` cannot give such a dot back. The data set has no `„` and `“`: these are synthetic, while
`"` is real (8 of 20 before, 0 of 21 since #177). Only sheets without an alphabet sheet were tested. The check knows whose ink a variant holds, not whether it looks right.

### 7.28 Three spacing rules on further writers

7.26 rests on one writer. The renderer has three rules for the white between two letters of a word, and #23 and A8 ask which one to keep. `research/spacing_rules.py` compares them on held-out lines of IAM-OnDB:

- *Clearance*: the smallest white is drawn from the writer's distribution.
- *Area*: the weighted white area between the two letters is drawn from one distribution per writer.
- *Area and pairs*: as *area*, with corrections per side of a letter and per letter pair. This is what the renderer does today.

**Protocol, written down before the first measurement** on these writers (the script was tried on one writer outside the comparison; protocol and results share a commit, so the history does not prove the order).

- *Writers.* The first 16 writers of the survey of 7.2 (most separately written words first) with at least 75 % separately written words. None is replaced; one that cannot be evaluated is reported.
- *Folds.* 2, whole forms held out, so the test texts are other texts. Letters, spacing, templates and ranges come from the other fold only. Words with a character that the library lacks are left out on both sides.
- *Rendering.* As `penclone render` writes a profile without an alphabet sheet, 3 seeds. The rules share the seeds, so the letters are the same and only the white differs. Side runs with 1 seed: *area* and *area and
  pairs* without the common part of 7.26 (`wordSpacing` 0; clearance never has it), and all three without whole letter sequences (`units` off), because a pair taken from the sheet as a whole keeps its own white under every rule.
- *Main measure.* Share of the gaps between letters whose smallest white lies outside the middle 95 % of the writer's train lines; per writer the absolute difference from the writer's own share on the same held-out lines.
- *Guards.* The same difference for the white area, and for touching letters that are not joined (white below one pen width). The smallest white favours clearance, which draws from it, and the area favours the other two.
- *Described only.* Shares below and above the range, word share of the variance (7.26), words the alignment cannot read.
- *Rule.* A rule is **better** than another if the mean gain over the writers is at least 1 point, its interval lies above 0, and no guard gets worse (interval below 0). They are the **same** if the interval lies within ±1 point.
  Anything else is **open**. Intervals: bootstrap over writers, corrected for three comparisons (98.3 %). The 1 point, the 75 % and the number of writers are assumptions.

**Table 26.** 16 writers, none failed; mean over writers (`research/results/spacing-rules-iam-23.json`). 9,611 gaps of the writers, about 36,200 per rule. *Distance*: mean absolute difference from the writer's own
share, in points; the last column compares two halves of a writer's own held-out lines.

| | writer | clearance | area | area and pairs | writer, halves |
|---|---|---|---|---|---|
| smallest white below / above the range | 3.5 / 2.5 % | 2.0 / 1.0 % | 2.1 / 2.2 % | 2.0 / 1.9 % | |
| smallest white outside the range | 6.0 % | 3.0 % | 4.3 % | 3.9 % | |
| **distance (main measure)** | | **2.9** | **2.1** | **2.2** | 1.5 |
| white area outside the range | 5.7 % | 6.8 % | 3.0 % | 3.2 % | |
| distance | | 1.3 | 2.7 | 2.5 | 1.8 |
| letters touch, not joined | 6.5 % | 3.4 % | 3.0 % | 2.9 % | |
| distance | | 3.1 | 3.4 | 3.6 | 2.2 |
| word share, smallest white / area | 8 / 8 % | -1 / -1 % | 7 / 9 % | 7 / 7 % | |
| word not read by the alignment | 22.4 % | 9.4 % | 8.9 % | 9.1 % | |

**Table 27.** Gain in points (positive: the first rule is closer to the writer), 98.3 % interval, writers for whom it is closer.

| | smallest white (main) | white area (guard) | touching (guard) | by the rule |
|---|---|---|---|---|
| area against clearance | +0.9 [+0.2, +1.5], 13 of 16 | -1.4 [-2.6, -0.2], 4 of 16 | -0.3 [-0.5, -0.1], 4 of 16 | open |
| area and pairs against clearance | +0.7 [+0.2, +1.2], 13 of 16 | -1.2 [-2.4, -0.0], 5 of 16 | -0.4 [-0.7, -0.2], 2 of 16 | open |
| area and pairs against area | -0.2 [-0.4, +0.1], 2 of 16 | +0.2 [+0.0, +0.4], 14 of 16 | -0.1 [-0.2, -0.0], 5 of 16 | same |

**No rule wins.** On the main measure both area rules are a little closer than clearance, but by less than the point fixed before, and both guards get worse. The corrections per side and pair change almost nothing.
Without whole letter sequences the decisions are the same: open, open, same (there the main gain over clearance is +1.4 and +1.2 points, but a guard gets worse in both cases). So are they without the common part of a word, where only the two area rules can be compared.

**The rules are too tame, not too wild.** The writers leave their own usual range more often than penclone does: on the smallest white in 6.0 % of the gaps against 3.0 to 4.3 %. Today's rule is above the writer's own share for 1 of 16
writers, clearance for none. The area rules are closer because they vary the smallest white more, not because they avoid odd gaps. One excess exists: clearance has more unusual white *areas* than the writer for 12 of 16 writers (6.8 against 5.7 %).
The remark of the blind test, gaps that never occur in the writing, is therefore not reproduced as a higher share of outliers here. These counters do not see whether a gap is odd for its two letters or its word.

**The word share is the clearest difference.** With the common part of 7.26, set on writer A alone, the area rules reach the writers' mean (7 and 9 % against 8 %; without it -2 %). The strength 0.3 thus fits these writers on average.
Clearance shows no word share because the renderer does not apply the common part to it, so this is not a property of the measure. A single writer's share is very uncertain (two halves differ by 6 to 7 points).

**Consequence.** The renderer keeps its rule. There is no evidence for going back to clearance, and none that the corrections per side and pair are worth their complexity.

*Limits.* English, on a whiteboard, no alphabet sheet, writers chosen for separate letters; nobody has looked at the lines. The alignment drops 22 % of the writers' words but 9 % of the generated ones, and dropped words may hold the oddest
gaps, so the writers' own shares are probably too low. The renderer cuts the widest 15 % of each distribution and keeps unjoined letters apart (`separate`), which may explain the missing outliers and touching letters; this was not tested.
All twelve writers of 7.2 are among the 16; there measured clearance was compared with a fixed minimum, and no spacing setting was chosen on them.

## 8 Discussion

**Habits beat randomness.** Most of the gain came from matching measured habits (spacing, glyph size, use of every
occurrence), not from adding noise. This agrees with Haines et al. [1], where learned spacing mattered more than the choice
of glyphs, and it held on a second population. A tool that measures the habit it claims to model also finds mistakes in its
own defaults: the undocumented 10 % squeeze and the fixed minimum clearance were invisible until compared with held-out
writing.

**A conservative reference.** For writer A, HWD of the generated lines (0.32) is lower than the writer's own training lines
against the test lines (0.42), because the reference compares different sentences. It is therefore not evidence that the
output is better than the real hand. The word-level classifier is the more honest measure, and it still tells generated from
real words in 54 % of the cases.

**Where the remaining difference probably lies.** The habits we measure (clearance, pen lifts, twin rate, word gaps) are
close to the writer's. What differs is something they do not capture, such as the shape of whole words, the relation between
neighbouring letters beyond clearance, and slow changes over a page. This is a hypothesis, not a measurement.

**The writer sees defects that the image measures do not.** After a first, invalid forced-choice test (Section 7.4), the
writer named local defects, and we found them in the generated lines. The classifier on word images separates generated
from real words in only 54 % of the cases, so the measures above describe the average habit, not these defects.

**What to do next.** (1) Fix the defect classes of Section 7.4 and add measures for them. (2) More raters, because one rater
who is also the writer is both the best and a biased judge. (3) Contextual choice of
variants: a letter's shape depends on its neighbours, and variants are now chosen mostly independently. (4) More writers with
their own sheets instead of IAM lines. (5) Cursive, which needs another segmentation.


## 9 Limitations

- **One human rater.** HWD, C2ST and TrOCR are models. The only valid forced-choice result (Section 7.7, 20 pairs, version F1) has one rater, who is the writer.
- **One writer in depth.** Writer A is also the writer the system was built for, and the changes were found on this writer's
  data. The IAM replication uses a different protocol (no alphabet sheet) and writers selected for separate letters, which
  flatters the result.
- **Print only.** Fully joined cursive cannot be segmented.
- **Small samples.** Writer A has 34 sentences, of which 47 % are accepted by the alignment. 2 folds × 5 seeds give paired
  tests with 10 pairs.
- **Conservative and unconservative at once.** The human reference compares different sentences, so HWD and word C2ST of
  the reference are pessimistic. The generated side shares sentences with its test lines, which is optimistic for word
  measures.
- **Recogniser mismatch.** TrOCR was trained on English, and the writer is German, so absolute error rates (63 % for real
  writing) describe the recogniser; only ratios are used.
- **Not isolated on IAM.** L1–L4, A7, B1, B2, B4, B5 and B7 were not run on IAM, so the effect of joins, deck and centre-line
  gaps is shown only for writer A.


## 10 Reproducing

```bash
python3 research/run_experiments.py PROFILE      # writer A: ~25 min on 6 CPU cores
python3 research/run_iam.py --writers 12         # IAM-OnDB writers
python3 research/report.py research/results/PROFILE.json
python3 research/blind_test.py PROFILE           # blind test for people (page + separate key, outside the repository)
```

Setup of the HWD environment: [research/README.md](../../research/README.md). The result files hold numbers only.

## References

1. T. Haines, O. Mac Aodha, G. Brostow. *My Text in Your Handwriting.* ACM Transactions on Graphics 35(3), 2016. doi:10.1145/2886099
2. I. Guyon. *Handwriting synthesis from handwritten glyphs.* Proc. 5th Int. Workshop on Frontiers of Handwriting Recognition, 1996.
3. Z. Lin, L. Wan. *Style-preserving English handwriting synthesis.* Pattern Recognition 40, 2097–2109, 2007. doi:10.1016/j.patcog.2006.11.024
4. J. Wang, C. Wu, Y.-Q. Xu, H.-Y. Shum, L. Ji. *Learning-based cursive handwriting synthesis.* Proc. 8th Int. Workshop on Frontiers in Handwriting Recognition (IWFHR), 2002.
5. A. Graves. *Generating sequences with recurrent neural networks.* arXiv:1308.0850, 2013.
6. V. Pippi, F. Quattrini, S. Cascianelli, R. Cucchiara. *HWD: A Novel Evaluation Score for Styled Handwritten Text Generation.* BMVC 2023. arXiv:2310.20316
7. J. Shin, S. Hong, J. Bak. *CASHG: Context-Aware Stylized Online Handwriting Generation.* arXiv:2604.02103v1, April 2026 (preprint, no venue stated). Renamed *BoundInk: Boundary-Aware Online Handwriting Generation* in v3, September 2026; the quotation is from v1.
8. L. Schomaker. Lecture on within-writer variability, 7th Conference of the International Graphonomics Society, 1995. https://www.ai.rug.nl/~lambert/papers/igs7-1995-TR-lecture.pdf
9. A. Martín-Albo, R. Plamondon, E. Vidal. *Training of on-line handwriting text recognizers with synthetic text generated using the kinematic theory of rapid human movements.* ICFHR 2014.
10. D. Lopez-Paz, M. Oquab. *Revisiting Classifier Two-Sample Tests.* ICLR 2017. arXiv:1610.06545
11. M. Liwicki, H. Bunke. *IAM-OnDB – an on-line English sentence database acquired from handwritten text on a whiteboard.* ICDAR 2005.
12. T. Leinster, C. A. Cobbold. *Measuring diversity: the importance of species similarity.* Ecology 93(3), 477–489, 2012. doi:10.1890/10-2402.1
