from pathlib import Path
from unittest import TestCase

import numpy as np

from openrestor.degradations.blind import load_blind_config
from openrestor.degradations.core import load_yaml
from openrestor.degradations.effects import apply_operation
from openrestor.degradations.pipeline import apply_recipe, validate_config


class MergedClippingCandidateTests(TestCase):
    def test_candidate_registry_and_blind_config(self):
        config = load_yaml(Path('configs/degradations/single/v0_3_candidate.yaml'))
        validate_config(config)
        _, blind_recipes = load_blind_config(Path('configs/degradations/blind_synthetic/v0_3_candidate.yaml'))
        ids = {recipe['id'] for recipe in config['recipes']}
        self.assertEqual(len(ids), 19)
        self.assertNotIn('clipping', ids)
        self.assertNotIn('neural_codec', ids)
        self.assertEqual(ids, set(blind_recipes))
        self.assertEqual(len(load_yaml(Path('configs/degradations/single/v0_1.yaml'))['recipes']), 24)

    def test_clipping_variant_matches_legacy_and_sampling_is_recorded(self):
        audio = np.tile(np.linspace(-0.8, 0.8, 4410, dtype=np.float32)[:, None], (1, 2))
        legacy, _ = apply_operation(audio, 44100, 'clipping', None, {}, np.random.default_rng(7))
        merged, meta = apply_operation(audio, 44100, 'saturation_overdrive', None, {'curve': 'legacy_hard_clip'}, np.random.default_rng(7))
        np.testing.assert_array_equal(legacy, merged)
        self.assertEqual(meta['variant'], 'legacy_hard_clip')
        config = load_yaml(Path('configs/degradations/single/v0_3_candidate.yaml'))
        recipe = next(r for r in config['recipes'] if r['id'] == 'saturation_overdrive')
        variants = {apply_recipe(audio, 44100, f'item-{i}', recipe, 42)[1][0]['parameters']['variant'] for i in range(50)}
        self.assertEqual(variants, {'soft', 'hard', 'asymmetric', 'legacy_hard_clip'})
