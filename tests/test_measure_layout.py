import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from measure_layout import robust_summary  # noqa: E402


def test_line_slope_summary_trims_an_extreme_line():
    result = robust_summary([0.10, 0.11, 0.12, 0.13, 12.0])
    assert result['n'] == 4
    assert result['median'] == 0.115
    assert result['sd'] < 0.02
