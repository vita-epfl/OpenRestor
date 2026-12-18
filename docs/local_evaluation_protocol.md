# OpenRestor local evaluation protocol

Participants run their models and compute metrics locally. The working downloads and the planned submission service are described separately below.

## Datasets and tracks

| Dataset | Tracks | Train | Validation | Test | Evaluation |
| --- | --- | ---: | ---: | ---: | ---: |
| Synthetic Simple | Synthetic Simple Informed, Synthetic Simple Blind | 19,279 | 2,403 | 100 | 2,389 |
| Synthetic Multiple Blind | Synthetic Multiple Blind | 19,279 | 2,403 | 100 | 2,389 |
| Live Real | Live Real | — | — | 100 | 500 |

Counts are source excerpts. Synthetic Simple has 19 versions per source, one for each degradation class, with the same data in both Simple tracks. The synthetic datasets share clean references. Each excerpt is 30 seconds at 44.1 kHz in stereo.

- **Train** is for fitting and **Validation** is for tuning and selecting a model.
- **Test** supplies degraded inputs for listening. Restore every applicable item and keep its ID. The benchmark policy is to withhold the matching clean audio. Earlier DASH archives exposed these references, and that exposure must be resolved before relying on the policy for benchmark integrity.
- **Evaluation** is the separate split for local metrics. The synthetic sets are paired with clean references. Live Real is unpaired and its metric protocol is still provisional.

The Simple Informed track may pass the degradation class to the model. Simple Blind and Multiple Blind must withhold the class or degradation details from inference, including any model routing based on the known class. Train and tune on the designated splits, keeping Test and Evaluation outside training and model selection.

## Downloads

Use the [working catalog](https://datasets.epfl.ch/openrestor/index.html) for published synthetic archive links. Download the degraded archives and the matching clean archives for the paired splits. In the [main mockup](https://vita-epfl.github.io/openrestor-site-mockup/#datasets), the sample buttons provide one paired Validation excerpt per synthetic dataset. The complete dataset launchers download the archive lists and exclude clean Test references.

The [Live Real page](https://vita-epfl.github.io/openrestor-site-mockup/#dataset/3) provides Test and Evaluation manifests, reconstruction instructions, and attribution. The script fetches audio from Internet Archive and reconstructs the excerpts locally. The earlier public audio preview predates the split, and its availability must be considered when assessing prior reuse.

## Local results and publication

1. Run inference on Evaluation and use the [scoring guide](phase_3_scoring.md) for compatible paired metrics. Record the dataset, split, configuration, and scorer versions. Live Real needs a separate, validated unpaired protocol.
2. Restore the Test inputs and keep one output per manifest ID, with the same sample rate, duration and channel count. Validate coverage and audio format before uploading.
3. Upload the linked metrics report and restored Test ZIP to a private versioned model card. The uploader reads the track and class from the two files. A participant chooses whether to publish the card. Publishing requires a public code link. Weights and a paper link are optional. Participants may use the [model template](https://github.com/vita-epfl/OpenRestor-audio-restoration-template) or their own local environment.

The listening interface presents one degraded example and two anonymous restorations of that same excerpt. Listeners can prefer A, prefer B, or choose a tie. Listening and participant-reported metrics are displayed separately. File and format checks help establish coverage, while metric provenance is reported separately. The web mockup demonstrates this workflow with sample audio and simulated votes.

## Synthetic submission files

For the December 14 synthetic release, a paired submission consists of
`restored_test.zip` and `evaluation_metrics.json`. The ZIP contains 100
top-level `<Test ID>.wav` files using 30-second, 44.1 kHz stereo PCM 24-bit WAV.
For Synthetic Simple, the submission covers one declared degradation class.
The JSON records schema and scorer versions, release, track, class, metric
pack and the 2,389 Evaluation IDs with the degraded and restored SI-SDR
(dB) and log-mel values and their arithmetic means. These metrics are
self-reported and use the fixed `synthetic_si_sdr_log_mel_v1` settings.

The model template prepares both linked files in one command using the same
`benchmark.toml` profile for Train, Validation, Test and Evaluation. For your
own inference pipeline, use the scorer directly and link the outputs before
validation.

```bash
openrestor-score score-submission --track multiple-blind \
  --evaluation-manifest evaluation/scoring_inputs.jsonl \
  --degraded-root evaluation/degraded --clean-root evaluation/clean \
  --restored-manifest evaluation/restoration_outputs.jsonl --output upload
```

When building the ZIP, add a top-level `submission_manifest.json` containing
`schema_version: 1`, `split: "test"` and the five shared fields below. Put the
same five fields in the Evaluation report, keeping its own schema and split.

| Shared field | Value |
| --- | --- |
| `run_id` | New lowercase UUID hex, without hyphens, for each export |
| `track` | Canonical scorer track such as `simple-blind` |
| `degradation_class` | Class slug for Simple, JSON `null` for Multiple Blind |
| `data_release` | Release identifier from the scorer report |
| `model_sha256` | Lowercase SHA-256 fingerprint of the same model adapter and declared checkpoint |

Once the ZIP is finalized, set `test_zip_sha256` in the Evaluation JSON to the
lowercase SHA-256 of the ZIP bytes. The shared metadata and the checksum check
that the files belong together. The track is a participant declaration.

```bash
openrestor-score validate-submission --track multiple-blind \
  --test-manifest test/inference_inputs.jsonl \
  --evaluation-manifest evaluation/scoring_inputs.jsonl --submission upload
```

Pass `--degradation-class CLASS` to both commands for `simple-informed`
or `simple-blind`. Use the released Test and Evaluation manifest IDs.
Evaluation scoring rows use the paired scorer fields (`id`,
`degraded_path`, `clean_path`, `sample_rate`, `channels` and
`duration_seconds`), plus `"split": "evaluation"`. The restored output
manifest uses `id` and `restored_audio_path`. The ZIP is built by naming each
listening WAV with its Test ID.

The validator compares exact ID coverage against the supplied manifests.
For service-side checks, supply the organizer's canonical manifests for the
selected release, track and class. Live Real has a separate provisional
unpaired protocol. The existing diagnostic scoring commands are also
available. For local inspection of historical pairs without run-link metadata
in either file, use `validate-submission --allow-legacy`.

## One class or all 19 Synthetic Simple classes

The template uses `degradation_class = "noise"` or `degradation_class = "all"`
in its shared TOML profile. The default submission command runs Test and
Evaluation and exports a linked pair for every selected class. All-class runs
also create `submission.zip`. Upload that package directly, or select an
individual class's pair to add results to the same model version and track.

When re-scoring existing template inference runs, select all classes with the
same scorer command.

```bash
openrestor-score score-submission --track simple-blind --degradation-class all \\
  --runs-root outputs/simple-blind/all/submission \\
  --degraded-root datasets --clean-root datasets --output rescored-all
```

Each `--runs-root/CLASS/evaluation/` folder must contain
`scoring_inputs.jsonl` and `restoration_outputs.jsonl`. New template runs also
write `scoring_context.json` with the resolved clean and degraded roots.
When that file is present its track and class must match the selected run.
Otherwise the supplied `--degraded-root` and `--clean-root` resolve input paths.
All 19 classes are required for `all`. Test output remains separate from the
Evaluation metrics.

If all classes have a linked `CLASS/upload/restored_test.zip`, the command
preserves those Test receipts, links the freshly computed Evaluation reports
and creates `rescored-all/submission.zip`. Without Test ZIPs it exports the
19 Evaluation reports. A mixture of present and missing Test exports is rejected.

Already scored class exports can be packaged without recomputing metrics.

```bash
openrestor-score bundle-submissions --track simple-blind --degradation-class all \\
  --submissions-root outputs/simple-blind/all/submission --output submission.zip
```

Use `--degradation-class noise` to package one class. The root can contain
`CLASS/upload/` folders from the template or `CLASS/` folders holding the two
export files directly. The packager checks full Evaluation coverage, equal IDs
across classes, report means, run links and ZIP checksums. Simple Blind requires
one model fingerprint across classes. Each class has its own run ID.

The outer ZIP contains `submission_bundle.json` and
`CLASS/{restored_test.zip,evaluation_metrics.json}`. It stores nested ZIPs
without recompressing and uses ZIP64 for large datasets. The site also accepts
the two files directly and exported folders. Adding classes preserves other
classes, while uploading the same class again replaces it.

To validate all exports against their inference manifests, use
`validate-submission --track simple-blind --degradation-class all --runs-root RUNS
--submission RUNS`. Individual-class flags keep their existing behavior.
Multiple Blind uses one export and omits the class selector. Live Real has a
separate unpaired protocol.
