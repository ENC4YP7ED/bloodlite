#!/usr/bin/env python3
"""Compare individual deletions from fragmented siblings, including the interior key."""
from row_stress import seed,run
from pathlib import Path
import tempfile,sys

def main():
    oracle,engine=sys.argv[1:3]
    matched=0
    count=0
    with tempfile.TemporaryDirectory() as work:
        path=Path(work)/'check.db'
        assert run(oracle,path,seed(512,35,'multi',True))[0]==0
        base=path.read_bytes()
        rows=run(oracle,path,'SELECT k FROM t ORDER BY k;')[1].splitlines()
        for mode in ('OFF','ON','FAST'):
            for key in map(int,rows):
                statement=f'PRAGMA secure_delete={mode};DELETE FROM t WHERE k={key};'
                images=[]
                for exe in (oracle,engine):
                    path.write_bytes(base)
                    result=run(exe,path,statement)
                    assert result[0]==0,(exe,mode,key,result)
                    images.append((result,path.read_bytes()))
                    assert run(oracle,path,'PRAGMA integrity_check;')==(0,b'ok\n',b''),(exe,mode,key)
                count+=1
                if images[0]==images[1]:
                    matched+=1
                else:
                    print('mismatch',mode,key)
    print(f'{matched}/{count} sparse index deletes exact')
    return int(matched!=count)

if __name__=='__main__':
    raise SystemExit(main())
