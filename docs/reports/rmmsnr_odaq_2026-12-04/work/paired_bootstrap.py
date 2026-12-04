"""Paired source-and-listener bootstrap of held-out Spearman differences."""
import csv
from collections import defaultdict
import numpy as np
from analyze_odaq import ROOT, corr, write


def main():
    with (ROOT / 'all_metrics.csv').open() as f:
        rows = [r for r in csv.DictReader(f) if r['split'] == 'evaluation'
                and r['content_type'] == 'music' and r['condition'].startswith('Q')]
    with (ROOT / 'dataset/ODAQ/ODAQ_listening_test/ODAQ_results.csv').open() as f:
        ratings = list(csv.DictReader(f))
    subjects = sorted({r['subject'] for r in ratings})
    raw = defaultdict(dict)
    for r in ratings:
        raw[(r['item'], r['process'])][r['subject']] = float(r['score'])
    grouped = defaultdict(dict)
    for r in rows:
        key = (r['trial_id'], r['process'])
        if key in grouped[r['metric']]:
            raise ValueError(f'Duplicate {r["metric"]}: {key}')
        grouped[r['metric']][key] = r
    selected = grouped['rmmsnr_gamma_0.2']
    output = []
    for other in ('rmmsnr_gamma_0.3', 'rmmsnr_fft_4096', 'mmsnr', 'si_sdr', 'mrstft', 'zimtohrli', 'haaqi'):
        keys = sorted(set(selected) & set(grouped[other]))
        if len(keys) != len(selected):
            raise ValueError(f'Incomplete paired sample for {other}')
        x = np.array([float(selected[k]['oriented']) for k in keys])
        z = np.array([float(grouped[other][k]['oriented']) for k in keys])
        y = np.array([float(selected[k]['mos']) for k in keys])
        votes = np.array([[raw[k][s] for s in subjects] for k in keys])
        groups = sorted({selected[k]['source_group'] for k in keys})
        indices = {g: np.array([i for i, k in enumerate(keys) if selected[k]['source_group'] == g]) for g in groups}
        rng = np.random.default_rng(20261204)
        values = []
        for _ in range(1000):
            ind = np.concatenate([indices[g] for g in rng.choice(groups, len(groups), replace=True)])
            people = rng.integers(0, len(subjects), size=len(subjects))
            yy = votes[ind][:, people].mean(axis=1)
            d = corr('spearman', x[ind], yy) - corr('spearman', z[ind], yy)
            if np.isfinite(d):
                values.append(d)
        lo, hi = np.quantile(values, [.025, .975])
        output.append({'comparison': other, 'difference_selected_minus_comparison': corr('spearman', x, y)-corr('spearman', z, y),
                       'ci_low': lo, 'ci_high': hi, 'n_items': len(keys), 'source_clusters': len(groups), 'bootstrap_valid': len(values)})
    write(ROOT / 'paired_spearman_differences.csv', output, list(output[0]))


if __name__ == '__main__':
    main()
