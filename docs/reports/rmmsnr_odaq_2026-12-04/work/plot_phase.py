"""Display phase-manipulation responses, with no subjective labels."""
from pathlib import Path
import csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
root=Path(__file__).resolve().parent.parent
with (root/'phase_robustness.csv').open() as f:rows=list(csv.DictReader(f))
configs=['rmmsnr_gamma_0.2','rmmsnr_gamma_0.3','mmsnr','si_sdr','mrstft','zimtohrli']
fig,axes=plt.subplots(2,3,figsize=(12,7),constrained_layout=True)
for ax,m in zip(axes.flat,configs):
    for transform in ('phase','allpass'):
        levels=sorted({float(r['amount']) for r in rows if r['metric']==m and r['transformation']==transform})
        if transform=='phase':
            med=[np.median([float(r['score']) for r in rows if r['metric']==m and r['transformation']==transform and float(r['amount'])==x]) for x in levels]
            ax.plot(levels,med,'o-');ax.set_xlabel('Phase rotation (degrees)')
        else:
            a=[float(r['score']) for r in rows if r['metric']==m and r['transformation']==transform];ax.text(.02,.95,'all-pass median: %.3g'%np.median(a),va='top',transform=ax.transAxes)
    ax.set_title(m);ax.set_ylabel('Score (metric units)')
fig.suptitle('Controlled phase changes on four ODAQ music references (no listener scores)');fig.savefig(root/'phase_robustness.png',dpi=150);plt.close(fig)
