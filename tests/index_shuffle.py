import os,random,json,subprocess
from pathlib import Path
from exec_compare import trace
def histories():
    for width,n in ((512,48),(1024,95)):
        for mode in ('OFF','ON','FAST'):
            for kind in ('unique','without','indexed'):
                for seed in range(5):
                    ids=list(range(1,n+1))
                    if seed==0:ids.reverse()
                    elif seed!=1:random.Random(seed).shuffle(ids)
                    base='xCREATE TABLE t(k INTEGER PRIMARY KEY,s TEXT'+(' UNIQUE'if kind=='unique' else '')+',v INTEGER)'+(' WITHOUT ROWID' if kind=='without'else'')
                    index=['xCREATE INDEX ix ON t(s)']if kind=='indexed' else []
                    batch='xINSERT INTO t VALUES '+','.join(f"({k},'c{k:04d}',{k%100})" for k in ids)
                    for suffix,s in (('start',[]),('append',[f"xINSERT INTO t VALUES({n+1},'x',2)"]),('delete',["xDELETE FROM t WHERE k=16"])):
                        yield f"{width}-{mode}-{kind}-{seed}-{suffix}",[f'xPRAGMA page_size={width}',f'xPRAGMA secure_delete={mode}',base]+index+['xBEGIN',batch]+s+['xCOMMIT','@','pSELECT k,s,v FROM t ORDER BY k','s','s','f']

if __name__=="__main__":
    import exec_compare
    exec_compare.histories=histories
    raise SystemExit(exec_compare.main())
