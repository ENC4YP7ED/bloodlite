#!/usr/bin/env python3
"""Check binary output and file bytes in 100 deterministic offline sessions."""
import random, subprocess, sys, json, tempfile, pathlib, hashlib
P=pathlib.Path
ref,sub=[str(P(s).resolve()) for s in sys.argv[1:3]]
def shell(cmd,root,sql,mode):
    r=subprocess.run([cmd,'-'+mode,'-header','data.db'],input=sql.encode(),cwd=root,capture_output=True,timeout=10)
    path=root/'data.db'
    return r.returncode,r.stdout,r.stderr,path.read_bytes() if path.exists() else b''
def inputs(seed):
    rng=random.Random(seed)
    mode=['list','tabs','json','csv','quote'][seed%5]
    names=["O''Brien","红","Hello, world","Über","Coffee ☕","Fish & chips",'un"quoted','x;y','', 'Line\nbreak']
    values=[]
    ids=list(range(1,rng.randint(9,65)))
    rng.shuffle(ids)
    for i in ids:
        label=rng.choice(names)
        n=rng.randint(-25000000,25000000)
        f=rng.randint(-2000,2000)/8.0
        blob=rng.randbytes(rng.randrange(0,12)).hex()
        values.append(f"({i},'{label}',{n},{f},x'{blob}')")
    yield 'BEGIN;\nCREATE TABLE t(id INTEGER PRIMARY KEY, label TEXT, n INTEGER, price REAL, payload BLOB);\nINSERT INTO t VALUES '+','.join(values)+';\nCOMMIT;\n',mode
    yield "SELECT id,label,n,price,hex(payload) AS tag FROM t WHERE n<15000000 ORDER BY price DESC,id LIMIT 14;\n",mode
    yield "UPDATE t SET n=n+1 WHERE id=2;\nSELECT count(*),sum(n),min(id),max(price) FROM t;\n",mode
    yield "BEGIN; DELETE FROM t WHERE id=2; ROLLBACK;\nSELECT * FROM t WHERE id<=3;\n",mode
    yield "DELETE FROM t WHERE id=3;\nINSERT INTO t (label,n) VALUES ('new',9);\nSELECT id,label FROM t ORDER BY id DESC LIMIT 3;\n",mode
def execute(seed):
    with tempfile.TemporaryDirectory() as d:
        roots=[P(d)/n for n in ('a','b')]
        for root in roots:root.mkdir()
        for step,(sql,m) in enumerate(inputs(seed)):
            a,b=[shell(cmd,root,sql,m) for cmd,root in zip((ref,sub),roots)]
            if a!=b or a[0]:
                for field,x,y in zip(('exit','stdout','stderr','db'),a,b):
                    if x==y:continue
                    p=next((k for k,(u,v) in enumerate(zip(x,y)) if u!=v),min(len(x),len(y))) if field!='exit' else 0
                    return [seed,step,field,p,str(x[p:p+24]) if field!='exit' else x,str(y[p:p+24]) if field!='exit' else y]
                return [seed,step,'reference-error',str(a[2])]
            r=subprocess.run([ref,'-readonly','data.db','PRAGMA integrity_check;'],cwd=roots[1],capture_output=True,timeout=10)
            assert (r.returncode,r.stdout,r.stderr)==(0,b'ok\n',b'')
        return [seed,"ok",hashlib.sha256(b[3]).hexdigest()]
rows=[execute(j) for j in range(100)]
bad=[x for x in rows if x[1]!='ok']
print(len(rows)-len(bad),'passed,',len(bad),'failed')
print(*bad[:10],sep='\n')
P('sequence-results.json').write_text(json.dumps(rows,indent=2)+'\n')
sys.exit(bool(bad))
