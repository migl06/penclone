# How the user writes the sample sheet

Explain this before the user starts:

- **Directly on the iPad:** `penclone capture NAME` prints a link to open in Safari on the iPad (same Wi-Fi); the user writes with
  the Apple Pencil and taps “Done” (“Fertig” on the German page); the strokes are imported automatically (no manifest needed).
- Or **open the PDF in a notes app on the iPad** (GoodNotes, Notability, …), write with the Apple Pencil and export the pages
  as PDF. The export keeps the strokes as vectors.
- **Experimental, off by default (needs `PENCLONE_EXPERIMENTAL=1` or `--experimental`): paper scan.** Only if the user asks. The filled-in penclone sheet can be imported from a clean image or raster PDF with its manifest.
  It estimates centre lines from the image, so it has no timing, pressure or tilt and is less reliable than tablet vectors.
  It supports print handwriting, not cursive. Use a multi-page PDF for a multi-page sheet; one image can contain only one page.
- Write every sentence **on the ruled line below it**, normally and at normal speed - not extra neat. Unfamiliar, slow or
  careful writing changes the handwriting.
- One sentence per line; smaller is fine. Do not write over the grey text. If you slip, cross out and rewrite the whole
  sentence.
- About 30 minutes for the whole sheet.

Then import it with the manifest that was written next to the sheet:

```bash
penclone import NAME written.pdf --manifest sheet.json
# Experimental, one-page scan:
penclone import NAME written.png --manifest sheet.json --experimental
```

## Guided sheet (too few variants)

When `status` lists the optional step `more-samples`, `penclone sample-sheet --next --profile NAME --out more.pdf` (or
`penclone capture NAME --next`) makes a sheet of about 15 minutes, in the language of the profile (German or English), with what it still lacks. Import it the same way
before making the next one. For the step `stuck-chars` use a character sheet.

## Character sheet (missing characters)

`penclone sample-sheet --chars "§@" --out missing.pdf` makes one line per character: `n§n n§n n§n`. The user writes the
character between two small n, three times, with a gap between the groups. The n tell penclone the size. Characters the
sheet's font cannot show are printed as `n?n` with their Unicode name. Import it the same way (`--manifest missing.json`).
