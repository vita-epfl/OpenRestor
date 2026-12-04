import argparse,os,subprocess,sys
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('split',choices=['dev','evaluation']);p.add_argument('--workers',type=int,default=4);args=p.parse_args()
root=Path(__file__).resolve().parent.parent;work=Path(__file__).resolve().parent;out=root/'haaqi'/args.split;out.mkdir(parents=True,exist_ok=True);jobs=[]
for i in range(args.workers):
    log=(out/f'worker_{i}.log').open('w');env={**os.environ,'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','NUMBA_NUM_THREADS':'1'}
    cmd=[sys.executable,str(work/'compute_haaqi.py'),'--split',args.split,'--shard',str(i),'--shards',str(args.workers),'--output',str(out/f'worker_{i}.csv')]
    jobs.append((i,subprocess.Popen(cmd,cwd=work,env=env,stdout=log,stderr=subprocess.STDOUT),log))
failed=[]
for i,p,log in jobs:
    rc=p.wait();log.close();print('HAAQI worker',i,'exit',rc,flush=True)
    if rc:failed.append(i)
if failed:raise SystemExit(f'Failed HAAQI workers: {failed}')
