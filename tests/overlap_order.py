"""Cross-index ORs with open intervals, rowid probes and extra residuals."""
import compare
import delete_multi
import reopen_check


def histories():
    predicates=(
        ('disjoint', "score<2 OR score>4 OR bucket='d'"),
        ('overlap', "score<4 OR score>2 OR bucket='b'"),
        ('three-spans', "score BETWEEN 1 AND 3 OR score BETWEEN 2 AND 5 OR bucket='d'"),
        ('ranges', "score>=4 OR bucket<'c' OR code>='q09'"),
        ('reversed', "code>='q09' OR bucket<'c' OR score>=4"),
        ('three-keys', "score=1 OR code='q08' OR bucket='c'"),
        ('guard', "(score<3 AND active<>0) OR (score>=4 AND active<>1) OR bucket='b'"),
        ('is-key', "score IS 1 OR bucket IS 'c' OR score IS 4"),
        ('is-filter', "(score>=3 AND active IS NOT 1) OR (bucket='c' AND active IS 1) OR score=0"),
        ('prefix', "score=4 OR bucket='b' OR code LIKE 'q1%'"),
        ('membership', "(score<3 AND active NOT IN(1,2)) OR bucket='d' OR score=6"),
        ('second', "(score<=2 AND code>'q04') OR (bucket='a' AND score>=2) OR code='q01'"),
        ('between', "score NOT BETWEEN 2 AND 4 OR bucket='b' OR score=3"),
        ('outer', "(score<=2 OR bucket='d' OR code>='q09') AND active<>0"),
        ('deferred', "score<=2 OR bucket='d' OR code>='q09' RETURNING code,score"),
    )
    rowid=(
        ('point', "rowid=10 OR bucket='d' OR score<=3"),
        ('range', "score=3 OR rowid<6 OR bucket='c'"),
        ('ids', "rowid IN (1,7,10) OR score=4 OR bucket='e'"),
        ('slice', "rowid BETWEEN 3 AND 6 OR bucket='d' OR score>=5"),
    )
    for name, steps in delete_multi.histories(1024, 'OFF'):
        if not name.endswith('-descending') or '-first-' in name:
            continue
        tests = predicates if '-without-' in name else predicates+rowid
        for label,predicate in tests:
            stmt=compare.Step("PRAGMA secure_delete=OFF; DELETE FROM t WHERE "+predicate+";")
            yield name.removesuffix('descending')+label,[*steps[:2], stmt, steps[3]]


if __name__=="__main__":
    raise SystemExit(reopen_check.main('overlap-order',histories(),'overlap-order.json'))
