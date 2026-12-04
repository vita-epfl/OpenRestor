from pathlib import Path
from unittest import TestCase

import numpy as np

from openrestor.degradations.blind import load_blind_config
from openrestor.degradations.core import load_yaml
from openrestor.degradations.pipeline import apply_recipe, validate_config


class BlindHistoricalBandwidthTests(TestCase):
    def test_blind_and_simple_share_experimental_recipe(self):
        single = load_yaml(Path('configs/degradations/single/v0_3_historical_cosine_experimental.yaml'))
        validate_config(single)
        _, recipes = load_blind_config(Path('configs/degradations/blind_synthetic/v0_3_historical_cosine_experimental.yaml'))
        self.assertEqual(len(recipes), 19)
        self.assertEqual(recipes['lowpass'], next(r for r in single['recipes'] if r['id'] == 'lowpass'))
        self.assertEqual(recipes['lowpass']['operations'][0]['parameters']['preset'], 'historical_cosine_fft')
        audio = np.random.default_rng(5).normal(0, 0.1, (4410, 2)).astype(np.float32)
        first, metadata = apply_recipe(audio, 44100, 'item', recipes['lowpass'], 42)
        second, repeated = apply_recipe(audio, 44100, 'item', recipes['lowpass'], 42)
        np.testing.assert_array_equal(first, second)
        self.assertEqual(metadata, repeated)
        self.assertEqual(metadata[0]['parameters']['preset'], 'historical_cosine_fft')
        standard = load_yaml(Path('configs/degradations/single/v0_3_candidate.yaml'))
        lowpass = next(r for r in standard['recipes'] if r['id'] == 'lowpass')
        self.assertNotEqual(lowpass['operations'][0]['parameters'].get('preset'), 'historical_cosine_fft')
