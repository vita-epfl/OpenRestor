"""Score and package Synthetic Simple class exports without mixing their IDs."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from .submission import (
    AUDIO_FILE,
    COUNTS,
    ITEM_ID,
    METRICS_FILE,
    RUN_FIELDS,
    SIMPLE_CLASSES,
    TEST_RECEIPT,
    context,
    link_errors,
    metrics_errors,
    score_submission,
    validate_submission,
)


def selected_classes(track: str, scope: str) -> tuple[str, ...]:
    if not track.startswith("simple-"):
        raise ValueError("Class batches apply to Synthetic Simple. Multiple Blind has one export.")
    if scope == "all":
        return SIMPLE_CLASSES
    if scope not in SIMPLE_CLASSES:
        raise ValueError(f"Unknown degradation class: {scope}")
    return (scope,)


def export_folder(root: Path, scope: str) -> Path:
    folder = root / scope
    if (folder / "upload").is_dir():
        return folder / "upload"
    return folder


def bundle_command(args: argparse.Namespace) -> None:
    bundle_submissions(args.submissions_root, args.output, args.track, args.degradation_class)


def bundle_submissions(root: Path, output: Path, track: str, scope: str = "all") -> None:
    """Write a portable ZIP after validating every selected report and run link."""
    classes = selected_classes(track, scope)
    exports = []
    evaluation_ids = None
    model_hashes = set()
    runs = set()
    test_ids = None
    for cls in classes:
        folder = export_folder(root, cls)
        report = json.loads((folder / METRICS_FILE).read_text(encoding="utf-8"))
        if not isinstance(report, dict) or not isinstance(report.get("items"), list):
            raise ValueError(f"{cls}: invalid Evaluation report.")
        if any(
            not isinstance(item, dict)
            or not isinstance(item.get("id"), str)
            or not ITEM_ID.fullmatch(item["id"])
            for item in report["items"]
        ):
            raise ValueError(f"{cls}: invalid Evaluation IDs.")
        ids = {item["id"] for item in report["items"]}
        errors = metrics_errors(report, ids, context(track, cls))
        if len(ids) != COUNTS["evaluation"]:
            errors.append("Each export requires full Evaluation coverage.")
        if evaluation_ids is not None and ids != evaluation_ids:
            errors.append("All classes must cover the same Evaluation IDs.")
        evaluation_ids = ids
        errors.extend(link_errors(folder / AUDIO_FILE, report))
        with ZipFile(folder / AUDIO_FILE) as archive:
            names = archive.namelist()
            current_test_ids = {name.removesuffix(".wav") for name in names if name != TEST_RECEIPT}
            if (
                len(names) != COUNTS["test"] + 1
                or len(set(names)) != len(names)
                or TEST_RECEIPT not in names
                or any(
                    not name.endswith(".wav") or not ITEM_ID.fullmatch(name[:-4])
                    for name in names
                    if name != TEST_RECEIPT
                )
            ):
                errors.append("Each Test ZIP must contain 100 top-level WAVs and its run manifest.")
            if test_ids is not None and current_test_ids != test_ids:
                errors.append("All classes must cover the same Test IDs.")
            if ids & current_test_ids:
                errors.append("Test and Evaluation IDs must be disjoint.")
            test_ids = current_test_ids
        if errors:
            raise ValueError(f"{cls}: " + "; ".join(errors))
        if report["run_id"] in runs:
            errors.append("Every class export needs its own run ID.")
        runs.add(report["run_id"])
        model_hashes.add(report["model_sha256"])
        if errors:
            raise ValueError(f"{cls}: " + "; ".join(errors))
        exports.append((cls, folder, report))
    if track == "simple-blind" and len(model_hashes) != 1:
        raise ValueError("Simple Blind requires the same model fingerprint for every class.")
    output.parent.mkdir(parents=True, exist_ok=True)
    lock = output.with_name(output.name + ".lock")
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise ValueError(f"A package operation already uses {output}.") from error
    try:
        if output.exists():
            raise FileExistsError(f"{output} already exists. Choose a new output path.")
        with TemporaryDirectory(prefix=".submission-bundle-", dir=output.parent) as temporary:
            staged = Path(temporary) / output.name
            manifest = {
                "schema_version": 1,
                "track": track,
                "scope": scope,
                "classes": [cls for cls, _, _ in exports],
                "data_release": exports[0][2]["data_release"],
                "format": "openrestor-class-exports-v1",
            }
            with ZipFile(staged, "w", allowZip64=True) as archive:
                archive.writestr("submission_bundle.json", json.dumps(manifest, indent=2) + "\n")
                for cls, folder, _ in exports:
                    # Store inner ZIPs so the browser can read them as disk-backed slices.
                    archive.write(
                        folder / AUDIO_FILE, f"{cls}/{AUDIO_FILE}", compress_type=ZIP_STORED
                    )
                    archive.write(
                        folder / METRICS_FILE, f"{cls}/{METRICS_FILE}", compress_type=ZIP_DEFLATED
                    )
            staged.rename(output)
    finally:
        lock.rmdir()
    print(f"Upload package ({len(classes)} classes): {output}")


def batch_runs(args: argparse.Namespace) -> list[tuple[str, Path]]:
    classes = selected_classes(args.track, "all")
    root = getattr(args, "runs_root", None)
    if root is None:
        raise ValueError("All-class scoring requires --runs-root with one folder per class.")
    runs = [(cls, root / cls) for cls in classes]
    for cls, folder in runs:
        required = (
            folder / "evaluation/scoring_inputs.jsonl",
            folder / "evaluation/restoration_outputs.jsonl",
        )
        for path in required:
            if not path.is_file():
                raise FileNotFoundError(f"Missing {cls} input: {path}")
    return runs


@contextmanager
def scoring_output(output: Path):
    output.parent.mkdir(parents=True, exist_ok=True)
    lock = output.with_name(output.name + ".lock")
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise ValueError(f"An all-class scoring run already uses {output}.") from error
    try:
        if output.exists():
            raise FileExistsError(f"{output} already exists. Choose a new output directory.")
        yield
    finally:
        lock.rmdir()


def score_all(args: argparse.Namespace) -> None:
    runs = batch_runs(args)
    output = args.output
    with (
        scoring_output(output),
        TemporaryDirectory(prefix=".all-class-scores-", dir=output.parent) as temporary,
    ):
        staging = Path(temporary)
        have_test = [(folder / "upload" / AUDIO_FILE).is_file() for _, folder in runs]
        if any(have_test) and not all(have_test):
            raise ValueError("Provide a Test export for every class, or score Evaluation alone.")
        for cls, folder in runs:
            evaluation = folder / "evaluation"
            context_path = evaluation / "scoring_context.json"
            roots = json.loads(context_path.read_text()) if context_path.is_file() else {}
            for key, expected in (("track", args.track), ("degradation_class", cls)):
                if key in roots and roots[key] != expected:
                    raise ValueError(f"{cls}: scoring context differs on {key}.")
            child = argparse.Namespace(
                **{
                    **vars(args),
                    "degradation_class": cls,
                    "evaluation_manifest": evaluation / "scoring_inputs.jsonl",
                    "restored_manifest": evaluation / "restoration_outputs.jsonl",
                    "degraded_root": Path(roots.get("degraded_root", args.degraded_root)),
                    "clean_root": Path(roots.get("clean_root", args.clean_root)),
                    "output": staging / cls,
                }
            )
            score_submission(child)
            if all(have_test):
                shutil.copyfile(folder / "upload" / AUDIO_FILE, child.output / AUDIO_FILE)
                with ZipFile(child.output / AUDIO_FILE) as archive:
                    receipt = json.loads(archive.read(TEST_RECEIPT))
                report_path = child.output / METRICS_FILE
                report = json.loads(report_path.read_text())
                for key in ("track", "degradation_class", "data_release"):
                    if report[key] != receipt[key]:
                        raise ValueError(f"{cls}: the Test receipt differs on {key}.")
                report.update({key: receipt[key] for key in RUN_FIELDS})
                with (child.output / AUDIO_FILE).open("rb") as stream:
                    report["test_zip_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
                report_path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
        if all(have_test):
            bundle_submissions(staging, staging / "submission.zip", args.track)
        staging.rename(output)
    print(f"All-class results: {output}")


def validate_all(args: argparse.Namespace) -> None:
    for cls, folder in batch_runs(args):
        validate_submission(
            argparse.Namespace(
                **{
                    **vars(args),
                    "degradation_class": cls,
                    "test_manifest": folder / "test/inference_inputs.jsonl",
                    "evaluation_manifest": folder / "evaluation/scoring_inputs.jsonl",
                    "submission": export_folder(args.submission, cls),
                }
            )
        )
