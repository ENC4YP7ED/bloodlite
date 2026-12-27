#!/usr/bin/env python3
"""Check literal INSERT dispatch against a separate CLI with no normalization."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def workloads():
    header = "CREATE TABLE t(k INTEGER PRIMARY KEY,x TEXT,n INT);"
    read = "SELECT changes(),total_changes(),last_insert_rowid(); SELECT rowid,* FROM t ORDER BY rowid;"
    many = lambda a, b: "".join(
        f"inSerT\tInto T\nvalues ({i},'röw; {i}''s', - {i});\n" for i in range(a, b)
    )
    for size in (512, 4096, 65536):
        for encoding in ("UTF-8", "UTF-16be", "UTF-16le"):
            start = f"PRAGMA page_size={size}; PRAGMA encoding='{encoding}'; BEGIN;" + header
            yield f"{size}-{encoding}", start + many(1, 150) + "COMMIT;" + read
    for name, body in (
        ("bool", "INSERT INTO t VALUES(false, '雪',TRUE); INSERT INTO t VALUES(NULL,'', null);"),
        ("negative", "INSERT INTO t VALUES(-5,'negative',-1); INSERT INTO t VALUES(NULL,'next',+12);"),
        ("flipped", many(3, 5) + many(1, 3) + many(5, 6)),
        ("savepoint", "BEGIN;" + many(1, 7) + "SAVEPOINT s;" + many(7, 9) + "ROLLBACK TO s; RELEASE s;" + many(7, 10) + "COMMIT;"),
        ("rollback", "BEGIN;" + many(1, 7) + "ROLLBACK;" + many(1, 4)),
        ("duplicate", many(1, 3) + "INSERT INTO t VALUES (1,'again',NULL);\n" + many(3, 6)),
        ("bad-syntax", many(1, 4) + "INSERT INTO t VALUES (4, 'broken',);\n" + many(4, 5)),
        ("too-few", many(1, 4) + "INSERT INTO t VALUES (4,'short');\n" + many(4, 5)),
        ("too-many", many(1, 3) + "INSERT INTO t VALUES (4,'long',3,4);\n" + many(5, 7)),
        ("multiline", "INSERT INTO t VALUES(1,'first\nsecond',1);\nINSERT INTO t VALUES(2, 'x',);\n"),
        ("line-comment", "INSERT -- skip\n INTO t VALUES (1, 'f', 3);\n" + many(2, 5)),
        ("conversions", "INSERT INTO t VALUES('77',42,'01'); INSERT INTO t VALUES(78,'x',+1.25);"),
        ("wide", "INSERT INTO t VALUES(-9223372036854775808,'min',-9223372036854775808); INSERT INTO t VALUES(9223372036854775807,'max',9223372036854775807);"),
        ("expressions", "INSERT INTO t VALUES(1+2, upper('hi'), 0xff); INSERT INTO t VALUES(4,'x',1_234);"),
        ("mixed", many(1, 4) + "INSERT INTO t VALUES(4,'a',12),(5,'b',10); INSERT INTO t(k,n) VALUES(6,23) RETURNING k;" + many(7, 11)),
        ("changes", "\n.changes on\nINSERT INTO t VALUES(1,'a',1);\nINSERT INTO t VALUES(2,'b',2);\n.changes off\n"),
        ("count", "PRAGMA count_changes=on; INSERT INTO t VALUES(1,'a',1);PRAGMA count_changes=off;"),
        ("two", "CREATE TABLE b(a); INSERT INTO b VALUES(1); INSERT INTO t VALUES(2,'a',1); INSERT INTO b VALUES(3); SELECT * FROM b;"),
        ("stale", many(1, 3) + "DROP TABLE t; CREATE TABLE t(k TEXT PRIMARY KEY, x, n TEXT);" + many(3, 5)),
        ("strict", "DROP TABLE t; CREATE TABLE t(k INTEGER PRIMARY KEY,x TEXT,n INT) STRICT;" + many(1, 4)),
        ("trigger", "CREATE TRIGGER tr AFTER INSERT ON t BEGIN UPDATE t SET n = NEW.k WHERE k=NEW.k; END;" + many(1, 3)),
        ("foreign", "PRAGMA foreign_keys=ON;" + many(1, 5)),
        ("overflow", "INSERT INTO t VALUES(1,'" + "λ"*3100 + "',22);" + many(2, 4)),
        ("default-pk", "INSERT INTO t VALUES(NULL,'abc',NULL); INSERT INTO t VALUES(NULL,'abc',NULL);"),
    ):
        yield name, header + body + read
    yield "non-rowid", "CREATE TABLE t(a PRIMARY KEY,b) WITHOUT ROWID;INSERT INTO t VALUES(1,'foo'); SELECT * FROM t;"
    yield "no-pk", "CREATE TABLE t(a,b); INSERT INTO t VALUES(1,'hi');INSERT INTO t VALUES(2,'bye');" + read
    yield "unicode", "CREATE TABLE cœur(a,b); INSERT INTO cœur VALUES(1,'ja');INSERT INTO cœur VALUES(-2,'nein'); SELECT rowid,* FROM cœur;"
    for i, identifier in enumerate(("名", "ß", "coé", "t_é", "пример", "réalité5", "🩸", '"hêllo"', "'ö quark'", "[x$λ]", "`字`", 'fine', '[pragma]')):
        yield f"dump-name-{i}", (f"CREATE TABLE {identifier}(値,Ö,[x$y],abc,[pragma]);"
                                 f"INSERT INTO {identifier} VALUES(0,1,'moon',-3,NULL);\n"
                                 ".dump --preserve-rowids\n.dump --data-only\n.schema\n")
    for identifier in ("select", "where", "from", "returning", "order", "end", "view", "always", "abort", "begin"):
        yield f"keyword-{identifier}", (f'CREATE TABLE "{identifier}"(v);\n'
                                        f'INSERT INTO "{identifier}" VALUES(1);\n'
                                        f'INSERT INTO {identifier} VALUES(2);\n'
                                        f'SELECT * FROM "{identifier}";')
    yield "required", "CREATE TABLE t(a NOT NULL); INSERT INTO t VALUES(7);\nINSERT INTO t VALUES(NULL);\n" + read
    yield "pk-last", "CREATE TABLE t(a TEXT,b INTEGER PRIMARY KEY); INSERT INTO t VALUES('hi',NULL); INSERT INTO t VALUES('x',2);" + read


def run(exe, sql, disk):
    history = []
    with tempfile.TemporaryDirectory() as tmp:
        steps = [sql]
        if disk:
            steps.append("PRAGMA integrity_check;\n.dump")
        for text in steps:
            p = subprocess.run([exe, "case.db" if disk else ":memory:"], cwd=tmp,
                               input=(text+"\n").encode(), capture_output=True, timeout=20)
            raw = {f.name: f.read_bytes() for f in Path(tmp).iterdir() if f.is_file()}
            history.append((p.returncode, p.stdout, p.stderr, raw))
    return history


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sqlite", type=Path)
    parser.add_argument("bloodlite", type=Path)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    fails = []
    count = 0
    for name, sql in workloads():
        for disk in (False, True):
            count += 1
            oracle = run(args.sqlite.resolve(), sql, disk)
            actual = run(args.bloodlite.resolve(), sql, disk)
            for i, (a, b) in enumerate(zip(oracle, actual)):
                for label, x, y in zip(("exit","stdout","stderr","files"), a, b):
                    if x != y:
                        fails.append(dict(case=name, disk=disk, step=i, field=label,
                                          expected=repr(x)[:120], actual=repr(y)[:120]))
    print(f"{count} cases, {len(fails)} discrepancies")
    report = dict(cases=count, failures=fails)
    if args.json:
        args.json.write_text(json.dumps(report,indent=2)+"\n")
    for failure in fails:
        print(failure)
    return int(bool(fails))


if __name__ == "__main__":
    raise SystemExit(main())
