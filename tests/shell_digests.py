"""Digest SQL extensions checked against the pinned shell in isolated processes."""
import compare
import reopen_check


def quoted(sql):
    return compare.Step(sql, ('-quote', '-header'))


def calls(value):
    return ','.join([f'sha1({value})', f'sha1b({value})', f'sha3({value})'] +
                    [f'sha3({value},{size})' for size in (224,256,384,512)])


def cases():
    sources = ['NULL', "''", "'abc'", "'🐝Ω'", "x''", "x'00FF17'", "x'FEFF0000F8'",
               "CAST(x'FEFF0000F8' AS TEXT)", "char(0)", "'A'||char(0)||'B'",
               "123", "-9345", "1.25", "0.0", "1.23456789012345", "1e90",
               "-9223372036854775808", "9223372036854775807", "1e999",
               "'The quick brown fox jumps over the lazy dog'"]
    for i, value in enumerate(sources):
        yield f'input-{i}', [quoted('SELECT '+calls(value)+';')]
    margins = {0, 1, 7, 8, 9, 55, 56, 57, 119, 120, 121, 255, 511, 512, 513, 1024}
    for width in (64,72,104,136,144):
        for size in (width,2*width):
            margins.update((size-1,size,size+1))
    for n in sorted(margins):
        payload = bytes((x*163+17) % 256 for x in range(n))
        expr = "x'"+payload.hex()+"'"
        yield f'length-{n}', [compare.Step('SELECT '+calls(expr)+';', ('-quote',))]
    for n in (32768, 65537):
        yield f'many-blocks-{n}', [quoted('SELECT '+calls(f'zeroblob({n})')+';')]
    for j, size in enumerate(['NULL', '0', '-1', '123', '225', '1024', '224.5', "'384B'",
                              '4294967520', "'2.24e2'", "x'323234'", "'  512'", "''"]):
        yield f'size-{j}', [quoted(f"SELECT sha3('abc',{size});")]
        yield f'null-size-{j}', [quoted(f"SELECT sha3(NULL,{size});")]
    for op,n in [('sha1',1),('sha1b',1),('sha3',2)]:
        for i in [0,n+1]:
            yield f'arity-{op}-{i}', [quoted(f'SELECT {op}('+','.join(['1']*i)+');')]
    yield 'composed', [quoted("SELECT sha3(sha1b(42),512),sha1(sha3('abc')),sha1(sha1('abc'));")]
    yield 'types', [quoted("SELECT typeof(sha1('abc')),typeof(sha1b('abc')),typeof(sha3('abc'));")]
    yield 'metadata', [quoted("SELECT * FROM pragma_function_list WHERE name IN ('sha1','sha1b','sha3') ORDER BY name,narg;")]
    yield 'bail', [compare.Step("SELECT sha1('abc');\nSELECT sha3(4,4);\nSELECT sha1(42);\n", ('-bail',), stdin=True)]
    fetch = quoted("SELECT id,a,b,c FROM digests ORDER BY id;")
    for enc in ('UTF-8','UTF-16be','UTF-16le'):
        yield 'stored-'+enc, [
            quoted(f"PRAGMA encoding='{enc}';CREATE TABLE digests(id INTEGER PRIMARY KEY,a TEXT,b BLOB,c BLOB);"),
            quoted("BEGIN;INSERT INTO digests VALUES(1,sha1('Ω'),sha1b('ß'),sha3(x'ff00ff'));COMMIT;"),
            fetch,
            quoted("BEGIN;UPDATE digests SET b=sha3(a),c=sha1b(b);ROLLBACK;"),
            fetch,
            quoted("UPDATE digests SET b=sha3(a),c=sha1b(b);"),
            fetch,
            quoted("SELECT sha1(a),sha1b(b),sha3(c,224) FROM digests;"),
        ]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('shell-digests',cases(),'shell-digests.json'))
