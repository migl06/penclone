"""Evaluate penclone tablet capture motion signals before using them in rendering.

Usage:
    python3 tools/motion_eval.py --capture writerA=captureA.json --xheight-pt 6.6
    python3 tools/motion_eval.py --capture w1=c1.json --capture w2=c2.json --glyphs glyphs.json --text "Hallo Welt"

Outputs only aggregate statistics (missingness, split-half reliability, cross-writer variation,
and optional held-out rendering checks). Never writes raw strokes, points, or writer text.
"""
import argparse
import json
import math
import os
import statistics
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPELINE = os.path.join(ROOT, 'pipeline')
ENGINE = os.path.join(ROOT, 'tools', 'motion_eval_engine.mjs')
if PIPELINE not in sys.path:
    sys.path.insert(0, PIPELINE)

from measure_layout import summary  # noqa: E402

SPIKE_SPEED_XH_PER_S = 100.0
DEFAULT_XH_PT = 6.6


def _clamp(lo, hi, value):
    return max(lo, min(hi, value))


def _pearson(xs, ys):
    if len(xs) < 3 or len(xs) != len(ys):
        return None
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den_x = sum((x - mx) ** 2 for x in xs)
    den_y = sum((y - my) ** 2 for y in ys)
    if den_x <= 0 or den_y <= 0:
        return None
    return round(num / math.sqrt(den_x * den_y), 4)


def _iqr(s):
    return round(s['q3'] - s['q1'], 4) if s else 0.0


def _split_half_reliability(per_stroke_values):
    odd = [v for i, vals in enumerate(per_stroke_values) if i % 2 == 1 for v in vals]
    even = [v for i, vals in enumerate(per_stroke_values) if i % 2 == 0 for v in vals]
    stroke_meds = [statistics.median(vals) for vals in per_stroke_values if vals]
    pooled = odd + even
    out = {
        'strokes_with_data': len(stroke_meds),
        'split_half_median_diff': None,
        'split_half_relative_diff': None,
        'stroke_median_iqr': None,
    }
    if len(stroke_meds) >= 2:
        s_med = summary(stroke_meds)
        out['stroke_median_iqr'] = _iqr(s_med) if s_med else None
    if len(odd) >= 2 and len(even) >= 2:
        diff = abs(statistics.median(odd) - statistics.median(even))
        out['split_half_median_diff'] = round(diff, 4)
        pooled_sum = summary(pooled)
        pooled_iqr = _iqr(pooled_sum)
        if pooled_iqr > 0:
            out['split_half_relative_diff'] = round(diff / pooled_iqr, 4)
    return out


def _curvature_speed_pair(p0, p1, p2, xh_pt):
    a = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    b = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    d = abs(b - a)
    if d > math.pi:
        d = 2 * math.pi - d
    span = math.hypot(p2[0] - p0[0], p2[1] - p0[1]) / xh_pt / 2.0
    if span <= 0:
        return None
    curv = d / span
    return (curv + 0.5) ** (-1.0 / 3.0)


def analyze_capture(data, xh_pt=DEFAULT_XH_PT):
    """Characterize missingness and within-writer reliability for one penclone-capture payload."""
    if data.get('format') != 'penclone-capture' or not isinstance(data.get('pages'), dict):
        raise ValueError('not a penclone capture file')
    if not math.isfinite(xh_pt) or xh_pt <= 0:
        raise ValueError('x-height must be a positive finite number')

    total_points = valid_points = ignored_points = 0
    total_segments = valid_segments = non_pos_dt = zero_dist = spike_segments = 0

    pressures, tilt_x, tilt_y, speeds = [], [], [], []
    stroke_pressures, stroke_tx, stroke_ty, stroke_speeds = [], [], [], []
    curv_measured, curv_predicted = [], []

    for strokes in data['pages'].values():
        if not isinstance(strokes, list):
            continue
        for stroke in strokes:
            if not isinstance(stroke, list):
                continue
            pts = []
            sp, stx, sty, ssp = [], [], [], []
            for point in stroke:
                total_points += 1
                try:
                    q = [float(point[i]) for i in range(6)]
                except (TypeError, ValueError, IndexError):
                    ignored_points += 1
                    pts.append(None)
                    continue
                x, y, t, pressure, tx, ty = q
                if not all(map(math.isfinite, q)) or not 0 <= pressure <= 1:
                    ignored_points += 1
                    pts.append(None)
                    continue
                valid_points += 1
                pts.append((x, y, t))
                pressures.append(pressure)
                tilt_x.append(tx)
                tilt_y.append(ty)
                sp.append(pressure)
                stx.append(tx)
                sty.append(ty)

            seg_speeds = []
            for a, b in zip(pts, pts[1:]):
                total_segments += 1
                if a is None or b is None:
                    seg_speeds.append(None)
                    continue
                dt = (b[2] - a[2]) / 1000.0
                dist = math.hypot(b[0] - a[0], b[1] - a[1])
                if dt <= 0:
                    non_pos_dt += 1
                    seg_speeds.append(None)
                    continue
                if dist <= 0:
                    zero_dist += 1
                    seg_speeds.append(None)
                    continue
                spd = dist / xh_pt / dt
                valid_segments += 1
                if spd > SPIKE_SPEED_XH_PER_S:
                    spike_segments += 1
                speeds.append(spd)
                ssp.append(spd)
                seg_speeds.append(spd)

            for i in range(1, len(pts) - 1):
                if pts[i - 1] is None or pts[i] is None or pts[i + 1] is None:
                    continue
                s0, s1 = seg_speeds[i - 1], seg_speeds[i]
                if s0 is None or s1 is None:
                    continue
                pred = _curvature_speed_pair(pts[i - 1], pts[i], pts[i + 1], xh_pt)
                if pred is not None:
                    curv_measured.append((s0 + s1) / 2.0)
                    curv_predicted.append(pred)

            if sp:
                stroke_pressures.append(sp)
                stroke_tx.append(stx)
                stroke_ty.append(sty)
            if ssp:
                stroke_speeds.append(ssp)

    ignored_rate = round(ignored_points / total_points, 4) if total_points else 0.0

    def _pressure_report():
        s = summary(pressures)
        n = len(pressures)
        fallback_rate = round(sum(1 for v in pressures if abs(v - 0.5) < 1e-6) / n, 4) if n else 1.0
        boundary_rate = round(sum(1 for v in pressures if v <= 1e-6 or v >= 1.0 - 1e-6) / n, 4) if n else 0.0
        is_const = (s is None) or (_iqr(s) == 0) or (len({round(v, 4) for v in pressures}) <= 1)
        return {
            'summary': s,
            'missingness': {
                'ignored_point_rate': ignored_rate,
                'fallback_default_rate': fallback_rate,
                'boundary_rate': boundary_rate,
                'is_constant': is_const,
            },
            'reliability': _split_half_reliability(stroke_pressures),
        }

    def _tilt_report(values, per_stroke):
        s = summary(values)
        n = len(values)
        zero_rate = round(sum(1 for v in values if abs(v) < 1e-6) / n, 4) if n else 1.0
        oor_rate = round(sum(1 for v in values if abs(v) > 90.0) / n, 4) if n else 0.0
        is_const = (s is None) or (_iqr(s) == 0) or (len({round(v, 3) for v in values}) <= 1)
        return {
            'summary': s,
            'missingness': {
                'ignored_point_rate': ignored_rate,
                'zero_rate': zero_rate,
                'out_of_range_rate': oor_rate,
                'is_constant': is_const,
            },
            'reliability': _split_half_reliability(per_stroke),
        }

    def _speed_report():
        s = summary(speeds)
        rel = _split_half_reliability(stroke_speeds)
        rel['curvature_pearson_r'] = _pearson(curv_measured, curv_predicted)
        return {
            'summary': s,
            'missingness': {
                'total_segments': total_segments,
                'valid_segments': valid_segments,
                'non_positive_dt_rate': round(non_pos_dt / total_segments, 4) if total_segments else 0.0,
                'zero_distance_rate': round(zero_dist / total_segments, 4) if total_segments else 0.0,
                'implausible_spike_rate': round(spike_segments / valid_segments, 4) if valid_segments else 0.0,
                'is_constant': (s is None) or (_iqr(s) == 0),
            },
            'reliability': rel,
        }

    return {
        'total_points': total_points,
        'valid_points': valid_points,
        'ignored_points': ignored_points,
        'signals': {
            'speed_xheights_per_second': _speed_report(),
            'pressure': _pressure_report(),
            'tilt_x_deg': _tilt_report(tilt_x, stroke_tx),
            'tilt_y_deg': _tilt_report(tilt_y, stroke_ty),
        },
    }


def summarize_cross_writer(writer_reports):
    """Aggregate between-writer vs within-writer variation across >= 2 captures."""
    out = {}
    for sig in ('speed_xheights_per_second', 'pressure', 'tilt_x_deg', 'tilt_y_deg'):
        medians, within_iqrs = [], []
        informative = 0
        for rep in writer_reports.values():
            block = rep['signals'][sig]
            s = block['summary']
            if s is None:
                continue
            medians.append(s['median'])
            within_iqrs.append(_iqr(s))
            if not block['missingness']['is_constant']:
                informative += 1
        if not medians:
            out[sig] = {'writer_count': 0}
            continue
        bw_sum = summary(medians)
        bw_sd = round(statistics.stdev(medians), 4) if len(medians) >= 2 else 0.0
        med_within_iqr = round(statistics.median(within_iqrs), 4)
        ratio = round(bw_sd / med_within_iqr, 4) if med_within_iqr > 0 else None
        out[sig] = {
            'writer_count': len(medians),
            'informative_writer_rate': round(informative / len(writer_reports), 4),
            'between_writer_median': bw_sum['median'],
            'between_writer_iqr': _iqr(bw_sum),
            'between_writer_sd': bw_sd,
            'median_within_writer_iqr': med_within_iqr,
            'between_to_within_ratio': ratio,
        }
    return out


def derive_candidates(writer_report):
    """Derive bounded candidate rendering parameters from one writer capture report."""
    candidates = {}
    p_block = writer_report['signals']['pressure']
    p_sum = p_block['summary']
    if p_sum and not p_block['missingness']['is_constant'] and p_block['missingness']['fallback_default_rate'] < 0.95:
        candidates['pressure_width'] = {
            'width_scale': round(_clamp(0.75, 1.35, 1.0 + 0.5 * (p_sum['median'] - 0.5)), 4),
        }
    s_block = writer_report['signals']['speed_xheights_per_second']
    s_sum = s_block['summary']
    if s_sum and s_block['missingness']['valid_segments'] >= 5 and _iqr(s_sum) > 0 and s_sum['median'] > 0:
        rel_iqr = min(1.5, _iqr(s_sum) / s_sum['median'])
        candidates['speed_thinning'] = {
            'thinning': round(_clamp(0.25, 0.65, 0.45 * (0.7 + 0.6 * rel_iqr)), 4),
        }
    return candidates


def evaluate_held_out(glyphs, text, writer_report, layout=None, size_mm=6.0, seed=1):
    """Run baseline vs candidate rendering comparison via the Node engine."""
    payload = {
        'glyphs': glyphs,
        'text': text,
        'layout': layout,
        'sizeMm': size_mm,
        'seed': seed,
        'candidates': derive_candidates(writer_report),
    }
    proc = subprocess.run(
        ['node', ENGINE],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        check=True,
    )
    return json.loads(proc.stdout)


def signal_decisions():
    """Return the current descriptive-only policy for all capture motion signals."""
    reason = (
        'Remains descriptive-only until multi-writer consented tablet captures and '
        'human legibility/naturalness ratings show a measurable improvement over the baseline.'
    )
    return {
        'speed_xheights_per_second': {'enabled': False, 'status': 'descriptive_only', 'reason': reason},
        'pressure': {'enabled': False, 'status': 'descriptive_only', 'reason': reason},
        'tilt_x_deg': {'enabled': False, 'status': 'descriptive_only', 'reason': reason},
        'tilt_y_deg': {'enabled': False, 'status': 'descriptive_only', 'reason': reason},
        'limitations': [
            'No multi-writer consented tablet-capture corpus is included in this repository.',
            'Browser Pointer Events may emit constant fallback pressure (0.5) or zero tilt on unsupported hardware.',
            'Geometric/legibility checks are automated proxies and do not replace human visual rating.',
        ],
    }


def _parse_capture_arg(spec):
    if '=' in spec:
        writer, path = spec.split('=', 1)
        return writer.strip(), path.strip()
    return os.path.splitext(os.path.basename(spec))[0], spec


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--capture', action='append', required=True, help='[WRITER=]capture.json (repeatable)')
    ap.add_argument('--xheight-pt', type=float, default=DEFAULT_XH_PT, help='writer x-height in pt')
    ap.add_argument('--glyphs', help='optional glyphs JSON for held-out baseline vs candidate rendering')
    ap.add_argument('--layout', help='optional layout.json for held-out rendering')
    ap.add_argument('--text', default='Hallo Welt, schreiben ohne Eile.', help='held-out text to render')
    ap.add_argument('--out', help='write aggregate JSON report to this path')
    args = ap.parse_args()

    writers = {}
    for spec in args.capture:
        writer, path = _parse_capture_arg(spec)
        with open(path, encoding='utf-8') as f:
            writers[writer] = analyze_capture(json.load(f), xh_pt=args.xheight_pt)

    report = {
        'format': 1,
        'writers': writers,
        'cross_writer': summarize_cross_writer(writers) if len(writers) >= 2 else None,
        'decisions': signal_decisions(),
    }

    if args.glyphs:
        with open(args.glyphs, encoding='utf-8') as f:
            glyphs = json.load(f)
        layout = None
        if args.layout:
            with open(args.layout, encoding='utf-8') as f:
                layout = json.load(f)
        first_writer = next(iter(writers))
        report['held_out'] = evaluate_held_out(glyphs, args.text, writers[first_writer], layout=layout)

    txt = json.dumps(report, indent=2)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(txt + '\n')
    print(txt)


if __name__ == '__main__':
    main()
