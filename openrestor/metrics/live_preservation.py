"""Experimental input/output CLAP similarity for real recordings, not a quality score."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Callable
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

from openrestor.degradations.core import read_jsonl


def windowed_similarity(
    original: np.ndarray,
    restored: np.ndarray,
    rate: int,
    embed: Callable[[np.ndarray], np.ndarray],
    window_seconds: float = 10.0,
) -> list[float]:
    """Cosine similarity of synchronized non-overlapping audio windows at 48 kHz."""
    if original.ndim != 2 or original.shape != restored.shape or not len(original):
        raise ValueError("input and output must have the same nonempty [samples, channels] shape")
    if not np.isfinite(original).all() or not np.isfinite(restored).all():
        raise ValueError("audio must contain finite samples")
    if rate <= 0 or window_seconds <= 0 or window_seconds > 10:
        raise ValueError("positive sample rate and windows no longer than 10 s are required")
    window = round(rate * window_seconds)
    similarities = []
    for start in range(0, len(original), window):
        vectors = []
        for data in (original, restored):
            mono = data[start : start + window].mean(axis=1).astype(np.float32)
            if not np.any(mono):
                raise ValueError("silent input or output window: similarity is undefined")
            if rate != 48000:
                mono = librosa.resample(mono, orig_sr=rate, target_sr=48000)
            vector = np.asarray(embed(mono), dtype=np.float64).reshape(-1)
            if not np.isfinite(vector).all() or np.linalg.norm(vector) < 1e-12:
                raise ValueError("invalid or zero embedding")
            vectors.append(vector)
        if vectors[0].shape != vectors[1].shape:
            raise ValueError("embedding dimensions do not match")
        similarities.append(
            float(
                np.clip(
                    np.dot(*vectors) / (np.linalg.norm(vectors[0]) * np.linalg.norm(vectors[1])),
                    -1,
                    1,
                )
            )
        )
    return similarities


class ClapAudioEncoder:
    """Explicit local checkpoint, with reproducible preprocessing and no audio downloads."""

    def __init__(self, checkpoint: Path, device: str):
        import torch
        from laion_clap import CLAP_Module

        self.torch = torch
        self.model = CLAP_Module(enable_fusion=False, device=device)
        self.model.load_ckpt(ckpt=str(checkpoint))
        self.model.eval()

    def __call__(self, audio: np.ndarray) -> np.ndarray:
        self.torch.manual_seed(0)
        np.random.seed(0)
        with self.torch.no_grad():
            return self.model.get_audio_embedding_from_data(audio[None, :], use_tensor=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--input-root", type=Path, required=True)
    parser.add_argument("--restored-manifest", type=Path, required=True)
    parser.add_argument("--restored-root", type=Path)
    parser.add_argument(
        "--checkpoint", type=Path, required=True, help="local LAION-CLAP non-fusion checkpoint"
    )
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.checkpoint.is_file():
        parser.error("checkpoint must be an existing local file")
    inputs = read_jsonl(args.manifest)
    outputs = read_jsonl(args.restored_manifest)
    input_ids = [r.get("id") for r in inputs]
    output_ids = [r.get("id") for r in outputs]
    if (
        not inputs
        or any(not isinstance(x, str) or not x for x in input_ids + output_ids)
        or len(set(input_ids)) != len(input_ids)
        or len(set(output_ids)) != len(output_ids)
        or set(input_ids) != set(output_ids)
    ):
        raise ValueError("input/output IDs must be nonempty, unique, and match exactly")
    by_id = {r["id"]: r for r in outputs}
    encoder = ClapAudioEncoder(args.checkpoint, args.device)
    rows, failures = [], []
    for row in inputs:
        item_id = row["id"]
        try:
            source = row.get("audio_path") or row.get("degraded_path")
            if not source:
                raise ValueError("missing input audio path")
            original, rate = sf.read(args.input_root / source, dtype="float32", always_2d=True)
            output_path = Path(by_id[item_id]["restored_audio_path"])
            restored, output_rate = sf.read(
                (args.restored_root or args.restored_manifest.parent) / output_path,
                dtype="float32",
                always_2d=True,
            )
            if rate != output_rate:
                raise ValueError("sample rates differ")
            similarities = windowed_similarity(original, restored, rate, encoder)
            rows.append(
                {
                    "id": item_id,
                    "window_cosines": similarities,
                    "mean_cosine": float(np.mean(similarities)),
                }
            )
        except Exception as error:
            failures.append({"id": item_id, "error": str(error)})
    digest = hashlib.sha256()
    with args.checkpoint.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    report = {
        "experimental": True,
        "metric": "clap_input_output_window_cosine",
        "checkpoint_sha256": digest.hexdigest(),
        "window_seconds": 10,
        "sample_rate_hz": 48000,
        "channel_mix": "mean",
        "seed": 0,
        "complete": not failures,
        "items": rows,
        "failures": failures,
        "warning": (
            "Similarity to the degraded input is not restoration quality or "
            "clean-reference fidelity. Identity scores highly."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
