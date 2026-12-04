"""Compute HAAQI for ODAQ Q1–Q5 with a normal-hearing audiogram."""
import argparse,csv,hashlib,json,time
from pathlib import Path
import numpy as np
from clarity.evaluator.haaqi.haaqi import haaqi_v1
from clarity.utils.audiogram import AUDIOGRAM_REF
from compute_odaq import ROOT,load

def main():
    p=argparse.ArgumentParser();p.add_argument('--split',choices=['dev','evaluation'],required=True);p.add_argument('--shard',type=int,default=0);p.add_argument('--shards',type=int,default=1);p.add_argument('--limit',type=int,default=0);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    records=json.loads((ROOT/'manifest.json').read_text())['records'];items=[r for r in records if r['split']==args.split and r['condition'] in ('Q1','Q2','Q3','Q4','Q5')][args.shard::args.shards];items=items[:args.limit or None]
    with args.output.open('w',newline='') as f:
        cols=['trial_id','source_group','content_type','method','condition','process','split','mos','metric','score','direction','peak_scale','seconds'];w=csv.DictWriter(f,fieldnames=cols);w.writeheader()
        for i,r in enumerate(items):
            ref=load(r['reference_path']);est=load(r['audio_path']);scale=min(1.,.999/max(float(np.abs(ref).max()),float(np.abs(est).max()),1e-20));seed=int(hashlib.sha256((r['trial_id']+r['process']).encode()).hexdigest()[:8],16);np.random.seed(seed)
            start=time.perf_counter();value=float(np.mean([haaqi_v1(ref[c]*scale,48000,est[c]*scale,48000,AUDIOGRAM_REF,2,level1=65)[0] for c in range(2)]));elapsed=time.perf_counter()-start
            if not np.isfinite(value):raise ValueError(f'Nonfinite HAAQI for {r["trial_id"]} {r["process"]}')
            w.writerow({k:r[k] for k in cols if k in r}|{'metric':'haaqi','score':value,'direction':'higher','peak_scale':scale,'seconds':elapsed});f.flush();print('completed',i+1,'/',len(items),'in',round(elapsed,2),'s',flush=True)
if __name__=='__main__':main()
