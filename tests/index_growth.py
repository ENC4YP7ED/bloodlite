"""Physical index page layouts at a split and after DROP and reuse."""
import random
import exec_compare
from released_roots import batch


def histories():
    for suffix,ddl in (
        ('without','xCREATE TABLE t(k INTEGER PRIMARY KEY,s TEXT,v INT) WITHOUT ROWID'),
        ('unique','xCREATE TABLE t(k INTEGER PRIMARY KEY,s TEXT UNIQUE,v INT)')):
        for mode in ('OFF','ON','FAST'):
            for width,n in ((512,55),(512,42),(512,43),(512,48),(512,50),(512,51),(512,56),(512,60),
                            (1024,95),(1024,105),(1024,110),(4096,332),(4096,370),(4096,400)):
                yield f"{suffix}-{mode}-{width}-{n}",[
                    f'xPRAGMA page_size={width}',f'xPRAGMA secure_delete={mode}',ddl,'xBEGIN',
                    batch(1,n+1),'@','xDROP TABLE t','@',ddl,'@','xCOMMIT','@']


    # Keep table rowids increasing while varying the order of the
    # secondary keys. Check serialized bytes after an append or delete.
    for width,n in ((512,48),(1024,95)):
        for mode in ('OFF','ON','FAST'):
            for kind in ('unique','indexed'):
                base='xCREATE TABLE t(k INTEGER PRIMARY KEY,s TEXT'+(' UNIQUE' if kind=='unique' else '')+',v INTEGER)'
                index=['xCREATE INDEX ix ON t(s)'] if kind=='indexed' else []
                for seed in range(5):
                    ids=list(range(1,n+1))
                    if seed==0:
                        ids.reverse()
                    elif seed!=1:
                        random.Random(seed).shuffle(ids)
                    rows=','.join(f"({idx},'c{k:04d}',{k%100})" for idx,k in enumerate(ids,1))
                    for suffix,extra in (('start',[]),('append',[f"xINSERT INTO t VALUES({n+1},'x',2)"]),
                                         ('delete',["xDELETE FROM t WHERE k=16"])):
                        label=f'{width}-{mode}-{kind}-{seed}-{suffix}'
                        setup=[f'xPRAGMA page_size={width}',f'xPRAGMA secure_delete={mode}',base]+index
                        yield label,setup+['xBEGIN','xINSERT INTO t VALUES '+rows]+extra+[
                            'xCOMMIT','@','pSELECT k,s,v FROM t ORDER BY k','s','s','f']


if __name__=='__main__':
    exec_compare.histories=histories
    raise SystemExit(exec_compare.main())
