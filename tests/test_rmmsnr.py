"""Numerical and behavioral checks for RMMSNR."""

import unittest

import torch

from openrestor.metrics.rmmsnr import RMMSNR, RMMSNRConfig


class RMMSNRTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)
        g = torch.Generator().manual_seed(4)
        cls.audio = torch.randn(2, 24000, generator=g) * 0.1
        cls.metric = RMMSNR()

    def test_identity_polarity_and_gain(self):
        identity = self.metric(self.audio, self.audio)
        self.assertTrue(torch.allclose(identity, self.metric(self.audio, -self.audio), atol=1e-7))
        self.assertTrue(
            torch.allclose(identity, self.metric(self.audio, self.audio * 0.25), atol=1e-6)
        )
        self.assertGreater(identity.item(), 100)

    def test_batch_and_channel_gain(self):
        a = torch.stack([self.audio, self.audio])
        b = a.clone()
        b[1, 0] *= 0.2
        score = self.metric(a, b)
        self.assertEqual(score.shape, (2,))
        self.assertGreater(score[0], score[1])
        self.assertEqual(self.metric(self.audio[0], self.audio[0]).shape, (1,))

    def test_silence_and_validation(self):
        silence = torch.zeros_like(self.audio)
        self.assertTrue(torch.isfinite(self.metric(silence, silence)).all())
        self.assertLess(
            self.metric(silence, self.audio).item(), self.metric(silence, silence).item()
        )
        self.assertLess(
            self.metric(self.audio, silence).item(), self.metric(self.audio, self.audio).item()
        )
        with self.assertRaises(ValueError):
            self.metric(self.audio, silence[:1])
        with self.assertRaises(ValueError):
            RMMSNR(RMMSNRConfig(gamma=0))
        for bad in (float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                RMMSNR(RMMSNRConfig(gamma=bad))
            with self.assertRaises(ValueError):
                RMMSNR(RMMSNRConfig(eps=bad))
        with self.assertRaises(ValueError):
            self.metric(self.audio, self.audio * float("nan"))

    def test_frozen_defaults_and_gamma_compatibility(self):
        self.assertEqual(RMMSNRConfig().gamma, 0.2)
        self.assertEqual(RMMSNRConfig().sample_rate, 48000)
        self.assertTrue(RMMSNRConfig().rms_normalize)
        self.assertFalse(RMMSNRConfig().align)
        self.assertEqual(
            RMMSNRConfig().resolutions,
            ((256, 64, 24), (1024, 256, 96), (4096, 1024, 192), (8192, 2048, 256)),
        )
        noisy = (
            self.audio
            + torch.randn(self.audio.shape, generator=torch.Generator().manual_seed(5)) * 0.01
        )
        current = self.metric(self.audio, noisy)
        legacy = RMMSNR(RMMSNRConfig(gamma=0.3))(self.audio, noisy)
        self.assertFalse(torch.allclose(current, legacy, atol=1e-3))

    def test_alignment_delay(self):
        g = torch.Generator().manual_seed(7)
        a = torch.zeros(1, 48000)
        a[:, 10000:18000] = torch.randn(1, 8000, generator=g) * 0.1
        a[:, 28000:31000] = torch.randn(1, 3000, generator=g) * 0.05
        b = torch.nn.functional.pad(a, (480, 0))[:, : a.shape[-1]]
        plain = self.metric(a, b)
        aligned = RMMSNR(RMMSNRConfig(align=True))(a, b)
        self.assertGreater(aligned.item(), plain.item() + 10)

    def test_noise_reduces_score(self):
        noise = torch.randn(self.audio.shape, generator=torch.Generator().manual_seed(3)) * 0.02
        self.assertLess(
            self.metric(self.audio, self.audio + noise), self.metric(self.audio, self.audio)
        )


class GainAndCoverageTests(unittest.TestCase):
    def test_coverage_and_invalid_bank(self):
        metric = RMMSNR()
        for mel in metric.mels:
            self.assertTrue(bool((mel.mel_scale.fb.max(0).values > 0).all()))
        with self.assertWarns(UserWarning):
            with self.assertRaisesRegex(ValueError, "Empty Mel"):
                RMMSNR(RMMSNRConfig(resolutions=((256, 64, 64),)))

    def test_gains_and_error(self):
        torch.set_num_threads(1)
        x = torch.randn(2, 16000, generator=torch.Generator().manual_seed(42)) * 0.1
        for method in ("rms", "spectral_projection", "spectral_robust"):
            metric = RMMSNR(RMMSNRConfig(gain_method=method))
            result = metric.measure(x, x * 0.25)
            self.assertAlmostEqual(result["gain"].item(), 4.0, places=4)
            self.assertLess(result["error"].item(), 1e-10)
            self.assertTrue(torch.allclose(metric(x, x * 0.25), result["score_db"]))


class AdditionalCompatibilityTests(unittest.TestCase):
    def test_measure_matches_forward_and_error_formula(self):
        x = torch.randn(2, 2, 4096, generator=torch.Generator().manual_seed(17)) * 0.1
        y = x + torch.randn(x.shape, generator=torch.Generator().manual_seed(18)) * 0.01
        metric = RMMSNR()
        result = metric.measure(x, y)
        torch.testing.assert_close(result["score_db"], metric(x, y))
        torch.testing.assert_close(
            result["score_db"], -10 * torch.log10(result["error"] + metric.config.eps)
        )
        self.assertEqual(result["gain"].shape, (2,))

    def test_shared_stereo_gain(self):
        x = torch.randn(2, 4096, generator=torch.Generator().manual_seed(123)) * 0.1
        y = x.clone()
        y[0] *= 2
        for method in ("rms", "spectral_projection", "spectral_robust"):
            metric = RMMSNR(RMMSNRConfig(gain_method=method))
            self.assertLess(metric(x, y).item(), metric(x, x).item() - 10)

    def test_alignment_exposes_lag_without_changing_old_api(self):
        from openrestor.metrics.rmmsnr import _align

        x = torch.zeros(1, 1, 48000)
        x[:, :, 4000:6000] = torch.randn(1, 1, 2000)
        y = torch.nn.functional.pad(x, (480, 0))[..., :48000]
        default = _align(x, y, 48000, 20)
        detail = _align(x, y, 48000, 20, return_lags=True)
        self.assertEqual(len(default), 2)
        self.assertEqual(detail[2].item(), 480)
        torch.testing.assert_close(default[0], detail[0])
        torch.testing.assert_close(default[1], detail[1])
