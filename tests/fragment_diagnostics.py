#!/usr/bin/env python3
"""Exercise rowid leaf fragments and malformed-file diagnostics."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile

import compare
from batch_shuffle import script


def image(seed, where, gap, reported):
    # Seed cells 1 and 2 occupy adjacent spans ending at the page end.
    result = bytearray(seed)
    top = int.from_bytes(seed[517:519], 'big')
    offset = int.from_bytes(seed[520:522], 'big')
    assert len(seed) == 1024 and seed[512] == 13 and seed[519] == 0
    assert int.from_bytes(seed[522:524], 'big') == top < offset
    result[517:519] = (top - gap).to_bytes(2, 'big')
    result[519] = reported
    if where in ('between', 'end'):
        stop = offset if where == 'between' else 512
        result[512+top-gap:512+stop-gap] = seed[512+top:512+stop]
        result[522:524] = (top - gap).to_bytes(2, 'big')
        if where == 'end':
            result[520:522] = (offset - gap).to_bytes(2, 'big')
    return bytes(result)


def checked_command(exe, raw, sql='PRAGMA integrity_check;', flags=(), stdin=False):
    with tempfile.TemporaryDirectory() as folder:
        db = Path(folder) / compare.DB
        db.write_bytes(raw)
        proc = subprocess.run([exe, *flags, compare.DB] + ([] if stdin else [sql]),
                              input=sql.encode() if stdin else None, cwd=folder,
                              capture_output=True, timeout=10)
        assert db.read_bytes() == raw and list(Path(folder).iterdir()) == [db]
        return (proc.returncode, proc.stdout, proc.stderr)


def main():
    oracle, subject = [str(Path(p).resolve()) for p in sys.argv[1:]]
    if os.path.samefile(oracle, subject):
        raise SystemExit('Supply two different binaries')
    os.environ.update(TZ='UTC', LC_ALL='C', LANG='C')
    info = subprocess.check_output([oracle, '-version'], timeout=10)
    if not info.startswith(b'3.55.0 '):
        raise SystemExit('Expected SQLite 3.55.0')
    setup = "PRAGMA page_size=512; CREATE TABLE items(id INTEGER PRIMARY KEY, label TEXT, n INT);" + script([1, 2])
    with tempfile.TemporaryDirectory() as folder:
        a = compare.run(oracle, Path(folder), compare.Step(setup), 10)
    with tempfile.TemporaryDirectory() as folder:
        b = compare.run(subject, Path(folder), compare.Step(setup), 10)
    assert a == b and a['exit'] == 0
    results = []
    ok = (0, b'ok\n', b'')
    for where in ('start', 'between', 'end'):
        specs = [(n, n) for n in range(256)]
        specs += [(4, 3), (4, 5), (5, 0), (60, 59), (61, 60), (60, 61), (4, 61),
                  (75, 4), (75, 76), (150, 200), (0, 24), (0, 25), (255, 254)]
        if where == 'start':
            specs.append((-1, 0))
        for gap, claimed in specs:
            data = image(a['db'], where, gap, claimed)
            left = checked_command(oracle, data)
            right = checked_command(subject, data)
            valid = gap == claimed
            assert (left == ok) == valid, (where, gap, claimed, left)
            if not valid:
                assert left[0] == 0 and b'*** in database main ***' in left[1], left
            results.append(dict(where=where, gap=gap, claimed=claimed, valid=valid,
                                exact=left == right, reference=repr(left), subject=repr(right)))
    flags = [(), ('-header',), ('-quote',), ('-json',), ('-csv', '-header'), ('-line',), ('-readonly',)]
    malformed = image(a['db'], 'between', 4, 3)
    for sql in ("PRAGMA main.integrity_check;", "/* input */ pragma quick_check(1);\n",
                "pragma integrity_check = 1;"):
        for opts in flags:
            for stdin in (False, True):
                left = checked_command(oracle, malformed, sql, opts, stdin)
                right = checked_command(subject, malformed, sql, opts, stdin)
                assert left[0] == 0 and b'Fragmentation' in left[1], left
                results.append(dict(sql=sql, flags=opts, stdin=stdin, valid=False, exact=left==right,
                                    reference=repr(left), subject=repr(right)))
    read_results = []
    for where in ('start', 'between', 'end'):
        specs = [(4, 3), (4, 5), (4, 61), (61, 61), (255, 255), (255, 254)]
        if where == 'start':
            specs.append((-1, 0))
        for gap, claimed in specs:
            data = image(a['db'], where, gap, claimed)
            for sql in ("SELECT * FROM items;", "SELECT count(*),sum(n) FROM items;",
                        "SELECT id,label FROM items WHERE id=2;",
                        "PRAGMA integrity_check(items);",
                        "PRAGMA integrity_check; SELECT id,label FROM items;",
                        "SELECT * FROM items ORDER BY id DESC; PRAGMA quick_check;"):
                for options in ((), ('-readonly', '-header', '-json')):
                    left = checked_command(oracle, data, sql, options)
                    right = checked_command(subject, data, sql, options)
                    assert left[0] == 0 and not left[2], left
                    read_results.append(dict(where=where, gap=gap, claimed=claimed, sql=sql,
                                             flags=options, exact=left==right,
                                             reference=repr(left), subject=repr(right)))
    # These are independent write-safety guards. A check must never leave
    # a partially decoded table available to any subsequent statement.
    guards = 0
    for data in (malformed, image(a['db'], 'start', 61, 61), image(a['db'], 'start', -1, 0)):
        for sql in ("DELETE FROM items;", "PRAGMA integrity_check; DELETE FROM items;",
                    "PRAGMA quick_check; INSERT INTO items VALUES (9, 'trial', 0);",
                    "PRAGMA integrity_check; VACUUM;", "SELECT * FROM items; DELETE FROM items;",
                    "PRAGMA user_version=1;", "PRAGMA integrity_check; PRAGMA user_version=2;"):
            status, out, err = checked_command(subject, data, sql)
            assert status == 2 and not out and b'BloodLite:' in err
            guards += 1
    # Never project rows if a pointer enters the directory, falls outside
    # the page or aliases an existing live cell.
    hard_guards = 0
    for pos in (0, 8, 10, int.from_bytes(a['db'][520:522], 'big'), 512, 65000):
        data = bytearray(malformed)
        data[522:524] = pos.to_bytes(2, 'big')
        for sql in ("SELECT * FROM items;", "PRAGMA integrity_check; SELECT * FROM items;"):
            status, out, err = checked_command(subject, data, sql)
            assert status == 2 and not out and b'BloodLite:' in err, (pos, status, out, err)
            hard_guards += 1
    report = dict(version=info.decode().strip(), cases=results, reads=read_results,
                  write_guards=guards, invalid_pointer_guards=hard_guards)
    Path('fragment-diagnostics.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    good = sum(r['valid'] for r in results)
    failures = [r for r in results + read_results if not r['exact']]
    print(f"{len(read_results)} read comparisons and {hard_guards} invalid pointer guards")
    print(f"{good} correctly counted and {len(results)-good} malformed checks, {len(failures)} differences, {guards} write guards")
    if failures:
        print(failures[:3])
        raise SystemExit(1)


if __name__ == '__main__':
    main()
