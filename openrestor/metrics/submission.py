"""Export and validate participant submissions for the paired synthetic release."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections import Counter
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import TypeGuard
from zipfile import BadZipFile, ZipFile

import numpy as np
import soundfile as sf

from ..data.core import read_jsonl
from .core import _log_mel, _si_ratio
from .pipeline import _audio, _resolve, validate_restored_manifest

RELEASE = "splits-2026-12-14-v1"
TRACKS = ("simple-informed", "simple-blind", "multiple-blind")
SIMPLE_CLASSES = (
    "spectral_eq",
    "smartphone_capture",
    "lowpass",
    "highpass",
    "compression",
    "saturation_overdrive",
    "reverb_small",
    "reverb_big",
    "reverb_mix",
    "reverb_real",
    "distant_mic_capture",
    "noise",
    "hum",
    "clicks_crackle",
    "dropouts_glitches",
    "codec",
    "stereo_collapse",
    "channel_damage",
    "pitch_speed_instability",
)
COUNTS = {"test": 100, "evaluation": 2389}
ITEM_ID = re.compile(r"item-[0-9a-f]{24}")
SAMPLE_RATE, CHANNELS, FRAMES = 44100, 2, 1323000
PACK = "synthetic_si_sdr_log_mel_v1"
METRICS = ("si_sdr_db", "log_mel")
STATES = ("degraded", "restored")
METRICS_FILE = "evaluation_metrics.json"
AUDIO_FILE = "restored_test.zip"
TEST_RECEIPT = "submission_manifest.json"
RUN_FIELDS = ("track", "degradation_class", "data_release", "run_id", "model_sha256")
SHA256 = re.compile(r"[a-f0-9]{64}")


def context(track: str, degradation_class: str | None) -> dict:
    if track not in TRACKS:
        raise ValueError(f"Unsupported paired synthetic track: {track}")
    if track.startswith("simple-") != (degradation_class is not None):
        raise ValueError("Select a degradation class for Synthetic Simple")
    if degradation_class is not None and not re.fullmatch(r"[a-z0-9_]+", degradation_class):
        raise ValueError(f"Invalid degradation class: {degradation_class}")
    return {
        "schema_version": 1,
        "data_release": RELEASE,
        "track": track,
        "degradation_class": degradation_class,
        "split": "evaluation",
        "metric_pack": PACK,
    }


def manifest_ids(rows: list[dict], split: str) -> set[str]:
    ids = set()
    if len(rows) != COUNTS[split]:
        raise ValueError(f"{split.capitalize()} coverage: {len(rows)} of {COUNTS[split]}")
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"{split.capitalize()} manifest rows must be objects")
        item_id = row.get("id")
        if not isinstance(item_id, str) or not ITEM_ID.fullmatch(item_id) or item_id in ids:
            raise ValueError(f"Invalid or duplicate {split} manifest ID: {item_id}")
        if row.get("split", split) != split:
            raise ValueError(f"Wrong split for {item_id}: expected {split}")
        rate = row.get("sample_rate", row.get("sample_rate_hz"))
        if (rate, row.get("channels"), row.get("duration_seconds")) != (SAMPLE_RATE, CHANNELS, 30):
            raise ValueError(f"Unexpected source audio format for {item_id}")
        ids.add(item_id)
    return ids


def metric_means(items: list[dict]) -> dict:
    return {
        metric: {
            state: math.fsum(row["metrics"][metric][state] for row in items) / len(items)
            for state in STATES
        }
        for metric in METRICS
    }


def score_submission(args: argparse.Namespace) -> None:
    if args.degradation_class == "all":
        from .submission_batch import score_all

        score_all(args)
        return
    if args.evaluation_manifest is None or args.restored_manifest is None:
        raise ValueError(
            "Single-class scoring requires --evaluation-manifest and --restored-manifest."
        )
    metadata = context(args.track, args.degradation_class)
    source = read_jsonl(args.evaluation_manifest)
    manifest_ids(source, "evaluation")
    for row in source:
        if row.get("split") != "evaluation":
            raise ValueError(f"{row['id']}: scoring inputs must declare split=evaluation")
        for key in ("degraded_path", "clean_path"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ValueError(f"{row['id']}: missing or invalid {key}")
    rows, failures = validate_restored_manifest(args.evaluation_manifest, args.restored_manifest)
    if failures:
        raise ValueError(json.dumps(failures))
    items = []
    for index, item in enumerate(rows, 1):
        row = item["degraded"]
        clean = _audio(
            _resolve(args.clean_root, row["clean_path"]), SAMPLE_RATE, CHANNELS, FRAMES, 0
        )
        degraded = _audio(
            _resolve(args.degraded_root, row["degraded_path"]), SAMPLE_RATE, CHANNELS, FRAMES, 0
        )
        restored = _audio(item["restored_file"], SAMPLE_RATE, CHANNELS, FRAMES, 0)
        mel_ref = _log_mel(clean, SAMPLE_RATE, 2048, 512, 128)
        metrics: dict[str, dict[str, float]] = {name: {} for name in METRICS}
        for state, audio in zip(STATES, (degraded, restored), strict=True):
            mel = _log_mel(audio, SAMPLE_RATE, 2048, 512, 128)
            metrics["si_sdr_db"][state] = _si_ratio(clean, audio)
            metrics["log_mel"][state] = float(np.sqrt(np.mean((mel_ref - mel) ** 2)))
        if not valid_metrics(metrics):
            raise ValueError(f"Non-finite Evaluation metrics for {row['id']}")
        items.append({"id": row["id"], "metrics": metrics})
        if index % 100 == 0 or index == len(rows):
            print(f"Scored {index}/{len(rows)} Evaluation clips", file=sys.stderr, flush=True)
    items.sort(key=lambda item: item["id"])
    try:
        scorer_version = version("openrestor")
    except PackageNotFoundError:
        scorer_version = "source"
    output = {
        **metadata,
        "scorer_version": scorer_version,
        "scored_count": len(items),
        "items": items,
        "mean": metric_means(items),
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / METRICS_FILE).write_text(
        json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def valid_metrics(metrics: object) -> TypeGuard[dict[str, dict[str, float]]]:
    try:
        return (
            isinstance(metrics, dict)
            and set(metrics) == set(METRICS)
            and all(
                isinstance(values, dict)
                and set(values) == set(STATES)
                and all(
                    type(value) in (float, int) and math.isfinite(value)
                    for value in values.values()
                )
                for values in metrics.values()
            )
        )
    except OverflowError:
        return False


def metrics_errors(data: object, expected: set[str], metadata: dict) -> list[str]:
    if not isinstance(data, dict):
        return ["Metrics JSON must be an object"]
    errors = [
        f"Unexpected metrics {key}: expected {value}"
        for key, value in metadata.items()
        if data.get(key) != value
    ]
    if not isinstance(data.get("scorer_version"), str) or not data["scorer_version"].strip():
        errors.append("Missing scorer version")
    items = data.get("items")
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        return [*errors, "Missing or invalid Evaluation rows"]
    if len(items) != len(expected) or data.get("scored_count") != len(items):
        errors.append(f"Evaluation coverage: {len(items)} of {len(expected)}")
    ids = [item.get("id") for item in items]
    if not all(isinstance(item_id, str) for item_id in ids):
        errors.append("Invalid Evaluation ID")
    else:
        counts = Counter(ids)
        errors.extend(coverage_errors(counts, expected, "Evaluation ID"))
    mean = data.get("mean")
    if not valid_metrics(mean) or not all(valid_metrics(item.get("metrics")) for item in items):
        errors.append("Missing, unsupported or non-finite metric values")
    elif items:
        recomputed = metric_means(items)
        if any(
            not math.isclose(mean[m][s], recomputed[m][s], rel_tol=1e-9, abs_tol=1e-10)
            for m in METRICS
            for s in STATES
        ):
            errors.append("Metric means do not match Evaluation rows")
    return errors


def coverage_errors(counts: Counter, expected: set[str], label: str) -> list[str]:
    return [
        *(f"Duplicate {label}: {key}" for key, n in counts.items() if n > 1),
        *(f"Missing {label}: {key}" for key in sorted(expected - counts.keys())),
        *(f"Unexpected {label}: {key}" for key in sorted(counts.keys() - expected)),
    ]


def audio_errors(path: Path, expected_ids: set[str]) -> list[str]:
    expected = {f"{item_id}.wav" for item_id in expected_ids}
    with ZipFile(path) as bundle:
        members = bundle.infolist()
        counts = Counter(info.filename for info in members if info.filename != TEST_RECEIPT)
        errors = coverage_errors(counts, expected, "Test WAV")
        for info in members:
            if info.filename not in expected or counts[info.filename] != 1:
                continue
            try:
                if not 0 < info.file_size <= 8_000_000:
                    raise ValueError("Unexpected WAV file size")
                with bundle.open(info) as stream, sf.SoundFile(stream) as audio:
                    signature = (
                        audio.format,
                        audio.subtype,
                        audio.samplerate,
                        audio.channels,
                        audio.frames,
                    )
                    if signature != ("WAV", "PCM_24", SAMPLE_RATE, CHANNELS, FRAMES):
                        raise ValueError("Expected 30-second, 44.1 kHz stereo PCM 24-bit WAV")
                    frames = 0
                    for block in audio.blocks(blocksize=65536, dtype="float32", always_2d=True):
                        frames += len(block)
                        if not np.isfinite(block).all():
                            raise ValueError("Non-finite decoded samples")
                    if frames != FRAMES:
                        raise ValueError(f"Decoded {frames} frames, expected {FRAMES}")
            except (BadZipFile, ValueError, OSError, RuntimeError) as error:
                errors.append(f"Invalid Test WAV {info.filename}: {error}")
    return errors


def link_errors(path: Path, report: dict, allow_legacy: bool = False) -> list[str]:
    """Verify the Test bundle and Evaluation report describe the same run."""
    with ZipFile(path) as bundle:
        receipts = [info for info in bundle.infolist() if info.filename == TEST_RECEIPT]
        linked = any(key in report for key in ("run_id", "model_sha256", "test_zip_sha256"))
        if allow_legacy and not receipts and not linked:
            return []
        if len(receipts) != 1 or not 0 < receipts[0].file_size <= 16384:
            return [f"Expected exactly one small {TEST_RECEIPT} in the Test ZIP"]
        try:
            receipt = json.loads(bundle.read(receipts[0]))
        except (ValueError, RuntimeError) as error:
            return [f"Invalid Test ZIP manifest: {error}"]
    if (
        not isinstance(receipt, dict)
        or receipt.get("schema_version") != 1
        or receipt.get("split") != "test"
    ):
        return ["The Test ZIP manifest must declare schema_version=1 and split=test"]
    errors = []
    for key in RUN_FIELDS:
        if key not in report or key not in receipt:
            errors.append(f"Missing {key} in Test ZIP manifest or Evaluation JSON")
        elif receipt[key] != report[key]:
            errors.append(
                f"Test ZIP and Evaluation JSON differ on {key}: {receipt[key]} vs {report[key]}"
            )
    run_id = report.get("run_id")
    if not isinstance(run_id, str) or not re.fullmatch(r"[a-f0-9]{32}", run_id):
        errors.append("Invalid submission run ID")
    for key in ("model_sha256", "test_zip_sha256"):
        value = report.get(key)
        if not isinstance(value, str) or not SHA256.fullmatch(value):
            errors.append(f"Invalid {key} in Evaluation JSON")
    if not errors:
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != report["test_zip_sha256"]:
            errors.append("The Test ZIP SHA-256 differs from the Evaluation JSON")
    return errors


def validate_submission(args: argparse.Namespace) -> None:
    if args.degradation_class == "all":
        from .submission_batch import validate_all

        validate_all(args)
        return
    if args.test_manifest is None or args.evaluation_manifest is None:
        raise ValueError(
            "Single-class validation requires --test-manifest and --evaluation-manifest."
        )
    metadata = context(args.track, args.degradation_class)
    test_ids = manifest_ids(read_jsonl(args.test_manifest), "test")
    evaluation_ids = manifest_ids(read_jsonl(args.evaluation_manifest), "evaluation")
    if test_ids & evaluation_ids:
        raise ValueError("Test and Evaluation manifest IDs must be disjoint")
    try:
        audio = audio_errors(args.submission / AUDIO_FILE, test_ids)
    except (BadZipFile, OSError) as error:
        audio = [str(error)]
    try:
        data = json.loads((args.submission / METRICS_FILE).read_text(encoding="utf-8"))
        metrics = metrics_errors(data, evaluation_ids, metadata)
        if isinstance(data, dict):
            metrics.extend(
                link_errors(
                    args.submission / AUDIO_FILE, data, getattr(args, "allow_legacy", False)
                )
            )
    except (BadZipFile, OSError, ValueError) as error:
        metrics = [str(error)]
    print(
        json.dumps(
            {"accepted": not (audio or metrics), "audio_errors": audio, "metrics_errors": metrics},
            indent=2,
        )
    )
    if audio or metrics:
        raise SystemExit(1)


def add_commands(commands: argparse._SubParsersAction) -> None:
    score = commands.add_parser(
        "score-submission", help="Export paired synthetic Evaluation metrics"
    )
    validate = commands.add_parser(
        "validate-submission", help="Check a paired synthetic submission"
    )
    for parser in (score, validate):
        parser.add_argument("--track", choices=TRACKS, required=True)
        parser.add_argument(
            "--degradation-class", help="One Simple class slug, or all for all 19 classes"
        )
        parser.add_argument("--evaluation-manifest", type=Path)
        parser.add_argument(
            "--runs-root", type=Path, help="Class run folders when --degradation-class all"
        )
    for name in ("degraded-root", "clean-root", "output"):
        score.add_argument(f"--{name}", type=Path, required=True)
    score.add_argument("--restored-manifest", type=Path)
    validate.add_argument("--test-manifest", type=Path)
    validate.add_argument("--submission", type=Path, required=True)
    validate.add_argument(
        "--allow-legacy",
        action="store_true",
        help="Allow a historical ZIP and JSON without any run-link metadata",
    )
    score.set_defaults(submission_command=score_submission)
    validate.set_defaults(submission_command=validate_submission)
    from .submission_batch import bundle_command

    bundle = commands.add_parser(
        "bundle-submissions", help="Package class exports in one upload ZIP"
    )
    bundle.add_argument("--track", choices=TRACKS, required=True)
    bundle.add_argument("--degradation-class", default="all", help="One Simple class, or all")
    bundle.add_argument("--submissions-root", type=Path, required=True)
    bundle.add_argument("--output", type=Path, required=True)
    bundle.set_defaults(submission_command=bundle_command)
