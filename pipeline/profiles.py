"""Handwriting profiles: your handwriting, saved under a name and reusable.

A profile keeps everything penclone knows about one person's handwriting,
outside the repository so it survives updates and re-downloads:

    $PENCLONE_HOME/profiles/<name>/          (default: ~/.local/share/penclone, on Windows %LOCALAPPDATA%/penclone)
        profile.json        name, languages, sample sources, rules, change log
        samples/<source>/   the sample PDF and its extracted pages (pg1.svg ...)
        glyphs.json         glyph library built from the samples + rules
        glyphs-v2.json      glyph library from sample sheet v2 (+ report-v2.json)
        glyphs-combined.json  sentence letters of the combined library (#65)
        glyphs-chars.json   characters added later with character sheets (make_sheet.py --chars)
        layout.json         measured line habits from sample sheet v2: word gaps, baseline drift (measure_layout.py)

How penclone improves:
  1. more samples   -> more variants per character, better proportions
  2. general rules  -> built into the pipeline, the same for everyone, documented
                       in docs/rules.md and changed only through reviewed pull
                       requests (users cannot change them)
  3. overrides      -> optional personal exceptions in profile.json, normally
                       empty; every change is logged with a reason

Usage:
    python3 profiles.py create NAME [--pdf samples.pdf --sheet alphabet-v1] [--lang de]   # without --pdf: empty profile
    python3 profiles.py add-sample NAME --pdf written.pdf --manifest sheet.json [--build]   # written sample sheet v2 or character sheet;
                                                    # a profile can hold several; --build builds and undoes everything on failure.
                                                    # Pages already imported (rescan, second export) are skipped (#95)
    python3 profiles.py add-notes NAME --file notes.pdf --text notes.txt   # experimental: own notes and what they say; always builds
    python3 profiles.py remove-source NAME ID --confirm   # remove one written sheet (its id is in profile.json) and rebuild the rest
    python3 profiles.py remove-source NAME ID --page N --confirm   # stop using one page of a sheet
    python3 profiles.py list
    python3 profiles.py show NAME
    # optional overrides (normally not needed):
    python3 profiles.py override NAME clean-dots ';!' --why "..."
    python3 profiles.py override NAME align-cap N --why "..."
    python3 profiles.py block NAME k alphabet-v1:p3 --why "..."
    python3 profiles.py unblock NAME k alphabet-v1:p3
    python3 profiles.py build NAME [--only v1|v2|chars]   # rebuild the glyph libraries
    python3 profiles.py export NAME out.zip        # backup / move to another computer
    python3 profiles.py import in.zip
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

import experimental

VERSION = 1
SHEETS = {'alphabet-v1': 3}          # sample sheet type -> number of pages (sample-v2 has as many pages as its manifest)
V2 = 'sample-v2'                     # sample sheet v2: sentences, needs the manifest written by make_sheet.py
NOTES = 'notes'                      # the writer's own notes with a text of what they say (notes.py, experimental)
CHARS = 'chars'                      # character sheet (make_sheet.py --chars): missing characters added later
OVERRIDE_KEYS = {
    'clean_dots': list,         # small marks of these chars become synthetic dots (default: marks stay as written)
    'blocked': dict,            # char -> ["<source>:p<page>", ...] variants not to use
    'align_cap_height': list,   # chars whose strokes each span baseline..cap height
}


def empty_overrides():
    return {k: t() for k, t in OVERRIDE_KEYS.items()}


def home():
    base = os.environ.get('PENCLONE_HOME') or os.path.join(
        (os.environ.get('LOCALAPPDATA') or os.path.expanduser('~/AppData/Local')) if os.name == 'nt'
        else (os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')), 'penclone')
    return os.path.join(base, 'profiles')


def path(name_or_dir):
    if os.path.isdir(name_or_dir) and os.path.isfile(os.path.join(name_or_dir, 'profile.json')):
        return os.path.abspath(name_or_dir)
    return os.path.join(home(), name_or_dir)


def new_path(name):
    """Folder of a profile that is made now. Its name must not leave or nest in the profiles folder (same rule as checkProfileName
    in lib/commands.js); profiles that already exist are not checked."""
    if (not name or name != name.strip() or name[0] in '.-' or name[-1] == '.'
            or re.search(r'[/\\:*?"<>|\x00-\x1f\x7f-\x9f]', name)):
        sys.exit(f'"{name}" cannot be a profile name; use letters and digits, for example me or my-notes')
    d = os.path.join(home(), name)
    if os.path.exists(d):
        sys.exit(f'profile already exists: {d}')
    return d


def load(name_or_dir):
    d = path(name_or_dir)
    fn = os.path.join(d, 'profile.json')
    if not os.path.isfile(fn):
        sys.exit(f'profile not found: {name_or_dir} (create it with: penclone profile create {name_or_dir})')
    with open(fn, encoding='utf-8') as f:
        P = json.load(f)
    P['_dir'] = d
    ov = empty_overrides()
    ov.update({k: v for k, v in P.get('overrides', {}).items() if k in OVERRIDE_KEYS})
    P['overrides'] = ov
    P.pop('rules', None)        # older format; general rules now live in the pipeline
    return P


def save(P):
    d = P.pop('_dir')
    with open(os.path.join(d, 'profile.json'), 'w', encoding='utf-8') as f:
        json.dump(P, f, ensure_ascii=False, indent=2)
    P['_dir'] = d


def glyphs_path(P):
    return os.path.join(P['_dir'], 'glyphs.json')


def source_dir(P, source_id):
    return os.path.join(P['_dir'], 'samples', source_id)


def log(P, change, why=None):
    P.setdefault('log', []).append({'date': datetime.date.today().isoformat(), 'change': change, 'why': why or ''})


def create(name, pdf=None, sheet='alphabet-v1', langs=('de',)):
    """Create a profile; without pdf it starts empty (add sample sheet v2 later with add-sample)."""
    d = new_path(name)
    if pdf is None:
        os.makedirs(d)
        P = {'name': name, 'version': VERSION, 'created': datetime.date.today().isoformat(), 'languages': list(langs),
             'sources': [], 'overrides': empty_overrides(), 'preferences': {}, '_dir': d}
        log(P, 'create (empty; samples follow)')
        save(P)
        return P
    if sheet not in SHEETS:
        sys.exit(f'unknown sample sheet {sheet!r}; known: {", ".join(SHEETS)}')
    import pdf_strokes          # needs numpy, which profile management otherwise does not
    src = os.path.join(d, 'samples', sheet)
    os.makedirs(src)
    try:
        pages = pdf_strokes.read_pages(pdf, range(1, SHEETS[sheet] + 1))
    except pdf_strokes.PdfReadError as e:
        shutil.rmtree(d, ignore_errors=True)
        sys.exit(f'cannot read page {e.page} of {os.path.basename(pdf)} as a PDF ({e})')
    shutil.copy(pdf, os.path.join(src, os.path.basename(pdf)))
    for n, (strokes, _) in pages.items():          # pgN.svg: the strokes of page N, read back by svg_strokes.load
        pdf_strokes.write_svg(strokes, os.path.join(src, f'pg{n}.svg'), *pdf_strokes.page_size(pdf, n))
    P = {'name': name, 'version': VERSION, 'created': datetime.date.today().isoformat(), 'languages': list(langs),
         'sources': [{'id': sheet, 'sheet': sheet, 'file': os.path.basename(pdf), 'pages': SHEETS[sheet],
                      'added': datetime.date.today().isoformat()}],
         'overrides': empty_overrides(), '_dir': d}
    log(P, f'create from {os.path.basename(pdf)} ({sheet})')
    save(P)
    return P


def is_v2(source):
    return source.get('sheet', source['id']) == V2


def v2_sources(P):
    """Written sample sheets v2 of a profile, in the order they were added, then its notes (cut with the letters of the sheets)."""
    return [s for s in P['sources'] if is_v2(s)] + [s for s in P['sources'] if s.get('sheet') == NOTES]


def next_id(P, base):
    ids = {s['id'] for s in P['sources']}
    n, sid = 1, base
    while sid in ids or os.path.exists(source_dir(P, sid)):
        n += 1
        sid = f'{base}-{n}'
    return sid


def file_hash(fn):
    h = hashlib.sha256()
    with open(fn, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def new_file(P, fn):
    """Hash of a file that no source of the profile holds yet; stops when one does."""
    name, digest = P['name'], file_hash(fn)
    for s in P['sources']:
        old = s.get('sha256')
        if old is None and s['id'] != 'alphabet-v1' and os.path.isfile(written_file(P, s['id'])):
            old = file_hash(written_file(P, s['id']))
        if old == digest:
            sys.exit(f'this file is already in profile {name} as {s["id"]}; import a different written sheet, '
                     f'or remove {s["id"]} first (profile remove-source {name} {s["id"]} --confirm)')
    return digest


def add_sample_v2(name, pdf, manifest):
    """Add a written sample sheet v2 or character sheet from a PDF, scan, or penclone capture.
    A profile can hold several: sample-v2, sample-v2-2, ... and chars-1, chars-2, ... The same file is refused a second time."""
    P = load(name)
    with open(manifest, encoding='utf-8') as f:
        man = json.load(f)
    kind = man.get('sheet', V2)
    if kind not in (V2, CHARS):
        sys.exit(f'unknown sheet type {kind!r} in {manifest}')
    ext = os.path.splitext(pdf)[1].lower()
    if ext not in {'.json', '.pdf', '.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp'}:
        sys.exit(f'unsupported sample format: {ext or "(no extension)"}')
    if ext not in {'.json', '.pdf'}:
        experimental.require('scan-import')       # an image is a scan
    digest = new_file(P, pdf)
    repeated = repeated_pages(P, read_source_pages(pdf, man))
    used = {l['page'] for l in man['lines']}
    if repeated:
        for page, (where, score) in sorted(repeated.items()):
            print(f'page {page} is the same page as {where[0]} page {where[1]} ({score:.0%} of the ink matches)')
        if set(repeated) >= used:
            sys.exit(f'this is a rescan or second export of pages already in profile {name}; nothing was imported')
        print('importing the other page(s) only')
        man = {**man, 'lines': [l for l in man['lines'] if l['page'] not in repeated]}
    if kind == CHARS:
        n = 1 + sum(1 for s in P['sources'] if s.get('sheet') == CHARS)
        taken = {s['id'] for s in P['sources']}
        while f'{CHARS}-{n}' in taken or os.path.exists(source_dir(P, f'{CHARS}-{n}')):
            n += 1
        sid = f'{CHARS}-{n}'
    else:
        sid = next_id(P, V2)
    src = source_dir(P, sid)
    os.makedirs(src)
    written = f'written{ext}'   # .json = iPad capture page; raster images are scanned handwriting samples
    shutil.copy(pdf, os.path.join(src, written))
    pages = max(l['page'] for l in man['lines'])
    if repeated:
        write_manifest(os.path.join(src, 'sheet.json'), man)
    else:
        shutil.copy(manifest, os.path.join(src, 'sheet.json'))
    entry = {'id': sid, 'sheet': kind, 'file': written, 'pages': pages, 'sentences': len(man['lines']),
             'added': datetime.date.today().isoformat(), 'sha256': digest}
    if kind == CHARS:
        entry['chars'] = man.get('chars', '')
    if repeated:
        entry['removed_pages'] = sorted(repeated)
    P['sources'].append(entry)
    what = f'characters {entry["chars"]}' if kind == CHARS else f'{len(man["lines"])} sentences, {pages} pages'
    log(P, f'add {sid} ({what}) from {os.path.basename(pdf)}')
    save(P)
    return P, sid


def notes_library(P):
    """The letters that notes are compared with: the alphabet sheet and the first written sheet, as build_glyphs_v2.py takes them."""
    import contextlib
    import io
    import notes
    from build_glyphs_v2 import own_templates, sheet_occurrences
    s = next(x for x in P['sources'] if is_v2(x))
    alphabet = {}
    if os.path.isfile(glyphs_path(P)):
        with open(glyphs_path(P), encoding='utf-8') as f:
            alphabet = json.load(f)
    with open(os.path.join(source_dir(P, s['id']), 'sheet.json'), encoding='utf-8') as f:
        man = json.load(f)
    if not os.path.isfile(written_file(P, s['id'])):
        sys.exit(f'the written sheet {s["id"]} is missing in the profile; nothing was imported')
    with contextlib.redirect_stdout(io.StringIO()):
        occ = sheet_occurrences(written_file(P, s['id']), man, glyphs_path(P) if alphabet else None)[0]
    return notes.library(alphabet, own_templates(occ))


def add_notes(name, file, text):
    """Add the writer's own notes (vector PDF or penclone capture) with a text of what they say. Only the lines that fit the text
    are stored; nothing is written when no line fits. Returns (profile, source id)."""
    experimental.require('notes-import')
    P = load(name)
    if os.path.splitext(file)[1].lower() not in {'.json', '.pdf'}:
        sys.exit('notes must be a PDF with pen strokes from a tablet, or a penclone capture; scans and photos are not supported')
    if not any(is_v2(s) for s in P['sources']):
        sys.exit(f'profile {name} has no written sample sheet yet; the letters of the notes are found with the letters of the sheet')
    if not os.path.isfile(os.path.join(P['_dir'], 'glyphs-v2.json')):
        sys.exit(f'profile {name} is not built yet; run: build {name}')
    digest = new_file(P, file)
    import notes                # needs numpy, which profile management otherwise does not
    import pdf_strokes
    words = notes.read_words(text)
    if not words:
        sys.exit(f'{os.path.basename(text)} has no words')
    if file.lower().endswith('.pdf'):
        try:
            read = pdf_strokes.read_pages(file, range(1, pdf_strokes.page_count(file) + 1))
        except pdf_strokes.PdfReadError as e:
            sys.exit(f'cannot read page {e.page} of {os.path.basename(file)} as a PDF ({e})')
        pages = {p: strokes for p, (strokes, _) in read.items()}
    else:
        from build_glyphs_v2 import pages_from_capture
        try:
            pages = pages_from_capture(file)
        except (ValueError, KeyError, TypeError, AttributeError):
            sys.exit(f'{os.path.basename(file)} is not a penclone capture file')
    if not any(pages.values()):
        sys.exit(f'{os.path.basename(file)} has no pen strokes; scans and photos are not supported')
    lines, _ = notes.align(pages, words, notes_library(P))
    used = {}
    for r in lines:
        if r['text'] is not None:
            used.setdefault(r['page'], []).extend(pages[r['page']][i] for i in r['strokes'])
    for page in repeated_pages(P, used):
        for r in lines:
            if r['page'] == page and r['text'] is not None:
                r.update(text=None, why='the page is already in the profile')
    capture, man = notes.manifest(pages, lines)
    found = notes.summary(lines)
    print(f'{found["lines_used"]} of {len(lines)} lines fit the text')
    for page in sorted({r['page'] for r in lines}):
        for n, r in enumerate((r for r in lines if r['page'] == page), 1):
            if r['why']:
                print(f'  skipped page {page} line {n}: {r["why"]}')
    if not man['lines']:
        sys.exit('no line of the notes can be used; nothing was imported')
    sid = next_id(P, NOTES)
    src = source_dir(P, sid)
    os.makedirs(src)
    write_manifest(os.path.join(src, 'written.json'), capture)      # only the strokes of the lines that are used
    write_manifest(os.path.join(src, 'sheet.json'), man)
    P['sources'].append({'id': sid, 'sheet': NOTES, 'file': 'written.json', 'pages': max(l['page'] for l in man['lines']),
                         'sentences': len(man['lines']), 'lines_skipped': found['lines_skipped'],
                         'skipped_because': found['skipped_because'], 'added': datetime.date.today().isoformat(), 'sha256': digest})
    log(P, f'add {sid} ({len(man["lines"])} lines used, {found["lines_skipped"]} skipped) from {os.path.basename(file)}')
    save(P)
    return P, sid


def write_manifest(fn, man):
    with open(fn, 'w', encoding='utf-8') as f:
        json.dump(man, f, ensure_ascii=False)


def read_source_pages(pdf, man):
    """{page: strokes} of the pages of a written sheet that its manifest has lines on, or {} when it cannot be read
    (the build reports why)."""
    try:
        from build_glyphs_v2 import pages_from_pdf        # needs numpy, which profile management otherwise does not
        pages = pages_from_pdf(pdf, max(l['page'] for l in man['lines']), man)
    except (Exception, SystemExit):
        return {}
    return {p: pages.get(p, []) for p in {l['page'] for l in man['lines']}}


def repeated_pages(P, pages):
    """Pages ({page: strokes}) of a new sheet that an earlier source already holds (rescan, second export): {page: ((id, page), score)}."""
    old = {}
    for s in P['sources']:
        if s['id'] == 'alphabet-v1':
            continue
        fn = os.path.join(source_dir(P, s['id']), 'sheet.json')
        if not os.path.isfile(fn):
            continue
        with open(fn, encoding='utf-8') as f:
            other = json.load(f)
        old.update({(s['id'], p): st for p, st in read_source_pages(written_file(P, s['id']), other).items()})
    if not old:
        return {}
    import duplicates
    return duplicates.find(pages, old)


def remove_page(P, sid, page):
    """Stop using one page of a written sheet: its lines leave the stored manifest (the sheet file itself stays)."""
    fn = os.path.join(source_dir(P, sid), 'sheet.json')
    with open(fn, encoding='utf-8') as f:
        man = json.load(f)
    man['lines'] = [l for l in man['lines'] if l['page'] != page]
    write_manifest(fn, man)
    entry = next(s for s in P['sources'] if s['id'] == sid)
    entry['removed_pages'] = sorted(set(entry.get('removed_pages', [])) | {page})
    entry['sentences'] = len(man['lines'])


def source_pages(P, sid):
    """The pages of a written sheet that are still used."""
    fn = os.path.join(source_dir(P, sid), 'sheet.json')
    if not os.path.isfile(fn):
        return []
    with open(fn, encoding='utf-8') as f:
        return sorted({l['page'] for l in json.load(f)['lines']})


def remove_source_files(P, sid):
    """Forget one source and its stored files; libraries that no source feeds any more are deleted."""
    shutil.rmtree(source_dir(P, sid), ignore_errors=True)
    P['sources'] = [s for s in P['sources'] if s['id'] != sid]
    sets = {'glyphs.json': any(s['id'] == 'alphabet-v1' for s in P['sources']),
            'glyphs-chars.json': any(s.get('sheet') == CHARS for s in P['sources'])}
    has_v2 = bool(v2_sources(P))
    for fn in ('glyphs-v2.json', 'glyphs-combined.json', 'report-v2.json', 'layout.json'):
        sets[fn] = has_v2
    for fn in ('glyphs-v3.json', 'report-v3.json'):
        sets[fn] = has_v2 and sets['glyphs.json']
    for fn, keep in sets.items():
        if not keep and os.path.isfile(os.path.join(P['_dir'], fn)):
            os.remove(os.path.join(P['_dir'], fn))


def snapshot(P):
    """Copy of the top-level files of a profile (profile.json and the built libraries), to undo a failed change."""
    snap = tempfile.mkdtemp(prefix='penclone-snapshot-')
    for n in os.listdir(P['_dir']):
        if os.path.isfile(os.path.join(P['_dir'], n)):
            shutil.copy2(os.path.join(P['_dir'], n), snap)
    return snap


def restore(P, snap):
    for n in os.listdir(P['_dir']):
        if os.path.isfile(os.path.join(P['_dir'], n)):
            os.remove(os.path.join(P['_dir'], n))
    for n in os.listdir(snap):
        shutil.copy2(os.path.join(snap, n), P['_dir'])
    shutil.rmtree(snap, ignore_errors=True)


def build_chars(P):
    """Build glyphs-chars.json from all character sheets: only the target characters are kept (the n give the size)."""
    import tempfile
    here = os.path.dirname(os.path.abspath(__file__))
    out, report = {}, {}
    for s in P['sources']:
        if s.get('sheet') != CHARS:
            continue
        src = source_dir(P, s['id'])
        with tempfile.TemporaryDirectory() as d:
            g, r = os.path.join(d, 'g.json'), os.path.join(d, 'r.json')
            rc = subprocess.run([sys.executable, os.path.join(here, 'build_glyphs_v2.py'), '--pdf',
                                 written_file(P, s['id']), '--manifest', os.path.join(src, 'sheet.json'),
                                 '--out', g, '--report', r], stdout=subprocess.DEVNULL).returncode
            if rc:
                print(f'{s["id"]}: could not read the sheet')
                return rc
            glyphs = json.load(open(g, encoding='utf-8'))
        for c in s.get('chars', ''):
            got = glyphs.get(c, [])
            report[c] = report.get(c, 0) + len(got)
            if got:
                out.setdefault(c, []).extend(got)
    json.dump(out, open(os.path.join(P['_dir'], 'glyphs-chars.json'), 'w', encoding='utf-8'), ensure_ascii=False,
              separators=(',', ':'))
    for c, n in report.items():
        print(f'  {c!r}: {n} variant(s)' + ('' if n else ' - not found; write it again with clear gaps to the n'))
    return 0


def fill_thin(sentences, extra, least=3):
    """Letters cut from sentences, in which every character with fewer than `least` variants also gets those of `extra` that it
    does not hold yet, without their links (same as fillThin in engine/glyphs.js)."""
    out = dict(sentences)
    for ch, vs in extra.items():
        own = out.get(ch, [])
        if len(own) < least:
            have = [v['s'] for v in own]
            out[ch] = own + [{k: x for k, x in v.items() if k not in ('id', 'nx', 'ng')} for v in vs if v['s'] not in have]
    return out


def combined_library(P):
    """The combined library of a profile (#65), as combined() in engine/node.js puts it together."""
    def read(fn):
        with open(os.path.join(P['_dir'], fn), encoding='utf-8') as f:
            return json.load(f)
    has = lambda fn: os.path.isfile(os.path.join(P['_dir'], fn))
    lib = next((read(fn) for fn in ('glyphs-combined.json', 'glyphs-v2.json') if has(fn)), {})
    for fn in ('glyphs-chars.json', 'glyphs-v3.json' if has('glyphs-v3.json') else 'glyphs.json'):
        if has(fn):
            lib = fill_thin(lib, read(fn))
    return lib


def written_file(P, source_id):
    s = next(x for x in P['sources'] if x['id'] == source_id)
    return os.path.join(source_dir(P, source_id), s.get('file', 'written.pdf'))


# Build the letters of the combined library (#65), which `auto` renders with (AUTO_GLYPH_SET in engine/node.js, docs/decisions.md
# §17)? A profile without an alphabet sheet takes about 45 s longer per sheet with it.
BUILD_COMBINED = True


def run_builder(cmd):
    """Run a builder script. Its diagnostics are for developers (run the script directly to see them), so they are printed only
    when it fails (#163); errors on stderr always reach the user."""
    r = subprocess.run(cmd, stdout=subprocess.PIPE, encoding='utf-8', errors='replace', env={**os.environ, 'PYTHONUTF8': '1'})
    if r.returncode:
        print(r.stdout, end='', flush=True)
    return r.returncode


def build_summary(seg, lib):
    """What a build from written sentences found, in one or two sentences for the user."""
    text = f'{sum(map(len, lib.values()))} letters of {len(lib)} characters from your sentences; {seg["words_ok"]} of {seg["words"]} words could be read.'
    if seg['words_ok'] < seg['words']:
        text += ' The other words are left out; nothing has to be written again.'
    return text


def build_v2(P, limit=0.9):
    """Build glyphs-v2.json from all written sample sheets v2 of a profile (their letters are pooled); the sheet-v1 glyphs
    (if built) serve as templates."""
    sheets = v2_sources(P)
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(P['_dir'], 'glyphs-v2.json')
    inputs = []
    for s in sheets:
        inputs += ['--pdf', written_file(P, s['id']), '--manifest', os.path.join(source_dir(P, s['id']), 'sheet.json')]
    cmd = [sys.executable, os.path.join(here, 'build_glyphs_v2.py'), *inputs, '--out', out,
           '--report', os.path.join(P['_dir'], 'report-v2.json'), '--limit', str(limit)]
    combined = os.path.join(P['_dir'], 'glyphs-combined.json')
    with_combined = BUILD_COMBINED or experimental.enabled()
    if with_combined:
        cmd += ['--combined-out', combined]
    elif os.path.isfile(combined):
        os.remove(combined)          # it would be older than the sheets
    if os.path.isfile(glyphs_path(P)):
        cmd += ['--templates', glyphs_path(P)]
    if len(sheets) > 1:
        print(f'using {len(sheets)} written sheets: {", ".join(s["id"] for s in sheets)}')
    rc = run_builder(cmd)
    if rc:
        return rc
    if os.path.isfile(glyphs_path(P)):
        # Curate sentence letters and evidence-backed punctuation against the separately written character sheet.
        import glyph_qa
        prop = json.load(open(os.path.join(P['_dir'], 'report-v2.json'), encoding='utf-8')).get('proportions')
        lib, qa = glyph_qa.curate(json.load(open(glyphs_path(P), encoding='utf-8')), json.load(open(out, encoding='utf-8')),
                                  proportions=prop, morphs=36, spread=0.6, habits=True, slant=True,
                                  use_sentence_shapes=True, use_punctuation_shapes=True)
        json.dump(lib, open(os.path.join(P['_dir'], 'glyphs-v3.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        json.dump(qa, open(os.path.join(P['_dir'], 'report-v3.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    # line-level habits (word gaps, baseline drift) for the renderer, measured at the same x-height as the glyphs
    with open(os.path.join(P['_dir'], 'report-v2.json'), encoding='utf-8') as f:
        rep = json.load(f)
    lay_fn = os.path.join(P['_dir'], 'layout.json')
    xheights = [x['xheight_pt'] for x in rep['sheets']] if len(sheets) > 1 else [rep['xheight_pt']]
    ruled = sum(is_v2(s) for s in sheets)          # the sheets come first; notes have no ruled line to measure against
    xheights = xheights[:ruled]
    cmd = [sys.executable, os.path.join(here, 'measure_layout.py'), *inputs[:4 * ruled], '--out', lay_fn]
    if os.path.isfile(glyphs_path(P)):
        cmd += ['--templates', glyphs_path(P)]
    if all(xh is not None for xh in xheights):
        for xh in xheights:
            cmd += ['--xheight-pt', str(xh)]
    rc = subprocess.run(cmd, stdout=subprocess.DEVNULL).returncode
    if rc == 0 and rep.get('letter_spacing'):
        # letter spacing comes from the aligned letters of the glyph build; the renderer reads it from layout.json
        with open(lay_fn, encoding='utf-8') as f:
            lay = json.load(f)
        lay['letter_spacing'] = rep['letter_spacing']
        if with_combined:            # its own spacing, and the part of the baseline drift that its letters do not carry themselves
            from build_glyphs_v2 import rest_drift_sd
            with open(combined, encoding='utf-8') as f:
                lay['combined'] = {'letter_spacing': rep['combined']['letter_spacing'],
                                   'drift_sd': rest_drift_sd(lay.get('drift'), json.load(f))}
        with open(lay_fn, 'w', encoding='utf-8') as f:
            json.dump(lay, f, indent=1)
    if rc == 0:
        with open(combined if with_combined else out, encoding='utf-8') as f:
            print(build_summary(rep['segmentation'], json.load(f)))
    return rc


def build_profile(name, only=None, no_fixes=False):
    """Build the glyph libraries of a profile from all its sources; returns 0 on success."""
    P = load(name)
    here = os.path.dirname(os.path.abspath(__file__))
    rc = 0
    want = lambda k: only in (None, k)
    if want('v1') and any(x['id'] == 'alphabet-v1' for x in P['sources']):
        cmd = [sys.executable, os.path.join(here, 'build_glyphs.py'), '--profile', name]
        if no_fixes:
            cmd.append('--no-fixes')
        rc = run_builder(cmd)
        if rc == 0:
            with open(glyphs_path(P), encoding='utf-8') as f:
                print(f'{len(json.load(f))} characters from the alphabet sheet')
    if rc == 0 and want('v2') and v2_sources(P):
        rc = build_v2(P)
    if rc == 0 and want('chars') and any(x.get('sheet') == CHARS for x in P['sources']):
        rc = build_chars(P)
    return rc


def undo(P, snap, why):
    """Put the profile back as it was before a failed change (files from the snapshot; new sample folders are removed)."""
    keep = {s['id'] for s in json.load(open(os.path.join(snap, 'profile.json'), encoding='utf-8'))['sources']}
    restore(P, snap)
    samples = os.path.join(P['_dir'], 'samples')
    for n in os.listdir(samples) if os.path.isdir(samples) else []:
        if n not in keep:
            shutil.rmtree(os.path.join(samples, n), ignore_errors=True)
    sys.exit(f'{why}; the profile is exactly as it was before')


def set_chars(P, key, chars, add=True):
    cur = list(P['overrides'].get(key, []))
    for c in chars:
        if add and c not in cur:
            cur.append(c)
        if not add and c in cur:
            cur.remove(c)
    P['overrides'][key] = cur


def main():
    ap = argparse.ArgumentParser(prog='penclone profile', description='Manage handwriting profiles.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('create'); c.add_argument('name'); c.add_argument('--pdf', help='alphabet sample sheet v1 (optional)')
    c.add_argument('--sheet', default='alphabet-v1'); c.add_argument('--lang', default='de')
    sv = sub.add_parser('add-sample', help='add a written sample sheet v2 or character sheet'); sv.add_argument('name')
    sv.add_argument('--pdf', required=True, help='vector PDF, scanned PDF/image, or penclone capture JSON')
    sv.add_argument('--manifest', required=True)
    sv.add_argument('--will-build', action='store_true', help='omit the next-step build hint when the caller builds right away')
    sv.add_argument('--build', action='store_true', help='build right away; when that fails, undo the import completely')
    nt = sub.add_parser('add-notes', help='experimental: add your own notes with a text of what they say, and build'); nt.add_argument('name')
    nt.add_argument('--file', required=True, help='vector PDF from a tablet, or penclone capture JSON')
    nt.add_argument('--text', required=True, help='text file (UTF-8) with what was written, in the same order')
    rs = sub.add_parser('remove-source', help='remove one written sheet and rebuild the rest'); rs.add_argument('name'); rs.add_argument('id')
    rs.add_argument('--confirm', action='store_true', help='yes, remove it (without this only what would happen is shown)')
    rs.add_argument('--why')
    rs.add_argument('--page', type=int, help='remove only this page of the sheet')
    sub.add_parser('list')
    s = sub.add_parser('show'); s.add_argument('name')
    r = sub.add_parser('override', help='optional personal exception (normally not needed)'); r.add_argument('name')
    r.add_argument('kind', choices=['clean-dots', 'align-cap'])
    r.add_argument('chars'); r.add_argument('--remove', action='store_true'); r.add_argument('--why')
    for cmd in ('block', 'unblock'):
        b = sub.add_parser(cmd, help='optional personal exception: do not use a variant'); b.add_argument('name'); b.add_argument('char'); b.add_argument('variant')
        b.add_argument('--why')
    bd = sub.add_parser('build'); bd.add_argument('name'); bd.add_argument('--no-fixes', action='store_true')
    bd.add_argument('--only', choices=['v1', 'v2', 'chars'], help='rebuild only one glyph library')
    e = sub.add_parser('export'); e.add_argument('name'); e.add_argument('zip')
    i = sub.add_parser('import'); i.add_argument('zip'); i.add_argument('--name')
    a = ap.parse_args()

    if a.cmd == 'create':
        P = create(a.name, a.pdf, a.sheet, a.lang.split(','))
        print('created', P['_dir'])
    elif a.cmd == 'add-sample':
        snap = snapshot(load(a.name)) if a.build else None
        try:
            P, sid = add_sample_v2(a.name, a.pdf, a.manifest)
        except BaseException:
            if snap:
                shutil.rmtree(snap, ignore_errors=True)
            raise
        if a.will_build and not a.build:
            print('added', sid, 'to', P['_dir'])
        elif not a.build:
            only = ' --only chars' if sid.startswith(CHARS) else ''
            print('added', sid, 'to', P['_dir'], f'- now run: build {a.name}{only}')
        if a.build:
            try:
                rc = build_profile(a.name, 'chars' if sid.startswith(CHARS) else None)
            except Exception as e:      # a crash in the build is as bad as a failed one: undo the import either way
                print(f'{type(e).__name__}: {e}')
                rc = 1
            if rc:
                undo(P, snap, f'importing {sid} failed (see above)')
            shutil.rmtree(snap, ignore_errors=True)
            print('added', sid, 'to', P['_dir'])         # only now is it certain
    elif a.cmd == 'add-notes':
        snap = snapshot(load(a.name))
        try:
            P, sid = add_notes(a.name, a.file, a.text)
        except BaseException:
            shutil.rmtree(snap, ignore_errors=True)
            raise
        print('added', sid, 'to', P['_dir'])
        try:
            rc = build_profile(a.name, 'v2')
        except Exception as e:
            print(f'{type(e).__name__}: {e}')
            rc = 1
        if rc:
            undo(P, snap, f'importing {sid} failed (see above)')
        shutil.rmtree(snap, ignore_errors=True)
        with open(os.path.join(P['_dir'], 'report-v2.json'), encoding='utf-8') as f:
            got = json.load(f)['sheets'][[s['id'] for s in v2_sources(P)].index(sid)]['letters']
        print(f'letters gained from {sid}: {sum(got.values())} ({", ".join(f"{c} {n}" for c, n in got.items())})')
    elif a.cmd == 'remove-source':
        P = load(a.name)
        s = next((x for x in P['sources'] if x['id'] == a.id), None)
        if s is None:
            sys.exit(f'profile {a.name} has no source {a.id!r}; it has: {", ".join(x["id"] for x in P["sources"]) or "none"}')
        if a.page is None and is_v2(s) and sum(map(is_v2, P['sources'])) == 1 and any(x.get('sheet') == NOTES for x in P['sources']):
            sys.exit(f'{a.id} is the last written sheet, and the notes of this profile are cut with its letters; remove the notes first')
        what = f'{s["id"]} ({s.get("sheet")}, added {s.get("added", "?")})'
        label = a.id
        if a.page is not None:
            used = source_pages(P, a.id)
            if a.page not in used:
                sys.exit(f'{a.id} has no page {a.page}; it uses page(s) {", ".join(map(str, used)) or "none"}')
            if used == [a.page]:
                sys.exit(f'page {a.page} is the only page of {a.id}; remove the whole source (leave out the page)')
            label = f'page {a.page} of {a.id}'
            if not a.confirm:
                sys.exit(f'This stops using page {a.page} of {what} and rebuilds the glyphs from the other pages and sources; '
                         'the stored sheet file stays. Run again with --confirm to do it.')
        if not a.confirm:
            sys.exit(f'This removes {what} and its stored sheet from profile {a.name} and rebuilds the glyphs from the other '
                     f'sources. Run again with --confirm to do it.')
        snap = snapshot(P)
        moved = os.path.join(tempfile.mkdtemp(prefix='penclone-source-'), a.id)
        shutil.copytree(source_dir(P, a.id), moved)
        if a.page is None:
            remove_source_files(P, a.id)
            log(P, f'remove source {a.id}', a.why)
        else:
            remove_page(P, a.id, a.page)
            log(P, f'remove {label}', a.why)
        save(P)
        try:
            rc = build_profile(a.name)
        except Exception as e:
            print(f'{type(e).__name__}: {e}')
            rc = 1
        if rc:
            shutil.copytree(moved, source_dir(P, a.id), dirs_exist_ok=True)
            undo(P, snap, f'removing {label} failed because the rebuild failed (see above)')
        shutil.rmtree(snap, ignore_errors=True)
        shutil.rmtree(os.path.dirname(moved), ignore_errors=True)
        print(f'removed {label} from profile {a.name}; {len(P["sources"])} source(s) left')
    elif a.cmd == 'list':
        h = home()
        for n in sorted(os.listdir(h)) if os.path.isdir(h) else []:
            if os.path.isfile(os.path.join(h, n, 'profile.json')):
                P = load(n)
                d = P['_dir']
                sets = [
                    ('v1', 'glyphs.json', any(s.get('id') == 'alphabet-v1' for s in P['sources'])),
                    ('v2', 'glyphs-v2.json', bool(v2_sources(P))),
                    ('v3', 'glyphs-v3.json', False),
                    ('chars', 'glyphs-chars.json', any(s.get('sheet') == CHARS for s in P['sources'])),
                ]
                built_sets = [k for k, fn, _ in sets if os.path.isfile(os.path.join(d, fn))]
                pending_sets = [k for k, fn, has_src in sets if has_src and not os.path.isfile(os.path.join(d, fn))]
                if built_sets:
                    state = 'built: ' + ', '.join(built_sets)
                    if pending_sets:
                        state += f" (not built: {', '.join(pending_sets)})"
                elif pending_sets:
                    state = f"not built ({', '.join(pending_sets)})"
                else:
                    state = 'not built'
                print(f"{n:20s} {','.join(P['languages']):6s} {len(P['sources'])} source(s), {state}")
    elif a.cmd == 'show':
        P = load(a.name)
        print(json.dumps({k: v for k, v in P.items() if k != '_dir'}, ensure_ascii=False, indent=2))
        print('dir:', P['_dir'])
    elif a.cmd == 'override':
        P = load(a.name)
        key = {'clean-dots': 'clean_dots', 'align-cap': 'align_cap_height'}[a.kind]
        set_chars(P, key, list(a.chars), add=not a.remove)
        log(P, f"{'remove' if a.remove else 'add'} override {a.kind} {a.chars}", a.why)
        save(P); print(key, '=', P['overrides'][key])
    elif a.cmd in ('block', 'unblock'):
        P = load(a.name)
        bl = P['overrides'].setdefault('blocked', {})
        cur = bl.setdefault(a.char, [])
        if a.cmd == 'block' and a.variant not in cur:
            cur.append(a.variant)
        if a.cmd == 'unblock' and a.variant in cur:
            cur.remove(a.variant)
        if not cur:
            bl.pop(a.char)
        log(P, f'override {a.cmd} {a.char} {a.variant}', a.why)
        save(P); print('blocked =', bl)
    elif a.cmd == 'build':
        load(a.name)
        sys.exit(build_profile(a.name, a.only, a.no_fixes))
    elif a.cmd == 'export':
        P = load(a.name)
        shutil.make_archive(a.zip[:-4] if a.zip.endswith('.zip') else a.zip, 'zip', os.path.dirname(P['_dir']),
                            os.path.basename(P['_dir']))
        print('exported to', a.zip)
    elif a.cmd == 'import':
        if not os.path.isfile(a.zip):
            sys.exit(f'file not found: {a.zip}')
        refused = f'{os.path.basename(a.zip)} is not a penclone profile archive (made with: penclone profile export NAME F.zip)'
        if not zipfile.is_zipfile(a.zip):
            sys.exit(refused)
        with zipfile.ZipFile(a.zip) as z:
            names = {n.split('/')[0] for n in z.namelist()}
            if len(names) != 1 or any(n.startswith('/') or '..' in n.split('/') for n in z.namelist()):
                sys.exit(refused)
            src = names.pop(); dst = a.name or src
            if f'{src}/profile.json' not in z.namelist():
                sys.exit(refused)
            d = new_path(dst)
            os.makedirs(home(), exist_ok=True)
            tmp = os.path.join(home(), '.import-tmp')
            shutil.rmtree(tmp, ignore_errors=True); z.extractall(tmp)
            shutil.move(os.path.join(tmp, src), d); shutil.rmtree(tmp)
        P = load(d); P['name'] = dst; log(P, f'import from {os.path.basename(a.zip)}'); save(P)
        print('imported', d)


if __name__ == '__main__':
    main()
