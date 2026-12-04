"""End-to-end checks for the versioned fidelity metric pack."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf
import yaml
from jsonschema import validate

from openrestor.degradations.core import write_jsonl
from openrestor.metrics.core import pairwise_metrics, zimtohrli_triplet
from openrestor.metrics.pipeline import score

CONFIG = Path("configs/evaluation/metrics.yaml")
HAS_BACKENDS = all(importlib.util.find_spec(name) for name in ("torch", "torchaudio", "pyohrli"))


@unittest.skipUnless(HAS_BACKENDS, "install .[rmmsnr,zimtohrli] for fidelity integration")
class FidelityIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import torch

        torch.set_num_threads(1)

    def test_end_to_end_rates_grouping_and_common_gain(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows, output_rows = [], []
            rng = np.random.default_rng(20261204)
            for index, (rate, effect, severity) in enumerate(
                ((48000, "noise", "mild"), (44100, "noise", "severe"), (48000, "lowpass", "severe"))
            ):
                t = np.arange(rate) / rate
                clean = np.column_stack(
                    (
                        0.27 * np.sin(2 * np.pi * 440 * t) + 0.08 * np.sin(2 * np.pi * 5900 * t),
                        0.22 * np.sin(2 * np.pi * 620 * t) + 0.07 * np.sin(2 * np.pi * 4100 * t),
                    )
                )
                noisy = clean + rng.normal(0, 0.035, clean.shape)
                restored = clean + 0.25 * (noisy - clean)
                if index == 2:
                    restored = 5 * restored  # FLOAT input > 1 tests shared peak safety.
                for name, audio in (("clean", clean), ("degraded", noisy), ("restored", restored)):
                    sf.write(root / f"{name}_{index}.wav", audio, rate, subtype="FLOAT")
                rows.append(
                    {
                        "id": str(index),
                        "clean_id": str(index),
                        "clean_path": f"clean_{index}.wav",
                        "degraded_path": f"degraded_{index}.wav",
                        "sample_rate": rate,
                        "channels": 2,
                        "duration_seconds": 1,
                        "dataset": "synthetic_fixture",
                        "split": "test",
                        "severity": severity,
                        "degradation_recipe_id": effect,
                        "degradation_params": [
                            {"parameters": {"effect": effect}, "variant": effect}
                        ],
                    }
                )
                output_rows.append(
                    {"id": str(index), "restored_audio_path": f"restored_{index}.wav"}
                )
            write_jsonl(root / "degraded.jsonl", rows)
            write_jsonl(root / "restored.jsonl", output_rows)
            report = score(
                root / "degraded.jsonl",
                root,
                root,
                root / "restored.jsonl",
                CONFIG,
                root / "scores",
            )
            items = [
                json.loads(line)
                for line in (root / "scores/per_item_scores.jsonl").read_text().splitlines()
            ]
            validate(report, json.loads(Path("schemas/scores.schema.json").read_text()))
            self.assertEqual(report["input_sample_rates_hz"], [44100, 48000])
            self.assertEqual(report["primary_metrics"], ["rmmsnr_db", "zimtohrli"])
            self.assertEqual(report["secondary_metrics"], ["mmsnr_db", "si_sdr_db", "mrstft"])
            self.assertEqual(report["metric_definitions"]["rmmsnr_db"]["parameters"]["gamma"], 0.2)
            self.assertTrue(report["configuration_sha256"])
            self.assertEqual(report["by_effect"]["noise"]["items"], 2)
            self.assertEqual(report["by_effect_and_severity"]["noise"]["mild"]["items"], 1)
            self.assertEqual(report["by_severity"]["severe"]["items"], 2)
            expected_macro = np.mean(
                [d["metrics"]["rmmsnr_db"]["restored"] for d in report["by_effect"].values()]
            )
            self.assertAlmostEqual(
                report["macro_by_effect"]["rmmsnr_db"]["restored"], expected_macro
            )
            for item in items:
                r, z = item["metrics"]["rmmsnr_db"], item["metrics"]["zimtohrli"]
                self.assertAlmostEqual(r["improvement"], r["restored"] - r["degraded"])
                self.assertAlmostEqual(z["improvement"], z["degraded"] - z["restored"])
                self.assertEqual(r["restoration_gain"], r["improvement"])
                self.assertEqual(z["restoration_gain"], z["improvement"])
                self.assertAlmostEqual(
                    r["restored"], -10 * np.log10(r["restored_linear_error"] + 1e-12)
                )
                self.assertGreater(r["improvement"], 0)
                self.assertTrue(np.isfinite(list(r.values())).all())
            self.assertLess(items[2]["metrics"]["zimtohrli"]["applied_scale"], 1.0)
            ref_44, _ = sf.read(root / "clean_1.wav", always_2d=True)
            deg_44, _ = sf.read(root / "degraded_1.wav", always_2d=True)
            direct_config = yaml.safe_load(CONFIG.read_text())
            direct_config["sample_rate"] = 44100
            direct_config["zimtohrli"]["enabled"] = False
            direct = pairwise_metrics(ref_44, deg_44, direct_config)
            self.assertAlmostEqual(
                items[1]["metrics"]["rmmsnr_db"]["degraded"], direct["rmmsnr_db"], places=5
            )
            # Existing diagnostics must keep their configured-rate semantics even
            # when the new fidelity metrics receive a 48 kHz manifest rate.
            ref_48, _ = sf.read(root / "clean_0.wav", dtype="float32", always_2d=True)
            deg_48, _ = sf.read(root / "degraded_0.wav", dtype="float32", always_2d=True)
            legacy_config = yaml.safe_load(CONFIG.read_text())
            for name in ("rmmsnr", "mmsnr", "zimtohrli"):
                legacy_config[name]["enabled"] = False
            previous = pairwise_metrics(ref_48, deg_48, legacy_config)
            for name, value in previous.items():
                self.assertAlmostEqual(items[0]["metrics"][name]["degraded"], value, places=6)
            self.assertEqual(report["overall"]["rmmsnr_db"], report["primary_summary"]["rmmsnr_db"])
            self.assertIn("ΔRMMSNR", (root / "scores/report.md").read_text())

    def test_compatibility_gamma_and_silence(self):
        config = yaml.safe_load(CONFIG.read_text())
        config["zimtohrli"]["enabled"] = False
        t = np.arange(8192) / 48000
        signal = np.sin(2 * np.pi * 440 * t)[:, None] * 0.2
        estimate = signal + np.random.default_rng(42).normal(0, 0.03, signal.shape)
        config["sample_rate"] = 48000
        default = pairwise_metrics(signal, estimate, config)
        self.assertEqual(default, pairwise_metrics(signal, estimate, config))
        config["rmmsnr"]["gamma"] = 0.3
        legacy = pairwise_metrics(signal, estimate, config)
        self.assertNotAlmostEqual(default["rmmsnr_db"], legacy["rmmsnr_db"], places=4)
        silence = np.zeros((8192, 1))
        scores = pairwise_metrics(silence, silence, config)
        self.assertTrue(all(np.isfinite(v) for v in scores.values()))
        self.assertAlmostEqual(scores["rmmsnr_db"], 120.0)
        self.assertEqual(scores["rmmsnr_linear_error"], 0.0)
        z1, z2, scale = zimtohrli_triplet(silence, silence, silence, 48000)
        self.assertTrue(np.isfinite([z1, z2, scale]).all())
        with self.assertRaisesRegex(ValueError, "fixed_gain"):
            zimtohrli_triplet(signal, signal, signal, 48000, "fixed", 0.0)
        with self.assertRaisesRegex(ValueError, "within"):
            zimtohrli_triplet(signal, signal * 6, signal, 48000, "reject")
        z1, z2, scale = zimtohrli_triplet(signal, signal * 6, signal, 48000, "fixed", 0.5)
        self.assertEqual(scale, 0.5)
        self.assertGreater(z1, z2)


if __name__ == "__main__":
    unittest.main()
