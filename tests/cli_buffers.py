"""CLI host regression checks for input ownership, output spans, and SQL limits.

Run with a previous BloodLite CLI and the candidate. SQLite cannot be used for
the application-specific size and failure diagnostics here.
"""
from pathlib import Path
import subprocess
import sys
import tempfile


def cases():
    for length in (256,4095,4096,4097,8191,8192,8193,16384,16385,55779,1048576,8388608,8388609):
        query=b"SELECT 7;"
        yield str(length), [':memory:'], b' '*(length-len(query))+query
    for name,args,query in [
        ('empty',[],b''), ('blank',[':memory:',''],b''),
        ('empty-prefix',['-cmd','',':memory:'],b'SELECT 7;'),
        ('commands',['-cmd','SELECT 1;','-cmd','SELECT 2;',':memory:'],b'SELECT 3;'),
        ('many',['-cmd','SELECT 1;',':memory:']+['SELECT 2;']*70,b''),
        ('separators',['-separator',';', '-nullvalue','N/A',':memory:'],b'SELECT 1,NULL;'),
        ('stdin-border',['-cmd','SELECT 1;',':memory:'],b' '*8388600),
        # Settings occupy a separate UTF-8 buffer, preserving the 8 MiB
        # cumulative SQL allowance even when a value follows a -cmd.
        ('ordered-just-fits',['-cmd','SELECT 1;','-separator','<>',':memory:'],
         b' '*(8388608-20)+b'SELECT 2,3;'),
        ('ordered-too-long',['-cmd','SELECT 1;','-separator','<>',':memory:'],
         b' '*(8388608-19)+b'SELECT 2,3;'),
        ('binary',[':memory:'],b"SELECT 1;\x00SELECT 2;\n"),
        ('utf8',[':memory:'],"SELECT 'é🌙';\n".encode()),
        ('streams',['case.db'],b'CREATE TABLE x(a);INSERT INTO x VALUES(1);SELECT * FROM x;\nSELECT * FROM missing;\n'),
        ('large-out',['case.db'],b'CREATE TABLE t(x);INSERT INTO t VALUES(zeroblob(100000));SELECT hex(x) FROM t;\nSELECT bad;'),
        ('mounted',['case.db'],b"ATTACH 'aux.db' AS aux;CREATE TABLE t(a);CREATE TABLE aux.tmp(x);INSERT INTO aux.tmp VALUES(1);SELECT * FROM aux.tmp;"),
    ]:
        yield name,args,query


def run(exe,args,data,file_input):
    with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryFile() as f:
        opts={'input':data}
        if file_input:
            f.write(b'ignored'+data)
            f.seek(7)
            opts={'stdin':f}
        p=subprocess.run([exe,*args],cwd=folder,timeout=30,capture_output=True,**opts)
        assert p.returncode in (0,1,2), p.returncode
        files={f.name:f.read_bytes() for f in Path(folder).iterdir() if f.is_file()}
        return p.returncode,p.stdout,p.stderr,files


def main():
    before,after=(Path(p).resolve() for p in sys.argv[1:])
    count=0
    for name,args,data in cases():
        for file_input in (False,True):
            base=run(before,args,data,file_input)
            test=run(after,args,data,file_input)
            assert test==base,(name,file_input,test[0],base[0],test[2][:100],base[2][:100])
            if name=='ordered-just-fits':
                assert test[:3]==(0,b'1\n2<>3\n',b'')
            if name in ('8388609','stdin-border','ordered-too-long'):
                assert test[:3]==(2,b'',b'bloodlite: cannot read SQL (8 MiB limit)\n')
            if name.isdecimal() and int(name)<=8388608:
                assert test[:3]==(0,b'7\n',b''),(name,test[0],test[2][:100])
            count+=1
    print(count,'exact host cases (pipes and offset regular files)')


if __name__=='__main__':
    main()
