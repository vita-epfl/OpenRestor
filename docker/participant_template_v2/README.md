# OpenRestor audio restoration template

This starter project implements the planned OpenRestor container interface. The included model is an **identity baseline**: it copies each degraded input to the output and does not restore audio. Replace `model.restore` and bundle your weights before submitting a trained model.

## Input and output contract

Each input manifest row supplies `id`, `degraded_path`, `sample_rate`, `channels`, and `duration_seconds`. The entry point reads one 44.1 kHz stereo WAV per row and preserves its duration (30 seconds for the paired synthetic track; a real-audio test track may use another duration). It writes one WAV and one `restoration_outputs.jsonl` row with the same ID. It reads the four organizer environment variables `OPENRESTORE_INPUT_MANIFEST`, `OPENRESTORE_INPUT_ROOT`, `OPENRESTORE_OUTPUT_ROOT`, and `OPENRESTORE_OUTPUT_MANIFEST`. Relative `degraded_path` values resolve under the input root. The output manifest uses paths relative to itself.

Set `OPENRESTORE_DATASET` to exactly one of `synthetic_simple`, `blind_synthetic`, or `blind_real` for each run. For Synthetic Simple set `OPENRESTORE_DEGRADATION_ACCESS` to `informed` or `blind`. Informed rows include `degradation_class`, for example `lowpass`; register callables in `MODEL_BY_DEGRADATION` for routing. Blind rows contain no class and must use the general model path. The organizer must generate a filtered manifest; the template is not a security boundary. For blind datasets, the runner must supply a manifest without degradation labels or revealing paths, and the system must decide how to process each item without a label. The template fails if blind metadata contains known revealing fields. The organizer-side allowlisted manifest builder is the security boundary; stripping fields in this template alone is not sufficient.

One submission selects one dataset. An informed Synthetic Simple submission may declare full coverage or a strict subset of classes; blind Synthetic Simple submissions require full coverage. Informed and blind results must be reported separately; a partial submission is reported only for its declared classes and cannot be ranked as full coverage. Blind submissions require full dataset coverage. Each track has a planned corresponding organizer-only hidden evaluation set; the same track submission is used. The web upload, runner enforcement, reporting and leaderboard are not implemented by this template.

The organizer does not mount clean references in the submission container. The published degradation metadata may guide training, but inference must handle the fields present in the supplied manifest. Do not expect hidden labels or reference audio.

## Local interface test

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
OPENRESTORE_DATASET=synthetic_simple OPENRESTORE_DEGRADATION_ACCESS=informed \
OPENRESTORE_INPUT_MANIFEST=/path/to/degraded/index.jsonl \
OPENRESTORE_INPUT_ROOT=/path/to/degraded/audio \
OPENRESTORE_OUTPUT_ROOT=outputs/audio \
OPENRESTORE_OUTPUT_MANIFEST=outputs/restoration_outputs.jsonl \
.venv/bin/python run_inference.py
```

Validate with the OpenRestor scorer when it is available:

```bash
openrestor-score validate-restored \
  --degraded-manifest /path/to/degraded/index.jsonl \
  --restored-manifest outputs/restoration_outputs.jsonl
```

## Container

```bash
docker build -t openrestor-template:local .
docker run --rm --network none -e OPENRESTORE_DATASET=synthetic_simple -e OPENRESTORE_DEGRADATION_ACCESS=informed \
  -v /path/to/degraded:/input/degraded:ro \
  -v "$PWD/outputs:/output" \
  openrestor-template:local
```

For the future official track, submit an immutable image digest, build recipe, model weights, and an inference command. The OpenRestor release and submission terms are still being finalized. See the project [guide](https://github.com/vita-epfl/OpenRestor/blob/main/docs/openrestor_guide.md) for the current contract.
