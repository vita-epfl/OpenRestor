"""Manifest validation, scoring, aggregation, and no-restoration baseline generation."""

from __future__ import annotations

import json
import shutil
from collections import defaultdict
from importlib import metadata
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

from openrestor.degradations.core import load_yaml, read_jsonl, sha256_file, write_jsonl

from .core import (
    METRIC_DIRECTIONS,
    aae_metrics,
    category_for_row,
    effect_name,
    pairwise_metrics,
    zimtohrli_triplet,
)


def _resolve(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def _audio(
    path: Path, expected_rate: int, expected_channels: int, expected_samples: int, tolerance: int
) -> np.ndarray:
    info = sf.info(path)
    if info.samplerate != expected_rate:
        raise ValueError(f"sample_rate {info.samplerate}, expected {expected_rate}")
    if info.channels != expected_channels:
        raise ValueError(f"channels {info.channels}, expected {expected_channels}")
    audio, _ = sf.read(path, always_2d=True, dtype="float32")
    if not np.isfinite(audio).all():
        raise ValueError("non-finite samples")
    if abs(len(audio) - expected_samples) > tolerance:
        raise ValueError(f"samples {len(audio)}, expected {expected_samples} within {tolerance}")
    if len(audio) != expected_samples:
        audio = (
            audio[:expected_samples]
            if len(audio) > expected_samples
            else np.pad(audio, ((0, expected_samples - len(audio)), (0, 0)))
        )
    return audio


def validate_restored_manifest(
    degraded_manifest: Path,
    restored_manifest: Path,
    restored_root: Path | None = None,
    duration_tolerance_samples: int = 0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    degraded_rows = read_jsonl(degraded_manifest)
    restored_rows = read_jsonl(restored_manifest)
    failures: list[dict[str, Any]] = []
    degraded_by_id = {str(row.get("id")): row for row in degraded_rows}
    if len(degraded_by_id) != len(degraded_rows):
        failures.append(
            {
                "code": "duplicate_degraded_id",
                "message": "The degraded manifest contains duplicate ids",
            }
        )
    restored_by_id: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(restored_rows, start=1):
        item_id, path = row.get("id"), row.get("restored_audio_path")
        if not isinstance(item_id, str) or not item_id or not isinstance(path, str) or not path:
            failures.append(
                {
                    "line": index,
                    "code": "invalid_restored_row",
                    "message": "id and restored_audio_path are required strings",
                }
            )
            continue
        if item_id in restored_by_id:
            failures.append(
                {
                    "line": index,
                    "id": item_id,
                    "code": "duplicate_restored_id",
                    "message": "Duplicate restored id",
                }
            )
            continue
        restored_by_id[item_id] = row
        if item_id not in degraded_by_id:
            failures.append(
                {
                    "line": index,
                    "id": item_id,
                    "code": "unknown_restored_id",
                    "message": "No matching degraded item",
                }
            )
    for item_id in degraded_by_id:
        if item_id not in restored_by_id:
            failures.append(
                {"id": item_id, "code": "missing_restored_id", "message": "No restored output row"}
            )
    root = restored_root or restored_manifest.parent
    validated: list[dict[str, Any]] = []
    for item_id, row in restored_by_id.items():
        if item_id not in degraded_by_id:
            continue
        path = _resolve(root, row["restored_audio_path"])
        if not path.is_file():
            failures.append(
                {"id": item_id, "code": "missing_restored_audio_file", "message": str(path)}
            )
            continue
        degraded = degraded_by_id[item_id]
        try:
            _audio(
                path,
                int(degraded["sample_rate"]),
                int(degraded["channels"]),
                round(float(degraded["duration_seconds"]) * int(degraded["sample_rate"])),
                duration_tolerance_samples,
            )
        except Exception as error:
            failures.append(
                {"id": item_id, "code": "invalid_restored_audio", "message": str(error)}
            )
            continue
        validated.append(
            {"degraded": degraded_by_id[item_id], "restored": row, "restored_file": path}
        )
    return validated, failures


def restoration_metadata(
    validated: list[dict[str, Any]], degraded_root: Path, clean_root: Path
) -> list[dict[str, Any]]:
    """Join participant run fields to trusted clean and degraded provenance."""
    result: list[dict[str, Any]] = []
    for item in validated:
        degraded, restored = item["degraded"], item["restored"]
        result.append(
            {
                "id": degraded["id"],
                "degraded_audio_path": str(_resolve(degraded_root, degraded["degraded_path"])),
                "clean_audio_path": str(_resolve(clean_root, degraded["clean_path"])),
                "degradation_type": effect_name(degraded),
                "source_id": str(
                    degraded.get("clean_id") or degraded.get("source_id") or degraded["id"]
                ),
                "restored_audio_path": str(item["restored_file"]),
                "restored_latent_shape": restored.get("restored_latent_shape"),
                "duration_sec": restored.get("duration_sec"),
                "inference_steps": restored.get("inference_steps"),
                "batch_time_seconds": restored.get("batch_time_seconds"),
                "timestamp": restored.get("timestamp"),
                "dataset": degraded.get("dataset"),
                "split": degraded.get("split"),
                "severity": degraded.get("severity"),
                "degradation_recipe_id": degraded.get("degradation_recipe_id"),
                "degradation_tracking": degraded.get("degradation_tracking"),
            }
        )
    return result


def _score_failures(output_dir: Path, failures: list[dict[str, Any]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "failures.json").write_text(
        json.dumps({"failures": failures}, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def score(
    degraded_manifest: Path,
    degraded_root: Path,
    clean_root: Path,
    restored_manifest: Path,
    config_path: Path,
    output_dir: Path,
    submission_id: str | None = None,
) -> dict[str, Any]:
    config = load_yaml(config_path)
    if submission_id:
        config = {**config, "submission_id": submission_id}
    tolerance = int(config["validation"]["duration_tolerance_samples"])
    directions = _metric_directions(config)
    validated, failures = validate_restored_manifest(
        degraded_manifest, restored_manifest, duration_tolerance_samples=tolerance
    )
    item_rows: list[dict[str, Any]] = []
    for item in validated:
        row, restored_file = item["degraded"], item["restored_file"]
        item_id = row["id"]
        try:
            sample_rate = int(row["sample_rate"])
            channels = int(row["channels"])
            expected_samples = round(float(row["duration_seconds"]) * sample_rate)
            clean = _audio(
                _resolve(clean_root, row["clean_path"]),
                sample_rate,
                channels,
                expected_samples,
                tolerance,
            )
            degraded = _audio(
                _resolve(degraded_root, row["degraded_path"]),
                sample_rate,
                channels,
                expected_samples,
                tolerance,
            )
            restored = _audio(restored_file, sample_rate, channels, expected_samples, tolerance)
            # New fidelity metrics use the actual input rate; retain the existing
            # configuration semantics of all legacy core metrics.
            item_config = {**config}
            if config.get("zimtohrli", {}).get("enabled", False):
                # Apply a *single* level factor to all three signals; computing
                # a separate factor per pair would confound restoration gain.
                deg_zim, rest_zim, zim_scale = zimtohrli_triplet(
                    clean,
                    degraded,
                    restored,
                    sample_rate,
                    config.get("zimtohrli", {}).get("level_handling", "common_peak"),
                    config.get("zimtohrli", {}).get("fixed_gain"),
                )
                item_config["zimtohrli"] = {"enabled": False}
            degraded_metrics = pairwise_metrics(
                clean, degraded, item_config, input_sample_rate=sample_rate
            )
            restored_metrics = pairwise_metrics(
                clean, restored, item_config, input_sample_rate=sample_rate
            )
            if config.get("zimtohrli", {}).get("enabled", False):
                degraded_metrics["zimtohrli"], restored_metrics["zimtohrli"] = deg_zim, rest_zim
            metrics = {
                name: {
                    "degraded": degraded_metrics[name],
                    "restored": restored_metrics[name],
                    "improvement": (degraded_metrics[name] - restored_metrics[name])
                    if direction == "lower"
                    else (restored_metrics[name] - degraded_metrics[name]),
                }
                for name, direction in directions.items()
            }
            if "rmmsnr_db" in metrics:
                metrics["rmmsnr_db"]["restoration_gain"] = metrics["rmmsnr_db"]["improvement"]
                for state, values in (
                    ("degraded", degraded_metrics),
                    ("restored", restored_metrics),
                ):
                    metrics["rmmsnr_db"][f"{state}_linear_error"] = values["rmmsnr_linear_error"]
                    metrics["rmmsnr_db"][f"{state}_applied_gain"] = values["rmmsnr_applied_gain"]
            if "zimtohrli" in metrics:
                metrics["zimtohrli"]["restoration_gain"] = metrics["zimtohrli"]["improvement"]
                metrics["zimtohrli"]["applied_scale"] = zim_scale
            category = category_for_row(row)
            item_rows.append(
                {
                    "id": item_id,
                    "restored_audio_path": str(restored_file),
                    "split": row.get("split"),
                    "dataset": row.get("dataset"),
                    "severity": row.get("severity"),
                    "sample_rate": sample_rate,
                    "degradation_recipe_id": row.get("degradation_recipe_id"),
                    "effect": effect_name(row),
                    "category": category,
                    "metrics": metrics,
                    "aae": aae_metrics(clean, degraded, restored, category, sample_rate),
                }
            )
        except Exception as error:
            failures.append({"id": item_id, "code": "invalid_audio", "message": str(error)})
    _score_failures(output_dir, failures)
    if failures:
        raise ValueError(
            f"Scoring rejected {len(failures)} manifest/audio failures; see "
            f"{output_dir / 'failures.json'}"
        )
    if not item_rows:
        raise ValueError("Scoring requires at least one validated item")
    write_jsonl(output_dir / "per_item_scores.jsonl", item_rows)
    write_jsonl(
        output_dir / "restoration_metadata.jsonl",
        restoration_metadata(validated, degraded_root, clean_root),
    )
    report = _report(config, item_rows, output_dir, config_sha256=sha256_file(config_path))
    (output_dir / "scores.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    _write_markdown(report, output_dir / "report.md")
    return report


def _metric_directions(config: dict[str, Any]) -> dict[str, str]:
    directions = dict(METRIC_DIRECTIONS)
    if config.get("zimtohrli", {}).get("enabled", False):
        directions["zimtohrli"] = "lower"
    if config.get("rmmsnr", {}).get("enabled", False):
        directions["rmmsnr_db"] = "higher"
    if config.get("mmsnr", {}).get("enabled", False):
        directions["mmsnr_db"] = "higher"
    return directions


def _metric_summary(rows: list[dict[str, Any]], directions: dict[str, str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for name, direction in directions.items():
        result[name] = {"direction": direction}
        for state in ("degraded", "restored", "improvement"):
            result[name][state] = float(np.mean([row["metrics"][name][state] for row in rows]))
        if name in ("rmmsnr_db", "zimtohrli"):
            result[name]["restoration_gain"] = result[name]["improvement"]
        if name == "rmmsnr_db":
            for state in ("degraded", "restored"):
                key = f"{state}_linear_error"
                result[name][key] = float(np.mean([row["metrics"][name][key] for row in rows]))
    result["aae"] = {
        key: float(np.mean([row["aae"][key] for row in rows]))
        for key in ("degraded", "restored", "reduction")
    }
    return result


def _group(rows: list[dict[str, Any]], field: str, directions: dict[str, str]) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[str(row[field])].append(row)
    return {
        name: {"items": len(group), "metrics": _metric_summary(group, directions)}
        for name, group in sorted(groups.items())
    }


def _macro(grouped: dict[str, Any], directions: dict[str, str]) -> dict[str, Any]:
    """Equal weight per observed group, independent of each group's size."""
    summaries = [group["metrics"] for group in grouped.values()]
    result = {}
    for name, direction in directions.items():
        keys = ["degraded", "restored", "improvement"]
        if name in ("rmmsnr_db", "zimtohrli"):
            keys.append("restoration_gain")
        if name == "rmmsnr_db":
            keys += ["degraded_linear_error", "restored_linear_error"]
        result[name] = {
            "direction": direction,
            **{key: float(np.mean([summary[name][key] for summary in summaries])) for key in keys},
        }
    result["aae"] = {
        key: float(np.mean([s["aae"][key] for s in summaries]))
        for key in ("degraded", "restored", "reduction")
    }
    return result


def _report(
    config: dict[str, Any],
    rows: list[dict[str, Any]],
    output_dir: Path,
    config_sha256: str | None = None,
) -> dict[str, Any]:
    directions = _metric_directions(config)
    by_effect = _group(rows, "effect", directions)
    by_severity = _group(rows, "severity", directions)
    definitions: dict[str, dict[str, Any]] = {
        name: {"direction": direction} for name, direction in directions.items()
    }
    definitions["si_sdr_db"].update(version="openrestor-si-sdr-1.0.0", channel_handling="flatten")
    definitions["mrstft"].update(
        version="openrestor-complex-mrstft-1.0.0",
        channel_handling="mono_mean",
        resolutions=config["analysis"]["mrstft_resolutions"],
    )
    if "rmmsnr_db" in directions:
        from dataclasses import asdict

        from .spectral_fidelity import RMMSNR_VERSION, rmmsnr_config

        definitions["rmmsnr_db"].update(
            version=RMMSNR_VERSION, parameters=asdict(rmmsnr_config(config["rmmsnr"]))
        )
    if "mmsnr_db" in directions:
        from .spectral_fidelity import MMSNR_VERSION

        definitions["mmsnr_db"].update(version=MMSNR_VERSION, analysis_rate_hz=48000)
    if "zimtohrli" in directions:
        definitions["zimtohrli"].update(
            version="openrestor-zimtohrli-1.0.0",
            recommended_backend_commit="bca3c9cdaa505b2c1c2c4ef083c514db9f5f1d94",
            analysis_rate_hz=48000,
            channel_reduction="mean",
            level_handling=config.get("zimtohrli", {}).get("level_handling", "common_peak"),
            fixed_gain=config.get("zimtohrli", {}).get("fixed_gain"),
        )
    packages = ("numpy", "scipy", "librosa", "torch", "torchaudio", "pyohrli")
    versions: dict[str, str | None] = {}
    for name in packages:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    if "zimtohrli" in directions:
        raw = metadata.distribution("pyohrli").read_text("direct_url.json")
        if raw:
            definitions["zimtohrli"]["backend_provenance"] = json.loads(raw)
    overall = _metric_summary(rows, directions)
    macro_effect = _macro(by_effect, directions)
    macro_severity = _macro(by_severity, directions)
    primary = [name for name in ("rmmsnr_db", "zimtohrli") if name in directions]
    return {
        "benchmark_version": str(config["benchmark_version"]),
        "submission_id": str(config["submission_id"]),
        "metric_pack": str(config["metric_pack"]),
        "ranking": "diagnostic_only_no_aggregate",
        "items": {"scored": len(rows), "failures": 0},
        "metric_definitions": definitions,
        "configuration_sha256": config_sha256,
        "package_versions": versions,
        "input_sample_rates_hz": sorted({row["sample_rate"] for row in rows}),
        "primary_metrics": primary,
        "secondary_metrics": [
            name for name in ("mmsnr_db", "si_sdr_db", "mrstft") if name in directions
        ],
        "primary_summary": {name: overall[name] for name in primary},
        "overall": overall,
        "by_category": _group(rows, "category", directions),
        "by_effect": by_effect,
        "by_degradation_class": _group(rows, "degradation_recipe_id", directions),
        "by_severity": by_severity,
        "by_effect_and_severity": {
            effect: _group(
                [row for row in rows if str(row["effect"]) == effect], "severity", directions
            )
            for effect in by_effect
        },
        "macro_by_effect": macro_effect,
        "macro_by_severity": macro_severity,
        "by_split": _group(rows, "split", directions),
        "by_dataset": _group(rows, "dataset", directions),
        "artifacts": {
            "per_item_scores": "per_item_scores.jsonl",
            "restoration_metadata": "restoration_metadata.jsonl",
            "report": "report.md",
            "failures": "failures.json",
        },
        "deferred_metric_pack": ["CLAP", "PANNS", "FAD", "FAD_LAION", "Audiobox"],
    }


def _write_markdown(report: dict[str, Any], path: Path) -> None:
    lines = [
        "# OpenRestor Metric Report",
        "",
        "The principal metrics are reported separately; "
        "no composite score or automatic rank is defined.",
        "",
        "Lower is better for distances/errors; higher is better for SNR, SI-SDR, SI-SNR, and SSIM. "
        "`improvement` is always positive when restoration improves over degraded audio.",
        "",
        f"Scored items: {report['items']['scored']}",
        "",
    ]

    def main_row(label: str, summary: dict[str, Any]) -> str:
        r, z = summary.get("rmmsnr_db"), summary.get("zimtohrli")

        def fmt(value: float | None) -> str:
            return "—" if value is None else f"{value:.4f}"

        return (
            f"| {label} | {fmt(r['restored'] if r else None)} | "
            f"{fmt(r['improvement'] if r else None)} | {fmt(z['restored'] if z else None)} | "
            f"{fmt(z['improvement'] if z else None)} |"
        )

    if report["primary_metrics"]:
        lines.extend(
            [
                "## Principal metrics",
                "",
                "RMMSNR and ΔRMMSNR are in dB, higher is better. "
                "Zimtohrli is a distance, lower is better; ΔZimtohrli is degraded distance "
                "minus restored distance, so positive means improvement.",
                "",
                "| Aggregation | RMMSNR restored | ΔRMMSNR | Zimtohrli restored | ΔZimtohrli |",
                "| --- | ---: | ---: | ---: | ---: |",
                main_row("Item-weighted", report["overall"]),
                main_row("Macro by degradation", report["macro_by_effect"]),
                main_row("Macro by severity", report["macro_by_severity"]),
                "",
                "Macro averages weight each observed group equally. "
                "Linear RMMSNR errors are in the JSON outputs.",
                "",
                "## Per-degradation and severity",
                "",
                "| Aggregation | RMMSNR restored | ΔRMMSNR | Zimtohrli restored | ΔZimtohrli |",
                "| --- | ---: | ---: | ---: | ---: |",
            ]
        )
        for effect, data in report["by_effect"].items():
            lines.append(main_row(f"{effect} (n={data['items']})", data["metrics"]))
            for severity, subgroup in report["by_effect_and_severity"][effect].items():
                lines.append(
                    main_row(f"{effect} / {severity} (n={subgroup['items']})", subgroup["metrics"])
                )
        for severity, data in report["by_severity"].items():
            lines.append(main_row(f"Severity {severity} (n={data['items']})", data["metrics"]))
    lines.extend(
        [
            "",
            "## Secondary comparison baselines",
            "",
            "| Metric | Degraded | Restored | Improvement |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for name in report["secondary_metrics"]:
        data = report["overall"][name]
        lines.append(
            f"| {name} | {data['degraded']:.4f} | {data['restored']:.4f} | "
            f"{data['improvement']:.4f} |"
        )
    lines.extend(
        [
            "",
            "## Category Summary",
            "",
            "| Category | Items | L1 restored | SNR restored | LSD restored | AAE reduction |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for category, data in report["by_category"].items():
        metrics = data["metrics"]
        lines.append(
            f"| {category} | {data['items']} | {metrics['l1']['restored']:.6f} | "
            f"{metrics['snr_db']['restored']:.3f} | {metrics['lsd_db']['restored']:.3f} | "
            f"{metrics['aae']['reduction']:.3f} |"
        )
    if "zimtohrli" in report["overall"]:
        metric = report["overall"]["zimtohrli"]
        lines.extend(
            [
                "",
                "## Zimtohrli",
                "",
                "Lower distance is better; positive improvement means closer to the clean "
                "reference.",
                "",
                f"Degraded: {metric['degraded']:.6f}; restored: {metric['restored']:.6f}; "
                f"improvement: {metric['improvement']:.6f}.",
            ]
        )
    reverb_categories = {"reverb", "distant_mic_capture", "reverb_room"}
    reverb_rows = [
        (category, data)
        for category, data in report["by_category"].items()
        if category in reverb_categories
    ]
    if reverb_rows:
        lines.extend(
            [
                "",
                "## Reverb And Distant-Capture Diagnostics",
                "",
                "`rt60_s`, `drr_db`, and `late_tail_db` are residual "
                "clean-to-evaluated transfer diagnostics; they are most meaningful "
                "for room-response degradations.",
                "",
                "| Category | Items | RT60 restored (s) | DRR "
                "restored (dB) | Late tail restored (dB) |",
                "| --- | ---: | ---: | ---: | ---: |",
            ]
        )
        for category, data in reverb_rows:
            metrics = data["metrics"]
            lines.append(
                f"| {category} | {data['items']} | {metrics['rt60_s']['restored']:.3f} "
                f"| {metrics['drr_db']['restored']:.3f} | "
                f"{metrics['late_tail_db']['restored']:.3f} |"
            )
    lines.extend(
        ["", "## Effect Summary", "", "| Effect | Items | AAE reduction |", "| --- | ---: | ---: |"]
    )
    for effect, data in report["by_effect"].items():
        lines.append(f"| {effect} | {data['items']} | {data['metrics']['aae']['reduction']:.3f} |")
    lines.extend(
        [
            "",
            "## Degradation Class Summary",
            "",
            "| Class | Items | AAE reduction |",
            "| --- | ---: | ---: |",
        ]
    )
    for name, data in report["by_degradation_class"].items():
        lines.append(f"| {name} | {data['items']} | {data['metrics']['aae']['reduction']:.3f} |")
    lines.extend(
        [
            "",
            "Learned embedding, distributional, and aesthetic metrics are deferred "
            "to the optional GPU metric pack.",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def no_restoration(
    degraded_manifest: Path, degraded_root: Path, output_root: Path, output_manifest: Path
) -> list[dict[str, Any]]:
    rows = read_jsonl(degraded_manifest)
    output_manifest.parent.mkdir(parents=True, exist_ok=True)
    result: list[dict[str, Any]] = []
    for row in rows:
        source = _resolve(degraded_root, row["degraded_path"])
        target = output_root / f"{row['id']}.wav"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        result.append(
            {
                "id": row["id"],
                "restored_audio_path": target.relative_to(output_manifest.parent).as_posix(),
                "restored_latent_shape": None,
                "duration_sec": float(row["duration_seconds"]),
                "inference_steps": None,
                "batch_time_seconds": None,
                "timestamp": None,
                "restored_audio_sha256": sha256_file(target),
            }
        )
    write_jsonl(output_manifest, result)
    return result
