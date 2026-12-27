"""Reproduce residual sibling retirement gaps using the standard native probe."""
import random
import exec_compare


def histories():
    for width,n,pivot in ((512,530,527),(2048,905,193)):
        ids=[3*i-n for i in range(1,n+1)]
        random.Random(11).shuffle(ids)
        if width==512:
            values=[f"({k},'c{k:04d}',{k%100})" for k in ids]
        else:
            values=["(%d,'%s',%d)" % (k,'x'*(k%13),-k*31) for k in ids]
        for mode in ('OFF','ON','FAST'):
            setup=[f'xPRAGMA page_size={width}',f'xPRAGMA secure_delete={mode}',
                   'xCREATE TABLE t(k INTEGER PRIMARY KEY CHECK(k<10000),s TEXT,v INTEGER)']
            for count in (pivot-1,pivot,n):
                batch='xINSERT INTO t VALUES '+','.join(values[:count])
                read=['pSELECT count(*),sum(k),sum(v) FROM t','s','s','f']
                yield f'{width}-{mode}-{count}',setup+['xBEGIN',batch,'xCOMMIT','@']+read


if __name__=='__main__':
    exec_compare.histories=histories
    raise SystemExit(exec_compare.main())
