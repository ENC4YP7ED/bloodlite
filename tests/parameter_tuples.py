"""Check numbering, parser fallback and stored bytes for bound INSERT statements."""
import exec_compare


def histories():
    for table in ('t', 'Δ'):
        for args in ('?,?,?', '?1,?1,?1', '?3, ?1, ?', '?2,?0001,?1', '?1,?2,?9999',
                     '?32766,?1,?2', '?1,?1+2,?1', '?1, :x, @y', '?1, ? /* note */, ?',
                     '?\n,?001, ?0002', '?1, -3, NULL'):
            yield table+args, [
                f'xCREATE TABLE {table}(x INTEGER, y, z TEXT)',
                f'pInSeRt INTO {table} VaLuEs({args}); SELECT 1',
                'b19','s','r','@','xBEGIN','b-12','s','r','@','xROLLBACK','@',
                'b31','s','f','@',f'pSELECT rowid,* FROM {table} ORDER BY rowid','s','s','s','f']
    for args in ('?0,?,?', '?32767,?,?', '?32766,?,?1', '?,?,', '?1,?2,?3,?4', '?1,?2'):
        yield 'error '+args, ['xCREATE TABLE t(x,y,z)', f'pINSERT INTO t VALUES({args})', '@']
    for n in (1, 2, 7, 8, 24, 59, 60, 61, 62, 63, 64):
        cols=','.join(f'x{i}' for i in range(n))
        args=','.join('?1' if i%2==0 else '?' for i in range(n))
        yield 'width '+str(n), [
            f'xCREATE TABLE t({cols})', f'pINSERT INTO t VALUES({args})', 'b35','s','f','@',
            'pSELECT * FROM t','s','s','f']


if __name__ == '__main__':
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
