from __future__ import annotations

from unittest import TestCase
import numpy as np
from openrestor.degradations.effects import apply_operation
from openrestor.degradations.pipeline import apply_recipe

SAMPLE_RATE = 44100

def _fixture_audio(seconds: float):
    t = np.arange(int(SAMPLE_RATE * seconds)) / SAMPLE_RATE
    return np.column_stack([np.sin(2 * np.pi * 440 * t) * 0.2] * 2).astype(np.float32)

class HistoricalBandwidthTests(TestCase):
    def test_historical_cosine_lowpass_response_and_stereo(self) -> None:
        # Integer-bin tones allow direct measurement of both magnitude and phase.
        time = np.arange(SAMPLE_RATE, dtype=np.float64) / SAMPLE_RATE
        left = 0.12 * np.cos(2 * np.pi * 2000 * time + 0.3)
        left += 0.08 * np.cos(2 * np.pi * 5000 * time + 0.6)
        left += 0.06 * np.cos(2 * np.pi * 8000 * time + 0.9)
        right = 0.15 * np.sin(2 * np.pi * 2000 * time + 0.7)
        right += 0.04 * np.sin(2 * np.pi * 5000 * time + 0.2)
        right += 0.05 * np.sin(2 * np.pi * 8000 * time + 0.4)
        audio = np.column_stack((left, right))
        params = {"preset": "historical_cosine_fft", "cutoff_hz": 4000,
                  "stop_hz": 6000, "floor_db": -80}
        output, actual = apply_operation(audio, SAMPLE_RATE, "bandwidth_filtering", "lowpass", params, np.random.default_rng(1))
        self.assertEqual(output.shape, audio.shape)
        self.assertFalse(np.allclose(output[:, 0], output[:, 1]))
        before, after = np.fft.rfft(audio, axis=0), np.fft.rfft(output, axis=0)
        for frequency, magnitude in ((2000, 1), (5000, (1 + 1e-4) / 2), (8000, 1e-4)):
            np.testing.assert_allclose(after[frequency] / before[frequency], magnitude, atol=1e-7)
        self.assertAlmostEqual(actual["transition_width_ratio"], 0.5)
        self.assertEqual(actual["peak_limit_gain"], 1.0)

    def test_historical_cosine_sampling_and_invalid_ranges(self) -> None:
        audio = _fixture_audio(0.1)
        recipe = {"id": "lowpass", "severity": "experimental", "operations": [{"primitive": "bandwidth_filtering", "variant": "lowpass", "parameters": {"preset": "historical_cosine_fft"}}]}
        first, first_meta = apply_recipe(audio, SAMPLE_RATE, "example", recipe, 42)
        repeat, repeat_meta = apply_recipe(audio, SAMPLE_RATE, "example", recipe, 42)
        np.testing.assert_array_equal(first, repeat)
        self.assertEqual(first_meta, repeat_meta)
        values = first_meta[0]["parameters"]
        self.assertTrue(3000 <= values["cutoff_hz"] <= 7500)
        self.assertTrue(-105 <= values["floor_db"] <= -75)
        width = values["transition_width_ratio"]
        self.assertTrue(0.12 <= width <= 0.24 or 0.30 <= width <= 0.55)
        self.assertAlmostEqual(values["stop_hz"], values["cutoff_hz"] * (1 + width))
        for invalid in ({"cutoff_hz": 4000, "stop_hz": 3000}, {"cutoff_hz": 4000, "stop_hz": 23000}, {"cutoff_hz": 4000, "stop_hz": 6000, "floor_db": 1}):
            with self.assertRaises(ValueError):
                apply_operation(audio, SAMPLE_RATE, "bandwidth_filtering", "lowpass", {"preset": "historical_cosine_fft", **invalid}, np.random.default_rng(1))
