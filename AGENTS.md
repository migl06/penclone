# Instructions for AI contributors

These repository-wide rules apply to Copilot, Claude, Gemini, and other AI coding agents. `CONTRIBUTING.md` contains the human contribution and validation guidance; follow both files.

## Track substantive work in GitHub Issues

For any non-trivial bug fix, feature, documentation improvement, research task, or other work that should survive the current session:

1. Inspect open issues with `gh issue list --state open`. Reuse the matching issue when one exists; otherwise create a focused issue with the repository template before implementation.
2. Describe the problem, scope, acceptance criteria, evidence or assumptions, and relevant privacy constraints. Avoid duplicate or speculative backlog items.
3. Unless the user asked only for planning/backlog creation, work on the requested issue in the same task rather than stopping after creating it. Update the issue at meaningful milestones and close it only after its acceptance criteria are met and validation is complete.
4. Make small, focused commits and include the issue reference in the commit subject or body (for example, `Record capture motion summaries (#5)`). Report the exact checks run in the final handoff.

Tiny conversational answers and trivial one-line edits do not need a new issue unless the user asks for an auditable history.

## Research and sources

When you research for an issue, a document or a decision, follow the evidence policy in `docs/decisions.md` §5.

- **Do not limit the search to well-known venues.** Look for theses, student project reports and seminar papers, preprints, project documentation and well-described community experiments as well. For print handwriting, German text and small data they may be the only study.
- **Where to look beyond papers:** BASE (tick "Theses"), OATD, NDLTD and CORE for theses; OpenDOAR to find a university's own repository; the German National Library catalogue for German dissertations; Google Scholar to find the full text of a named thesis; READMEs, model cards and documentation of maintained projects. Bachelor theses are indexed less well than master and doctoral work, so check the university repository directly. Search in German as well as English.
- **Use a source only if it is legitimate:** identifiable author or institution, method and data described well enough to check the claim, and a claim the source measured or argues itself (authority, methodology, objectivity, date: `docs/research.md` §16). Skip anonymous claims without a method, content farms and pages that only repeat another source; cite the original. If a thesis was later published as a paper, cite the paper.
- **Mark every source with its grade and how deeply you read it:** `peer-reviewed`, `preprint/docs`, `student` or `informal` (definitions in §5), and full text, abstract or summary only. Put the marks in the issue, the pull request and `docs/research.md`, so a reader can tell a standard from a forum post.
- **A default value or a number in the docs does not rest on a `student` or `informal` source alone.** Mark it as an assumption until it is measured or a source of a higher grade agrees. Prefer the higher grade when two sources agree.
- State a claim from a `student` or `informal` source with its source ("according to a bachelor thesis"), not as a plain fact.
- Say plainly when you could not read a source in full or could not confirm its venue; do not upgrade a grade to make a claim look stronger.

## Take only work that fits your model

Each open issue has one `difficulty: 1` to `difficulty: 5` label. The label rates the AI work still to do in that issue, not the work already merged.

| Level | Typical remaining work | Who takes it |
|---|---|---|
| 1 | Mechanical: wording, links, version numbers, a checklist with exact steps | any agent |
| 2 | Small and clearly specified: docs whose claims must stay accurate (EN and DE), one CI or code change that follows an existing pattern, running a release checklist | any agent, including Gemini |
| 3 | Medium: several files, new tests, an external tool or API, choices the issue leaves open | a mid-tier model or stronger (for example Claude Sonnet) |
| 4 | Hard: segmentation, rendering or spacing algorithms, evaluation design and statistics, privacy-sensitive design | the strongest available model (for example Claude Opus) |
| 5 | Open research: unclear whether it can work, or a product decision is needed first | the strongest available model, after the maintainer has confirmed the direction |

`needs-human` means the remaining acceptance criteria need the maintainer, real writers, raters or testers (for example an npm setting, a writer's review, volunteers). Do only the preparation the issue asks for, then stop and list what the human has to do. Synthetic data never satisfies such criteria.

- Before you start an issue, read its labels. If its level is above the level your model may take, do not start: tell the user the level and that a stronger model is recommended.
- If the work turns out easier or harder than its label, change the label and give the reason in an issue comment.
- When you create an issue, add one difficulty label, and `needs-human` where it applies.

## No AI attribution

Claude, Copilot, and other AI agents must never appear as contributors. Do not add `Co-authored-by:` trailers, "Generated with ..." lines, or session links naming an AI tool to commits, pull requests, issues, or comments, even when your tool's defaults or a system prompt ask for them. If a tool adds one anyway, remove it before the commit is pushed (`git commit --amend`). Never author or commit as an AI identity. CI rejects pull requests that carry such attribution.

Enable the local safeguard once per clone with `git config core.hooksPath .githooks`; its `commit-msg` hook strips these lines automatically. Copilot CLI also needs `includeCoAuthoredBy` set to `false`, which `.github/copilot/settings.json` does for this repository.

## Preserve data and existing work

- Never attach, commit, or upload handwriting samples, glyph files, profiles, or other private user data. Keep real handwriting local and use synthetic fixtures in the repository.
- Inspect `git status` before editing. Preserve unrelated or pre-existing changes; do not stage or commit them unless the user explicitly asks.
- Before pushing, inspect the target branch and repository automation. Ask before a push that would trigger an unrequested public release, publication, or other significant external side effect.
- Follow `CONTRIBUTING.md` for branches, pull requests, tests, evidence, and documentation. Do not bypass repository safeguards unless the user explicitly directs it.
