"""Recheck each unique extracted audio file against the recorded manifest hash."""
import hashlib
import json
from pathlib import Path
from prepare_odaq import ROOT


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def main():
    manifest=json.loads((ROOT/'manifest.json').read_text());files={}
    for row in manifest['records']:
        for prefix in ('audio','reference'):
            path=Path(row[prefix+'_path']);expected=row[prefix+'_sha256']
            if path in files and files[path]!=expected:raise ValueError('Inconsistent manifest hash')
            files[path]=expected
    mismatches=[str(path) for path,expected in files.items() if sha(path)!=expected]
    summary={'files':len(files),'mismatches':mismatches}
    (ROOT/'dataset_hash_recheck.json').write_text(json.dumps(summary,indent=2)+'\n')
    if mismatches:raise ValueError(f'{len(mismatches)} extracted files failed their recorded hash')
    print('Verified',len(files),'unique extracted audio files')


if __name__=='__main__':main()
