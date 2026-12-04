# OpenRestor

OpenRestor is an EPFL benchmark for music restoration with three tracks: Synthetic Simple, Synthetic Blind and Live Real. Each track has a planned organizer-only hidden evaluation dataset. Dataset construction, hosted submissions and publication remain subject to implementation, quality review and source rights.

The current clean-corpus objective is 200 hours, prioritizing FMA after quality screening. This is an objective, not a claim that 200 hours have been validated or approved for redistribution. Earlier SonicMaster datasets and their frozen split are preserved for historical and comparative use.

Install the local package with `python -m pip install -e .`. Commands print progress by default; add `--quiet` for automated runs.

Start with the [OpenRestor Guide](docs/openrestore_guide.md) for the public artifacts, dataset roles, local validation workflow, degradation pipeline, and submission contract. No new release is implied by the configurations. Use the public scorer to compare compatible outputs.

The [scoring guide](docs/phase_3_scoring.md) describes the principal RMMSNR and
Zimtohrli scores and restoration gains. See [RMMSNR and Zimtohrli](docs/rmmsnr_zimtohrli.md)
for their definitions, configuration and validation limits.

## Repository Context

This repository pins Node.js 20 for Repomix via `.nvmrc`, `.node-version`,
and the `package.json` Volta setting. If your shell does not auto-select Node
20, run Repomix through the repository script:

```bash
npm run repomix
```

## Dataset Preparation

The following commands describe the historical SonicMaster-based workflow. FMA curation uses a separate pipeline and its own manifests; these commands do not produce the planned 200-hour pool.

```bash
openrestor-data audit --config configs/datasets/sonicmaster_clean.yaml --output build/audits/sonicmaster_clean.json
openrestor-data ingest --config configs/datasets/sonicmaster_clean.yaml --output build/indexes/sonicmaster.jsonl
openrestor-data ingest --config configs/datasets/sdd_transfer.yaml --output build/indexes/sdd.jsonl
openrestor-data ingest --config configs/datasets/musdb18_hq_transfer.yaml --output build/indexes/musdb18_hq.jsonl
openrestor-data split --indexes build/indexes/sonicmaster.jsonl build/indexes/sdd.jsonl build/indexes/musdb18_hq.jsonl --output build/sources.jsonl
openrestor-data source-stats --manifest build/sources.jsonl --output build/source_statistics.json
openrestor-data segment --sources build/sources.jsonl --output-root /path/to/openrestor-clips --manifest build/index.jsonl --checksums build/checksums.jsonl
openrestor-data shard --output-root /path/to/openrestor-clips --manifest build/index.jsonl --shards-dir build/shards
openrestor-data verify --root /path/to/openrestor-clips --checksums build/checksums.jsonl
openrestor-data stats --manifest build/index.jsonl --output build/statistics.json
```

## Degradation Pipeline

The current v0.3 design has **19 degradation classes**. Synthetic Simple applies one class; Synthetic Blind combines compatible classes. The 24-class v0.1 registry remains available only for historical reproducibility.

The 19 classes are `spectral_eq`, `smartphone_capture`, `lowpass`, `highpass`, `compression`, `saturation_overdrive`, `reverb_small`, `reverb_big`, `reverb_mix`, `reverb_real`, `distant_mic_capture`, `noise`, `hum`, `clicks_crackle`, `dropouts_glitches`, `codec`, `stereo_collapse`, `channel_damage`, and `pitch_speed_instability`. Clipping is a saturation variant, not a separate class; the neural-codec proxy is excluded.

Validate and inspect the current registry with:

```bash
openrestor-degrade validate-config --config configs/degradations/single/v0_3.yaml
openrestor-degrade list-recipes --config configs/degradations/single/v0_3.yaml
openrestor-degrade shard --output-root build/degraded --manifest build/degraded/manifest.jsonl --shards-dir build/release/shards --output-index build/release/index.jsonl --shard-size 960

# Metrics and local restored-output validation
openrestor-score validate-restored --degraded-manifest build/degraded/manifest.jsonl --restored-manifest build/restored/restoration_outputs.jsonl
openrestor-score score --degraded-manifest build/degraded/manifest.jsonl --degraded-root build/degraded --clean-root build/clean --restored-manifest build/restored/restoration_outputs.jsonl --config configs/evaluation/metrics_v0_3.yaml --output-dir build/scores
```

For the scoring contracts, perceptual-cache setup, and artifact meanings, read [the Phase 3 scoring guide](docs/phase_3_scoring.md). The versioned task and ownership contract is [docs/benchmark_contract.md](docs/benchmark_contract.md). The historical v0.1 asset layout is [docs/degradation_assets.md](docs/degradation_assets.md).

`docs/dataset_audits.md` records historical source roles and release gates; FMA preparation and legal status must be tracked separately. The dataset implementation renders canonical 30-second, 44.1 kHz, stereo PCM WAV clips; partial segments are rejected, mono is duplicated to stereo, multichannel sources are downmixed to stereo, and silent clips fail the RMS quality gate.

## Perceptual Metrics

Zimtohrli and RMMSNR are planned restoration-fidelity metrics, and MAD/KAD are planned distribution-level quality metrics; their integration and validation are not yet established here. For unpaired Live Real, content preservation is planned to be assessed through human listening against the degraded input.

The existing optional GPU pack is documented in [Phase 3 scoring](docs/phase_3_scoring.md). Install it with `python -m pip install -e '.[perceptual]'`, run `openrestor-score setup-perceptual` once to populate a verified model cache, then use `openrestor-score perceptual` for the separate learned-metric report.
