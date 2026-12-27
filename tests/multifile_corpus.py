"""Generate per-session digests and identical seed files for native multi-file hosts."""
from pathlib import Path
from itertools import chain
import base64, hashlib, json, os, subprocess, sys, tempfile
import attached_compare as attachments
import clone_compare as clones
import clone_extra
from catalog_vacuum import make_seed

def capture(exe, wd, sql, database='data.db', stdin=True):
    script=sql+'\n' if stdin else sql
    args=[exe,database] if stdin else [exe,database,script]
    result=subprocess.run(args,cwd=wd,input=script.encode() if stdin else b'',
                          capture_output=True,timeout=25,env=dict(os.environ,TZ='UTC',LC_ALL='C'))
    digest=lambda b:hashlib.sha256(b).hexdigest()
    files={p.name:digest(p.read_bytes()) for p in sorted(wd.iterdir()) if p.is_file()}
    return dict(database=database,stdin=stdin,sql=script,code=result.returncode,
                stdout=digest(result.stdout),stderr=digest(result.stderr),files=files)

def generate(exe):
    import next_features, once_compare
    for name,scripts in next_features.cases():
        with tempfile.TemporaryDirectory() as d:
            yield dict(name='extra-'+name,steps=[capture(exe,Path(d),s) for s in scripts])
    for name,scripts in once_compare.cases():
        if not name.startswith(('csv-once-on-', 'csv-output-on-', 'json-once-off-', 'json-output-off-')):
            continue
        with tempfile.TemporaryDirectory() as d:
            yield dict(name='output-'+name,steps=[capture(exe,Path(d),s) for s in scripts])
    for mode in ('FULL','INCREMENTAL'):
        for count in (6,7,10,20,25,38):
            for indexed in (False,True):
                with tempfile.TemporaryDirectory() as d:
                    wd=Path(d)
                    setup=make_seed(512,mode,count,0,indexed)
                    init=capture(exe,wd,setup,'source.db')
                    assert init['code']==0
                    seed=(wd/'source.db').read_bytes()
                    steps=[capture(exe,wd,f'DROP TABLE x{i:03};','source.db') for i in range(1,count)]
                    assert all(s['code']==0 for s in steps)
                    yield dict(name=f'drop-{mode}-{count}-{int(indexed)}',seed=base64.b64encode(seed).decode(),steps=steps)
    for tag,scripts in attachments.cases():
        with tempfile.TemporaryDirectory() as d:
            yield dict(name=tag,steps=[capture(exe,Path(d),s) for s in scripts])
    for name,sql in chain(clones.CASES.items(),clones.wide_catalogs(),clone_extra.cases()):
        with tempfile.TemporaryDirectory() as d:
            wd=Path(d)
            source=wd/'source.db'
            code,out,err=clones.cli(exe,source,sql)
            if code or err: raise ValueError((name,err))
            seed=source.read_bytes() if source.exists() else b''
            source.write_bytes(seed)
            steps=[capture(exe,wd,'.clone duplicate.db','source.db',False),
                   capture(exe,wd,clones.CHECK,'duplicate.db',False)]
            yield dict(name='clone-'+name,seed=base64.b64encode(seed).decode(),steps=steps)

if __name__=='__main__':
    data=list(generate(Path(sys.argv[1]).resolve()))
    Path('reference-files.json').write_text(json.dumps(data,indent=2)+'\n')
    print(len(data),'cases across',sum(len(t['steps']) for t in data),'steps')
