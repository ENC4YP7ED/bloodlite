"""Probe same-key updates on a fragmented partial-index leaf."""
import compare
import partial_transactions
import reopen_check


def histories():
    for width,mode in ((512,'OFF'),(1024,'FAST'),(4096,'ON')):
        for tag,steps in partial_transactions.histories(width,mode):
            if not tag.endswith('-update2'):
                continue
            prefix = f'PRAGMA secure_delete={mode};'
            fragment = 'UPDATE queue SET active=1-active;'
            for label,assign,guard in (
                ('negate','score=-score','active=1'),
                ('identity','score=score','active=1'),
                ('title','title=title','active=1'),
                ('predicate','active=1','active=1'),
                ('subset','score=-score','active=1 AND score<7'),
                ('rollback','score=score+4','active=1'),
                ('nonkey','comment=comment','active=1'),
            ):
                change = f'UPDATE queue SET {assign} WHERE {guard};'
                finish = 'ROLLBACK;' if label=='rollback' else 'COMMIT;'
                yield tag[:-7]+label,[steps[0],compare.Step(prefix+fragment),
                    compare.Step(prefix+'BEGIN;'+change+finish),steps[-1]]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('partial-key-rewrite', histories(), 'partial-key-rewrite.json'))
