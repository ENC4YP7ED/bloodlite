from exec_compare import trace
from pathlib import Path
import random,json,collections,tempfile,subprocess,sys
def histories():
    for width,n in ((512,209),(512,360),(512,530),(1024,300),(2048,905)):
        for mode in ('OFF','ON','FAST'):
            for seed in (0,5,11,410):
                ids=[3*i-n for i in range(1,n+1)]
                if seed==0:ids.reverse()
                else:random.Random(seed).shuffle(ids)
                for shape in ('fixed','variable','pk'):
                    base='xCREATE TABLE t(k INTEGER PRIMARY KEY CHECK(k<10000),s TEXT,v INTEGER)' if shape!='pk' else 'xCREATE TABLE t(k INTEGER PRIMARY KEY CHECK(k<10000))'
                    batch='xINSERT INTO t VALUES '+','.join(f"({k},'c{k:04d}',{k%100})" if shape=='fixed' else f"({k},'{'x'*(k%13)}',{-k*31})" if shape=='variable' else f"({k})" for k in ids)
                    yield f'{width}-{n}-{mode}-{seed}-{shape}',[f'xPRAGMA page_size={width}',f'xPRAGMA secure_delete={mode}',base,'xBEGIN',batch,'xCOMMIT','@','pSELECT k FROM t ORDER BY k','s','s','f']

if __name__=="__main__":
    import exec_compare
    exec_compare.histories=histories
    raise SystemExit(exec_compare.main())
