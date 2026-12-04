# ODAQ study archive

This directory archives the public-data portion of the ODAQ study that informed the RMMSNR default. The private restoration and checkpoint investigation is maintained separately. The archived `work/openrestor/metrics/rmmsnr.py` is the frozen research implementation; it is intentionally separate from the production module and retains its original gamma 0.3 default. The report records the explicit gamma 0.2 configuration selected using development data before looking at held-out results.

No audio or downloaded dataset is included. Download the original 2024 ICASSP ODAQ release from <https://zenodo.org/records/10405774> as `dataset/ODAQ.zip`, then extract under `dataset/`. Its MD5 is `9b4c1eba479ea698995798523eb80999`. Individual files have different source licences, including CC BY-NC; consult the dataset's detailed licence information. Data in this archive are metric outputs and figures derived from that release, with dataset identifiers and the authors' published mean ratings.

The research run used Python 3.10, numpy 1.23.5, scipy 1.13.1, torch/torchaudio 2.7.0, librosa 0.11.0, soundfile 0.13.1, matplotlib 3.9.4, numba 0.60.0, pyclarity 0.8.0 and `pyohrli` from <https://github.com/google/zimtohrli> at commit `bca3c9cdaa505b2c1c2c4ef083c514db9f5f1d94`. Run these commands from this directory in an environment with those dependencies; adjust worker counts for CPU and memory:

```bash
python work/prepare_odaq.py
python work/test_optimized.py
python -m unittest discover -s work -p test_statistics.py
python work/launch_metrics.py dev --workers 6
python work/freeze_selection.py
python work/launch_metrics.py evaluation --workers 6
python work/launch_haaqi.py dev --workers 4
python work/launch_haaqi.py evaluation --workers 4
python work/analyze_odaq.py --bootstrap 1000
python work/paired_bootstrap.py
python work/phase_robustness.py
python work/plot_phase.py
python work/plot_details.py
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1 python work/benchmark_odaq.py
```

`prepare_odaq.py` regenerates `manifest.json` with machine-specific absolute file paths and hashes. The archived `frozen_selection.json` records the original development-only choice. A recreated manifest has a different hash when its absolute root differs; compare the data hashes and split assignments, not the path-dependent manifest digest. The score CSVs, group and listener bootstrap intervals, plots and runtime benchmark are included. `work/plot_details.py` skips its separate private-restoration figure when the private inputs are absent.
