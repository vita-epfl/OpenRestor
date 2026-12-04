from pathlib import Path
from unittest import TestCase

from openrestor.degradations.blind import load_blind_config
from openrestor.degradations.core import load_yaml
from openrestor.degradations.pipeline import (
    ACTIVE_DEGRADATION_IDS,
    CANONICAL_DEGRADATION_IDS,
    validate_config,
)


class CurrentRegistryTests(TestCase):
    def test_current_and_historical_registries_are_distinct_and_valid(self):
        current = load_yaml(Path('configs/degradations/single/v0_3.yaml'))
        old = load_yaml(Path('configs/degradations/single/v0_1.yaml'))
        validate_config(current)
        validate_config(old)
        self.assertEqual(tuple(r['id'] for r in current['recipes']), ACTIVE_DEGRADATION_IDS)
        self.assertEqual(len(ACTIVE_DEGRADATION_IDS), 19)
        self.assertNotIn('clipping', ACTIVE_DEGRADATION_IDS)
        self.assertNotIn('neural_codec', ACTIVE_DEGRADATION_IDS)
        self.assertEqual(tuple(r['id'] for r in old['recipes']), CANONICAL_DEGRADATION_IDS)
        self.assertEqual(len(CANONICAL_DEGRADATION_IDS), 24)
        _, blind = load_blind_config(Path('configs/degradations/blind_synthetic/v0_3.yaml'))
        self.assertEqual(tuple(blind), ACTIVE_DEGRADATION_IDS)
        candidate = load_yaml(Path('configs/degradations/single/v0_3_candidate.yaml'))
        self.assertEqual(current['recipes'], candidate['recipes'])
        current['recipes'] = current['recipes'][1:]
        with self.assertRaises(ValueError):
            validate_config(current)
