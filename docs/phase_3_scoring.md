# Phase 3 Local Scoring

## Restoration Manifest

Every inference system writes one row per degraded item to `restoration_outputs.jsonl`. Use [restoration_outputs.jsonl](templates/restoration_outputs.jsonl) as the template.

```json
{"id":"<degraded-manifest id>","restored_audio_path":"relative/or/absolute/output.wav","restored_latent_shape":null,"duration_sec":null,"inference_steps":null,"batch_time_seconds":null,"timestamp":null}
```

`id` and `restored_audio_path` are required. The timing, latent-shape, and step fields are nullable because not every restoration system exposes them. Relative paths resolve from the manifest directory. The scorer rejects duplicate, unknown, missing, unreadable, non-finite, wrong-rate, wrong-channel, and wrong-duration outputs; it never silently scores a partial submission.

The scorer joins these participant fields to trusted benchmark data and writes `restoration_metadata.jsonl`. That artifact contains the clean/degraded paths, effect, source ID, dataset, split, severity, and deterministic degradation provenance. Participants must not invent or copy hidden clean-path metadata.

```bash
openrestor-validate restoration_outputs --input restoration_outputs.jsonl
openrestor-score validate-restored \
  --degraded-manifest degraded/index.jsonl \
  --restored-manifest restoration_outputs.jsonl
```

## CPU Metrics

```bash
openrestor-score no-restoration \
  --degraded-manifest degraded/index.jsonl \
  --degraded-root degraded/audio \
  --output-root baseline/audio \
  --output-manifest baseline/restoration_outputs.jsonl

openrestor-score score \
  --degraded-manifest degraded/index.jsonl \
  --degraded-root degraded/audio \
  --clean-root clean/audio \
  --restored-manifest baseline/restoration_outputs.jsonl \
  --config configs/evaluation/metrics.yaml \
  --output-dir baseline/scores
```

Install the principal metrics with `pip install '.[rmmsnr,zimtohrli]'`. The default
`cpu_fidelity_v1_0` pack reports RMMSNR, Zimtohrli and their restoration gains
as its principal columns. MMSNR, SI-SDR and MR-STFT remain secondary comparison
baselines; the existing diagnostics are retained. The scorer reports each metric
separately and does not invent a composite score or automatic rank.

CPU scoring writes `scores.json`, `per_item_scores.jsonl`, `restoration_metadata.jsonl`,
`report.md`, and `failures.json`. The first two contain degraded and restored
scores, direction-corrected improvements, and RMMSNR linear errors. The principal
improvements also appear as `restoration_gain`, an alias of the existing
`improvement` field. The report includes item-weighted means, per-degradation,
per-severity and crossed groups,
plus separate macro means across observed degradations and severities. Configuration
SHA-256, metric versions, parameters, input rates and package versions are recorded
in `scores.json`. A macro mean weights each observed group equally; it is not the
mean over items when groups have different sizes.

See [RMMSNR and Zimtohrli](rmmsnr_zimtohrli.md) for formulas, configuration,
limitations, the held-out ODAQ evaluation and interpretation of gains.

## GPU Perceptual Metrics

Install and cache the optional pack once on every scoring machine:

```bash
pip install '.[perceptual]'
openrestor-score setup-perceptual \
  --config configs/evaluation/perceptual.yaml \
  --cache-dir ~/.cache/openrestor/perceptual-v0_1
```

The setup command downloads the pinned CLAP, FADTK, and Audiobox weights, and records versions and hashes in `perceptual_cache_manifest.json`. IT and benchmark users run the same command. The FMA-Pop comparison uses the built-in `fadtk` `fma_pop` statistics for the same `clap-laion-music` backend as ARIEL. No separately supplied FMA statistics file is needed.

```bash
openrestor-score perceptual \
  --degraded-manifest degraded/index.jsonl \
  --degraded-root degraded/audio \
  --clean-root clean/audio \
  --restored-manifest outputs/restoration_outputs.jsonl \
  --config configs/evaluation/perceptual.yaml \
  --cache-dir ~/.cache/openrestor/perceptual-v0_1 \
  --output-dir outputs/perceptual_scores
```

The GPU-only command writes `perceptual_scores.json`, `per_item_perceptual_scores.jsonl`, `restoration_metadata.jsonl`, `perceptual_report.md`, and `perceptual_failures.json`. It reports CLAP cosine similarity, FADTK restored-vs-clean and FADTK restored-vs-FMA-Pop, and Audiobox CE/CU/PC/PQ. Higher is better for CLAP and Audiobox; lower is better for FAD. Every reported improvement is positive when restored audio is better than degraded audio.


## Metric dependencies and compatibility

Zimtohrli uses the pinned official [implementation](https://github.com/google/zimtohrli)
and requires Git and a C++ compiler at install time. To reproduce the earlier
RMMSNR compression, set `rmmsnr.gamma: 0.3`; the default is now `0.2`. Both
metrics can be disabled explicitly in a custom configuration for older workflows.
MMSNR can likewise be disabled, but then it is omitted from the secondary table.
The original `mrstft` and `si_sdr_db` output keys and existing diagnostics remain
available. Compare results only with the same metric version and configuration.
