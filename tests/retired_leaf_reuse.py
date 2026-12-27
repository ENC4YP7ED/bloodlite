"""Probe the lifetime of a retired page across transaction boundaries."""
import exec_compare
from retired_leaf_cases import histories as base_histories


def histories():
    for label, steps in base_histories():
        width, mode, count = label.split('-')
        if count not in ('527', '193'):
            continue
        setup, batch = steps[:3], steps[4]
        report = ['pSELECT count(*),sum(k),sum(v) FROM t','s','s','f']
        create = ['xBEGIN',batch,'xCOMMIT','@']
        more = [f"({i},'next',{i})" for i in range(2000,2210)]
        append = 'xINSERT INTO t VALUES '
        for n in (1, 25, 115, 210):
            extra = ','.join(more[:n])
            yield f'{label}-inline-{n}',setup+['xBEGIN',batch+','+extra,'xCOMMIT','@']+report
            yield f'{label}-later-{n}',setup+create+[append+extra,'@']+report
        yield f'{label}-rollback',setup+['xBEGIN',batch,'@','xROLLBACK','@']+create+report
        yield f'{label}-savepoint',setup+create+['xSAVEPOINT s',append+','.join(more),'@',
                                                 'xROLLBACK TO s','@','xRELEASE s','@']+report
        yield f'{label}-schema',setup+create+['xCREATE TABLE u(k)','@']+report
        yield f'{label}-error',setup+create+[append+"(12001,'no',0)",'@']+report


if __name__ == '__main__':
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
