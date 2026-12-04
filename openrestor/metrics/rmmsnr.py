"""Robust multi-resolution mel signal-to-noise ratio for paired audio."""

from __future__ import annotations

import math
from dataclasses import dataclass

import torch
import torchaudio


@dataclass(frozen=True)
class RMMSNRConfig:
    sample_rate: int = 48000
    resolutions: tuple[tuple[int, int, int], ...] = (
        (256, 64, 24),
        (1024, 256, 96),
        (4096, 1024, 192),
        (8192, 2048, 256),
    )
    gamma: float = 0.2
    rms_normalize: bool = True
    align: bool = False
    max_shift_ms: float = 20.0
    eps: float = 1e-12
    gain_method: str | None = None


def _prepare(x: torch.Tensor) -> torch.Tensor:
    x = torch.as_tensor(x)
    if x.ndim == 1:
        x = x[None, None, :]
    elif x.ndim == 2:
        x = x[None, :, :]
    elif x.ndim != 3:
        raise ValueError("Expected [time], [channels,time] or [batch,channels,time]")
    if not x.is_floating_point():
        x = x.float()
    if x.dtype in (torch.float16, torch.bfloat16):
        x = x.float()
    if not x.numel() or not torch.isfinite(x).all():
        raise ValueError("Audio must be nonempty and finite")
    return x


def _align(
    reference: torch.Tensor,
    estimate: torch.Tensor,
    sample_rate: int,
    max_shift_ms: float,
    *,
    return_lags: bool = False,
):
    """Find one lag per item from 1 ms energy envelopes, crop to common overlap."""
    step = max(1, round(sample_rate / 1000))
    n = reference.shape[-1] // step
    if n < 3:
        if return_lags:
            return (
                reference,
                estimate,
                torch.zeros(reference.shape[0], dtype=torch.int64, device=reference.device),
            )
        return reference, estimate

    def envelope(x):
        return x[..., : n * step].square().mean(dim=1).reshape(x.shape[0], n, step).mean(-1).sqrt()

    a, b = envelope(reference), envelope(estimate)
    max_lag = min(round(max_shift_ms * sample_rate / (1000 * step)), n - 2)
    out_a, out_b, lags = [], [], []
    for i in range(reference.shape[0]):
        best_score, best_lag = None, 0
        for lag in range(-max_lag, max_lag + 1):
            aa, bb = (
                (a[i, :-lag], b[i, lag:])
                if lag > 0
                else ((a[i, -lag:], b[i, :lag]) if lag < 0 else (a[i], b[i]))
            )
            aa, bb = aa - aa.mean(), bb - bb.mean()
            denom = torch.linalg.vector_norm(aa) * torch.linalg.vector_norm(bb)
            score = float((aa * bb).sum() / denom) if denom > 1e-20 else -1.0
            if (
                best_score is None
                or score > best_score + 1e-7
                or (abs(score - best_score) <= 1e-7 and abs(lag) < abs(best_lag))
            ):
                best_score, best_lag = score, lag
        shift = best_lag * step
        lags.append(shift)
        # Fixed output length across the batch, with identical crop for both ends.
        margin = max_lag * step
        end = reference.shape[-1] - margin
        out_a.append(reference[i, :, margin:end])
        out_b.append(estimate[i, :, margin + shift : end + shift])
    result = (torch.stack(out_a), torch.stack(out_b))
    return (*result, torch.tensor(lags, device=reference.device)) if return_lags else result


class RMMSNR(torch.nn.Module):
    """Return one score per batch item; channels share one gain and one lag."""

    def __init__(self, config: RMMSNRConfig | None = None):
        super().__init__()
        config = config or RMMSNRConfig()
        if (
            config.sample_rate <= 0
            or not config.resolutions
            or not math.isfinite(config.gamma)
            or config.gamma <= 0
            or not math.isfinite(config.eps)
            or config.eps <= 0
            or not math.isfinite(config.max_shift_ms)
            or not 0 <= config.max_shift_ms <= 20
        ):
            raise ValueError("Invalid RMMSNR configuration")
        if config.gain_method not in (
            None,
            "none",
            "rms",
            "spectral_projection",
            "spectral_robust",
        ):
            raise ValueError("Unknown gain method")
        self.config = config
        self.mels = torch.nn.ModuleList()
        for fft, hop, bands in config.resolutions:
            if fft < 2 or hop < 1 or bands < 1:
                raise ValueError("Invalid mel resolution")
            mel = torchaudio.transforms.MelSpectrogram(
                sample_rate=config.sample_rate,
                n_fft=fft,
                hop_length=hop,
                n_mels=bands,
                power=2,
                center=True,
                pad_mode="constant",
            )
            if (mel.mel_scale.fb.max(dim=0).values <= 0).any():
                raise ValueError(
                    f"Empty Mel filters for FFT {fft} with {bands} bands; reduce band count"
                )
            self.mels.append(mel)

    def forward(self, reference: torch.Tensor, estimate: torch.Tensor) -> torch.Tensor:
        return self.measure(reference, estimate)["score_db"]

    def measure(self, reference: torch.Tensor, estimate: torch.Tensor) -> dict[str, torch.Tensor]:
        """Return score, mean normalized spectral error, and applied waveform gain."""
        a, b = _prepare(reference), _prepare(estimate)
        if a.shape != b.shape or a.device != b.device:
            raise ValueError("Reference and estimate must have the same shape and device")
        a, b = a.to(torch.float64), b.to(torch.float64)
        if self.config.align:
            a, b = _align(a, b, self.config.sample_rate, self.config.max_shift_ms)
        method = self.config.gain_method or ("rms" if self.config.rms_normalize else "none")
        gain = torch.ones((a.shape[0], 1, 1), dtype=a.dtype, device=a.device)
        if method == "rms":
            ar = a.square().mean(dim=(1, 2), keepdim=True).sqrt()
            br = b.square().mean(dim=(1, 2), keepdim=True).sqrt()
            gain = torch.where(
                (ar > self.config.eps) & (br > self.config.eps),
                ar / br.clamp_min(self.config.eps),
                gain,
            )
        elif method in ("spectral_projection", "spectral_robust"):
            mel = self.mels[1 if len(self.mels) > 1 else 0].to(device=a.device, dtype=a.dtype)
            x, y = mel(a).clamp_min(0).sqrt(), mel(b).clamp_min(0).sqrt()
            if method == "spectral_projection":
                gain = (
                    (x * y).sum((1, 2, 3)) / y.square().sum((1, 2, 3)).clamp_min(self.config.eps)
                ).view(-1, 1, 1)
            else:
                # Median log magnitude ratio over jointly active bins, per item.
                values = []
                for xx, yy in zip(x, y, strict=False):
                    mask = (
                        (xx > xx.max() * 1e-3)
                        & (yy > yy.max() * 1e-3)
                        & (xx > self.config.eps)
                        & (yy > self.config.eps)
                    )
                    values.append(
                        torch.exp(torch.median(torch.log(xx[mask]) - torch.log(yy[mask])))
                        if mask.any()
                        else xx.new_tensor(1.0)
                    )
                gain = torch.stack(values).view(-1, 1, 1)
            active = (a.square().mean((1, 2), keepdim=True) > self.config.eps**2) & (
                b.square().mean((1, 2), keepdim=True) > self.config.eps**2
            )
            gain = torch.where(active, gain, torch.ones_like(gain))
        b = b * gain
        errors = []
        for mel in self.mels:
            # Move buffers without changing the caller's inputs.
            mel = mel.to(device=a.device, dtype=a.dtype)
            x, y = (
                mel(a).clamp_min(0).pow(self.config.gamma),
                mel(b).clamp_min(0).pow(self.config.gamma),
            )
            numerator = (x - y).square().sum(dim=(1, 2, 3))
            denominator = x.square().sum(dim=(1, 2, 3))
            errors.append(numerator / (denominator + self.config.eps))
        error = torch.stack(errors).mean(0)
        if not torch.isfinite(error).all() or not torch.isfinite(gain).all():
            raise ValueError("RMMSNR calculation produced a non-finite result")
        return {
            "score_db": -10 * torch.log10(error + self.config.eps),
            "error": error,
            "gain": gain.flatten(),
        }
