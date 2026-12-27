"""Emit CLI test batches for the Windows CLI and standalone WASM runner.

The five original SQLLogicTest fixtures remain external. Each chunk has a
single digest of the unmodified output stream. Use logic.py for per-query
diagnostics and individual process isolation.
"""
from pathlib import Path
import tempfile,hashlib,sys,json,subprocess,re

def parse(path):
    raw=Path(path).read_bytes()
    chunks=[]
    for block in re.split(r'\n\s*\n',raw.decode().strip()):
        if re.fullmatch(r'hash-threshold \d+',block):continue
        kind,rest=block.split('\n',1)
        sql=rest.split('\n----',1)[0].strip()
        if ';' in sql or re.search(r'(?im)^\s*\.|\b(load_extension|readfile|writefile|shell|attach|detach|system|edit|pragma|vacuum)\s*\(?',sql):
            raise SystemExit("fixture contains unsupported commands")
        select=kind.startswith('query ') and sql.upper().startswith('SELECT ')
        if not select and not (kind.startswith("statement ok") and re.match(r'(?i)^(CREATE TABLE|CREATE INDEX|INSERT INTO)\s+',sql)):
            raise SystemExit("bad SQLLogicTest directive")
        if not chunks or chunks[-1][0]!=select or (select and len(chunks[-1][1])>=80):
            chunks.append((select,[]))
        chunks[-1][1].append(sql+';\n')
    return chunks

def digest(data):
    return hashlib.sha256(data).hexdigest()

def corpus(ref,root):
    for i in range(1,6):
        name='select'+str(i)
        steps=[]
        count=0
        with tempfile.TemporaryDirectory() as work:
            for read,sql in parse(root/(name+'.test')):
                flags=['-readonly','-quote','-header'] if read else []
                cmd=[ref,*flags,'case.db']
                proc=subprocess.run(cmd,cwd=work,input=''.join(sql).encode(),capture_output=True,timeout=60)
                assert proc.returncode==0 and not proc.stderr,(name,proc.stderr[:250])
                if read:count+=len(sql)
                steps.append(dict(code=0,sql=''.join(sql),stdin=True,database='case.db',flags=flags,
                                  stdout=digest(proc.stdout),stderr=digest(proc.stderr),
                                  db=digest(Path(work,'case.db').read_bytes())))
            print(name,count,'queries,',len(steps),'steps')
        yield dict(name=name,steps=steps)

if __name__=='__main__':
    ref,root=[Path(p).resolve() for p in sys.argv[1:3]]
    data=list(corpus(ref,root))
    Path('reference-streams.json').write_text(json.dumps(data,separators=(',',':')),encoding='utf8')
