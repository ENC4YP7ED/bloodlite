"""Exploratory multi-page index / WITHOUT ROWID records before and after DROP."""
from released_roots import batch
import exec_compare

def histories():
    for kind,ddl in (
        ('without','xCREATE TABLE t(k INTEGER PRIMARY KEY,s TEXT,v INT) WITHOUT ROWID'),
        ('unique','xCREATE TABLE t(k INTEGER PRIMARY KEY,s TEXT UNIQUE,v INT)')):
        for mode in ('OFF','ON','FAST'):
            yield f"{kind}-{mode}",['xPRAGMA page_size=512',f'xPRAGMA secure_delete={mode}',ddl,'xBEGIN',batch(1,56),'@','xDROP TABLE t','@',ddl,'@','xCOMMIT','@']

if __name__=="__main__":
    import hashlib,json,sys
    from pathlib import Path
    trace=exec_compare.trace
    pending=[]
    results=[]
    def digest(b):
        return None if b is None else dict(length=len(b),sha256=hashlib.sha256(b).hexdigest())
    def audited(program,commands):
        obs=trace(program,commands)
        if not pending:
            pending.append(obs)
        else:
            ref=pending.pop()
            record=dict(images={},sqlite_exit=ref['status'],bloodlite_exit=obs['status'])
            for field in ('stdout','stderr'):
                record[field]=[digest(x[field]) for x in (ref,obs)]
            for name in sorted(set(ref['files'])|set(obs['files'])):
                a,b=(d['files'].get(name) for d in (ref,obs))
                r=dict(sqlite=digest(a),bloodlite=digest(b),exact=a==b)
                if a is not None and b is not None and a!=b:
                    delta=[i for i,(l,h) in enumerate(zip(a,b)) if l!=h]
                    r['different_bytes']=len(delta)+abs(len(a)-len(b))
                    i=delta[0] if delta else min(len(a),len(b))
                    r.update(first_offset=i,page=1+i//512,sqlite_hex=a[i:i+12].hex(),bloodlite_hex=b[i:i+12].hex())
                record['images'][name]=r
            results.append(record)
        return obs
    exec_compare.trace=audited
    exec_compare.histories=histories
    status=exec_compare.main()
    if '--report' in sys.argv:
        path=Path(sys.argv[sys.argv.index('--report')+1])
        report=json.loads(path.read_text())
        report['evidence']={k:r for (k,_),r in zip(histories(),results,strict=True)}
        path.write_text(json.dumps(report,indent=2)+'\n')
    raise SystemExit(status)
