import argparse
import hashlib
import json
from pathlib import Path
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import pytest

from openrestor.metrics import submission, submission_batch as batch


TEST_ID = "item-" + "1" * 24
EVALUATION_ID = "item-" + "2" * 24


def export(root, cls, index=1, model="a" * 64, track="simple-blind"):
    folder = root / cls / "upload"
    folder.mkdir(parents=True)
    run = dict(track=track, degradation_class=cls, data_release=submission.RELEASE,
               run_id=f"{index:032x}", model_sha256=model)
    with ZipFile(folder / submission.AUDIO_FILE, "w", ZIP_DEFLATED) as archive:
        archive.writestr(submission.TEST_RECEIPT, json.dumps({**run, "schema_version": 1, "split": "test"}))
        archive.writestr(TEST_ID + ".wav", b"test audio")
    metrics = {name: dict(degraded=1.0, restored=2.0) for name in submission.METRICS}
    report = {**submission.context(track, cls), **run, "scorer_version": "test",
              "scored_count": 1, "items": [dict(id=EVALUATION_ID, metrics=metrics)], "mean": metrics,
              "test_zip_sha256": hashlib.sha256((folder / submission.AUDIO_FILE).read_bytes()).hexdigest()}
    (folder / submission.METRICS_FILE).write_text(json.dumps(report))
    return folder


@pytest.fixture
def small_release():
    with patch.dict(submission.COUNTS, test=1, evaluation=1):
        yield


def test_single_and_all_packages_keep_linked_pairs(tmp_path, small_release):
    for index, cls in enumerate(submission.SIMPLE_CLASSES, 1):
        export(tmp_path, cls, index)
    single = tmp_path / "noise.zip"
    batch.bundle_submissions(tmp_path, single, "simple-blind", "noise")
    with ZipFile(single) as archive:
        assert set(archive.namelist()) == {
            "submission_bundle.json", "noise/restored_test.zip", "noise/evaluation_metrics.json",
        }
    all_classes = tmp_path / "all.zip"
    batch.bundle_submissions(tmp_path, all_classes, "simple-blind")
    with ZipFile(all_classes) as archive:
        assert len(archive.namelist()) == 39
        assert all(info.compress_type == ZIP_STORED for info in archive.infolist()
                   if info.filename.endswith(".zip"))
    with pytest.raises(FileExistsError):
        batch.bundle_submissions(tmp_path, all_classes, "simple-blind")


def test_package_rejects_partial_coverage_and_mixed_blind_models(tmp_path, small_release):
    for index, cls in enumerate(submission.SIMPLE_CLASSES, 1):
        export(tmp_path, cls, index, model=("b" if cls == "hum" else "a") * 64)
    with pytest.raises(ValueError, match="same model fingerprint"):
        batch.bundle_submissions(tmp_path, tmp_path / "bad.zip", "simple-blind")
    assert not (tmp_path / "bad.zip").exists()
    folder = tmp_path / "noise" / "upload"
    report = json.loads((folder / submission.METRICS_FILE).read_text())
    report["items"] = []
    (folder / submission.METRICS_FILE).write_text(json.dumps(report))
    with pytest.raises(ValueError, match="coverage"):
        batch.bundle_submissions(tmp_path, tmp_path / "pilot.zip", "simple-blind", "noise")


def test_all_scoring_preflights_inputs_then_scores_each_class(tmp_path, small_release):
    runs = tmp_path / "runs"
    for cls in submission.SIMPLE_CLASSES:
        evaluation = runs / cls / "evaluation"
        evaluation.mkdir(parents=True)
        (evaluation / "scoring_inputs.jsonl").write_text("{}\n")
        (evaluation / "restoration_outputs.jsonl").write_text("{}\n")
        (evaluation / "scoring_context.json").write_text(json.dumps({
            "track": "simple-blind", "degradation_class": cls, "degraded_root": str(evaluation),
        }))
    output = tmp_path / "scores"
    args = argparse.Namespace(track="simple-blind", degradation_class="all", runs_root=runs,
                              degraded_root=tmp_path, clean_root=tmp_path, output=output)
    observed = []
    def score(child):
        observed.append(child.degradation_class)
        assert child.degraded_root == runs / child.degradation_class / "evaluation"
        child.output.mkdir(parents=True)
        (child.output / submission.METRICS_FILE).write_text("{}")
    missing = runs / "hum/evaluation/restoration_outputs.jsonl"
    missing.unlink()
    with patch.object(batch, "score_submission", side_effect=score):
        with pytest.raises(FileNotFoundError):
            submission.score_submission(args)
        assert not observed
        missing.write_text("{}\n")
        submission.score_submission(args)
    assert observed == list(submission.SIMPLE_CLASSES)
    assert len(list(output.glob("*/evaluation_metrics.json"))) == 19
    assert not (output / "submission.zip").exists()


def test_all_scope_rejects_multiple_and_unknown_class():
    with pytest.raises(ValueError, match="Synthetic Simple"):
        batch.selected_classes("multiple-blind", "all")
    with pytest.raises(ValueError, match="Unknown"):
        batch.selected_classes("simple-blind", "made-up")
