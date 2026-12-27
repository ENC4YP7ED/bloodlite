#!/usr/bin/env python3
"""Linux shell export probes in isolated scratch directories.
Compare streams, status, complete files and close counts for the two output leaves.
The protection checks are BloodLite-specific, outside the compatibility score.
"""
from pathlib import Path
import ctypes, hashlib, json, os, stat, struct, subprocess, sys, tempfile
PIN='cff8823697f67068f11eb2ca988a875c3c3b839895f6ac35635df0f7a14f8072'
def sha(b):return hashlib.sha256(b).hexdigest()
def cases():
    yield 'read-write-read', "SELECT hex(readfile('a')),writefile('a','1'),hex(readfile('a'));"
    yield 'local-alias', "SELECT writefile('./a',X'00FF'),hex(readfile('./a')),hex(readfile('a'));"
    yield 'reread', "SELECT writefile('a','1'),hex(readfile('seed')),hex(readfile('a'));"
    yield 'twice', "SELECT writefile('a','one'),hex(readfile('seed')),writefile('a','two'),hex(readfile('a'));"
    yield 'failure-middle', "SELECT writefile('a','one'),writefile('seed/b','bad'),hex(readfile('seed')),writefile('b','two');"
    yield 'failure-late', "SELECT writefile('a','one'); SELECT writefile('seed/b','bad',384); SELECT writefile('b','no');"
    yield 'failure-fallback', "SELECT coalesce(writefile('seed/b','bad'),writefile('b',X'00FF'));"
    yield 'rollback', "BEGIN;SELECT writefile('a','one');ROLLBACK;SELECT hex(readfile('a'));"
    yield 'attach', "SELECT writefile('a','one');ATTACH 'aux.db' AS other;SELECT hex(readfile('a'));"
    yield 'attach-before', "ATTACH 'aux.db' AS other; SELECT writefile('b',readfile('seed'));"
    yield 'where', "SELECT writefile('a','no') WHERE 2=3;"
    yield 'lazy', "SELECT CASE WHEN 0 THEN writefile('a','no') ELSE writefile('b','yes') END;"
    yield 'limit', "SELECT writefile('a','no') LIMIT 0;"
    yield 'quoted', 'SELECT "writefile"(\'b\',\'yes\');'
    yield 'rows', "WITH v(x) AS (VALUES('a'),('bbb'),('x')) SELECT writefile('b',x),hex(readfile('b')) FROM v;"
    yield 'prep-error', "SELECT writefile('a','no'),unknown_col;"
    yield 'empty', "SELECT writefile('a',NULL),length(readfile('a'));"
    yield 'read-missing', "SELECT hex(readfile('b')),writefile('b','new'),hex(readfile('b'));"
    yield 'blocked-read', "SELECT writefile('a','ok'),hex(readfile('seed')),writefile('seed/b','bad',384);"
    yield 'failed-then-read', "SELECT writefile('seed/b','bad'),hex(readfile('seed'));"
def perform(exe,sql,guard=False):
    with tempfile.TemporaryDirectory(prefix='bl-export-') as td:
        path=Path(td)
        (path/'seed').write_bytes(b'\x00s\xff')
        (path/'a').write_bytes(b'old')
        (path/'main.db').write_bytes(b'')
        (path/'aux.db').write_bytes(b'')
        if guard:
            (path/'soft').symlink_to('seed')
            os.link(path/'seed',path/'hard')
        env=dict(HOME='.',TMPDIR='.',SQLITE_TMPDIR='.',TZ='UTC',LC_ALL='C',LANG='C')
        libc=ctypes.CDLL(None,use_errno=True)
        fd=libc.inotify_init1(os.O_CLOEXEC|os.O_NONBLOCK)
        if fd<0:raise OSError(ctypes.get_errno(),'inotify_init1')
        try:
            if libc.inotify_add_watch(fd,os.fsencode(td),40)<0:raise OSError(ctypes.get_errno(),'inotify_add_watch')
            p=subprocess.run([exe,'main.db',sql],cwd=td,env=env,input=b'',capture_output=True,timeout=10,umask=0o077)
            writes=[]
            while True:
                try:events=os.read(fd,65536)
                except BlockingIOError:break
                k=0
                while k<len(events):
                    _,mask,_,size=struct.unpack_from('iIII',events,k)
                    name=events[k+16:k+16+size].split(b'\0')[0].decode()
                    if mask&16384:raise ValueError('inotify overflow')
                    if mask&8 and name in ('a','b'):writes.append(name)
                    k+=16+size
        finally:os.close(fd)
        files={}
        for f in path.iterdir():
            if f.is_symlink():assert guard and f.name=='soft' and os.readlink(f)=='seed';continue
            assert f.is_file() and f.name in ('a','b','seed','main.db','aux.db','hard')
            files[f.name]=dict(sha256=sha(f.read_bytes()),mode=stat.S_IMODE(f.stat().st_mode))
        assert files['seed']['sha256']==sha(b'\x00s\xff')
        assert p.returncode in (0,1)
        return dict(stdout=p.stdout.hex(),stderr=p.stderr.hex(),status=p.returncode,files=files,writes=writes)
def main():
    if len(sys.argv)!=3 or not sys.platform.startswith("linux") or not __debug__:raise SystemExit("export_history.py ORACLE CLI")
    ref,cli=[Path(a).resolve(strict=True) for a in sys.argv[1:]]
    assert sha(ref.read_bytes())==PIN and not ref.samefile(cli)
    report=dict(reference=PIN,subject=sha(cli.read_bytes()),cases=[],protections=[])
    for name,sql in cases():
        a,b=[perform(f,sql) for f in (ref,cli)]
        assert a==perform(ref,sql) and b==perform(cli,sql)
        diff=[k for k in a if a[k]!=b[k]]
        report['cases'].append(dict(name=name,sql=sql,oracle=a,subject=b,differences=diff))
        if diff:print(name,diff,file=sys.stderr)
    for leaf in ('soft','hard','main.db','main.db-wal','main.db-journal','main.db-shm','./main.db'):
        v=perform(cli,f"SELECT writefile('{leaf}','never');",True)
        assert v['stdout']=='0a' and v['status']==0 and not v['stderr'] and not v['writes']
        assert v['files']['main.db']['sha256']==sha(b'') and v['files']['hard']['sha256']==sha(b'\x00s\xff')
        report['protections'].append(leaf)
    report['passed']=sum(not x['differences'] for x in report['cases'])
    print(json.dumps(report,indent=2))
    print(report['passed'],len(report['cases']),report['protections'],file=sys.stderr)
    return int(report['passed']!=len(report['cases']))
if __name__=='__main__':raise SystemExit(main())
