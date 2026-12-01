import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
from spacing_eval import area_targets, held_out, learn_targets, make_word, pair_measure, parse_contours


class SpacingEvalTests(unittest.TestCase):
    def test_parse_contours_checks_pairs_and_normalized_coordinates(self):
        parsed = parse_contours('a 0 0 1 0 1 1 0 1\n')
        self.assertEqual(parsed, [('a', [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])])
        with self.assertRaisesRegex(ValueError, 'normalized'):
            parse_contours('a 0 0 2 0 1 1')
        with self.assertRaisesRegex(ValueError, 'x/y pairs'):
            parse_contours('a 0 0 1')

    def test_word_geometry_uses_writer_xheight_and_engine_bands(self):
        chars = [
            ('a', [(0.0, 0.25), (0.2, 0.25), (0.2, 0.75), (0.0, 0.75)]),
            ('n', [(0.3, 0.25), (0.5, 0.25), (0.5, 0.75), (0.3, 0.75)]),
        ]
        word = make_word(chars, 100, 100)
        self.assertEqual(word['text'], 'an')
        self.assertAlmostEqual(word['glyphs'][0]['W'], 0.168)
        self.assertEqual(len(word['glyphs'][0]['L']), 30)
        self.assertAlmostEqual(word['glyphs'][1]['x0'] - word['glyphs'][0]['x0'], 0.252)

    def test_word_string_split_is_stable_and_case_insensitive(self):
        self.assertEqual(held_out('Weather', 0.2), held_out('weather', 0.2))
        self.assertEqual(held_out('weather', 0.2), held_out('weather', 0.2))

    def test_reference_gap_uses_original_glyph_origins_once(self):
        left_r, right_l = [None] * 30, [None] * 30
        left_r[10] = 0.3
        right_l[10] = 0.1
        left = {'W': 0.5, 'R': left_r}
        right = {'L': right_l}
        clearance, area, bands = pair_measure(left, right, 0.6)
        self.assertAlmostEqual(clearance, (0.6 + 0.1 - 0.3) / 0.42)
        self.assertIsNone(area)
        self.assertEqual(bands, 1)

    def test_pair_and_side_targets_require_independent_word_contexts_and_shrink(self):
        records = []
        examples = [
            ('kite', 0.6, 'k', 'l'), ('keep', 0.7, 'k', 'l'), ('kind', 0.8, 'k', 'l'),
            ('meet', 0.1, 'm', 'l'), ('many', 0.2, 'm', 'l'), ('most', 0.3, 'm', 'l'),
        ]
        for context, gap, left_ch, right_ch in examples:
            left = {'ch': left_ch}
            right = {'ch': right_ch}
            records.append({
                'context': context, 'left': left, 'right': right, 'pair': left_ch + '>' + right_ch,
                'clearance': gap, 'area': gap, 'area_bands': 4, 'reference': 0.5,
            })
        profile = learn_targets(records)
        targets = area_targets(profile, 'k', 'l')
        self.assertIsNotNone(profile['pairs']['k>l'])
        self.assertGreater(targets['B'], 0)
        self.assertAlmostEqual(targets['B'], 0.45)
        self.assertAlmostEqual(targets['C'], 0.45 + ((0.7 - 0.45) * 3 / 11) / 2)
        self.assertAlmostEqual(targets['D'], targets['C'] + (0.7 - targets['C']) * 3 / 11)
        self.assertEqual(
            area_targets({'area': 0.3, 'after': {}, 'before': {}, 'pairs': {}}, 'k', 'l')['D'],
            0.3,
        )


if __name__ == '__main__':
    unittest.main()
