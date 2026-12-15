"""Exercise the paired scorer export and upload validation on a small release fixture."""

import io
import json
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
import soundfile as sf

from openrestor.metrics import submission

TEST_ID = "item-" + "1" * 24
EVALUATION_ID = "item-" + "2" * 24
AUDIO_FORMAT = {"sample_rate": 44100, "channels": 2, "duration_seconds": 30}


def jsonl(path: Path, row: dict) -> Path:
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    return path


def test_export_and_preflight(tmp_path: Path, capsys):
    audio = np.zeros((1323000, 2), dtype=np.float32)
    audio[::32] = 0.05
    wav = tmp_path / "reference.wav"
    sf.write(wav, audio, 44100, subtype="PCM_24")
    evaluation = jsonl(
        tmp_path / "evaluation.jsonl",
        {
            "id": EVALUATION_ID,
            "split": "evaluation",
            "degraded_path": wav.name,
            "clean_path": wav.name,
            **AUDIO_FORMAT,
        },
    )
    restored = jsonl(
        tmp_path / "restored.jsonl", {"id": EVALUATION_ID, "restored_audio_path": wav.name}
    )
    test = jsonl(tmp_path / "test.jsonl", {"id": TEST_ID, **AUDIO_FORMAT})
    args = Namespace(
        track="multiple-blind",
        degradation_class=None,
        evaluation_manifest=evaluation,
        test_manifest=test,
        restored_manifest=restored,
        degraded_root=tmp_path,
        clean_root=tmp_path,
        output=tmp_path,
        submission=tmp_path,
    )
    with patch.dict(submission.COUNTS, {"test": 1, "evaluation": 1}):
        submission.score_submission(args)
        with ZipFile(tmp_path / submission.AUDIO_FILE, "w") as bundle:
            bundle.write(wav, f"{TEST_ID}.wav")
        submission.validate_submission(args)

    assert json.loads(capsys.readouterr().out)["accepted"]
    data = json.loads((tmp_path / submission.METRICS_FILE).read_text())
    assert data["items"][0]["id"] == EVALUATION_ID
    assert data["mean"]["log_mel"] == {"degraded": 0.0, "restored": 0.0}

    metadata = submission.context("multiple-blind", None)
    assert submission.metrics_errors(data, {EVALUATION_ID}, metadata) == []
    data["items"][0]["metrics"]["si_sdr_db"]["restored"] = float("nan")
    assert "Missing, unsupported or non-finite metric values" in submission.metrics_errors(
        data, {EVALUATION_ID}, metadata
    )
    data["items"] = []
    assert "Evaluation coverage: 0 of 1" in submission.metrics_errors(
        data, {EVALUATION_ID}, metadata
    )


def test_zip_rejects_wrong_format_and_ids(tmp_path: Path):
    invalid = io.BytesIO()
    sf.write(invalid, np.zeros((1323000, 2)), 48000, format="WAV", subtype="PCM_24")
    path = tmp_path / submission.AUDIO_FILE
    with ZipFile(path, "w") as bundle:
        bundle.writestr(f"{TEST_ID}.wav", invalid.getvalue())
        bundle.writestr("unknown.wav", b"unexpected")
    errors = submission.audio_errors(path, {TEST_ID, EVALUATION_ID})
    assert len(errors) == 3
    assert any(error.startswith("Invalid Test WAV") for error in errors)
    assert any(error.startswith("Missing Test WAV") for error in errors)
    assert any(error.startswith("Unexpected Test WAV") for error in errors)
