"""Serialized in-memory images across root reuse and trigger replacements."""
import exec_compare


def batch(first, stop):
    rows = (f"({k},'ö;{k}',{(k * 37) % 12000 - 350})" for k in range(first, stop))
    return 'xINSERT INTO t VALUES ' + ','.join(rows)


def histories():
    create = 'xCREATE TABLE t(k INTEGER PRIMARY KEY,s TEXT,v INT)'
    trigger = 'xCREATE TRIGGER ins AFTER INSERT ON t BEGIN UPDATE t SET v=42 WHERE k=NEW.k; END'
    show = ['pSELECT count(*),sum(v),max(k) FROM t', 's', 's', 'f', '@']
    for width, n in ((512, 3), (512, 55), (1024, 105), (4096, 333), (8192, 710), (65536, 4101)):
        for mode in ('OFF', 'FAST', 'ON'):
            settings = [f'xPRAGMA page_size={width}', f'xPRAGMA secure_delete={mode}']
            label = f'{width}-{n}-{mode}'
            seed = settings + [create, 'xBEGIN', batch(1,n), '@']
            recreate = ['xDROP TABLE t', '@', create, '@', batch(n,n+4), '@']
            replace = [trigger, '@', batch(n,n+4), '@']
            for name, changes in (('recreate',recreate), ('trigger',replace)):
                yield f'{label}-{name}', seed + changes + ['xCOMMIT'] + show
                yield f'{label}-{name}-save', seed + ['xSAVEPOINT x'] + changes + [
                    'xROLLBACK TO x', '@', 'xRELEASE x', 'xEND'] + show
            yield label+'-separate', settings + [create, batch(1,n), '@', 'xBEGIN'] + recreate + ['xROLLBACK'] + show
    for mode in ('OFF', 'FAST', 'ON'):
        settings = ['xPRAGMA page_size=512', f'xPRAGMA secure_delete={mode}']
        for target in ('table', 'index'):
            setup = settings + [create, 'xCREATE INDEX ix ON t(v)', batch(1,4), '@', 'xBEGIN']
            ddl = ['xDROP INDEX ix','@','xCREATE INDEX ix ON t(v)'] if target == 'index' else [
                'xDROP TABLE t','@',create]
            yield f'{mode}-{target}', setup + ddl + ['@','xCOMMIT'] + show
    for n in (3,55):
        stmt = create + ' WITHOUT ROWID'
        yield f'without-{n}', ['xPRAGMA page_size=512',stmt,'xBEGIN',batch(1,n),'@',
                               'xDROP TABLE t','@',stmt,'@','xCOMMIT'] + show


if __name__ == '__main__':
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
