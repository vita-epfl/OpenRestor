"""Verify cached RMMSNR values against the actual production-independent module."""
import json
import numpy as np
import torch
from compute_odaq import spectral_metrics,load,GAMMAS,ROOT
from openrestor.metrics.rmmsnr import RMMSNR,RMMSNRConfig

def main():
    torch.set_num_threads(1); data=json.loads((ROOT/'manifest.json').read_text())['records']; pairs=[data[4],data[100]]
    for r in pairs:
        a=load(r['reference_path'])[:,:48000];b=load(r['audio_path'])[:,:48000]
        fast=spectral_metrics(a,b,RMMSNR().double().mels)
        for gamma in GAMMAS:
            model=RMMSNR(RMMSNRConfig(gamma=gamma));slow=float(model(torch.from_numpy(a),torch.from_numpy(b))[0]);name=f'rmmsnr_gamma_{gamma:g}'
            if not np.isclose(fast[name],slow,atol=1e-5,rtol=1e-8):raise AssertionError((name,fast[name],slow))
        for cfg in RMMSNRConfig().resolutions:
            model=RMMSNR(RMMSNRConfig(resolutions=(cfg,)));slow=float(model(torch.from_numpy(a),torch.from_numpy(b))[0]);name=f'rmmsnr_fft_{cfg[0]}'
            if not np.isclose(fast[name],slow,atol=1e-5,rtol=1e-8):raise AssertionError((name,fast[name],slow))
        slow=float(RMMSNR(RMMSNRConfig(rms_normalize=False))(torch.from_numpy(a),torch.from_numpy(b))[0]);assert np.isclose(fast['rmmsnr_no_gain'],slow,atol=1e-5,rtol=1e-8)
    print('Verified 22 cached RMMSNR results against module on ODAQ excerpts')
if __name__=='__main__':main()
