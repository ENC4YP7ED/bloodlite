"""Host file scalar comparisons. Random name invariants are not byte equality."""
from pathlib import Path
import tempfile, hashlib, subprocess, json, os, re, argparse
def sha(x):return hashlib.sha256(x).hexdigest()
def tests():
    for idx,expr in enumerate(["NULL","''","'empty'","'binary'","'blob.bin'","'missing'","'two words'","'é-雪'",
                              "1","12.5","x'62696E617279'","'binary'||char(0)||'x'","'dir/../empty'",
                              "'dir'","'dir/file'","realpath('binary')","substr('binarystuff',1,6)","'binary/'"]):
        yield 'read-'+str(idx),[f"SELECT typeof(readfile({expr})),length(readfile({expr})),hex(readfile({expr}));"]
    if os.name=='posix':
        for name,expr in [('symlink',"'link'"),('dangling',"'absent-link'"),('cycle',"'loop'"),('raw',"X'FF0078'")]:
            yield name,[f"SELECT quote(readfile({expr}));"]
    for f in ('readfile','shell_temp_filename'):
        for i,args in enumerate(('','1,2')):
            yield f+'-arity-'+str(i),[f"SELECT {f}({args});"]
    yield "catalog",["SELECT name,flags,narg FROM pragma_function_list WHERE name IN ('readfile','shell_temp_filename');select capable('readfile'),capable('shell_temp_filename');"]
    yield "empty-and-absent",["SELECT quote(readfile('empty')),quote(readfile('absent')),quote(readfile(NULL));"]
    yield "dead-arm",["SELECT CASE WHEN 0 THEN readfile('.') ELSE 'done' END,coalesce('hello',readfile('.'));"]
    yield "two-reads",["SELECT quote(readfile('binary')),quote(readfile('empty')),quote(readfile('binary'));"]
    yield "columns",["CREATE TABLE t(path TEXT,b BLOB);INSERT INTO t(path) VALUES('binary'),('empty'),('absent'),(null);",
                     "UPDATE t SET b=readfile(path);SELECT path,quote(b) FROM t ORDER BY rowid;",
                     "SELECT length(b),quote(b) FROM t;PRAGMA integrity_check;"]
    yield "rollback",["CREATE TABLE t(b BLOB);INSERT INTO t VALUES(readfile('empty'));",
                      "BEGIN;UPDATE t SET b=readfile('blob.bin');SELECT length(b) FROM t;ROLLBACK;",
                      "SELECT quote(b) FROM t;PRAGMA integrity_check;"]
    yield "file-payload",["CREATE TABLE t(b BLOB);","INSERT INTO t VALUES(readfile('blob.bin'));",
                          "SELECT length(b),hex(substr(b,155,8)) FROM t;PRAGMA integrity_check;"]
    for trust in ('on','off'):
        prefix='PRAGMA trusted_schema='+trust+';'
        for key,history in [
            ('view',["CREATE VIEW v AS SELECT readfile('binary') AS b;","SELECT * FROM v;"]),
            ('quoted-view',["CREATE VIEW v AS SELECT \"readfile\"('binary') AS v;","SELECT * FROM v;"]),
            ('trigger',["CREATE TABLE t(k);CREATE TRIGGER tr AFTER INSERT ON t BEGIN SELECT readfile('binary');END;","INSERT INTO t VALUES(1);","SELECT * FROM t;"]),
            ('trigger-when',["CREATE TABLE t(k);CREATE TRIGGER tr AFTER INSERT ON t WHEN readfile('binary') IS NOT NULL BEGIN SELECT 1;END;","INSERT INTO t VALUES(1);","SELECT * FROM t;"]),
            ('index',["CREATE TABLE t(k);","CREATE INDEX ix ON t(readfile(k));"]),
            ('partial',["CREATE TABLE t(k);","CREATE INDEX ix ON t(k) WHERE readfile(k) IS NOT NULL;"]),
            ('generated',["CREATE TABLE t(k,b AS (readfile(k)));"]),
            ('check',["CREATE TABLE t(k CHECK(readfile(k) IS NULL));"]),
            ('default',["CREATE TABLE t(k DEFAULT (readfile('binary')));","INSERT INTO t DEFAULT VALUES;","SELECT * FROM t;"]),
            ('temp-generated',["CREATE TABLE t(k,b AS (shell_temp_filename(k)));"]),
            ('temp-view',["CREATE VIEW v AS SELECT shell_temp_filename('db') AS s;","SELECT typeof(s),substr(s,-3) FROM v;"])]:
            yield key+'-'+trust,[prefix+sql for sql in history]
def run(exe,cwd,steps,options):
    rows=[]
    for sql in steps:
        p=subprocess.run([exe,*options,'probe.db',sql],cwd=cwd,capture_output=True,timeout=10)
        state={f.name:sha(f.read_bytes()) for f in cwd.glob('probe.db*') if f.is_file()}
        rows.append((dict(stdout=sha(p.stdout),stderr=sha(p.stderr),exit=p.returncode,images=state),p.stdout,p.stderr))
    for f in cwd.glob('probe.db*'):f.unlink()
    return rows
def random_names(exe,cwd):
    # Avoid embedding OS-specific paths, names or process identifiers in the report.
    suffixes=[('NULL',''),("''",''),("'.db'",'.db'),('123','123'),("x'61620063'",'ab'),("'é-雪'",'é-雪'),("'sub/dir'",'sub/dir')]
    sql=''.join('SELECT shell_temp_filename('+s+');' for s,v in suffixes)
    sql+=''.join("SELECT shell_temp_filename('db');" for _ in range(128))
    p=subprocess.run([exe,':memory:',sql],cwd=cwd,capture_output=True,timeout=10)
    outputs=p.stdout.decode('utf-8').splitlines()
    expected=[v for s,v in suffixes]+['db']*128
    prefixes=set()
    ids=set()
    for line,ext in zip(outputs,expected):
        m=re.fullmatch(r'(.*[/\\])temp-([0-9a-z]{31})\.'+re.escape(ext),line)
        if m:
            prefixes.add(m.group(1))
            ids.add(m.group(2))
    good=not p.stderr and p.returncode==0 and len(outputs)==len(expected)==len(ids) and len(prefixes)==1
    return dict(valid=good,count=len(outputs),distinct=len(ids)),prefixes
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('reference','subject','report'):parser.add_argument(name,type=Path)
    parser.add_argument('--diagnose',action='store_true')
    parser.add_argument('--portable',action='store_true')
    a=parser.parse_args()
    pair=[p.resolve() for p in (a.reference,a.subject)]
    d=dict(reference=sha(pair[0].read_bytes()),subject=sha(pair[1].read_bytes()),platform=os.name,portable=a.portable,steps=0,passed=0,cases=[])
    with tempfile.TemporaryDirectory() as work:
        cwd=Path(work)
        for i,n in enumerate(['binary','empty','blob.bin','é-雪','two words','1','12.5']):
            (cwd/n).write_bytes([b'\0\xff\r\n\x7f',b'',bytes(range(256))*22][i] if i<3 else bytes([65+i,0,254]))
        (cwd/'dir').mkdir()
        (cwd/'dir/file').write_bytes(b'yes')
        if os.name=='posix':
            for src,dst in [('binary','link'),('nope','absent-link'),('loop','loop')]:os.symlink(src,cwd/dst)
            (cwd/os.fsdecode(b'\xff')).write_bytes(b'raw')
        original={f.name:sha(f.read_bytes()) for f in cwd.iterdir() if f.is_file() and not f.is_symlink()}
        for name,steps in tests():
            left,right=[run(exe,cwd,steps,['-newline','\x1e'] if a.portable else []) for exe in pair]
            group=dict(name=name,passed=True,steps=[])
            for sql,l,r in zip(steps,left,right,strict=True):
                diff=[k for k in l[0] if l[0][k]!=r[0][k]]
                group['steps'].append(dict(sql_sha256=sha(sql.encode()),expected=l[0],actual=r[0],differences=diff))
                d['steps']+=1
                if diff:
                    group['passed']=False
                    if a.diagnose:print(name,diff,repr(l[1:])[:1024],repr(r[1:])[:1024])
            d['cases'].append(group)
            d['passed']+=group['passed']
        ref,sub=[random_names(exe,cwd) for exe in pair]
        d['random_name_checks']=dict(reference=ref[0],subject=sub[0],same_prefix=ref[1]==sub[1])
        assert original=={f.name:sha(f.read_bytes()) for f in cwd.iterdir() if f.is_file() and not f.is_symlink()}
    d['failed']=len(d['cases'])-d['passed']
    a.report.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
    print(d['passed'],len(d['cases']),d['steps'],d['random_name_checks'])
    return int(d['failed']!=0 or not (ref[0]['valid'] and sub[0]['valid'] and ref[1]==sub[1]))
if __name__=='__main__':raise SystemExit(main())
