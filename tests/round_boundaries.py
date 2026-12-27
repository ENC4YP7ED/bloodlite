"""Boundary values for numeric conversion, rounding and date modifiers."""
from pathlib import Path
import math,sys,subprocess,tempfile,hashlib,os,json
os.environ.update(TZ='UTC',LC_ALL='C')
def cases():
    seeds = [0.0,0.5,1.0,1.5,5.5,6.0,6.5,7.5,63.5,255.5,1023.5,65535.5,
             2**30+0.5,2**49+0.5,2**51-0.5,2**51,2**52-0.5,2**52,2**53,1e16]
    for sign in (-1,1):
        for seed in seeds:
            f=float(seed*sign)
            for x in (math.nextafter(f,-math.inf),f,math.nextafter(f,math.inf)):
                s=repr(x)
                expr=f"round({s}),round({s},-2),CAST('{s}' AS NUMERIC),typeof(CAST('{s}' AS NUMERIC))"
                yield 'numeric '+s,["PRAGMA page_size=512; CREATE TABLE t(a REAL,b REAL,c,d TEXT);",
                    f"INSERT INTO t VALUES({expr});SELECT quote(a),quote(b),quote(c),d FROM t;",
                    "SELECT typeof(a),typeof(c),quote(c) FROM t;PRAGMA integrity_check;"]
    for sign in ('','-'):
        for s in ('0.0','0.005','0.04','0.004','5e-324','0.49999999999999994','0.5','0.5000000000000001','1.25','2.5'):
            for places in (-1,0,1,2,30):
                expr=f"round({sign}{s},{places})"
                yield f'zero {sign}{s} {places}',["CREATE TABLE q(v REAL);",f"INSERT INTO q VALUES({expr});SELECT hex(ieee754_to_blob({expr}));","SELECT quote(v),hex(ieee754_to_blob(v)) FROM q;PRAGMA integrity_check;"]
    for s in ('-0','-0.0','0.0','1','-1','1.25','1.9999999999999998','2.0','-4.0','5.999999999999999','6','6.1','-6','7','nan','1e309'):
        yield 'weekday '+s,[f"SELECT date('1999-12-31','weekday {s}'),date('2024-02-29','weekday {s}');"]
    for sign in ('+','-'):
        for amount in ('0.00049999','0.0005','0.00050001','0.0015','0.0055','1.2345','1.5','2.75','30000.9995'):
            for unit in ('seconds','days','months','years'):
                yield sign+amount+' '+unit,[f"SELECT strftime('%Y-%m-%d %H:%M:%f','2024-02-28 23:59:59.500','{sign}{amount} {unit}');"]
def sha(x):return None if x is None else hashlib.sha256(x).hexdigest()
def execute(path,folder,sql):
    p=subprocess.run([path,'-quote','case.db',sql],cwd=folder,capture_output=True,timeout=10)
    return dict(code=p.returncode,stdout=p.stdout.hex(),stderr=p.stderr.hex(),
                files={x.name:sha(x.read_bytes()) for x in folder.iterdir() if x.is_file()})
def check(ref,previous,candidate,dest):
    paths=list(map(lambda p:Path(p).resolve(),(ref,previous,candidate)))
    result=dict(hashes=list(map(lambda p:sha(p.read_bytes()),paths)),cases=[],counts=[0,0],steps=0)
    for name,sql in cases():
        with tempfile.TemporaryDirectory() as work:
            dirs=[Path(work)/str(k) for k in range(3)]
            for f in dirs:f.mkdir()
            rows=[]
            for stmt in sql:
                obs=[execute(p,folder,stmt) for p,folder in zip(paths,dirs)]
                assert obs[0]['code']==0 and not obs[0]['stderr']
                rows.append(dict(sql=stmt,outcomes=obs))
                result['steps']+=1
            same=[all(r['outcomes'][0]==r['outcomes'][k] for r in rows) for k in (1,2)]
            for k,ok in enumerate(same):result['counts'][k]+=ok
            result['cases'].append(dict(name=name,steps=rows,match=same))
    Path(dest).write_text(json.dumps(result,indent=2)+'\n')
    print(len(result['cases']),result['steps'],result['counts'])
    print('outliers',[(x['name'],x['match']) for x in result['cases'] if not all(x['match'])][:10])
    return int(result["counts"][1]!=len(result["cases"]))
if __name__=='__main__':raise SystemExit(check(*sys.argv[1:]))
