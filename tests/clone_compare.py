#!/usr/bin/env python3
"""Compare .clone on identical closed inputs, then reopen each destination.

Pass --stress for the separate wide-catalog matrix. The matrix deliberately
checks physical layout and returns nonzero on any mismatch.
"""
from pathlib import Path
import argparse, hashlib, json, subprocess, sys, tempfile

CASES = {
    'empty': '',
    'metadata': 'pragma user_version=9;',
    'empty-after-drop': 'create table t(a); drop table t;',
    'ordinary': 'create table t(a);insert into t values(1),(2);',
    'sparse': "create table t(a);insert into t(rowid,a)values(-3,4),(20,1),(21,8);",
    'storage-types': "create table q(a);insert into q values(NULL),(x'0102ff'),(-9223372036854775808),(1.25),('abc');",
    'cli-clone': "CREATE TABLE t(k INTEGER PRIMARY KEY, label TEXT);INSERT INTO t VALUES(1,'first'),(2,'other'),(3,'first');CREATE INDEX ix ON t(label);",
    'indexed': "create table t(a integer primary key,b text);insert into t values(3,'a'),(1,'b');create index tb on t(b);",
    'schema-order': "create table t(a,b);create index ix on t(a);create table z(v); create view vv as select * from t;create trigger tr after insert on t begin insert into z values(new.a);end;insert into t values(1,2);",
    'small-pages': "pragma page_size=512;pragma user_version=27;pragma application_id=64;create table q(a);insert into q values('a');",
    'utf16le': "pragma encoding='utf-16le';create table t(a);insert into t values('ø東京');",
    'utf16be': "pragma encoding='utf-16be';create table t(a);insert into t values('é');",
    'autoincrement': "create table t(a integer primary key autoincrement,b text);insert into t values(8,'foo'),(10,'hi');delete from t where a=10;",
    'statistics': "create table a(a unique,b not null);insert into a values(1,'q');create index ix on a(b);analyze;",
    'without-rowid': "create table t(a,b, primary key(a,b)) without rowid;insert into t values(2,5),(1,3);",
    'generated': "create table t(a,b as(a+1),c as (a+2) stored);insert into t values(4);",
    'views': "create view vi as select 1; create view vii as select * from vi;",
    'view-only': "create view xyz as select 1;",
    'unique': "create table t(a text unique);insert into t values('z'),('a');",
    'free-pages': "create table t(a);create table z(b);insert into t values(zeroblob(27000));drop table t;insert into z values(99);",
    'wal': "pragma journal_mode=wal; create table t(a);insert into t values('a');",
    'overflow': "pragma page_size=512;create table t(a);insert into t values(zeroblob(4000)),(zeroblob(2000));",
    'alter': "create table t(a);insert into t values(1);alter table t add column b default 2;",
    'partial': "create table t(a);create index pos on t(a) where a>0;insert into t values(-1),(2);",
    'expression': "create table t(a);create index exp on t(lower(a));insert into t values('AB'),('xy');",
    'large-index': "pragma page_size=512;create table t(a);with recursive x(n) as (values(1) union all select n+1 from x where n<200) insert into t select -n from x; create index q on t(a);",
    'interleaved': "create table q(a); create view t as select a from q; create index y on q(a); create trigger ins after insert on q begin select 2;end; create table z(b); create view t2 as select b from z;",
    'shadowed-rowids': "create table q(rowid, _rowid_, oid,desc); insert into q values(4,3,2,1);",
    'utf16-view': "pragma encoding='utf-16le'; create view t as select 6;",
    'drop-before': "create table z(v); create table t(a primary key,b); drop table z; create table y(u); insert into t values(3,5),(2,9),(1,4);",
    'indexed-overflow': "pragma page_size=512; create table z(v); create index zv on z(v); insert into z values(zeroblob(600)),(zeroblob(800));",
    'secondary-without-rowid': "create table t(a,b,c, primary key(a,b)) without rowid; create index tt on t(c); insert into t values('q',3,4),('z',4,1),('a',2,5);",
    'many-tables': "pragma page_size=512;"+''.join(f'create table t{i}(a,b,c); insert into t{i} values(1,2,3);' for i in range(25)),
    'many-rows': "pragma page_size=512;create table t(a);with recursive x(n) as (values(1) union all select n+1 from x where n<200) insert into t select n from x;",
}
CHECK = ('pragma integrity_check;pragma page_size;pragma application_id;pragma user_version;'
         'pragma schema_version;select rowid,type,name,rootpage,sql from sqlite_schema;')

def cli(exe, path, sql):
    r = subprocess.run([exe, path.name, sql], cwd=path.parent, capture_output=True, timeout=30)
    return r.returncode, r.stdout, r.stderr

def compare(oracle, candidate, name, sql):
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / 'seed.db'
        status, _, error = cli(oracle, source, sql)
        assert not status and not error, (name, error)
        seed = source.read_bytes() if source.exists() else b''
        results = []
        for label, exe in [('oracle', oracle), ('candidate', candidate)]:
            root = Path(work) / label
            root.mkdir()
            src, dst = root/'source.db', root/'duplicate.db'
            src.write_bytes(seed)
            run = cli(exe, src, '.clone duplicate.db')
            image = dst.read_bytes() if dst.exists() else b''
            unchanged = src.read_bytes() == seed
            reopen = cli(exe, dst, CHECK) if image else None
            results.append((run, image, unchanged, reopen))
        (run, image, unchanged, reopen), (other, data, stable, check) = results
        assert run == (0,b'',b'') and image and unchanged and reopen[0]==0, (name,run,reopen)
        match = results[0] == results[1]
        item = dict(name=name, match=match, streams=run==other, source_unchanged=stable,
                    reopen=reopen==check, image=image==data,
                    sha256=[hashlib.sha256(buf).hexdigest() for buf in (image,data)])
        if not match:
            item.update(actual=repr(other), sizes=[len(image),len(data)],
                        first_diff=next((i for i,(l,r) in enumerate(zip(image,data)) if l!=r),None))
            print(name, item)
        return item

def wide_catalogs():
    for kind in ('plain','unique','index','multi','long-sql','utf16','overflow'):
        for width, count in [(512,11),(512,25),(512,50),(1024,23),(1024,35),(4096,100)]:
            parts = [f'pragma page_size={width};']
            if kind=='utf16':
                parts.append("pragma encoding='utf-16le';")
            for i in range(count):
                columns = {'unique':'a,b unique,c', 'multi':'a,b unique,c unique',
                           'long-sql':'a,b,c default "' + 'a'*600 + '"'}.get(kind, 'a,b,c')
                val = 'zeroblob(600)' if kind=='overflow' else '3'
                parts.append(f'create table t{i}({columns}); insert into t{i} values(1,2,{val});')
                if kind in ('index','multi'):
                    parts.append(f'create index ix{i} on t{i}(a);')
            yield f'{kind}-{width}-{count}', ''.join(parts)

if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('oracle',type=Path)
    args.add_argument('candidate',type=Path)
    args.add_argument('report',type=Path,nargs='?')
    args.add_argument('--stress',action='store_true',help='run the separate wide-catalog matrix')
    config=args.parse_args()
    oracle, candidate = config.oracle.resolve(), config.candidate.resolve()
    cases = wide_catalogs() if config.stress else CASES.items()
    report = [compare(oracle,candidate,k,v) for k,v in cases]
    hits = sum(r['match'] for r in report)
    if config.report:
        config.report.write_text(json.dumps(report,indent=2)+'\n')
    print(f'{hits}/{len(report)} exact clone cases')
    sys.exit(hits!=len(report))
