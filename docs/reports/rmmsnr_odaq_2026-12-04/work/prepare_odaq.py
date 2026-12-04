"""Build a fixed source-disjoint ODAQ v1 manifest from official ratings."""
import csv,hashlib,json
from collections import defaultdict
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parent.parent
AUDIO=ROOT/'dataset/ODAQ/ODAQ_listening_test'
DEV_MUSIC={'AmateurOnPurpose','11_guitar','27_castanets','04_choral','01b_trumpet','20c_accordion'}
EVAL_MUSIC={'CreatureFromTheBlackjackTable','23_jazz','39_clapping','13_glockenspiel','02_violin','21_violin'}
DEV_DIALOG={'CosmosLandromat','SitaSings','female_speech_music'}
EVAL_DIALOG={'Meridian','ElephantsDream'}

def group(item):
    method,suffix=item.split('_',1)
    if method!='DE':
        if suffix in DEV_MUSIC:return 'music',suffix,'dev'
        if suffix in EVAL_MUSIC:return 'music',suffix,'evaluation'
        raise ValueError('Unknown music content: '+item)
    if suffix.startswith('female_speech_music_'):name='female_speech_music'
    else:name=suffix.split('_',1)[0]
    if name in DEV_DIALOG:return 'dialogue',name,'dev'
    if name in EVAL_DIALOG:return 'dialogue',name,'evaluation'
    raise ValueError('Unknown dialogue content: '+item)

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def main():
    d=defaultdict(list)
    with (AUDIO/'ODAQ_results.csv').open(newline='') as f:
        for r in csv.DictReader(f):d[(r['item'],r['process'],r['method'],r['condition'])].append(float(r['score']))
    records=[];reference_splits=defaultdict(set)
    for (item,process,method,condition),scores in sorted(d.items()):
        kind,source,split=group(item); ref=AUDIO/item/'reference.wav';audio=AUDIO/item/(process+'.wav')
        if len(scores)!=26 or not ref.is_file() or not audio.is_file():raise ValueError(f'incomplete item {item} {process} {len(scores)}')
        hash_ref=sha(ref);reference_splits[hash_ref].add(split)
        records.append({'trial_id':item,'method':method,'condition':condition,'process':process,'source_group':source,'content_type':kind,'split':split,'reference_path':str(ref),'audio_path':str(audio),'reference_sha256':hash_ref,'audio_sha256':sha(audio),'n_listeners':len(scores),'mos':float(np.mean(scores)),'mos_std':float(np.std(scores,ddof=1))})
    if len(records)!=240 or any(len(v)>1 for v in reference_splits.values()):raise ValueError('Unexpected number of samples or reference overlap')
    paths={'dataset':'https://doi.org/10.5281/zenodo.10405774','zip_md5':'9b4c1eba479ea698995798523eb80999','official_results_sha256':sha(AUDIO/'ODAQ_results.csv'),'split_rule':'fixed before metric results; grouped by source; dialogue remixes grouped by production','records':records}
    (ROOT/'manifest.json').write_text(json.dumps(paths,indent=2)+'\n')
    with (ROOT/'manifest.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=records[0]);w.writeheader();w.writerows(records)
    print('Items:',len(records),'by split:',{k:sum(r['split']==k for r in records) for k in ['dev','evaluation']},'unique references:',len(reference_splits))
if __name__=='__main__':main()
