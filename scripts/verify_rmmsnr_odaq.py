"""Verify production metric wrappers against frozen ODAQ research outputs."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import soundfile as sf
import torch

from openrestor.metrics.core import zimtohrli_triplet
from openrestor.metrics.spectral_fidelity import paired_spectral_metrics


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--metrics", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    torch.set_num_threads(1)
    records = json.loads(args.manifest.read_text())["records"]
    # Q3 for each held-out music trial; selection was already frozen in the study.
    trials = [
        r
        for r in records
        if r["split"] == "evaluation" and r["content_type"] == "music" and r["condition"] == "Q3"
    ]
    with args.metrics.open() as f:
        lookup = {
            (r["trial_id"], r["process"], r["metric"]): float(r["score"]) for r in csv.DictReader(f)
        }
    rows = []
    for item in trials:
        ref, sr = sf.read(item["reference_path"], dtype="float32", always_2d=True)
        est, sr_est = sf.read(item["audio_path"], dtype="float32", always_2d=True)
        if sr != 48000 or sr_est != 48000:
            raise ValueError("Unexpected ODAQ sample rate")
        values = paired_spectral_metrics(ref, est, {"gamma": 0.2}, use_rmmsnr=True, use_mmsnr=True)
        values["zimtohrli"] = zimtohrli_triplet(ref, est, est, 48000)[0]
        for name, baseline in (
            ("rmmsnr_db", "rmmsnr_gamma_0.2"),
            ("mmsnr_db", "mmsnr"),
            ("zimtohrli", "zimtohrli"),
        ):
            expected = lookup[(item["trial_id"], item["process"], baseline)]
            actual = values[name]
            difference = abs(actual - expected)
            rows.append(
                {
                    "trial_id": item["trial_id"],
                    "metric": name,
                    "reference_score": expected,
                    "pipeline_score": actual,
                    "absolute_difference": difference,
                }
            )
            if difference > 1e-5:
                raise AssertionError(rows[-1])
    if len(rows) != 30:
        raise ValueError(f"Expected 30 comparisons, got {len(rows)}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(
        f"Verified {len(rows)} frozen ODAQ scores; max absolute difference "
        f"{max(r['absolute_difference'] for r in rows):.3g}"
    )


if __name__ == "__main__":
    main()
