"""Insert out-of-order rowids across root splits, then append and delete."""
import random
import exec_compare


def histories():
    for width,n in ((512,42),(512,53),(1024,84),(1024,105),(2048,175),(4096,349)):
        for mode in ('OFF','ON','FAST'):
            for kind in ('unique','indexed'):
                base='xCREATE TABLE t(k INTEGER PRIMARY KEY,s TEXT'+(' UNIQUE' if kind=='unique' else '')+',v INTEGER)'
                index=['xCREATE INDEX ix ON t(s)'] if kind=='indexed' else []
                for seed in (0,19,73,407):
                    ids=list(range(1,n+1))
                    if seed==0:
                        ids.reverse()
                    else:
                        random.Random(seed).shuffle(ids)
                    batch='xINSERT INTO t VALUES '+','.join(f"({k},'c{k:04d}',{k%100})" for k in ids)
                    prefix=[f'xPRAGMA page_size={width}',f'xPRAGMA secure_delete={mode}',base]+index
                    suffix=['xBEGIN',batch,'@',f"xINSERT INTO t VALUES({n+1},'x',2)",'@',
                            'xDELETE FROM t WHERE k=16','@','xCOMMIT','@',
                            'pSELECT k,s,v FROM t ORDER BY k','s','s','f']
                    yield f'{width}-{n}-{mode}-{kind}-{seed}',prefix+suffix


    # A CHECK constraint selects the full table writer. Repeated splits
    # in the middle of a tree can assign newer frames before older ones.
    for width,n in ((512,48),(512,80),(512,105),(512,147),(512,243),(1024,141),(2048,310),(4096,635)):
        for mode in ('OFF','ON','FAST'):
            for seed in (0,5,11,410):
                ids=list(range(1,n+1))
                if seed==0:
                    ids.reverse()
                else:
                    random.Random(seed).shuffle(ids)
                for shape in ('fixed','variable','pk'):
                    extra='' if shape=='pk' else ',s TEXT,v INTEGER'
                    ddl=f'xCREATE TABLE t(k INTEGER PRIMARY KEY CHECK(k>0){extra})'
                    if shape=='pk':
                        rows=(f"({k})" for k in ids)
                    elif shape=='fixed':
                        rows=(f"({k},'c{k:04d}',{k%100})" for k in ids)
                    else:
                        rows=("(%d,'%s',%d)" % (k,'x'*(k%13),-k*31) for k in ids)
                    batch='xINSERT INTO t VALUES '+','.join(rows)
                    yield f'{width}-{n}-{mode}-{seed}-{shape}',[
                        f'xPRAGMA page_size={width}',f'xPRAGMA secure_delete={mode}',ddl,
                        'xBEGIN',batch,'xCOMMIT','@','pSELECT k FROM t ORDER BY k','s','s','f']


if __name__=='__main__':
    exec_compare.histories=histories
    raise SystemExit(exec_compare.main())
