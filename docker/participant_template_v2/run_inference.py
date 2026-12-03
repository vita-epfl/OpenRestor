"""OpenRestor container entry point for public and hidden degraded inputs."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from model import restore

SAMPLE_RATE = 44_100
CHANNELS = 2


def safe_input(root: Path, relative: str) -> Path:
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Unsafe degraded_path: {relative}")
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError(f"Input escapes root: {relative}")
    return resolved


DATASETS = {"synthetic_simple", "blind_synthetic", "blind_real"}


def participant_metadata(row: dict, dataset: str, degradation_access: str | None = None) -> dict:
    """Pass only explicitly permitted fields to participant model code."""
    metadata = {key: row[key] for key in ("id", "sample_rate", "channels", "duration_seconds")}
    if dataset == "synthetic_simple" and degradation_access not in {"informed", "blind"}:
        raise ValueError("synthetic_simple requires informed or blind degradation access")
    if dataset == "synthetic_simple" and degradation_access == "informed":
        name = row.get("degradation_class")
        if not isinstance(name, str) or not name:
            raise ValueError("synthetic_simple requires degradation_class")
        metadata["degradation_class"] = name
    elif any(key in row for key in ("degradation_class", "degradation_recipe_id", "degradation_chain", "degradation_params", "degradation_tracking", "degradation_seed")):
        raise ValueError("Blind manifests must not contain degradation information")
    return metadata


def main() -> None:
    dataset = os.environ.get("OPENRESTORE_DATASET", "")
    if dataset not in DATASETS:
        raise ValueError("OPENRESTORE_DATASET must be synthetic_simple, blind_synthetic, or blind_real")
    access = os.environ.get("OPENRESTORE_DEGRADATION_ACCESS")
    if dataset == "synthetic_simple" and access not in {"informed", "blind"}:
        raise ValueError("OPENRESTORE_DEGRADATION_ACCESS must be informed or blind")
    if dataset != "synthetic_simple" and access is not None:
        raise ValueError("OPENRESTORE_DEGRADATION_ACCESS is only for synthetic_simple")
    manifest = Path(os.environ.get("OPENRESTORE_INPUT_MANIFEST", "/input/degraded/index.jsonl"))
    input_root = Path(os.environ.get("OPENRESTORE_INPUT_ROOT", "/input/degraded/audio"))
    output_root = Path(os.environ.get("OPENRESTORE_OUTPUT_ROOT", "/output/audio"))
    output_manifest = Path(os.environ.get("OPENRESTORE_OUTPUT_MANIFEST", "/output/restoration_outputs.jsonl"))
    output_root.mkdir(parents=True, exist_ok=True)
    output_manifest.parent.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    count = 0
    with manifest.open(encoding="utf-8") as source, output_manifest.open("w", encoding="utf-8") as target:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            item_id = row.get("id")
            if not isinstance(item_id, str) or not item_id or item_id in seen:
                raise ValueError(f"Missing or duplicate item ID on line {line_number}")
            seen.add(item_id)
            duration = row.get("duration_seconds")
            if row.get("sample_rate") != SAMPLE_RATE or row.get("channels") != CHANNELS or not isinstance(duration, (int, float)) or duration <= 0:
                raise ValueError(f"Noncanonical input metadata for {item_id}")
            path = safe_input(input_root, row["degraded_path"])
            audio, rate = sf.read(path, dtype="float32", always_2d=True)
            expected_samples = round(float(duration) * SAMPLE_RATE)
            if rate != SAMPLE_RATE or audio.shape != (expected_samples, CHANNELS) or not np.isfinite(audio).all():
                raise ValueError(f"Noncanonical input WAV for {item_id}")
            start = time.monotonic()
            restored = np.asarray(restore(audio, rate, participant_metadata(row, dataset, access)), dtype=np.float32)
            elapsed = time.monotonic() - start
            if restored.shape != audio.shape or not np.isfinite(restored).all():
                raise ValueError(f"Invalid model output for {item_id}")
            if np.max(np.abs(restored)) > 1.0:
                raise ValueError(f"Model output exceeds PCM range for {item_id}")
            output_path = output_root / f"item-{count:06d}.wav"
            sf.write(output_path, restored, SAMPLE_RATE, format="WAV", subtype="PCM_24")
            result = {
                "id": item_id,
                "restored_audio_path": os.path.relpath(output_path, output_manifest.parent).replace(os.sep, "/"),
                "duration_sec": float(duration),
                "batch_time_seconds": elapsed,
            }
            target.write(json.dumps(result, sort_keys=True) + "\n")
            count += 1
    if count == 0:
        raise ValueError("Input manifest contains no items")
    print(f"Wrote {count} restored item(s) to {output_manifest}")


if __name__ == "__main__":
    main()
