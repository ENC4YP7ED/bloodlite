"""Replay shell status, output formatting and raw images under the host's default profile."""
import hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path

def cases():
    args = ["on","OFF","ON","Yes","yEs","nO","2","00","02","03A","04x","0xyz","0x2","0X20","0x","0x0",
            "0x0001","0x100000000","0x8000000000000000","-0","-1","+1","1.0","1e+1","1xxx","''","' 1'",
            "0x03a","12345678901234567","4294967296","256","18446744073709551616","12345678999999999999999999999999",
            "0xFFFFFFFF00000000","00.0","true","False","on off","on","foo bar baz","off","NO","x","0xCaFe"]
    for v in args:
        yield [], ".crlf on\n.crlf "+v+"\n.crlf\nselect 1, 'two';\n"
    yield [], ".crlf ON\n.help crlf\n.crlf\nselect 1;\n"
    yield [], ".crlf on\n.mode csv\nselect 1;\n.crlf off\nselect 2;\n.mode list\n.crlf\nselect 3;\n"
    yield ["-cmd",".crlf on"], ".crlf\nselect 'ok';\n"
    yield ["-newline","@@"], ".crlf on\nselect 5;\n.crlf off\nselect 6;\n"
    yield [], ".crlf\ncreate table t(a);begin;insert into t values(3);rollback;\n.crlf on\ninsert into t values(4);\nselect * from t;\n"
    yield [], ".crlf off\nselect char(10),char(13),char(10);\n.crlf on\nselect char(10),char(13),char(10);\n"

def digest(data):
    return hashlib.sha256(data).hexdigest()

def check(exe, wd, opts, sql):
    r=subprocess.run([exe,*opts,'case.db'],input=sql.encode(),capture_output=True,cwd=wd,timeout=20)
    return r.returncode,r.stdout,r.stderr,{x.name:x.read_bytes() for x in wd.iterdir() if x.is_file()}

def main(ref, product, dest):
    records=[]
    with tempfile.TemporaryDirectory() as home:
        os.environ.update(USERPROFILE=home,HOME=home,TZ='UTC',LC_ALL='C')
        for i,(opts,sql) in enumerate(cases()):
            with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b:
                steps=[]
                for flags,src in [(opts,sql),([],".crlf\nselect count(*) from sqlite_schema;\n")]:
                    x=check(ref,Path(a),flags,src)
                    y=check(product,Path(b),flags,src)
                    steps.append(dict(match=x==y,expected=[x[0],x[1].hex(),x[2].hex(),{k:digest(v) for k,v in x[3].items()}],
                                      actual=[y[0],y[1].hex(),y[2].hex(),{k:digest(v) for k,v in y[3].items()}]))
                    if x!=y:print(i,repr(src)[:60],repr(x[:3])[:130],repr(y[:3])[:130])
                records.append(dict(sql=sql,flags=opts,steps=steps))
    passed=sum(all(s['match'] for s in r['steps']) for r in records)
    dest.write_text(json.dumps(dict(passed=passed,total=len(records),sha256=[digest(f.read_bytes()) for f in [ref,product]],cases=records),indent=2)+'\n')
    print(passed,'of',len(records),'sessions,',len(records)*2,'steps')
    if passed!=len(records):raise SystemExit(1)
if __name__=='__main__':
    main(*(Path(x).resolve() for x in sys.argv[1:]))
