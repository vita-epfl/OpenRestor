import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase

import numpy as np
import soundfile as sf

from openrestor.metrics.live_preservation import windowed_similarity


class LivePreservationTests(TestCase):
    def test_windowed_similarity_identity_and_wrong_content(self):
        rate = 48000
        t = np.arange(rate * 2) / rate
        original = np.column_stack([np.sin(t * 800), np.sin(t * 800)]).astype(np.float32)
        different = np.column_stack([np.cos(t * 2600), np.cos(t * 2600)]).astype(np.float32)
        def embed(audio):
            spectrum = np.abs(np.fft.rfft(audio))
            return np.array([np.sum(spectrum[:1000]), np.sum(spectrum[1000:])])
        identity = windowed_similarity(original, original, rate, embed, 1)
        mismatch = windowed_similarity(original, different, rate, embed, 1)
        np.testing.assert_allclose(identity, [1, 1], atol=1e-6)
        self.assertLess(np.mean(mismatch), np.mean(identity))
        with self.assertRaises(ValueError):
            windowed_similarity(original, np.zeros_like(original), rate, embed, 1)
        with self.assertRaises(ValueError):
            windowed_similarity(original, original[:-1], rate, embed, 1)

    def test_blind_real_incomplete_cli_fails_and_writes_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sf.write(root/'input.wav', np.ones((4410, 2), dtype=np.float32)*0.1, 44100)
            (root/'input.jsonl').write_text(json.dumps({'id':'a', 'audio_path':'input.wav', 'internet_archive_identifier':'source'})+'\n')
            (root/'output.jsonl').write_text('')
            result = subprocess.run([sys.executable, '-m', 'openrestor.metrics.cli', 'score-blind-real', '--manifest', str(root/'input.jsonl'), '--degraded-root', str(root), '--restored-manifest', str(root/'output.jsonl'), '--output', str(root/'report.json'), '--quiet'], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue((root/'report.json').exists(), result.stderr)
            report = json.loads((root/'report.json').read_text())
            self.assertFalse(report['complete'])
            self.assertEqual(report['missing_restorations'], ['a'])
