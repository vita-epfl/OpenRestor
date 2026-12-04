"""Measure single-core warmed end-to-end metric cost on one held-out item."""
import csv
import json
import platform
import time
import numpy as np
import torch
import pyohrli
from clarity.evaluator.haaqi.haaqi import haaqi_v1
from clarity.utils.audiogram import AUDIOGRAM_REF
from compute_odaq import ROOT, load
from evaluate_rmmsnr import mmsnr, sisdr, mrstft
from openrestor.metrics.rmmsnr import RMMSNR, RMMSNRConfig


def main():
    torch.set_num_threads(1)
    records = json.loads((ROOT / 'manifest.json').read_text())['records']
    item = next(r for r in records if r['split'] == 'evaluation' and r['content_type'] == 'music' and r['condition'] == 'Q3')
    ref, est = load(item['reference_path']), load(item['audio_path'])
    a, b = torch.from_numpy(ref).double(), torch.from_numpy(est).double()
    scale = min(1., .999 / max(np.abs(ref).max(), np.abs(est).max(), 1e-20))
    zim = pyohrli.Pyohrli()
    rm02 = RMMSNR(RMMSNRConfig(gamma=.2)).double()
    rm03 = RMMSNR().double()
    def hearing():
        np.random.seed(20261204)
        return np.mean([haaqi_v1(ref[c]*scale, 48000, est[c]*scale, 48000, AUDIOGRAM_REF, 2, level1=65)[0] for c in range(2)])
    functions = {'rmmsnr_gamma_0.2': lambda: rm02(a,b), 'rmmsnr_gamma_0.3': lambda: rm03(a,b),
                 'mmsnr': lambda: mmsnr(a,b), 'si_sdr': lambda: sisdr(a,b), 'mrstft': lambda: mrstft(a,b),
                 'zimtohrli': lambda: np.mean([zim.distance(ref[c]*scale,est[c]*scale) for c in range(2)]), 'haaqi': hearing}
    rows = []
    with torch.inference_mode():
        for name, f in functions.items():
            f()  # warm-up is not timed
            timings, cpu = [], []
            for _ in range(2):
                t0, c0 = time.perf_counter(), time.process_time(); f()
                timings.append(time.perf_counter()-t0); cpu.append(time.process_time()-c0)
            duration = ref.shape[1] / 48000
            rows.append({'metric': name, 'trial_id': item['trial_id'], 'process': item['process'], 'audio_seconds': duration,
                         'wall_seconds_median': np.median(timings), 'cpu_seconds_median': np.median(cpu),
                         'real_time_factor': np.median(timings)/duration, 'repeats': 2, 'torch_threads': 1,
                         'cpu': platform.processor(), 'machine': platform.machine()})
            print(name, timings, flush=True)
    with (ROOT/'runtime_benchmark.csv').open('w', newline='') as f:
        w=csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


if __name__ == '__main__':
    main()
