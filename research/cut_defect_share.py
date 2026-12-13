"""Defect share of letter cuts for a profile, with and without the agreement gate (#63, counters from #108).

    python3 research/cut_defect_share.py PROFILE [--limit 0.9]

Reads the written sample-v2 sheets of the profile (local, never uploaded), cuts the letters by template alignment
(the sheet-v1 glyphs of the profile are the templates) and by cluster counting, and prints aggregate counts only:
all aligned cuts, the cuts the gate keeps, the cuts it rejects, and for reference the cluster-counting cuts. The medians
for size, stub and slant come from all aligned cuts, so the groups are judged by the same standard.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline'))
import profiles  # noqa: E402
from build_glyphs_v2 import merge_sheets, sheet_occurrences  # noqa: E402
from cut_defects import count  # noqa: E402
from segment_v2 import agreement_gate  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('profile')
    ap.add_argument('--limit', type=float, default=0.9)
    a = ap.parse_args()
    P = profiles.load(a.profile)
    if not os.path.isfile(profiles.glyphs_path(P)):
        sys.exit('the profile has no sheet-v1 glyphs to use as templates; the gate needs both segmentations')
    groups = {k: [] for k in ('aligned', 'kept', 'rejected', 'strict')}
    for s in profiles.v2_sources(P):
        pdf, man = profiles.written_file(P, s['id']), json.load(open(os.path.join(profiles.source_dir(P, s['id']), 'sheet.json'), encoding='utf-8'))
        aligned, st = sheet_occurrences(pdf, man, profiles.glyphs_path(P), a.limit, gate=False)
        strict, _ = sheet_occurrences(pdf, man)
        kept, rejected = agreement_gate(aligned, strict)
        for k, v in zip(groups, (aligned, kept, rejected, strict)):
            groups[k].append((v, st, man))
    merged = {k: merge_sheets(v)[0] for k, v in groups.items()}
    ref = merged['aligned']
    out = {k: count(v, ref=ref if k != 'strict' else merged['strict']) for k, v in merged.items()}
    print(json.dumps(out, indent=1))
    for k, v in out.items():
        print(f'{k:9s} {v["cuts"]:5d} cuts, {v["defective"]:4d} defective' + (f' ({100 * v["share"]:.1f} %)' if v['share'] is not None else ''))


if __name__ == '__main__':
    main()
