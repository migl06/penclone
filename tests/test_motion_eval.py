import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import motion_eval  # noqa: E402


def _make_curved_capture(*, pressure_base=0.45, pressure_span=0.15, tilt_x=12.0, tilt_y=-8.0, speed_scale=1.0):
    """Build a synthetic penclone-capture with 4 curved strokes where curves are slower than straights."""
    strokes = []
    t = 0.0
    for s_idx in range(4):
        pts = []
        y0 = 20.0 + s_idx * 15.0
        for i in range(9):
            angle = i * (math.pi / 8.0)
            x = 10.0 + i * 3.0
            y = y0 - 4.0 * math.sin(angle)
            # Slow down near peak curvature (middle of arc)
            dt = (35.0 + 30.0 * math.sin(angle)) / speed_scale
            if i > 0:
                t += dt
            p = round(min(1.0, max(0.0, pressure_base + pressure_span * (0.5 - abs(i - 4) / 8.0))), 3)
            tx = round(tilt_x + (i % 3 - 1) * 1.5, 2)
            ty = round(tilt_y + ((i + 1) % 3 - 1) * 1.0, 2)
            pts.append([round(x, 2), round(y, 2), round(t, 1), p, tx, ty])
        t += 120.0
        strokes.append(pts)
    return {'format': 'penclone-capture', 'version': 1, 'pages': {'1': strokes}}


def _synthetic_glyphs():
    return {
        'a': [{'adv': 0.34, 's': [[[0.04, -0.42], [0.24, -0.42], [0.24, 0.0], [0.04, 0.0], [0.04, -0.2]]]}],
        'b': [{'adv': 0.36, 's': [[[0.05, -0.75], [0.05, 0.0], [0.25, 0.0], [0.25, -0.42], [0.05, -0.42]]]}],
        'c': [{'adv': 0.32, 's': [[[0.24, -0.42], [0.05, -0.42], [0.05, 0.0], [0.24, 0.0]]]}],
    }


def test_missingness_and_fallback_detection():
    capture = {
        'format': 'penclone-capture',
        'version': 1,
        'pages': {
            '1': [
                [
                    [0.0, 0.0, 0.0, 0.5, 0.0, 0.0],
                    [0.0, 0.0, 10.0, 0.5, 0.0, 0.0],      # zero-distance segment
                    [5.0, 0.0, 10.0, 0.5, 0.0, 0.0],      # non-positive dt segment
                    [5000.0, 0.0, 11.0, 0.5, 0.0, 0.0],   # implausible speed spike
                    ['bad', 0.0, 20.0, 0.5, 0.0, 0.0],    # malformed point
                    [10.0, 0.0, 30.0, 1.5, 0.0, 0.0],     # out-of-range pressure
                ]
            ]
        },
    }
    rep = motion_eval.analyze_capture(capture, xh_pt=6.6)
    assert rep['total_points'] == 6
    assert rep['valid_points'] == 4
    assert rep['ignored_points'] == 2

    p = rep['signals']['pressure']
    assert p['missingness']['fallback_default_rate'] == 1.0
    assert p['missingness']['is_constant'] is True

    tx = rep['signals']['tilt_x_deg']
    assert tx['missingness']['zero_rate'] == 1.0
    assert tx['missingness']['is_constant'] is True

    spd = rep['signals']['speed_xheights_per_second']
    assert spd['missingness']['valid_segments'] == 1
    assert spd['missingness']['zero_distance_rate'] > 0
    assert spd['missingness']['non_positive_dt_rate'] > 0
    assert spd['missingness']['implausible_spike_rate'] == 1.0

    assert motion_eval.derive_candidates(rep) == {}


def test_reliability_and_cross_writer_variation():
    w1 = motion_eval.analyze_capture(
        _make_curved_capture(pressure_base=0.35, tilt_x=8.0, tilt_y=-4.0, speed_scale=0.8),
        xh_pt=6.6,
    )
    w2 = motion_eval.analyze_capture(
        _make_curved_capture(pressure_base=0.75, tilt_x=22.0, tilt_y=-16.0, speed_scale=1.6),
        xh_pt=6.6,
    )

    assert w1['signals']['pressure']['missingness']['is_constant'] is False
    assert w1['signals']['speed_xheights_per_second']['reliability']['split_half_median_diff'] is not None
    assert w1['signals']['speed_xheights_per_second']['reliability']['curvature_pearson_r'] is not None
    assert w1['signals']['speed_xheights_per_second']['reliability']['curvature_pearson_r'] > 0.3

    cw = motion_eval.summarize_cross_writer({'w1': w1, 'w2': w2})
    assert cw['pressure']['writer_count'] == 2
    assert cw['pressure']['informative_writer_rate'] == 1.0
    assert cw['pressure']['between_writer_sd'] > 0
    assert cw['tilt_x_deg']['between_writer_sd'] > 0
    assert cw['speed_xheights_per_second']['between_writer_sd'] > 0


def test_held_out_baseline_vs_candidate_and_descriptive_policy():
    rep = motion_eval.analyze_capture(
        _make_curved_capture(pressure_base=0.72, pressure_span=0.12, speed_scale=1.2),
        xh_pt=6.6,
    )
    res = motion_eval.evaluate_held_out(_synthetic_glyphs(), 'ab cba cab', rep, size_mm=6.0, seed=1)

    assert 'baseline' in res
    assert 'pressure_width' in res
    assert 'speed_thinning' in res
    assert res['baseline']['strokes'] > 0
    assert res['baseline']['finding_count'] == 0
    assert res['pressure_width']['delta_finding_count'] == 0
    assert res['pressure_width']['width_scale'] > 1.0
    assert 0.25 <= res['speed_thinning']['thinning'] <= 0.65

    decisions = motion_eval.signal_decisions()
    for sig in ('speed_xheights_per_second', 'pressure', 'tilt_x_deg', 'tilt_y_deg'):
        assert decisions[sig]['enabled'] is False
        assert decisions[sig]['status'] == 'descriptive_only'

    serialized = json.dumps(res)
    assert 'ab cba cab' not in serialized
