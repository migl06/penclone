# Security policy

## Reporting a problem

Please **do not open a public issue** for security problems. Report them privately via
[GitHub private vulnerability reporting](https://github.com/migl06/penclone/security/advisories/new). Only the maintainer can
see the report.

Helpful details: what the problem is, how to reproduce it, which commit you used, and what impact you expect.

## Scope

penclone runs locally and reads files you give it (sample PDFs/SVGs, profile archives). Problems that are in scope include, for
example, a crafted sample or profile archive that writes files outside the profile directory, or anything that could leak a
user's handwriting data.

## Supported versions

penclone is in early development; only the latest commit on `main` is supported.

## Downloads

penclone never sends anything about you or your handwriting. Network access happens only when you run `penclone setup` or install
the package, and only to fixed addresses:

| What | From | When | How it is checked |
|---|---|---|---|
| The npm package and `@resvg/resvg-wasm` | registry.npmjs.org | `npm install` | npm's integrity check of the registry; the dependency is pinned to one exact version |
| `numpy scipy pillow pypdfium2 matplotlib` | pypi.org, files.pythonhosted.org | `penclone setup` | pip, wheels only (`--only-binary`) |
| [uv](https://github.com/astral-sh/uv) 0.13.14, one program | `https://github.com/astral-sh/uv/releases/download/0.13.14/` | `penclone setup` only when the system has no suitable Python, or with `--managed` | SHA-256 per archive, pinned in `lib/uv.js`; a mismatch discards the download |
| CPython 3.12 (python-build-standalone) | github.com/astral-sh and releases.astral.sh, chosen by uv | the same | uv carries the SHA-256 of every Python archive for its release and refuses a mismatch; pinning uv pins the Python patch version |

Everything lands in penclone's data folder (`$PENCLONE_HOME/uv` and `$PENCLONE_HOME/venv`); nothing is installed system-wide and
no administrator rights are used. uv runs with `--no-config`, so a `uv.toml` of yours does not change what is installed. `PYTHON`
or `penclone setup --python PATH` use a Python you already have and download no Python. The pinned checksums are compared with the
ones the uv release publishes in CI (`tests/e2e/check_uv_pins.mjs`).
