"""Describe quality-level summaries, ranking disagreements, and pilot gains."""
from collections import defaultdict
import csv
import numpy as np
from scipy.stats import rankdata
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from analyze_odaq import ROOT, write


def main():
    with (ROOT/'all_metrics.csv').open() as f:
        rows=[r for r in csv.DictReader(f) if r['split']=='evaluation' and r['content_type']=='music' and r['condition'].startswith('Q')]
    metrics=('rmmsnr_gamma_0.2','rmmsnr_gamma_0.3','mmsnr','si_sdr','mrstft','zimtohrli','haaqi')
    summaries=[]
    for name in metrics:
        for method in sorted({r['method'] for r in rows}):
            for quality in ('Q1','Q2','Q3','Q4','Q5'):
                subset=[r for r in rows if r['metric']==name and r['method']==method and r['condition']==quality]
                if subset:
                    scores=np.array([float(r['score']) for r in subset]); mos=np.array([float(r['mos']) for r in subset])
                    summaries.append({'metric':name,'method':method,'quality_condition':quality,'n':len(subset),
                                      'mean_mos':mos.mean(),'median_mos':np.median(mos),'mean_score':scores.mean(),
                                      'median_score':np.median(scores),'min_score':scores.min(),'max_score':scores.max()})
    write(ROOT/'quality_level_summary.csv',summaries,list(summaries[0]))
    # Assess ordering within each trial, rather than treating repeated excerpts as independent.
    monotonic=[]
    for name in metrics:
      for trial in sorted({r['trial_id'] for r in rows}):
        group=sorted((r for r in rows if r['metric']==name and r['trial_id']==trial),key=lambda r:r['condition'])
        if len(group)!=5:raise ValueError(f'Incomplete quality levels: {name} {trial}')
        pairs=[(group[i],group[j]) for i in range(5) for j in range(i+1,5)]
        nominal=sum(float(b['oriented'])>float(a['oriented']) for a,b in pairs)/len(pairs)
        comparable=[(a,b) for a,b in pairs if float(a['mos'])!=float(b['mos'])]
        human=sum(np.sign(float(b['oriented'])-float(a['oriented']))==np.sign(float(b['mos'])-float(a['mos'])) for a,b in comparable)/len(comparable)
        monotonic.append({'metric':name,'trial_id':trial,'source_group':group[0]['source_group'],'method':group[0]['method'],
                          'quality_pairs':len(pairs),'fraction_ordered_by_nominal_quality':nominal,
                          'fraction_agreeing_with_human_order':human})
    write(ROOT/'quality_monotonicity.csv',monotonic,list(monotonic[0]))
    selected=[r for r in rows if r['metric']=='rmmsnr_gamma_0.2']
    human=rankdata([float(r['mos']) for r in selected]);objective=rankdata([float(r['oriented']) for r in selected])
    ranked=[]
    for r,h,m in zip(selected,human,objective):
        ranked.append({k:r[k] for k in ('trial_id','source_group','method','condition','mos','score')}|
                      {'mos_rank':h,'rmmsnr_rank':m,'rank_difference_metric_minus_mos':m-h})
    ranked.sort(key=lambda r:abs(r['rank_difference_metric_minus_mos']),reverse=True)
    write(ROOT/'ranking_disagreements.csv',ranked,list(ranked[0]))
    fig,axes=plt.subplots(1,5,figsize=(15,3.5),sharey=True,constrained_layout=True)
    for ax,method in zip(axes,sorted({r['method'] for r in selected})):
        for r in selected:
            if r['method']==method: ax.scatter(float(r['score']),float(r['mos']),s=24,alpha=.8)
        ax.set_title(method);ax.set_xlabel('RMMSNR γ=0.2 (dB)')
    axes[0].set_ylabel('Mean human rating');fig.suptitle('Held-out music: separate degradation types');fig.savefig(ROOT/'degradation_types.png',dpi=150);plt.close(fig)
    if not (ROOT/'actual_restoration_metrics.csv').is_file():
        return  # Private restoration audit is deliberately not part of this archive.
    with (ROOT/'actual_restoration_metrics.csv').open() as f:
        actual=[r for r in csv.DictReader(f) if r['metric']=='rmmsnr_gamma_0.2' and r['basis']=='raw']
    fig,ax=plt.subplots(figsize=(10,4),constrained_layout=True)
    ax.bar(np.arange(len(actual)),[float(r['improvement']) for r in actual],color=['#4878ad' if r['split']=='dev' else '#dd8452' for r in actual]);ax.axhline(0,color='black',linewidth=.8)
    ax.set_xlabel('Saved restoration candidate (blue: development; orange: evaluation)');ax.set_ylabel('RMMSNR restoration gain (dB)');fig.savefig(ROOT/'restoration_gains.png',dpi=150);plt.close(fig)


if __name__=='__main__':main()
