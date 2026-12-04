"""Replace the identity baseline and optionally register specialized models.

All models receive float32 [samples, 2] audio and must return the same shape.
Register callables by degradation class only for Synthetic Simple. For blind
tracks, leave the mapping empty and implement the general restoration path.
"""
from __future__ import annotations
import numpy as np

# Example: {"lowpass": restore_lowpass, "saturation_overdrive": restore_saturation}
MODEL_BY_DEGRADATION = {}


def restore(audio: np.ndarray, sample_rate: int, metadata: dict) -> np.ndarray:
    if MODEL_BY_DEGRADATION:
        name = metadata.get("degradation_class")
        if not name:
            raise ValueError("Specialized class routing is unavailable for a blind dataset")
        if name not in MODEL_BY_DEGRADATION:
            raise ValueError(f"No registered model for degradation class: {name}")
        return MODEL_BY_DEGRADATION[name](audio, sample_rate)
    return audio  # Identity baseline only; replace with your model.
