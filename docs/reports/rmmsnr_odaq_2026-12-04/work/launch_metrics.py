"""Launch bounded CPU workers for one frozen source split."""
import argparse,os,subprocess,sys
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('split',choices=['dev','evaluation']);p.add_argument('--workers',type=int,default=6);args=p.parse_args()
root=Path(__file__).resolve().parent.parent;work=Path(__file__).resolve().parent;out=root/'metrics'/args.split;out.mkdir(parents=True,exist_ok=True);processes=[]
for i in range(args.workers):
    log=(out/f'worker_{i}.log').open('w');env={**os.environ,'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','NUMBA_NUM_THREADS':'1'}
    cmd=[sys.executable,str(work/'compute_odaq.py'),'--split',args.split,'--shard',str(i),'--shards',str(args.workers),'--output',str(out/f'worker_{i}.csv')]
    processes.append((i,subprocess.Popen(cmd,cwd=work,env=env,stdout=log,stderr=subprocess.STDOUT),log))
failed=[]
for i,proc,log in processes:
    rc=proc.wait();log.close();print('worker',i,'exit',rc,flush=True)
    if rc:failed.append(i)
if failed:raise SystemExit(f'Failed workers: {failed}')
