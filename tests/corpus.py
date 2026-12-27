"""Emit expected digests from an explicitly supplied standalone reference CLI."""
from pathlib import Path
import tempfile,json,hashlib,sys
import compare,matrix,frontier,additional
def digest(b):
    return None if b is None else hashlib.sha256(b).hexdigest()
def corpus():
    yield from compare.tests()
    for name,batches in matrix.batches():
        yield 'extended-'+name,[compare.Step(sql) for sql in batches]
    for name,batches in frontier.batches():
        yield "frontier-"+name,[compare.Step(sql) for sql in batches]
    for name,batches in additional.batches():
        yield "extra-"+name,[compare.Step(sql) for sql in batches]
    import settings
    for name,sql in settings.cases():
        yield "settings-"+name,[compare.Step(sql,("-quote","-header"),":memory:")]
    yield "reindex-reopen",[compare.Step("CREATE TABLE a(x UNIQUE); INSERT INTO a VALUES(3),(2),(1);"),compare.Step("REINDEX a;"),compare.Step("SELECT * FROM a;")]
def extended():
    import transactions,alter_compare
    yield from transactions.cases()
    yield from alter_compare.cases()
def main():
    data=[]
    if len(sys.argv)>2 and sys.argv[2] not in ("--extended","--relations","--checkpoints"):
        raise SystemExit("usage: corpus.py sqlite3 [--extended|--relations|--checkpoints]")
    import relation_compare,checkpoint_compare
    extra=len(sys.argv)>2
    rel=extra and sys.argv[2]=="--relations"
    wal=extra and sys.argv[2]=="--checkpoints"
    for name,steps in (checkpoint_compare.cases() if wal else relation_compare.cases() if rel else extended() if extra else corpus()):
        with tempfile.TemporaryDirectory() as work:
            rows=[]
            for step in steps:
                ref=compare.run(str(Path(sys.argv[1]).resolve()),Path(work),step,10)
                if ref['exit'] not in (0,1):raise RuntimeError((name,ref['exit']))
                row=dict(sql=step.sql,stdin=step.stdin,flags=list(step.flags),database=step.database,code=ref['exit'])
                for field in ['stdout','stderr','db']: row[field]=digest(ref[field])
                rows.append(row)
            data.append(dict(name=name,steps=rows))
    Path('reference-checkpoints.json' if wal else 'reference-relations.json' if rel else 'reference-extended.json' if extra else 'reference.json').write_text(json.dumps(data,ensure_ascii=True),encoding='utf-8')
if __name__=='__main__':main()
