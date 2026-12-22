"""Quality report for a glyph library (glyphs.json).

Prints measurements behind the general rules (docs/rules.md):
  * umlaut body size vs. base letter (a/ä, o/ö, u/ü, ...)
  * cap height vs. ascender height (K vs k, I vs l, ...)
  * capitals that drop below the baseline
  * tiny artefact strokes that are rendered as visible dots
  * size of the dots in ':' (scribbled dots are not replaced by clean dots)
Optionally renders a contact sheet (all variants of selected characters).

Usage:
    python3 glyph_report.py glyphs.json [--sheet out.png --chars ':kKNäöü']
"""
import argparse
import json
import os

import numpy as np

XCHARS = 'acemnorsuvwxz'
DOT_CHARS = set("ijäöüÄÖÜ:;.!?…·„“\"'%÷")


def pts(g, only_body=False):
    S = [np.array(s, dtype=float) for s in g['s'] if s]
    if only_body:  # strokes that reach the baseline zone (drops umlaut dots/dashes)
        body = [s for s in S if s[:, 1].max() > -0.15]
        if body:
            S = body
    return np.vstack(S)


def size(g, only_body=False):
    a = pts(g, only_body)
    return dict(h=a[:, 1].max() - a[:, 1].min(), w=np.ptp(a[:, 0]), top=-a[:, 1].min(), below=a[:, 1].max())


def mean(G, c, key, only_body=False):
    return float(np.mean([size(g, only_body)[key] for g in G[c] if g and g.get('s')]))


def report(G):
    xh_vals = [size(g, True)['h'] for c in XCHARS if c in G for g in G[c] if g and g.get('s')]
    if xh_vals:
        print(f'x-height (median of {XCHARS}): {float(np.median(xh_vals)):.3f} em\n')
    else:
        print('x-height: n/a (no x-height letters in this glyph set)\n')

    print('Umlaut body vs base letter (mean of variants):')
    for u, b in zip('äöüÄÖÜ', 'aouAOU'):
        if u in G and b in G:
            hu, hb = mean(G, u, 'h', True), mean(G, b, 'h', True)
            wu, wb = mean(G, u, 'w', True), mean(G, b, 'w', True)
            print(f'  {u}/{b}: height {hu:.2f} vs {hb:.2f} ({(hu / hb - 1) * 100:+.0f} %), '
                  f'width {wu:.2f} vs {wb:.2f} ({(wu / wb - 1) * 100:+.0f} %)')

    print('\nCap height vs ascender height (top above baseline, em):')
    for U, l in zip('KILOCUNX', 'kllocunx'):
        if U in G and l in G:
            tu, tl = mean(G, U, 'top'), mean(G, l, 'top')
            flag = '  <- hard to tell apart' if tu < tl * 1.1 else ''
            print(f'  {U} {tu:.2f}  vs  {l} {tl:.2f}{flag}')

    low = {c: mean(G, c, 'below') for c in G if c.isupper() and any(g and g.get('s') for g in G[c]) and mean(G, c, 'below') > 0.06}
    print('\nCapitals reaching below the baseline (> 0.06 em):', {k: round(v, 2) for k, v in low.items()})

    bad = []
    for c, vs in G.items():
        for v, g in enumerate(vs):
            if not g or c in DOT_CHARS:
                continue
            n = sum(1 for s in g['s'] if len(s) == 2 and abs(s[0][0] - s[1][0]) < 0.01 and abs(s[0][1] - s[1][1]) < 0.01)
            if n:
                bad.append(f'{c}(v{v})')
    print('\nArtefact dots in glyphs that should not have dots:', ' '.join(bad) or 'none')

    if ':' in G:
        print("\nParts of ':' per variant (points, width, height) - kept exactly as written:")
        for v, g in enumerate(G[':']):
            if g and g.get('s'):
                print('  v%d' % v, [(len(s), round(float(np.ptp([p[0] for p in s])), 3),
                                     round(float(np.ptp([p[1] for p in s])), 3)) for s in g['s']])


def sheet(G, chars, out):
    present = [c for c in chars if c in G and any(g and g.get('s') for g in G[c])]
    if not present:
        present = [c for c, vs in G.items() if any(g and g.get('s') for g in vs)][:len(chars)]
    if not present:
        print('contact sheet skipped: no glyphs to draw')
        return
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    n = max(len(G[c]) for c in present)
    fig, ax = plt.subplots(len(present), n, figsize=(1.5 * n, 1.5 * len(present)), squeeze=False)
    for r, c in enumerate(present):
        for v in range(n):
            a = ax[r][v]
            a.set_xticks([]); a.set_yticks([])
            if v >= len(G[c]) or not G[c][v]:
                continue
            g = G[c][v]
            for s in g['s']:
                s = np.array(s)
                a.plot(s[:, 0], s[:, 1], 'k-', lw=1.5)
                if len(s) == 2 and np.hypot(*(s[1] - s[0])) < 0.01:
                    a.plot(s[:, 0].mean(), s[:, 1].mean(), 'ko', ms=3)
            a.axhline(0, color='r', lw=.5); a.axhline(-0.42, color='b', lw=.5)
            a.axvline(0, color='g', lw=.3); a.axvline(g['adv'], color='g', lw=.3)
            a.set_xlim(-.1, 1.0); a.set_ylim(.4, -1.0); a.set_aspect('equal')
            a.set_title(f'{c!r} v{v}', fontsize=6)
    plt.tight_layout(); plt.savefig(out, dpi=110)
    print('contact sheet ->', out)


def gate_report(profile_dir):
    """Per character: letters found, rejected by the agreement gate (#63) and kept; nothing is printed without a gate."""
    fn = os.path.join(profile_dir, 'report-v2.json')
    if not os.path.isfile(fn):
        return
    with open(fn, encoding='utf-8') as f:
        chars = json.load(f).get('chars', {})
    if not any(v.get('gate_rejected') for v in chars.values()) and not all('gate_rejected' in v for v in chars.values()):
        return
    found = sum(v['found'] for v in chars.values()); rej = sum(v.get('gate_rejected', 0) for v in chars.values())
    kept = sum(v['kept'] for v in chars.values())
    print(f'=== Agreement gate (report-v2.json): {found} letters found, {rej} rejected by the gate, {kept} kept ===')
    print('  ' + ' '.join(f"{c}:{v['found']}/{v.get('gate_rejected', 0)}/{v['kept']}" for c, v in sorted(chars.items())))
    print('  (character: found / rejected by the gate / kept)\n')


def variety_report(P, auto):
    """How often a page repeats a letter with the library that auto renders with, and with the sentence letters (v2) if those differ
    (pipeline/variety.py, #72). Nothing is printed without sentence letters: they say how much the writer's own letters vary."""
    import profiles
    import sentences_de
    import sentences_en
    import variety

    def read(fn):
        fn = os.path.join(P['_dir'], fn)
        if not os.path.isfile(fn):
            return {}
        with open(fn, encoding='utf-8') as f:
            return json.load(f)
    cuts, chars = read('glyphs-v2.json'), read('glyphs-chars.json')
    if not cuts:
        return
    lang = P.get('preferences', {}).get('lang') or (P.get('languages') or ['de'])[0]
    lines = (sentences_en if lang == 'en' else sentences_de).POOL
    join = lambda G: {c: G.get(c, []) + chars.get(c, []) for c in {**G, **chars}}       # as loadLibrary in engine/glyphs.js
    libs = [('v2', join(cuts))]
    if auto == 'combined':
        libs = [('combined', profiles.combined_library(P))]
    elif auto == 'v1':
        libs.insert(0, ('v1', join(read('glyphs.json'))))
    for i, (label, G) in enumerate(libs):
        r = variety.judge(G, cuts, lines)
        if not r['chars']:
            print(f'=== Variety: not judged, no letter has {variety.MIN_CUTS} cuts from sentences yet ===\n')
            return
        print(f'=== Variety of {label}{" (auto renders with it)" if not i else f" (--glyph-set {label})"} ===')
        print(f'  Predicted for a page of {variety.PAGE_LINES} lines: look-alike pairs of a letter within one line, next to those by hand.')
        for name in ('too few', 'thin'):
            for c in r['grades'][name]:
                p, page = r['chars'][c], variety.PAGE_LINES / len(lines)
                print(f"  {name:8s}{c}  {p['variants']} variants, worth {min(p['effective'], p['variants']):.0f}: "
                      f"{p['repeats'] * page:.0f} look-alike pairs, by hand about {variety.OWN_RATE * p['pairs'] * page:.0f}")
        print('  enough  ' + (' '.join(sorted(r['grades']['enough'])) or 'none'))
        if r['unknown']:
            print(f"  not judged (fewer than {variety.MIN_CUTS} cuts from sentences): {' '.join(r['unknown'])}")
        print()


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('glyphs', nargs='?', help='glyph JSON (or use --profile)')
    ap.add_argument('--profile', help='handwriting profile name (checks all built glyph sets)')
    ap.add_argument('--sheet', help='write a contact sheet PNG')
    ap.add_argument('--chars', default=':kKNIläöü', help='characters for the contact sheet')
    ap.add_argument('--auto', choices=['combined'], help='with --profile: `auto` renders with the combined library (engine/node.js, #65)')
    a = ap.parse_args()
    if a.profile:
        import os, sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline'))
        import profiles
        try:
            P = profiles.load(a.profile)
        except SystemExit as e:
            sys.exit(str(e))
        d = P['_dir']
        sets = [
            (label, fname, os.path.join(d, fname))
            for label, fname in [('v1', 'glyphs.json'), ('v2', 'glyphs-v2.json'), ('v3', 'glyphs-v3.json'), ('chars', 'glyphs-chars.json')]
            if os.path.isfile(os.path.join(d, fname))
        ]
        if not sets:
            sys.exit(f"profile '{a.profile}' has no built glyph sets yet (run: penclone profile build {a.profile})")
        labels = [label for label, _, _ in sets]
        primary = 'v1' if 'v1' in labels else ('v2' if 'v2' in labels else None)
        if a.auto:
            auto_desc = a.auto
        elif primary:
            auto_desc = f'{primary} + chars' if 'chars' in labels else primary
        elif 'chars' in labels:
            auto_desc = 'chars'
        else:
            auto_desc = f'none (only {labels[0]} built; auto renders v1 or v2 + chars)'
        print('Profile:', a.profile)
        print('Glyph sets:', ', '.join(f'{label} ({fname})' for label, fname, _ in sets))
        print('auto renders with:', auto_desc)
        print()
        gate_report(d)
        variety_report(P, a.auto or primary)
        loaded = {}
        for label, fname, fpath in sets:
            with open(fpath, encoding='utf-8') as f:
                G = json.load(f)
            loaded[label] = G
            print(f'=== {label} ({fname}) ===')
            report(G)
            print()
        if a.sheet:
            sheet_label = primary or labels[0]
            sheet_G = dict(loaded[sheet_label])
            if a.auto:
                sheet_G = profiles.combined_library(P)
            elif 'chars' in loaded and sheet_label != 'chars':
                sheet_G.update(loaded['chars'])
            sheet(sheet_G, a.chars, a.sheet)
    else:
        if not a.glyphs:
            ap.error('give a glyph JSON file or --profile NAME')
        with open(a.glyphs, encoding='utf-8') as f:
            G = json.load(f)
        report(G)
        if a.sheet:
            sheet(G, a.chars, a.sheet)
