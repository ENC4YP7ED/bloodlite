"""Verify the supported catalog and report missing SQLite shell extensions separately."""
import collections
import json
from pathlib import Path
import subprocess
import sys


def run(tool, sql):
    p = subprocess.run([tool, ':memory:', sql], capture_output=True, timeout=15)
    return p.returncode, p.stdout, p.stderr


def catalog(tool):
    rc, out, err = run(tool, 'PRAGMA function_list;')
    if rc or err or not out: raise AssertionError((rc, err[:250]))
    return out.decode().splitlines()


def main(oracle, candidate, report):
    oracle_rows, subject_rows = catalog(oracle), catalog(candidate)
    expected, actual = map(collections.Counter, (oracle_rows, subject_rows))
    # A missing extension remains a compatibility failure. Separately verify
    # the unsorted order among the signatures the engine really provides.
    projection = [row for row in oracle_rows if row in actual]
    same_order = projection == subject_rows
    extra = sorted((actual-expected).elements())
    missing = sorted((expected-actual).elements())
    # No extension or stored SQL is invoked by these metadata queries.
    checks = [
        "SELECT * FROM pragma_function_list WHERE name='expire';",
        "SELECT expire(NULL),quote(expire(x'410042',1)),subtype(expire(json('[]')));",
        "SELECT * FROM pragma_function_list WHERE name='stmtrand';",
        "SELECT capable('stmtrand'),stmtrand(42),stmtrand(),stmtrand(-1);",
        "SELECT * FROM pragma_function_list WHERE name='shell_prompt_test';",
        "SELECT shell_prompt_test('/A-/v /C','SELECT (('), shell_prompt_test('/f',NULL,'dir/db.sqlite');",
        """SELECT name,builtin,type,enc,narg,flags FROM pragma_function_list
           WHERE name IN ('count','max','min','like','concat','coalesce','iif','json_array','json_type','rank','lag','decimal_sum','regexp','->','->>')
           ORDER BY name,type,narg;""",
        "SELECT * FROM pragma_function_list() WHERE name LIKE 'json%' ORDER BY name,narg;",
        "SELECT * FROM pragma_function_list WHERE type='w' ORDER BY name,narg;",
        "SELECT name,narg,flags FROM pragma_function_list WHERE name LIKE 'ieee754%' ORDER BY name,narg;",
        "SELECT name,narg,flags FROM pragma_function_list WHERE name LIKE 'decimal%' ORDER BY name,narg;",
        """SELECT "->"('{"x":4}','x'),"->>"('{"y":"yes"}','y');""",
        """SELECT "->>"('{}');""",
        "SELECT * FROM pragma_function_list WHERE name IN ('sha1','sha1b','sha3');",
        "SELECT * FROM pragma_function_list WHERE name IN ('lag','lead','max','min','like');",
        "SELECT * FROM pragma_function_list WHERE name LIKE 'json%';",
        "SELECT * FROM pragma_function_list WHERE name LIKE 'decimal%';",
    ]
    failed = [sql for sql in checks if run(oracle, sql)!=run(candidate, sql)]
    # Compile a concrete call for every advertised signature on the
    # candidate only. An unreachable CASE keeps all effects suppressed.
    rejected = []
    for row in actual:
        name, _, kind, _, narg, _ = row.split('|')
        if not name.replace('_','').isalnum() and name not in ('->','->>'):
            raise ValueError(name)
        n = int(narg)
        argc = n if n>=0 else max(0, -n-2)
        args = ['1']*argc
        if name == 'likelihood': args[1] = '0.5'
        if name in ('nth_value', 'ntile'): args[-1] = '1'
        call = '"' + name + '"(' + ','.join(args) + ')'
        if kind == 'w': call += ' OVER ()'
        sql = 'SELECT CASE WHEN 0 THEN ' + call + ' END WHERE 0;'
        rc, output, err = run(candidate, sql)
        if rc or err:
            rejected.append([name, n, err.decode(errors='replace')])
    result = dict(rejected=rejected, reference=sum(expected.values()), reported=sum(actual.values()), extra=extra,
                  missing=missing, checks=len(checks), failed=failed,
                  supported_order_match=same_order, full_match=subject_rows==oracle_rows)
    Path(report).write_text(json.dumps(result, indent=2)+'\n')
    print(result['reported'], 'reported,', len(extra), 'extra,', len(missing), 'missing,',
          len(checks)-len(failed), '/', len(checks), 'targeted queries match, supported order', same_order)
    return int(bool(extra or failed or rejected or not same_order))


if __name__ == '__main__':
    raise SystemExit(main(*sys.argv[1:]))
