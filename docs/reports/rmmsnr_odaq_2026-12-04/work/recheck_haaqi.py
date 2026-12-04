"""Independently repeat the one worker that failed during interpreter shutdown."""
import csv
import json
import os
import subprocess
import sys
from pathlib import Path
from compute_odaq import ROOT


def main():
    out=ROOT/'haaqi_recheck';out.mkdir(exist_ok=True)
    env={**os.environ,'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','NUMBA_NUM_THREADS':'1'}
    jobs=[]
    for shard in (3,7,11,15):
        output=out/f'shard_{shard}.csv';log=(out/f'shard_{shard}.log').open('w')
        cmd=[sys.executable,str(Path(__file__).with_name('compute_haaqi.py')),'--split','dev','--shard',str(shard),'--shards','16','--output',str(output)]
        jobs.append((shard,subprocess.Popen(cmd,env=env,stdout=log,stderr=subprocess.STDOUT),log))
    for shard,process,log in jobs:
        code=process.wait();log.close()
        if code:raise RuntimeError(f'Recheck shard {shard} failed: {code}')
    def read(path):
        with path.open() as f:return {(r['trial_id'],r['process']):float(r['score']) for r in csv.DictReader(f)}
    original=read(ROOT/'haaqi/dev/worker_3.csv');repeated={}
    for shard in (3,7,11,15):repeated.update(read(out/f'shard_{shard}.csv'))
    if set(original)!=set(repeated):raise ValueError('Rechecked HAAQI items do not match')
    maximum=max(abs(original[k]-repeated[k]) for k in original)
    (out/'comparison.json').write_text(json.dumps({'items':len(original),'max_absolute_difference':maximum,'tolerance':1e-12},indent=2)+'\n')
    if maximum>1e-12:raise ValueError(f'HAAQI differences: {maximum}')
    print('All',len(original),'recomputed HAAQI results match exactly')


if __name__=='__main__':main()
