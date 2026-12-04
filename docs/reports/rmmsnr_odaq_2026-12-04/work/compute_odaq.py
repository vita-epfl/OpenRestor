"""Compute ODAQ paired audio metrics; cache spectra across RMMSNR ablations."""
from __future__ import annotations
import argparse,csv,hashlib,json,time,warnings
from pathlib import Path
from collections import defaultdict
import numpy as np
import soundfile as sf
import torch,torchaudio
from openrestor.metrics.rmmsnr import RMMSNR,RMMSNRConfig
from evaluate_rmmsnr import mmsnr,sisdr,mrstft
import pyohrli

ROOT=Path(__file__).resolve().parent.parent
GAMMAS=(.1,.15,.2,.25,.3,.5)
EPS=1e-12

def spectral_metrics(ref,est,mel_filters):
    """Equivalent to RMMSNR but computes each power spectrum just once."""
    ref=torch.as_tensor(ref,dtype=torch.float64);est=torch.as_tensor(est,dtype=torch.float64)
    ar=ref.square().mean().sqrt();br=est.square().mean().sqrt()
    gain=ar/br if ar>EPS and br>EPS else ref.new_tensor(1.)
    results={};errors=defaultdict(list)
    for i,mel in enumerate(mel_filters):
        x=mel(ref).clamp_min(0);y=mel(est).clamp_min(0)
        for gamma in GAMMAS:
            sx=x.pow(gamma);sy=y.pow(gamma)*gain.pow(2*gamma)
            err=float((sx-sy).square().sum()/(sx.square().sum()+EPS));errors[gamma].append(err)
            if gamma==.3:results[f'rmmsnr_fft_{(256,1024,4096,8192)[i]}']=-10*np.log10(err+EPS)
        if i==0:no_gain=[]
        a=x.pow(.3);b=y.pow(.3);no_gain.append(float((a-b).square().sum()/(a.square().sum()+EPS)))
    for g,values in errors.items():results[f'rmmsnr_gamma_{g:g}']=-10*np.log10(np.mean(values)+EPS)
    results['rmmsnr_no_gain']=-10*np.log10(np.mean(no_gain)+EPS)
    return results

def load(path):
    a,sr=sf.read(path,dtype='float32',always_2d=True)
    if sr!=48000 or a.shape[1]!=2 or not np.isfinite(a).all():raise ValueError(f'Unexpected audio {path} {sr} {a.shape}')
    return np.ascontiguousarray(a.T)

def main():
    p=argparse.ArgumentParser();p.add_argument('--split',choices=['dev','evaluation'],required=True);p.add_argument('--shard',type=int,default=0);p.add_argument('--shards',type=int,default=1);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    torch.set_num_threads(1);warnings.filterwarnings('ignore',message='At least one mel filterbank')
    records=json.loads((ROOT/'manifest.json').read_text())['records'];trials=sorted({r['trial_id'] for r in records if r['split']==args.split})[args.shard::args.shards]
    mel=RMMSNR().double().mels;zim=pyohrli.Pyohrli();args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('w',newline='') as f,torch.no_grad():
        fields=['trial_id','source_group','content_type','method','condition','process','split','mos','metric','score','direction','peak_scale','seconds']
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for trial in trials:
            group=[r for r in records if r['trial_id']==trial];ref=load(group[0]['reference_path'])
            for r in group:
                est=load(r['audio_path'])
                if ref.shape!=est.shape:raise ValueError(f'Shape mismatch {trial} {r["process"]}')
                scale=min(1.,.999/max(float(np.max(np.abs(ref))),float(np.max(np.abs(est))),1e-20))
                a=torch.from_numpy(ref).double();b=torch.from_numpy(est).double()
                start=time.perf_counter();scores=spectral_metrics(a,b,mel);spectral_time=time.perf_counter()-start
                results={name:(value,'higher',spectral_time) for name,value in scores.items()}
                for name,func,direction in [('mmsnr',mmsnr,'higher'),('si_sdr',sisdr,'higher'),('mrstft',mrstft,'lower')]:
                    start=time.perf_counter();value=func(a,b);results[name]=(float(value),direction,time.perf_counter()-start)
                start=time.perf_counter();value=np.mean([zim.distance(ref[c]*scale,est[c]*scale) for c in range(2)]);results['zimtohrli']=(float(value),'lower',time.perf_counter()-start)
                for name,(value,direction,dt) in results.items():
                    if not np.isfinite(value):raise ValueError(f'Nonfinite {trial} {r["process"]} {name}')
                    w.writerow({k:r[k] for k in fields if k in r}|{'metric':name,'score':value,'direction':direction,'peak_scale':scale,'seconds':dt})
            f.flush();print('completed',trial,flush=True)
if __name__=='__main__':main()
