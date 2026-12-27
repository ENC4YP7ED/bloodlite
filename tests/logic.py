"""Run SELECT statements from an externally supplied SQLLogicTest corpus.
The reference executable computes answers anew. No sorting or normalization.
Run: python3 logic.py sqlite3 bloodlite path/to/select1.test [report.json]
"""
import sys,json,re,subprocess,tempfile,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ref,sub,src=[Path(x).resolve() for x in sys.argv[1:4]]
raw=src.read_bytes()
parts=re.split(r'\n\s*\n',raw.decode().strip())
queries=[]
statements=[]
segments=[]
start=0
for block in parts:
    if re.fullmatch(r'hash-threshold \d+', block): continue
    kind,rest=block.split('\n',1)
    sql=rest.split('\n----',1)[0].strip()
    if ';' in sql or re.search(r'(?im)^\s*\.|\b(load_extension|readfile|writefile|shell|attach|detach|system|edit|pragma|vacuum)\s*\(?',sql):
        raise SystemExit("fixture contains unsupported commands")
    if kind.startswith("statement ok") and re.match(r'(?i)^(CREATE TABLE|CREATE INDEX|INSERT INTO)\s+',sql):
        if start<len(queries):
            segments.append((statements,range(start,len(queries))))
            statements=[]
            start=len(queries)
        statements.append(sql)
    elif kind.startswith('query ') and sql.upper().startswith('SELECT '):queries.append(sql)
    else: raise SystemExit("unsupported SQLLogicTest directive")
segments.append((statements,range(start,len(queries))))
def run(exe,path,sql,read):
    cmd=[str(exe),*(['-readonly','-quote','-header'] if read else []),str(path),sql]
    try:
        r=subprocess.run(cmd,capture_output=True,timeout=10 if read else 120)
        return r.returncode,r.stdout,r.stderr
    except subprocess.TimeoutExpired:
        return -1,b'',b'timeout'
def check(i):
    sql=queries[i]+';'
    x=run(ref,left,sql,True)
    y=run(sub,right,sql,True)
    if x==y and x[0]==0:return None
    def desc(r):return dict(exit=r[0],stdout=hashlib.sha256(r[1]).hexdigest(),stderr=hashlib.sha256(r[2]).hexdigest(),error=r[2].split(b'\n')[0][:115].decode('utf-8','replace'))
    # Diagnostic only. Raw stream mismatches always remain failures.
    lines_x=x[1].splitlines(keepends=True)
    lines_y=y[1].splitlines(keepends=True)
    reordered=(x[0]==y[0]==0 and x[2]==y[2] and lines_x[:1]==lines_y[:1] and sorted(lines_x[1:])==sorted(lines_y[1:]))
    return dict(case=i+1,expected=desc(x),actual=desc(y),same_lines=reordered)
with tempfile.TemporaryDirectory() as work:
    left=Path(work)/'reference.db'
    right=Path(work)/'candidate.db'
    bad=[]
    images=[]
    for statements,batch in segments:
        if statements:
            setup=';'.join(statements)+';'
            a=run(ref,left,setup,False)
            b=run(sub,right,setup,False)
            if a!=b or a[0]!=0:raise SystemExit(f'mismatched fixture setup {a!r} {b!r}')
            images.append(dict(statements=len(statements),exact=left.read_bytes()==right.read_bytes(),reference=hashlib.sha256(left.read_bytes()).hexdigest(),candidate=hashlib.sha256(right.read_bytes()).hexdigest()))
        with ThreadPoolExecutor(max_workers=4) as pool:
            bad.extend(r for r in pool.map(check,batch) if r is not None)
report=dict(suite=src.name,sha256=hashlib.sha256(raw).hexdigest(),setup=images,queries=len(queries),passed=len(queries)-len(bad),failed=len(bad),same_lines=sum(r["same_lines"] for r in bad),failures=bad)
Path(sys.argv[4] if len(sys.argv)>4 else 'logic-results.json').write_text(json.dumps(report,indent=2))
print(report['passed'],'passed,',report['failed'],'failed')
for row in bad[:8]:print(row['case'],row['actual']['error'])
print('same lines in another order',report['same_lines'])
print('setup image parity',images)
sys.exit(int(bool(bad) or not all(i['exact'] for i in images)))
