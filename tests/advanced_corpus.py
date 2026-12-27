"""Reference-only generator for additional deterministic cross-platform tests."""
from pathlib import Path
import tempfile,sys,json
from compare import Step,run,MEM
from corpus import digest
from deep_compare import seed
from parameter_slots import scripts_to_test

def cases():
    from catalog_vacuum import fixtures
    from dml_compare import cases as opcodes_insert
    for name,ddl,queries in fixtures():
        yield 'catalog-'+name,[Step(s+'\n',stdin=True) for s in [ddl,*queries]]
    for i,(name,ddl,stmt) in enumerate(opcodes_insert()):
        for mode,pre in [('raw','.explain off\n.mode quote\n'),('listing','')]:
            sql=pre+ddl+'\nEXPLAIN '+stmt+';\nSELECT count(*) FROM t;\n'
            yield f'dml-{i}-{mode}-{name}',[Step(sql,stdin=True)]
    from stats_lifetime import cases as lifetime
    for name,scripts in lifetime():
        yield 'lifetime-'+name,[Step(s+'\n',stdin=True) for s in scripts]
    from temporary_compare import cases as temp
    from vacuum_compare import cases as vacuum
    from insert_explain import cases as opcodes
    from trigger_compare import cases as triggers
    for name,sql in temp():
        yield "temporary-"+name,[Step(sql,stdin=True),Step("SELECT name,type FROM sqlite_master; SELECT name,type FROM sqlite_temp_schema; PRAGMA integrity_check;")]
    for name,batch in vacuum():
        yield "vacuum-"+name,[Step(sql+"\n",stdin=True) for sql in batch]
    for i,(ddl,stmt) in enumerate(opcodes()):
        if i%10==0:
            yield f"listing-{i}",[Step(ddl+"\n"+stmt+"\n",stdin=True),Step(".explain off\n.mode quote\n"+stmt+"\n",stdin=True)]
    for i,(label,batch) in enumerate(triggers()):
        if i<15:
            yield f"trigger-{label}-{i}",[Step(sql+"\n",stdin=True) for sql in batch]
    for i,script in enumerate(scripts_to_test()):
        yield f'parameters-{i}',[Step(script,stdin=True)]
    for style in ["table","index","bulk","unique"]:
        for size in ([110,460,860,1110] if style=="table" else [30,54,76,108,224]):
            for n in ([90,310] if style=="table" else [64,230]):
                yield f"deep-{style}-{size}-{n}",[Step(seed(512,n,style,size)+"\n",stdin=True),
                    Step("select count(*),sum(k),sum(length(a)) from t;"),
                    Step("pragma integrity_check;")]
    for n in (6,32,96,120):
        values=",".join(f"({i},{i%3},{(i*7)%17},'V{i}')" for i in range(1,n+1))
        ddl=f"CREATE TABLE t(id INTEGER PRIMARY KEY,d INT,r INT,s TEXT);INSERT INTO t VALUES{values};"
        for a,b in (("d","r"),("d","d,r"),("r","d,r")):
            create=f"CREATE INDEX aa ON t({a});CREATE INDEX bb ON t({b});ANALYZE;"
            yield f"stats-{n}-{a}-{b}",[Step(ddl+create+"SELECT * FROM sqlite_stat1;"),
                Step("EXPLAIN QUERY PLAN SELECT * FROM t WHERE d=1 AND r=3;"),
                Step("SELECT * FROM t WHERE d=1 AND r=3;"),
                Step("BEGIN; ANALYZE; ROLLBACK; SELECT rowid,* FROM sqlite_stat1;"),
                Step("DROP INDEX aa;SELECT * FROM sqlite_stat1;"),
                Step("PRAGMA integrity_check;")]
    for i,x in enumerate(["NULL","0","1","-1","1.5","1234.125","1.0e-9","2147483648","-9223372036854775808","'2.00001'","'xyz'"]):
        yield f"decimal-{i}",[Step(f"SELECT decimal({x}),decimal_exp({x}),decimal_cmp({x},2),decimal_add({x},'0.1'),decimal_sub({x},-3),decimal_mul({x},4);",("-quote",),MEM)]
        yield f"ieee-{i}",[Step(f"SELECT ieee754({x}),ieee754_mantissa({x}),ieee754_exponent({x}),hex(ieee754_to_blob({x}));",("-quote",),MEM)]
    for n in (0,1,2,3,4,8,17,31,56,57,58,79,80,256,500):
        blob="x'"+bytes((i*37+9)%256 for i in range(n)).hex()+"'"
        yield f"codecs-{n}",[Step(f"SELECT base64({blob}),base85({blob}),hex(base64(base64({blob}))),hex(base85(base85({blob})));",("-quote",),MEM)]
    for i,expr in enumerate(["base85()","sqrt(1)","decimal_add(1)","ieee754_to_blob(1,2)","decimal_sum(3,4)","unistr('\\gggg')"]):
        yield f"errors-{i}",[Step(f"SELECT {expr};",(),MEM)]
    for n in [1,2,3,6,9,12]:
        yield f"bindings-{n}",[Step(f".param set :v {n}\n.param set ?2 'abc'\nCREATE TABLE t(k,v);\nINSERT INTO t SELECT :v, ?2;\n",stdin=True),
             Step("SELECT * FROM t;"),Step("PRAGMA integrity_check;")]

if __name__=="__main__":
    data=[]
    for name,batch in cases():
        with tempfile.TemporaryDirectory() as work:
            rows=[]
            for step in batch:
                ref=run(str(Path(sys.argv[1]).resolve()),Path(work),step,20)
                if ref["exit"] not in (0,1):raise RuntimeError((name,ref["exit"]))
                row=dict(sql=step.sql,stdin=step.stdin,flags=list(step.flags),database=step.database,code=ref["exit"])
                for k in ("stdout","stderr","db"):row[k]=digest(ref[k])
                rows.append(row)
            data.append(dict(name=name,steps=rows))
    Path("reference-advanced.json").write_text(json.dumps(data,ensure_ascii=True))
    print(len(data),"cases",sum(len(c["steps"]) for c in data),"steps")
