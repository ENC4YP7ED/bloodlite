"""Exercise multiple viable indexes and disjunctions after schema edits."""
import compare
import delete_multi
import reopen_check


def histories():
    predicates=(
        ("score-code", "score>2 AND code>'q06'"),
        ("bucket-score", "bucket='d' AND score>=1"),
        ("in", "score IN(2,5)"),
        ("or", "score<2 OR code>='q09'"),
        ("both-range", "bucket<'d' AND score BETWEEN 1 AND 4"),
        ("bucket-code", "bucket='b' AND code>'q02'"),
        ("prefix", "code LIKE 'q0%' AND score<=3"),
        ("union", "(score<=2 AND active=0) OR (bucket='b' AND active=1)"),
        ("reverse-in", "score IN (6,3,1,1,NULL)"),
        ("not-in", "score NOT IN (1,5,4)"),
        ("echo", "score BETWEEN 0 AND 4 AND bucket > 'a' RETURNING code,score"),
        ("either", "bucket='c' OR bucket='d'"),
    )
    for name,steps in delete_multi.histories(1024,"OFF"):
        if not name.endswith("-descending"): continue
        for label,predicate in predicates:
            stmt=compare.Step("PRAGMA secure_delete=OFF; DELETE FROM t WHERE "+predicate+";")
            yield name.removesuffix('descending')+label, [*steps[:2], stmt, steps[3]]


if __name__=="__main__":
    raise SystemExit(reopen_check.main('competing',histories(),'competing.json'))
