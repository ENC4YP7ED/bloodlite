"""Check repeated primary/secondary keys, aliases and LIKE sensitivity."""
import compare
import delete_multi
import reopen_check


def histories():
    cases=(
        ('equals', "rowid=12 OR rowid=5 OR rowid=2"),
        ('same', "rowid>8 OR rowid<4"),
        ('joint', "score<2 OR rowid=5 OR score>=5"),
        ('joint-reversed', "score>=5 OR rowid=5 OR score<2"),
        ('slice', "score IS 2 OR rowid>=6 OR score=5"),
        ('mix', "rowid>7 OR score<4 OR code>='q09'"),
        ('all', "score<=2 OR score>=5 OR score>3"),
        ('ordered', "score=1 OR rowid IN (12,7,3) OR score=4"),
        ('negative', "score<>4 AND (score<2 OR rowid=5 OR score>=5)"),
        ('alias', "_rowid_=3 OR score=4 OR oid=5"),
        ('sensitive', "score=1 OR code LIKE 'Q0%' OR rowid=6"),
        ('wildcard', "score=1 OR code LIKE '%3' OR rowid=6"),
    )
    for name, steps in delete_multi.histories(1024, 'OFF'):
        if not name.endswith('-descending') or '-without-' in name:
            continue
        for label,predicate in cases:
            settings="PRAGMA secure_delete=OFF;"
            if label=='sensitive':
                settings+=" PRAGMA case_sensitive_like=ON;"
            stmt=compare.Step(settings+" DELETE FROM t WHERE "+predicate+";")
            yield name.removesuffix('descending')+label,[*steps[:2], stmt, steps[3]]


if __name__=="__main__":
    raise SystemExit(reopen_check.main('overlap-rowid',histories(),'overlap-rowid.json'))
