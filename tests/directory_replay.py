"""Record closed-file catalog and range histories for portable CLI and Wasm replay."""
from pathlib import Path
import base64, json, zlib, hashlib, sys, tempfile
import compare, alter_sequence, directory_changes, delete_ranges, delete_secure
oracle=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2])
def sha(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None
cases=[]
replay=[]
for module in (alter_sequence,directory_changes,delete_ranges,delete_secure):
    for name,steps in module.histories():
        label=module.__name__+'/'+name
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
assert (len(replay),steps)==(891,3717)
(out/'directory-wasm.json').write_text(json.dumps(cases,separators=(',',':')))
(out/'preview-directory.b64').write_text(base64.b64encode(zlib.compress(json.dumps(replay,separators=(',',':')).encode(),9)).decode())
src=Path(__file__).with_name('preview-shuffle.cjs').read_text().replace('preview-shuffle.b64','preview-directory.b64').replace('2367','891').replace('7765','3717')
(out/'preview-directory.cjs').write_text(src)
print(len(replay),steps,sha(oracle.read_bytes()))
