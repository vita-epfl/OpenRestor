# OpenRestor Guide

## Local evaluation

See the [local evaluation protocol](local_evaluation_protocol.md) for the current tracks, published downloads, and planned submission workflow.

## What OpenRestor Is

OpenRestor is a reproducible benchmark for restoring degraded 30-second music clips. A system receives one degraded 44.1 kHz stereo WAV and produces one restored WAV with the same item ID, channel layout, sample rate, and duration. Synthetic tracks pair generated degradations with clean references; Live Real generally has no matched clean reference.

The benchmark reports separate diagnostic metrics. It does not currently define a combined score or leaderboard rank.

## What Is Public And What Is Private

| Artifact | Availability | Purpose |
| --- | --- | --- |
| Repository code, configurations, schemas, documentation, and tests | Public | Build datasets, render degradations, and inspect the benchmark implementation. |
| Validation and evaluation package (`openrestor-score`), metric configurations, schemas, templates, and command documentation | Public and downloadable from the Git repository and versioned release archive | Validate restored WAVs and generate the same local CPU and optional GPU diagnostic reports used by OpenRestor. The interface is model-agnostic, so it can be called from any training or inference pipeline. |
| Optional perceptual-model cache: CLAP, FADTK LAION Music/FMA-Pop reference, and Audiobox Aesthetics | Downloaded by `openrestor-score setup-perceptual` into a user- or IT-selected cache directory | The setup script downloads the approved checkpoint assets through the model backends, then records package versions, FMA-Pop reference provenance, and a cache hash in `perceptual_cache_manifest.json`. The GPU scorer refuses an absent or modified cache. |
| Working releases and manifests | [OpenRestor downloads](https://datasets.epfl.ch/openrestor/index.html) | Obtain the appropriate synthetic splits or the Live Real reconstruction instructions. |
| SonicMaster clean originals | Obtain under the upstream release terms | Historical baseline; frozen original splits are preserved. |
| SDD and MUSDB18-HQ source audio | Obtain under their respective terms | Separately reported public transfer/local-evaluation sets. They are not main-track training or in-distribution public-test data. |
| Degradation assets | Versioned separately, outside Git | The real-reverb class requires appropriately licensed RIRs; validate provenance for the selected bundle. See [degradation_assets.md](degradation_assets.md). |

FMA-Pop is not an OpenRestor music dataset. FADTK uses its built-in FMA-Pop reference statistics only for an optional perceptual diagnostic.

## What Users Do

1. Choose a track and download its data. Use Train for fitting and Validation for model selection when those splits are provided.
2. Run inference locally on Evaluation and compute the applicable metrics.
3. Restore every Test excerpt for listening. Keep its clip ID in the output manifest.
4. In the planned platform, upload the metrics report and restored Test audio to a private model card, then choose whether to publish it.

## Public Evaluation Code

OpenRestor publishes the validation and evaluation scripts as the downloadable `openrestor-score` package, including metric configurations, schemas, templates, and documentation. Users should run the supplied scorer rather than reimplement the metrics, so reports remain comparable across models. The interface is deliberately pipeline-agnostic: it does not import a model, training framework, checkpoint format, or inference library. Any system can participate by reading a degraded manifest, writing canonical restored WAVs, and emitting `restoration_outputs.jsonl`.

The CPU scorer is part of the base package and runs locally wherever the clean references are available. The GPU perceptual pack is optional: install it, then run `openrestor-score setup-perceptual` once to download and verify the approved CLAP, FADTK, and Audiobox model cache. Both commands produce versioned, machine-readable reports as well as Markdown summaries, making them suitable for local experiments, training-validation hooks, and later organizer-side execution.

## Local Validation And Evaluation

The CPU scorer compares degraded-to-clean and restored-to-clean audio using waveform and spectral metrics plus degradation-aware diagnostics. For `reverb_*` and `distant_mic_capture`, it also reports paired residual-room diagnostics: `rt60_s`, `drr_db`, and `late_tail_db`, estimated from the clean-to-evaluated transfer rather than from music in isolation:

```bash
openrestor-score validate-restored \
  --degraded-manifest degraded/index.jsonl \
  --restored-manifest outputs/restoration_outputs.jsonl

openrestor-score score \
  --degraded-manifest degraded/index.jsonl \
  --degraded-root degraded/audio \
  --clean-root clean/audio \
  --restored-manifest outputs/restoration_outputs.jsonl \
  --config configs/evaluation/metrics_v0_3.yaml \
  --output-dir outputs/cpu_scores
```

This writes `scores.json`, `per_item_scores.jsonl`, `restoration_metadata.jsonl`, `report.md`, and `failures.json`. `restoration_metadata.jsonl` is created by the trusted scorer after joining participant output with benchmark-owned clean/degraded provenance.

The optional GPU command adds CLAP similarity, FADTK against the local clean distribution and FADTK's built-in FMA-Pop reference, plus Audiobox CE/CU/PC/PQ. See [phase_3_scoring.md](phase_3_scoring.md) for installation and cache setup.

## Degradations

The active v0.3 design contains 19 classes. Every render is deterministic from the item, recipe, and seed; the manifest stores sampled parameters, provenance, and output checksum. The old 24-class v0.1 registry is preserved for historical reproducibility. Dataset generation and publication remain subject to source rights and release approval.

```bash
openrestor-degrade validate-config --config configs/degradations/single/v0_3.yaml
openrestor-degrade list-recipes --config configs/degradations/single/v0_3.yaml
```

Use the renderer when reproducing or preparing an approved degradation release. Do not replace release assets or alter recipe configurations while comparing methods: that changes the benchmark input distribution.

## Local Output Contract

For each supplied degraded item, provide a valid restored WAV and one row in `restoration_outputs.jsonl`:

```json
{"id":"<degraded-manifest id>","restored_audio_path":"relative/or/absolute/output.wav","restored_latent_shape":null,"duration_sec":null,"inference_steps":null,"batch_time_seconds":null,"timestamp":null}
```

`id` and `restored_audio_path` are required. The other fields are optional run metadata. Relative output paths resolve from the JSONL file. The scorer rejects duplicate or unknown IDs, missing items/files, non-finite audio, or sample-rate, channel, and duration mismatches.

## Where To Go Next

- [Benchmark contract](benchmark_contract.md): task and ownership rules.
- [Dataset audits](dataset_audits.md): source-license and role decisions.
- [Degradation assets](degradation_assets.md): required RIR and microphone artifact bundle.
- [Phase 3 scoring](phase_3_scoring.md): restored-output validation and CPU/GPU scoring commands.
- [Phase reports](reports/): implementation detail and IT handoffs by project phase.
