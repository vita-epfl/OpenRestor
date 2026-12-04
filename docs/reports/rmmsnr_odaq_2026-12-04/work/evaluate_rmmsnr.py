"""Reproducible RMMSNR sensitivity and ablation experiment."""
import argparse
import csv
import json
import platform
from pathlib import Path

import librosa
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import scipy
from scipy import signal
import soundfile as sf
import torch
import torchaudio
from openrestor.metrics.rmmsnr import RMMSNR, RMMSNRConfig

SR = 48000

def mmsnr(a, b):
    # MSRKit calculate_metrics.py: mono per-channel waveform projection, mel power,
    # average dB across resolutions and channels. The tiny numerator floor is only
    # for finite CSV output on silent reference signals.
    values = []
    for x, y in zip(a, b):
        y = y * (torch.dot(x, y) / (torch.dot(y, y) + 1e-8))
        for fft, hop, bands in ((512, 256, 80), (1024, 512, 128), (2048, 1024, 192)):
            mel = torchaudio.transforms.MelSpectrogram(sample_rate=SR, n_fft=fft, hop_length=hop, n_mels=bands, f_max=24000, power=2.0).double()
            xx, yy = mel(x), mel(y)
            values.append(float(10 * torch.log10(xx.square().sum().clamp_min(1e-30) / ((xx - yy).square().sum() + 1e-8))))
    return np.mean(values)


def sisdr(a, b):
    a, b = a.flatten(), b.flatten()
    a, b = a - a.mean(), b - b.mean()
    target = (a @ b) * a / (a @ a + 1e-12)
    return float(10 * torch.log10((target @ target + 1e-12) / ((b-target) @ (b-target) + 1e-12)))


def mrstft(a, b):
    values = []
    for fft in (256, 1024, 4096, 8192):
        w = torch.hann_window(fft, dtype=a.dtype)
        x = torch.stft(a, fft, fft//4, window=w, return_complex=True, pad_mode='constant').abs()
        y = torch.stft(b, fft, fft//4, window=w, return_complex=True, pad_mode='constant').abs()
        values.append(float(torch.linalg.vector_norm(x-y) / (torch.linalg.vector_norm(x) + 1e-12)))
    return np.mean(values)


def distortions(a):
    rng = np.random.default_rng(20261202)
    n = a.shape[-1]
    x = a.numpy()
    delayed = np.pad(x, ((0, 0), (480, 0)))[:, :n]
    allpass = signal.lfilter([0.7, 1.0], [1.0, 0.7], x, axis=-1)
    phase = np.real(signal.hilbert(x, axis=-1) * np.exp(1j * np.pi / 2))
    lowpass = signal.sosfilt(signal.butter(6, 5000, fs=SR, output='sos'), x, axis=-1)
    impulse = np.zeros(7201); impulse[0] = 1; impulse[2400] = .35; impulse[7200] = .2
    reverb = signal.fftconvolve(x, impulse[None, :], mode='full', axes=-1)[:, :n]
    mono = np.repeat(x.mean(axis=0, keepdims=True), x.shape[0], axis=0)
    return {'identity': x, 'polarity': -x, 'gain_0.25': x*.25, 'phase_90': phase, 'allpass': allpass, 'delay_10ms': delayed,
        'noise_20db': x + rng.normal(size=x.shape)*np.sqrt(np.mean(x*x))/10,
        'lowpass_5khz': lowpass, 'clipping': np.clip(x*4, -.5, .5)/4,
        'reverb': reverb, 'harmonic': x + .5*x*x, 'stereo_collapse': mono}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--audio', nargs='*', default=[])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seconds', type=float, default=3)
    args = parser.parse_args()
    torch.set_num_threads(1)
    args.output.mkdir(parents=True, exist_ok=True)
    t = np.arange(round(SR*args.seconds))/SR
    env = .3 + .7*(np.sin(2*np.pi*1.7*t)**2)
    synthetic = np.stack([env*(.2*np.sin(2*np.pi*440*t)+.1*np.sin(2*np.pi*3000*t)), env*(.16*np.sin(2*np.pi*660*t)+.08*np.sin(2*np.pi*5000*t))])
    sources = [('synthetic_tones', synthetic)]
    rng = np.random.default_rng(42)
    sources.append(('synthetic_transients', np.stack([signal.sosfilt(signal.butter(2, 10000, fs=SR, output='sos'), rng.normal(0,.08,len(t))) * (np.sin(2*np.pi*2*t)**8), synthetic[1]])))
    for path in args.audio:
        audio, sr = sf.read(path, dtype='float32', always_2d=True, frames=round(args.seconds*sf.info(path).samplerate))
        audio = audio.T
        if sr != SR: audio = librosa.resample(audio, orig_sr=sr, target_sr=SR)
        if audio.shape[0] == 1: audio = np.repeat(audio, 2, axis=0)
        sources.append((str(Path(path)), audio[:2]))
    configs = {'default': RMMSNRConfig(), 'no_rms': RMMSNRConfig(rms_normalize=False),
        'align': RMMSNRConfig(align=True), **{f'gamma_{g}': RMMSNRConfig(gamma=g) for g in (.2,.5,1.)},
        'single_1024': RMMSNRConfig(resolutions=((1024,256,96),)),
        'short_256_1024': RMMSNRConfig(resolutions=((256,64,24),(1024,256,96)))}
    models = {k: RMMSNR(v) for k,v in configs.items()}
    rows=[]
    with torch.no_grad():
        for name, audio in sources:
            a = torch.from_numpy(np.ascontiguousarray(audio)).double()
            for kind, altered in distortions(a).items():
                b = torch.from_numpy(np.ascontiguousarray(altered)).double()
                row = {'source':name, 'distortion':kind, 'mmsnr_db':mmsnr(a,b), 'si_sdr_db':sisdr(a,b), 'mrstft_distance':mrstft(a,b)}
                row.update({f'rmmsnr_{key}_db':float(model(a,b)[0]) for key,model in models.items()})
                rows.append(row)
                print(name, kind, flush=True)
    with (args.output/'results.csv').open('w', newline='') as f:
        writer=csv.DictWriter(f, fieldnames=rows[0].keys()); writer.writeheader(); writer.writerows(rows)
    keys=['mmsnr_db','si_sdr_db','mrstft_distance','rmmsnr_default_db']
    kinds=list(distortions(torch.from_numpy(synthetic)).keys())
    fig, axes=plt.subplots(4,1,figsize=(13,13), constrained_layout=True)
    for ax,key in zip(axes,keys):
        means=[np.mean([r[key] for r in rows if r['distortion']==kind]) for kind in kinds]
        ax.bar(kinds,means); ax.set_title(key+' (mean across excerpts)'); ax.tick_params(axis='x',rotation=45)
    fig.savefig(args.output/'metric_comparison.png', dpi=150); plt.close(fig)
    fig, ax=plt.subplots(figsize=(13,5), constrained_layout=True)
    for key in ('default','no_rms','align','gamma_0.2','gamma_0.5','gamma_1.0','single_1024','short_256_1024'):
        ax.plot(kinds,[np.mean([r['rmmsnr_'+key+'_db'] for r in rows if r['distortion']==kind]) for kind in kinds],marker='.',label=key)
    ax.tick_params(axis='x',rotation=45); ax.set_ylabel('RMMSNR (dB)'); ax.legend(ncol=4); fig.savefig(args.output/'ablation.png',dpi=150); plt.close(fig)
    (args.output/'run.json').write_text(json.dumps({'seed':20261202,'seconds':args.seconds,'sources':[s[0] for s in sources], 'python':platform.python_version(),'torch':torch.__version__,'torchaudio':torchaudio.__version__,'numpy':np.__version__,'scipy':scipy.__version__,'sample_rate':SR}, indent=2)+'\n')

if __name__ == '__main__': main()
