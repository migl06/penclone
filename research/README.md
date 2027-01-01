# Realism experiments

How close is penclone's writing to the writer's own hand, and which changes bring it closer? The paper with the method and
the results is [docs/paper/realism.md](../docs/paper/realism.md).

## Protocol in short

- **Held-out sentences.** Sample sheet v2 has 34 sentences. Fold 0 tests on the even lines, fold 1 on the odd lines. Glyphs
  and measured habits are built from the *other* fold only, and penclone writes the test sentences. The result is compared
  with the writer's real test lines, never with the lines the glyphs were cut from.
- **Same code for both sides.** Line assignment, word split, template alignment, every measurement and the word images are
  produced by the same functions for real and generated writing. Sheet v1 (the alphabet sheet, recorded separately) provides
  the alignment templates for both.
- **Human reference.** The writer's train lines compared with the test lines: same hand, other sentences.
- **Repetitions.** 2 folds × 5 seeds per condition. Each condition uses the same seeds, so conditions can be compared run by run.

## Measures

| Measure | What it shows | Ideal |
|---|---|---|
| HWD | Handwriting Distance (Pippi et al., BMVC 2023): distance of the mean VGG-16 handwriting features of the word images | the human reference |
| C2ST words / letters | classifier two-sample test (Lopez-Paz & Oquab, ICLR 2017): cross-validated accuracy of a classifier that separates generated from real words (HWD features) or letters (shape rasters) | 0.5 |
| twins | share of letters with a near-identical twin of the same character in the same text; the threshold comes from the writer's train letters | the writer's own rate |
| clearance W1 | Wasserstein distance between the distributions of white between neighbouring letters (x-heights) | the human reference |
| pen lifts / letter, join rate | how often the pen leaves the paper; how often two letters are written in one stroke | the writer's own values |
| size / width CV | variation of the height / width of the same letter | the writer's own values |

## Run it

Long runs: start them with `tools/awake COMMAND`, otherwise the power manager may suspend the machine when it is idle and
the run freezes.

The HWD reference implementation needs PyTorch, which is kept in its own environment in `local/hwd-eval` (git-ignored,
never committed). Run these from the repository root:

```bash
git clone https://github.com/aimagelab/HWD local/hwd-eval/HWD
python3 -m venv local/hwd-eval/venv
local/hwd-eval/venv/bin/pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision
local/hwd-eval/venv/bin/pip install torchmetrics scikit-learn opencv-python-headless tqdm transformers tiktoken \
    protobuf msgpack editdistance scipy pillow six matplotlib
local/hwd-eval/venv/bin/pip install --no-deps -e local/hwd-eval/HWD

python3 research/run_experiments.py PROFILE            # about 20 minutes on 6 CPU cores
python3 research/report.py research/results/PROFILE.json
```

Word images and intermediate glyph sets go to `~/.cache/penclone-research` (`PENCLONE_RESEARCH_CACHE`). The results file
holds numbers only: no strokes, no images, nothing that shows the handwriting.

## Defects of whole lines (#62)

`python3 research/line_defects.py PROFILE [--conditions beta2,J2] [--seeds 3] [--out FILE]` counts what a reader sees and the word
images hide: stubs, size, slant and height outliers, touching letters, gaps outside the writer's range, repeated drawings, and
words that the alignment cannot read. The ranges come from the writer's train lines, and the writer's own held-out lines are counted
in the same way, so compare with the `writer` column and not with zero. The script also plays the blind test with a classifier:
trained on other sentences, how often does it find the real line of a pair? It needs scikit-learn, but not the HWD environment.
Joins are read with the stricter test of `pipeline/joins.py` (a pen lift must not explain the ink as well); `drawn joins` is the renderer's own count.
`--first-seed N` repeats a result with fresh random draws. The condition `beta2` is what `penclone render` of 0.1.0-beta.2 writes by default,
`v2` what it writes for a profile without an alphabet sheet, and `M1` and `M2` are the combined library (#65) for these two kinds of profile.

## How varied a library is (#72)

`python3 research/coverage.py PROFILE [--conditions beta2,J2,K4,v2,M1,M2] [--out FILE]` checks the model behind the variety section of
`penclone report` (`pipeline/variety.py`): predicted against drawn repeats on the held-out sentences, next to what a plain count predicts.
`--iam N` instead measures how often print-like writers of IAM-OnDB repeat a letter themselves (needs `iam-survey.json` from `run_iam.py`; about 20 minutes).

## Own notes with a known text (#93)

`python3 research/notes_alignment.py` writes synthetic notes with planted mismatches and counts which lines the import of own notes uses. It needs
`tests/quality/requirements.txt` and no handwriting. `python3 research/notes_on_sheet.py PROFILE [--half 0|1]` reads one half of a written sheet as if it were notes,
with one changed word or letter in about half of the lines, and prints counts only (about 7 minutes). Results in `docs/paper/realism.md` 7.23.

## Missing and foreign ink in a library (#173)

`python3 research/library_ink.py [--detail] [--out FILE]` lets six fixed writers of the public UJI Pen Characters data set fill the German and the English sample sheet, imports and builds them, and
counts per character the variants that lack a pen stroke or hold one of another character. `--writers` takes others, `--data` a copy of the data set. It needs `tests/quality/requirements.txt` and Node.js,
but no profile (about two minutes with 3 processes). Results in `docs/paper/realism.md` 7.27.

## Pages without a transcript (#94)

`python3 research/line_habits.py notes.pdf photo.jpg --profile PROFILE` measures slant, slope, drift, size, line spacing and gaps per page and per file, names every
skipped page with the reason, and compares each file with the written sheet of the profile (*agree*, *differ* or *open*). About 150 lines of notes are needed for an answer other than
*open*. Without files it reads the sheet blindly against its known text. `--iam dev|eval` does the same on IAM-OnDB (needs `iam-survey.json` from `run_iam.py`; about 2 minutes).
Only numbers are printed, the profile is not changed, and `--out` holds numbers only. Results in `docs/paper/realism.md` 7.24.

## Two styles of one writer (#95)

`python3 research/style_difference.py PROFILE [PROFILE2 ...]` compares every pair of written sentence sources of the given profiles: size, width, slant
and join rate per character, in standard deviations of that character inside a source, with a verdict per pair (*pool* or *separate*). It
needs no HWD environment and about a minute per source without an alphabet sheet. The differences per character are only printed; `--out` holds aggregates.
`--iam 65` calibrates the rule on IAM-OnDB (needs `iam-survey.json` from `run_iam.py`); results in `docs/paper/realism.md` 7.20.

## Chosen or random extra sentences (#91)

`python3 research/sample_choice.py --iam eval` compares three ways to spend five more minutes of writing on a thin profile: random sentences, the coverage rule of the guided
sheets, and an uncertainty rule. Lines of 32 print-like writers of IAM-OnDB are dealt into base, candidate and held-out lines; the strategies see texts and
counts, never the ink of a line that is not written yet. It needs `iam-survey.json` from `run_iam.py`, but not the HWD environment (about an hour with 3 jobs). `--iam dev --rules`
repeats the choice of the uncertainty settings on the other 33 writers, and a profile name runs the comparison on one written sheet. The rule for *adopt*, *drop* and *open* is in
the header of the script; results in `docs/paper/realism.md` 7.25.

## Three rules for the white between letters (#23)

`python3 research/spacing_rules.py [--out FILE]` lets penclone write held-out forms of 16 print-like writers of IAM-OnDB with three spacing rules (smallest white, white area, area with corrections per
letter side and pair) and compares how far each is from the writer's own share of unusual gaps. It needs `iam-survey.json` from `run_iam.py` and Node.js, but not the HWD environment (about 11 minutes with 3
processes). Finished folds are kept in the cache folder, so a stopped run goes on where it was; `--only ID` takes a writer outside the comparison. Results in `docs/paper/realism.md` 7.28.

## Blind test with several raters (#62)

1. `python3 research/blind_test.py PROFILE --conditions beta2,NEW` writes four forms (HTML, `--forms N` for more raters) and their keys into the cache folder. No
   sentence appears twice on a form, and from form to form the versions swap their sentences. Per version and form the real line stands on each side equally often (differing by at
   most one), in random order. Do not open the keys.
2. Give **each rater one form only**, on a local computer: form 1 to the first rater, form 2 to the second and so on. All forms share the
   same real lines, so a second form from the same person is not an independent result. The page asks for a rater code (a few
   letters, not the full name). The pages show real handwriting: do not upload them.
3. Every rater picks one line of each pair, may tick "no difference" or "both look generated", and hands back the text at the end, or the file
   that the last page saves.
4. `python3 research/blind_test.py --score rater1.json rater2.json ...` prints the result per rater and version with 95 % intervals, the
   result for real lines on side A and on side B, and the share of A answers. It marks several files with the same rater code as not
   independent. Answer files from before the code existed can still be scored; add `"rater": "CODE"` to them to get the same check.
   The last lines compare the two versions over all raters (first form of each rater only), with an interval and a p value that respect that
   all raters judge the same sentences. Four raters show only a large difference (`docs/paper/realism.md` 7.19).

**Short form:** `python3 research/blind_test.py PROFILE --conditions beta2,NEW --short --forms 8` makes forms of 12 pairs (6 per version) for a sitting of about 5 minutes, if a
pair takes about 25 seconds (an assumption). The forms share out the sentences, so three forms already cover all 34, and a repeated sentence is written by the other version. Everything
else, including `--score`, works as above. The price is evidence: in the simulation a large difference (85 % against 60 % found) is shown in 38 % of the tests with 4 raters, 68 % with 8 and
92 % with 14 (full form: 86 %, 99 to 100 % and 100 %); a difference of 12 points only in 8, 15 and 30 %. Plan at least 14 raters, and do not read "may be chance" as "no difference".
`python3 research/blind_power.py` repeats the simulation without any handwriting (about a minute with 6 processes; `--form`, `--raters` and `--pairs` pick a part).

The script needs numpy, scipy, Pillow and pypdfium2. The keys stay in the cache folder; `--score` needs them, so run it on the same computer.
Cached training results belong to one state of the handwriting and of `pipeline/`; after a change they are made anew (about 2 minutes).

With 34 sentences there are 17 pairs per version and rater on the full form. If the writer has written the same sheet twice, `--repeat SOURCE` adds
pairs of two real lines as a control (6 more on a short form).

## Vision-model evaluation (#75)

`python3 research/vlm_prepare.py` copies the cached F1, H3 and J2 blind-test pairs into the ignored `local/vlm-eval/` folder. This is
the rater input only. Add `real-real` control cases produced with `research/blind_test.py --repeat SOURCE`, plus defect cases with
writer labels and matching #62 counters and reroll groups with their #62 counter scores before running the full experiment.

`python3 research/vlm_eval.py local/vlm-eval/cases.json --model MODEL_A --model MODEL_B` compares a local OpenAI-compatible vision endpoint
on forced-choice real/generated line pairs, defect reports, and reroll choices. The endpoint defaults to `127.0.0.1:1234`; a non-local
endpoint is refused unless `--allow-remote` is present. Use that switch only after the maintainer explicitly approves sending the images
to that provider. `VLMEVAL_API_KEY` is optional and is never read from a file.

The private manifest has one `cases` list. A rater case contains `id`, `role: "rater"`, paths `a` and `b`, `real: "a"` or `"b"`, and
`condition` (for example `F1`, `H3` or `J2`). `vlm_prepare.py` adds the writer's previously reported aggregate accuracy for these three
conditions from [realism.md 7.7–7.9](../docs/paper/realism.md); it does not invent per-pair writer answers. Set `kind: "real-real"` for a
real-against-real control. A defect case contains `id`,
`role: "defect"`, `image`, `is_real`, and separate `truth` and `counter_truth` lists of `{ "word": "...", "class": "overlap" }` items.
`truth` records the writer's labels, while `counter_truth` records the #62 counters in the same form. A reroll case contains `id`,
`role: "reroll"`, and `candidates`, each with an `id`, `image`, and numeric `counter_score` from #62. Paths are relative to the
manifest. Each line pair is shown in both orders; all cases are repeated twice by default. Change that with `--runs`.

Raw responses stay under `local/vlm-eval/`; `metrics.json` contains aggregate measures only. The prompt texts and their version are in
`research/prompts/vlm-v1.json`. The runner measures accuracy, order consistency, defect precision/recall and false alarms on real lines,
and the reroll pick's counter score against a random pick. It is a research tool; none of its output is a product gate or renderer target.
