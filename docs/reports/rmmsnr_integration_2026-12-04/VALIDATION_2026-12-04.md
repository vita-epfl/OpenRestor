# RMMSNR and Zimtohrli scoring integration — validation

The default `cpu_fidelity_v1_0` configuration enables the frozen RMMSNR 1.0.0 settings and the pinned Zimtohrli backend. The principal report contains both absolute scores and direction-corrected restoration gains; original diagnostics and the MMSNR, SI-SDR and MR-STFT secondary baselines remain available. RMMSNR linear errors are retained at item and aggregate level. Summaries provide observed degradation, severity and crossed groups, and separately report equal-weight degradation and severity macro means. No composite rank is computed.

On haas, the repository's Python 3.12 environment passed 11 RMMSNR unit tests, 4 Zimtohrli tests, 2 new full-pipeline integration tests, and 5 existing scoring/perceptual tests (one additional GPU-only test was skipped). Together, these tests cover mono/stereo, 44.1/48 kHz inputs, silence, non-finite checks, filterbank coverage, deterministic results, gamma 0.3, common triplet peak scaling, fixed/reject policies, linear errors, gains, unbalanced group macro means and the existing JSON schema. Ruff checks passed on the edited metric code and new tests/scripts.

On vita7, the scoring implementation was compared against the frozen research outputs for the ten held-out ODAQ music trials at Q3. RMMSNR gamma 0.2, the original-formula MMSNR and Zimtohrli were compared for each item: all 30 values matched with maximum absolute difference `1.42e-14` using the study environment. See `odaq_score_reproduction.csv` and `scripts/verify_rmmsnr_odaq.py`. This checks implementation consistency only; no parameter was selected or tuned on these held-out samples.

The selected configuration's ODAQ evidence and limitations are documented in `docs/rmmsnr_zimtohrli.md` and the separate ODAQ study report. These data do not establish universal perceptual restoration quality. The pilot negative-gain and checkpoint-integrity investigation remains separate and was not used to modify metric development.

## Rebase onto current main

The integration was replayed on `origin/main` at `6b8a607`, preserving its existing perceptual module, configuration and `by_degradation_class` summaries. Legacy core diagnostics retain the configured sample-rate behavior; only the new metrics resample using the manifest's actual rate. On haas the same 22 tests passed, with the optional GPU-only perceptual test skipped. The 30 frozen ODAQ scores were reproduced again with maximum absolute difference `1.42e-14`. Full-package Ruff and Codespell checks passed, and the lockfile check passed. The GitHub test workflow installs CPU-only PyTorch and the pinned official Zimtohrli backend so the actual integration is exercised without CUDA downloads.

The full-package mypy check reports four pre-existing errors in three files untouched by this integration: duplicate `_moving_rms` in `openrestor/degradations/effects.py`, two type errors in `openrestor/metrics/blind_real.py`, and one return-type error in `openrestor/submissions/dataset_contract.py`. These files are unchanged from `origin/main`; the modified metric modules have no additional reported mypy errors. This inherited issue may make the existing CI type-check job fail.

## CI collection follow-up

The first PR CI run exposed a Python import collision: pytest discovered two historical ODAQ check scripts whose archived `openrestor` package shadowed the main package. The scripts were renamed to prevent test discovery, and the archive instructions updated. Root-level collection now finds 63 tests without import errors. The full suite on haas gave 60 passed, 2 skipped and 1 failure because `ffprobe` is absent from that host; the GitHub workflow installs ffmpeg/ffprobe before running the tests. No degradation or perceptual code was changed.
