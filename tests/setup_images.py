"""Verify SQLLogicTest database images at each setup boundary, without executing SELECTs."""
from pathlib import Path
import tempfile,subprocess,re,sys,hashlib


def segments(src):
    group=[]
    for block in re.split(r'\n\s*\n',Path(src).read_text().strip()):
        kind,_,sql=block.partition('\n')
        if kind.startswith('query '):
            if group:
                yield group
                group=[]
        elif kind.startswith("statement ok"):
            if not re.match(r'(?i)^(CREATE TABLE|CREATE INDEX|INSERT INTO)\s+',sql) or ';' in sql or re.search(r'(?im)^\s*\.|\b(load_extension|readfile|writefile|shell|attach|detach|system|edit|pragma|vacuum)\s*\(?',sql):
                raise ValueError("unexpected setup statement")
            group.append(sql)
    if group:
        yield group


with tempfile.TemporaryDirectory() as work:
    oracle,subject,fixture=sys.argv[1:4]
    paths=[Path(work)/name for name in ('ref.db','test.db')]
    success=True
    for group in segments(fixture):
        for cmd,path in zip([oracle,subject],paths):
            subprocess.run([cmd,str(path),';'.join(group)+';'],check=True,capture_output=True,timeout=60)
        a,b=[path.read_bytes() for path in paths]
        integrity=subprocess.run([oracle,str(paths[1]),'pragma integrity_check;'],check=True,capture_output=True)
        print(len(group),len(b),'exact' if a==b else 'different',hashlib.sha256(b).hexdigest(),integrity.stdout.decode().strip())
        success=success and a==b and integrity.stdout==b'ok\n'
    sys.exit(int(not success))
