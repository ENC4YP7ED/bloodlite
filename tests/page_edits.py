"""Measure complete file bytes on index rebuilds and page edits."""
import tempfile,subprocess,pathlib,sys,json,hashlib
ref,sub=[pathlib.Path(p).resolve() for p in sys.argv[1:3]]
def data():
    for k in ['on','off','fast']:
        for index in ['','create index ix on t(v);']:
            for sql in ('delete from t','delete from t where id=2','delete from t where id in(2,3)','drop table t','update t set v=42 where id=2',"update t set v='longer replacement' where id=1","delete from t where id=3;insert into t values(3,'last');"):
                yield 'pragma secure_delete='+k+';create table t(id integer primary key,v);'+index+"insert into t values(1,'alpha'),(2,'bravo'),(3,'charl');"+sql
    for target in ['',' t',' i',' main.i',' binary',' nocase']:
        for cols in ['v','v desc','v collate nocase','lower(v)','v desc,q']:
            yield "create table t(q integer primary key,v);create index i on t("+cols+");insert into t values(1,'c'),(2,'B'),(3,'a'); reindex"+target+";"
    for target in ['',' t',' binary']:
        yield "create table t(x primary key) without rowid;insert into t values(3),(2),(1);reindex"+target+";"
def call(exe,path,sql):
    r=subprocess.run([exe,path,sql],capture_output=True,timeout=10)
    img=path.read_bytes() if path.exists() else None
    return r.returncode,r.stdout,r.stderr,img
bad=[]
rows=list(data())
for i,q in enumerate(rows):
    with tempfile.TemporaryDirectory() as w:
        x,y=[call(exe,pathlib.Path(w)/file,q) for exe,file in [(ref,'a.db'),(sub,'b.db')]]
        if x!=y or x[0]!=0:
            pos=next((k for k,(a,b) in enumerate(zip(x[3] or b'',y[3] or b'')) if a!=b),None)
            bad.append(dict(sql=q,offset=pos,errors=repr(y[2])))
            if len(bad)<=10:print(i,q[:30],q[-48:],pos,y[2][:100])
print(len(rows)-len(bad),'passed,',len(bad),'failed')
pathlib.Path('page_edits-results.json').write_text(json.dumps(dict(total=len(rows),failures=bad),indent=2))
sys.exit(int(bool(bad)))