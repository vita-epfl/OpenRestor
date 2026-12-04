"""Freeze RMMSNR choice using only dev music Q1-Q5; no evaluation results read."""
import csv,json,hashlib
from pathlib import Path
from collections import Counter
import numpy as np
from scipy.stats import spearmanr
ROOT=Path(__file__).resolve().parent.parent
rows=[]
for p in sorted((ROOT/'metrics/dev').glob('worker_*.csv')):
    with p.open() as f:rows.extend(csv.DictReader(f))
manifest=json.loads((ROOT/'manifest.json').read_text())['records'];expected=sum(r['split']=='dev' for r in manifest)
counts=Counter((r['trial_id'],r['process']) for r in rows)
if len(counts)!=expected or any(n!=15 for n in counts.values()):raise SystemExit(f'incomplete dev: {len(counts)} pairs, expected {expected}; pair counts={set(counts.values())}')
rows=[r for r in rows if r['content_type']=='music' and r['condition'].startswith('Q')]
gamma_names=[f'rmmsnr_gamma_{g:g}' for g in (.1,.15,.2,.25,.3,.5)];single_names=[f'rmmsnr_fft_{n}' for n in (256,1024,4096,8192)]
results={}
for name in gamma_names+single_names:
    r=[x for x in rows if x['metric']==name]
    results[name]={'spearman':float(spearmanr([float(x['score']) for x in r],[float(x['mos']) for x in r]).statistic),'n':len(r),'source_groups':len({x['source_group'] for x in r})}
base='rmmsnr_gamma_0.3';best=max(gamma_names,key=lambda n:results[n]['spearman']);choice=best if results[best]['spearman']-results[base]['spearman']>=.02 else base
best_single=max(single_names,key=lambda n:results[n]['spearman'])
if results[best_single]['spearman']-results[choice]['spearman']>=.05:choice=best_single
payload={'frozen_before_evaluation':True,'selection_subset':'development music Q1–Q5; no anchors or hidden references','predeclared_rule':'Start with gamma 0.3 multiresolution; adopt best alternate gamma only if dev Spearman improves by at least 0.02; adopt best individual resolution (gamma 0.3) only if it exceeds selected multiresolution by at least 0.05. RMS matching on; external alignment off.','dev_results':results,'selected_metric':choice,'development_source_groups':sorted({x['source_group'] for x in rows}),'manifest_sha256':hashlib.sha256((ROOT/'manifest.json').read_bytes()).hexdigest()}
(ROOT/'frozen_selection.json').write_text(json.dumps(payload,indent=2)+'\n');print(json.dumps(payload,indent=2))
