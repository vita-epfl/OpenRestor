"""Integration checks for the optional official Zimtohrli backend."""

import importlib.util
import unittest

import numpy as np

from openrestor.metrics.core import zimtohrli_distance
from openrestor.metrics.pipeline import _metric_directions, _metric_summary


@unittest.skipUnless(importlib.util.find_spec("pyohrli"), "optional pyohrli is not installed")
class ZimtohrliTests(unittest.TestCase):
    def test_identity_noise_and_stereo(self):
        rate = 44100
        t = np.arange(rate, dtype=np.float32) / rate
        signal = 0.2 * np.sin(2 * np.pi * 440 * t)
        clean = np.column_stack((signal, signal))
        noisy = clean.copy()
        noisy[:, 1] += 0.05 * np.random.default_rng(1).standard_normal(rate)
        identity = zimtohrli_distance(clean, clean, rate)
        distance = zimtohrli_distance(clean, noisy, rate)
        self.assertAlmostEqual(identity, 0.0, places=5)
        self.assertGreater(distance, identity)
        self.assertAlmostEqual(distance, zimtohrli_distance(clean, noisy, rate), places=6)

    def test_rejects_out_of_range(self):
        with self.assertRaisesRegex(ValueError, "within"):
            zimtohrli_distance(np.ones((4800, 1)) * 2, np.zeros((4800, 1)), 48000)


class SummaryTests(unittest.TestCase):
    def test_optional_direction_and_summary(self):
        directions = _metric_directions({"zimtohrli": {"enabled": True}})
        self.assertEqual(directions["zimtohrli"], "lower")
        self.assertNotIn("zimtohrli", _metric_directions({}))
        metrics = {
            name: {"degraded": 1.0, "restored": 0.5, "improvement": 0.5} for name in directions
        }
        result = _metric_summary(
            [{"metrics": metrics, "aae": {"degraded": 1.0, "restored": 0.5, "reduction": 0.5}}],
            directions,
        )
        self.assertEqual(result["zimtohrli"]["improvement"], 0.5)


@unittest.skipUnless(importlib.util.find_spec("pyohrli"), "optional pyohrli is not installed")
class ScoringIntegrationTests(unittest.TestCase):
    def test_score_includes_zimtohrli(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory

        import yaml
        from test_metrics import CONFIG, _audio, _row, _write

        from openrestor.degradations.core import write_jsonl
        from openrestor.metrics.pipeline import no_restoration, score

        with TemporaryDirectory() as directory:
            root = Path(directory)
            clean = _audio()
            _write(root / "audio/clean/clean.wav", clean)
            _write(root / "audio/degraded/item.wav", clean * 0.5)
            manifest = root / "degraded.jsonl"
            write_jsonl(manifest, [_row("item", "volume")])
            restored = root / "restored.jsonl"
            no_restoration(manifest, root / "audio", root / "restored", restored)
            config = yaml.safe_load(CONFIG.read_text())
            config["zimtohrli"] = {"enabled": True}
            config_path = root / "metrics.yaml"
            config_path.write_text(yaml.safe_dump(config))
            report = score(
                manifest, root / "audio", root / "audio", restored, config_path, root / "scores"
            )
            self.assertEqual(report["metric_definitions"]["zimtohrli"]["direction"], "lower")
            self.assertAlmostEqual(report["overall"]["zimtohrli"]["improvement"], 0.0)
            item = json.loads((root / "scores/per_item_scores.jsonl").read_text().strip())
            self.assertIn("zimtohrli", item["metrics"])
            self.assertIn("Zimtohrli", (root / "scores/report.md").read_text())
