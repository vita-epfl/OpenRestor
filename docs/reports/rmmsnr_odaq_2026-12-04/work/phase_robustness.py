"""Controlled phase manipulations on held-out ODAQ references, without human labels."""
from pathlib import Path
import csv,json,time,hashlib,warnings
import numpy as np
from scipy import signal
import torch
from compute_odaq import ROOT,load,spectral_metrics
from evaluate_rmmsnr import mmsnr,sisdr,mrstft
from openrestor.metrics.rmmsnr import RMMSNR
import pyohrli

def main():
    torch.set_num_threads(1);warnings.filterwarnings('ignore',message='At least one mel filterbank')
    records=json.loads((ROOT/'manifest.json').read_text())['records'];by_group={}
    for r in records:
        if r['split']=='evaluation' and r['content_type']=='music':by_group.setdefault(r['source_group'],r)
    groups=sorted(by_group)[:4];mel=RMMSNR().double().mels;zim=pyohrli.Pyohrli();rows=[]
    with torch.no_grad():
      for group in groups:
        r=by_group[group];ref=load(r['reference_path'])[:,:5*48000];analytic=signal.hilbert(ref,axis=-1)
        variants=[('phase',deg,np.real(analytic*np.exp(1j*np.deg2rad(deg)))) for deg in (30,90,180)]
        variants.append(('allpass',.5,signal.lfilter([.5,1],[1,.5],ref,axis=-1)))
        for kind,amount,x in variants:
            x=np.ascontiguousarray(x,dtype=np.float32);a=torch.from_numpy(ref).double();b=torch.from_numpy(x).double();scale=min(1.,.999/max(float(np.abs(ref).max()),float(np.abs(x).max()),1e-20))
            scores=spectral_metrics(a,b,mel)
            scores.update({'mmsnr':float(mmsnr(a,b)),'si_sdr':float(sisdr(a,b)),'mrstft':float(mrstft(a,b)),'zimtohrli':float(np.mean([zim.distance(ref[c]*scale,x[c]*scale) for c in range(2)]))})
            for metric,value in scores.items():rows.append({'source_group':group,'transformation':kind,'amount':amount,'metric':metric,'score':value,'has_subjective_rating':False,'peak_scale':scale})
    with (ROOT/'phase_robustness.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    print('Computed',len(rows),'phase metric rows on',len(groups),'reference sources; no subjective ratings')
if __name__=='__main__':main()
