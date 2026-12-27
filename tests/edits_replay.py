"""Record closed-file multi-index and rounding histories for portable CLI and Wasm replay."""
from pathlib import Path
import base64, json, zlib, hashlib, sys, tempfile
import compare, delete_multi, round_boundaries
oracle=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2])
def sha(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None
cases=[]
replay=[]
def histories():
    for name,steps in delete_multi.cases():
        yield 'delete_multi/'+name,steps
    for name,statements in round_boundaries.cases():
        yield 'round_boundaries/'+name,[compare.Step(sql,('-quote',)) for sql in statements]
for label,steps in histories():
    packed=[]
    group=[]
    with tempfile.TemporaryDirectory() as work:
        for step in steps:
            ref=compare.run(oracle,Path(work),step,10)
            assert ref['exit'] in (0,1) and step.database==compare.DB
            db=sha(ref['db'])
            row=dict(sql=step.sql,database=step.database,flags=step.flags,stdin=step.stdin,stdout=sha(ref['stdout']),stderr=sha(ref['stderr']),code=ref['exit'],db=db)
            group.append(row)
            packed.append([step.sql,row['stdout'],row['stderr'],row['code'],db,db,step.flags,step.stdin])
    cases.append(dict(name=label,steps=group))
    replay.append([label,packed])
steps=sum(len(q[1]) for q in replay)
assert (len(replay),steps)==(596,1900)
(out/'edits-wasm.json').write_text(json.dumps(cases,separators=(',',':')))
(out/'preview-edits.b64').write_text(base64.b64encode(zlib.compress(json.dumps(replay,separators=(',',':')).encode(),9)).decode())
src=Path(__file__).with_name('preview-shuffle.cjs').read_text().replace('preview-shuffle.b64','preview-edits.b64').replace('2367','596').replace('7765','1900')
(out/'preview-edits.cjs').write_text(src)
print(len(replay),steps,sha(oracle.read_bytes()))
