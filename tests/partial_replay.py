"""Generate deterministic replay for the Windows CLI and the Studio engine."""
from pathlib import Path
import json,sys,hashlib,base64,zlib
import partial_followup,partial_transactions,partial_scan_order,partial_key_rewrite,leaf_actions
root=Path(sys.argv[1])
cases=[]
replay=[]
for sub in [partial_followup,partial_transactions,partial_scan_order,partial_key_rewrite,leaf_actions]:
    label=sub.__name__.replace('_','-')
    records=json.loads((root/(label+'.json')).read_text())['cases']
    source=sub.cases() if sub==partial_transactions else sub.histories()
    for (name,steps),record in zip(source,records,strict=True):
        assert name==record['name']
        group=[]
        packed=[]
        for step,obs in zip(steps,record['steps'],strict=True):
            result=obs['expected']
            assert not obs['differences']
            assert hashlib.sha256(step.sql.encode()).hexdigest()==obs['sql_sha256']
            db=result['db']['sha256'] if result['db'] else None
            row=dict(sql=step.sql,database=step.database,flags=step.flags,stdin=step.stdin,stdout=result['stdout']['sha256'],stderr=result['stderr']['sha256'],code=result['exit'],db=db)
            group.append(row)
            packed.append([step.sql,row['stdout'],row['stderr'],row['code'],db,db,step.flags,step.stdin])
        cases.append(dict(name=label+'/'+name,steps=group))
        replay.append([label+'/'+name,packed])
steps=sum(len(q[1]) for q in replay)
assert (len(replay),steps)==(655,1876)
Path('build/partial-wasm.json').write_text(json.dumps(cases))
Path('tests/preview-partial.b64').write_text(base64.b64encode(zlib.compress(json.dumps(replay,separators=(',',':')).encode(),9)).decode())
src=Path('tests/preview-shuffle.cjs').read_text().replace('preview-shuffle.b64','preview-partial.b64').replace('2367','655').replace('7765','1876')
Path('tests/preview-partial.cjs').write_text(src)
print(len(replay),steps)
