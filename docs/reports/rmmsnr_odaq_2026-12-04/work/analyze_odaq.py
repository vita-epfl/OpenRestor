"""Source-clustered correlations against official ODAQ MUSHRA mean scores."""
from pathlib import Path
from collections import defaultdict,Counter
import argparse,csv,json,warnings
import numpy as np
from scipy import stats
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parent.parent

def corr(name,x,y):
    if len(x)<3 or np.ptp(x)==0 or np.ptp(y)==0:return np.nan
    if name=='kendall':return float(stats.kendalltau(x,y).statistic)
    if name=='spearman':x,y=stats.rankdata(x),stats.rankdata(y)
    x=x-np.mean(x);y=y-np.mean(y);denom=np.sqrt(np.dot(x,x)*np.dot(y,y))
    return float(np.dot(x,y)/denom) if denom>0 else np.nan

def bootstrap(data,name,listener_scores,n=1000,seed=20261204):
    groups=sorted({r['source_group'] for r in data});indices={g:np.array([i for i,r in enumerate(data) if r['source_group']==g]) for g in groups}
    x=np.array([r['oriented'] for r in data]);y=np.array([r['mos'] for r in data]);votes=np.stack([listener_scores[(r['trial_id'],r['process'])] for r in data]);estimate=corr(name,x,y)
    if len(groups)<3:return estimate,np.nan,np.nan,0
    rng=np.random.default_rng(seed);values=[]
    for _ in range(n):
        ind=np.concatenate([indices[g] for g in rng.choice(groups,size=len(groups),replace=True)]);listeners=rng.integers(0,votes.shape[1],size=votes.shape[1]);boot_mos=votes[ind][:,listeners].mean(axis=1);value=corr(name,x[ind],boot_mos)
        if np.isfinite(value):values.append(value)
    if len(values)<100:return estimate,np.nan,np.nan,len(values)
    lo,hi=np.quantile(values,[.025,.975]);return estimate,float(lo),float(hi),len(values)

def write(path,rows,fields):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

def main():
    p=argparse.ArgumentParser();p.add_argument('--partial',action='store_true');p.add_argument('--bootstrap',type=int,default=1000);args=p.parse_args()
    if not (ROOT/'frozen_selection.json').is_file():raise SystemExit('Freeze development selection before evaluation analysis')
    paths=sorted((ROOT/'metrics').glob('*/*.csv'))+sorted((ROOT/'haaqi').glob('*/*.csv'))
    data=[]
    for path in paths:
        with path.open() as f:
            for r in csv.DictReader(f):
                r['score']=float(r['score']);r['mos']=float(r['mos']);r['oriented']=r['score'] if r['direction']=='higher' else -r['score']
                # RMMSNR = -10 log10(D + eps); invert the reported full-precision score.
                r['linear_error']=max(0.,10**(-r['score']/10)-1e-12) if r['metric'].startswith('rmmsnr_') else ''
                data.append(r)
    rating_rows=[]
    with (ROOT/'dataset/ODAQ/ODAQ_listening_test/ODAQ_results.csv').open(newline='') as f:rating_rows=list(csv.DictReader(f))
    listeners=sorted({r['subject'] for r in rating_rows});votes=defaultdict(dict)
    for r in rating_rows:
        key=(r['item'],r['process']);subject=r['subject']
        if subject in votes[key]:raise ValueError('Duplicate subject/item rating')
        votes[key][subject]=float(r['score'])
    if len(listeners)!=26 or any(set(v)!=set(listeners) for v in votes.values()):raise ValueError('Incomplete listener rating table')
    listener_scores={key:np.array([v[s] for s in listeners]) for key,v in votes.items()}
    manifest=json.loads((ROOT/'manifest.json').read_text())['records'];counts=Counter((r['split'],r['trial_id'],r['process'],r['metric']) for r in data)
    base={f'rmmsnr_gamma_{g:g}' for g in (.1,.15,.2,.25,.3,.5)}|{f'rmmsnr_fft_{n}' for n in (256,1024,4096,8192)}|{'rmmsnr_no_gain','mmsnr','si_sdr','mrstft','zimtohrli'}
    absent=[(x['trial_id'],x['process'],m) for x in manifest for m in base if counts[(x['split'],x['trial_id'],x['process'],m)]!=1]
    if absent:raise ValueError(f'{len(absent)} missing or duplicate metrics: {absent[:4]}')
    missing_haaqi=[(x['trial_id'],x['process']) for x in manifest if x['condition'].startswith('Q') and counts[(x['split'],x['trial_id'],x['process'],'haaqi')]!=1]
    if missing_haaqi and not args.partial:raise ValueError(f'{len(missing_haaqi)} HAAQI items missing')
    write(ROOT/'all_metrics.csv',data,['trial_id','source_group','content_type','method','condition','process','split','mos','metric','score','direction','peak_scale','seconds','oriented','linear_error'])
    primary=[];detail=[]
    for split in ('dev','evaluation'):
      for scope in ('music','all'):
       for metric in sorted({r['metric'] for r in data}):
        subset=[r for r in data if r['split']==split and r['condition'].startswith('Q') and r['metric']==metric and (scope=='all' or r['content_type']=='music')]
        if len(subset)<3:continue
        for name in ('spearman','pearson','kendall'):
            value,lo,hi,n=bootstrap(subset,name,listener_scores,args.bootstrap)
            primary.append({'split':split,'scope':scope,'metric':metric,'correlation':name,'coefficient':value,'ci_low':lo,'ci_high':hi,'n_items':len(subset),'source_clusters':len({r['source_group'] for r in subset}),'bootstrap_valid':n,'incomplete_haaqi':bool(missing_haaqi and metric=='haaqi')})
    write(ROOT/'correlations.csv',primary,['split','scope','metric','correlation','coefficient','ci_low','ci_high','n_items','source_clusters','bootstrap_valid','incomplete_haaqi'])
    for split in ('dev','evaluation'):
      for metric in sorted({r['metric'] for r in data}):
       for kind in ('method','condition'):
        for level in sorted({r[kind] for r in data}):
         subset=[r for r in data if r['split']==split and r['metric']==metric and r['condition'].startswith('Q') and r[kind]==level and (kind!='condition' or r['content_type']=='music')]
         if len(subset)<3:continue
         x=np.array([r['oriented'] for r in subset]);y=np.array([r['mos'] for r in subset])
         detail.append({'split':split,'metric':metric,'group_by':kind,'group':level,'n_items':len(subset),'source_clusters':len({r['source_group'] for r in subset}),'spearman':corr('spearman',x,y),'pearson':corr('pearson',x,y),'kendall':corr('kendall',x,y),'mean_mos':float(np.mean(y)),'median_score':float(np.median([r['score'] for r in subset]))})
    write(ROOT/'correlations_by_group.csv',detail,['split','metric','group_by','group','n_items','source_clusters','spearman','pearson','kendall','mean_mos','median_score'])
    chosen=json.loads((ROOT/'frozen_selection.json').read_text())['selected_metric']
    names=[chosen,'rmmsnr_gamma_0.3','mmsnr','si_sdr','mrstft','zimtohrli','haaqi'];names=list(dict.fromkeys(names))
    fig,axes=plt.subplots(2,4,figsize=(15,8),constrained_layout=True)
    for ax,name in zip(axes.flat,names):
        ss=[r for r in data if r['metric']==name and r['split']=='evaluation' and r['content_type']=='music' and r['condition'].startswith('Q')]
        for typ in sorted({r['method'] for r in ss}):
            t=[r for r in ss if r['method']==typ];ax.scatter([r['oriented'] for r in t],[r['mos'] for r in t],s=22,alpha=.7,label=typ)
        ax.set_title(name);ax.set_xlabel('Metric (oriented: higher = better)');ax.set_ylabel('Mean listener rating')
    for ax in axes.flat[len(names):]:ax.axis('off')
    axes.flat[0].legend(fontsize=7);fig.suptitle('Held-out ODAQ music, Q1–Q5; labels are real MOS');fig.savefig(ROOT/'evaluation_scatter.png',dpi=150);plt.close(fig)
    fig,ax=plt.subplots(figsize=(9,4.5),constrained_layout=True)
    for split in ('dev','evaluation'):
        vals=[]
        for g in (.1,.15,.2,.25,.3,.5):
            m=f'rmmsnr_gamma_{g:g}';r=next((r for r in primary if r['split']==split and r['scope']=='music' and r['metric']==m and r['correlation']=='spearman'),None);vals.append(r['coefficient'] if r else np.nan)
        ax.plot([.1,.15,.2,.25,.3,.5],vals,'o-',label=split)
    ax.set_xlabel('Compression gamma');ax.set_ylabel('Spearman with MOS');ax.set_ylim(-1,1);ax.axvline(.2,color='gray',ls='--',label='frozen dev choice');ax.legend();fig.savefig(ROOT/'gamma_split.png',dpi=150);plt.close(fig)
    (ROOT/'analysis_metadata.json').write_text(json.dumps({'primary':'Q1-Q5, music, official mean of 26 listeners; no hidden references or anchors','pearson':'raw score, sign-oriented; no logistic or train-fitted mapping','bootstrap':'Resample source groups and 26 listener identities jointly; each listener is resampled consistently across stimuli','seed':20261204,'partial_haaqi_missing':len(missing_haaqi),'selection':chosen,'notes':'Per-method correlations have very few source groups. ODAQ phase robustness is not directly scored by phase-rotation trials.'},indent=2)+'\n')
    print('Analyzed',len(data),'metric rows; HAAQI missing',len(missing_haaqi),'frozen selection',chosen)
if __name__=='__main__':main()
