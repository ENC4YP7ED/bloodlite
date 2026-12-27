"""An equality chain on one key is a single membership walk."""
import compare
import reopen_check


def histories():
    seq=[7,2,9,10,3,6,13,12,4,11,1,5,8]
    rows=','.join(f"({k},{k%5},'abc{k}')" for k in seq)
    for mode in ('ASC','DESC'):
        for family in ('',' WITHOUT ROWID'):
            setup=f'PRAGMA page_size=1024;CREATE TABLE t(k INT PRIMARY KEY,score INT,b TEXT){family}; INSERT INTO t VALUES {rows}; CREATE INDEX x ON t(score {mode});'
            if not family:
                setup=setup.replace('k INT PRIMARY KEY','k INTEGER PRIMARY KEY')
            for i,where in enumerate(('score=1 OR score=4','score=4 OR score=1','score=3 OR score=1 OR score=2','score=0 OR score=3 OR score=2','score=4 OR score=2 OR score=1','score<2 OR score>3','score IN(1,4,2)')):
                stmt='DELETE FROM t WHERE '+where+';'
                yield f'{mode}-{bool(family)}-{i}',[compare.Step(q) for q in (setup,stmt,'SELECT * FROM t ORDER BY k;PRAGMA integrity_check;')]


if __name__=="__main__":
    raise SystemExit(reopen_check.main('ordered-branch-single',histories(),'ordered-branch-single.json'))
