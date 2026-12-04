"""Versioned 48 kHz RMMSNR and original-formula MSRKit MMSNR baselines."""

from __future__ import annotations

import warnings
from functools import lru_cache
from typing import Any

import numpy as np
import torch
import torchaudio

from .rmmsnr import RMMSNR, RMMSNRConfig

RMMSNR_VERSION = "rmmsnr-1.0.0"
MMSNR_VERSION = "msrkit-mmsnr-formula-1.0.0"
DEFAULT_RESOLUTIONS = ((256, 64, 24), (1024, 256, 96), (4096, 1024, 192), (8192, 2048, 256))


def rmmsnr_config(settings: dict[str, Any]) -> RMMSNRConfig:
    """Resolve explicit overrides while retaining the frozen scoring defaults."""
    sample_rate = int(settings.get("sample_rate", 48000))
    if sample_rate != 48000:
        raise ValueError("RMMSNR scoring requires a 48000 Hz analysis rate")
    return RMMSNRConfig(
        sample_rate=sample_rate,
        resolutions=tuple(
            (int(fft), int(hop), int(bands))
            for fft, hop, bands in settings.get("resolutions", DEFAULT_RESOLUTIONS)
        ),
        gamma=float(settings.get("gamma", 0.2)),
        rms_normalize=bool(settings.get("rms_normalize", True)),
        align=bool(settings.get("align", False)),
        max_shift_ms=float(settings.get("max_shift_ms", 20.0)),
        eps=float(settings.get("eps", 1e-12)),
        gain_method=settings.get("gain_method"),
    )


@lru_cache(maxsize=16)
def _rmmsnr(config: RMMSNRConfig) -> RMMSNR:
    return RMMSNR(config).double().eval()


@lru_cache(maxsize=1)
def _mmsnr_filters() -> tuple[torch.nn.Module, ...]:
    # These original MSRKit settings intentionally preserve its filterbank,
    # including empty bands, so that the baseline remains comparable.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="At least one mel filterbank")
        return tuple(
            torchaudio.transforms.MelSpectrogram(
                sample_rate=48000,
                n_fft=fft,
                hop_length=hop,
                n_mels=bands,
                f_max=24000,
                power=2.0,
            ).double()
            for fft, hop, bands in ((512, 256, 80), (1024, 512, 128), (2048, 1024, 192))
        )


def paired_spectral_metrics(
    reference: np.ndarray,
    estimate: np.ndarray,
    settings: dict[str, Any],
    *,
    use_rmmsnr: bool,
    use_mmsnr: bool,
) -> dict[str, float]:
    """Score matching (samples, channels) arrays already resampled to 48 kHz."""
    if reference.shape != estimate.shape or reference.ndim != 2 or not reference.size:
        raise ValueError("Spectral metrics require nonempty matching (samples, channels) arrays")
    if not np.isfinite(reference).all() or not np.isfinite(estimate).all():
        raise ValueError("Spectral metrics require finite audio samples")
    a = torch.from_numpy(np.ascontiguousarray(reference.T)).double()
    b = torch.from_numpy(np.ascontiguousarray(estimate.T)).double()
    result: dict[str, float] = {}
    with torch.inference_mode():
        if use_rmmsnr:
            measured = _rmmsnr(rmmsnr_config(settings)).measure(a, b)
            result.update(
                rmmsnr_db=float(measured["score_db"][0]),
                rmmsnr_linear_error=float(measured["error"][0]),
                rmmsnr_applied_gain=float(measured["gain"][0]),
            )
        if use_mmsnr:
            values = []
            for x, y in zip(a, b, strict=False):
                y = y * (torch.dot(x, y) / (torch.dot(y, y) + 1e-8))
                for mel in _mmsnr_filters():
                    xx, yy = mel(x), mel(y)
                    values.append(
                        10
                        * torch.log10(
                            xx.square().sum().clamp_min(1e-30) / ((xx - yy).square().sum() + 1e-8)
                        )
                    )
            result["mmsnr_db"] = float(torch.stack(values).mean())
    if not all(np.isfinite(value) for value in result.values()):
        raise ValueError("Spectral metric produced a non-finite result")
    return result
