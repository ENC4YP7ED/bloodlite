"""Cross-check competing ordered scans with overlap, reversed arms and RETURNING."""
import compare
import delete_multi
import reopen_check


def histories():
    predicates=(
        ("swapped", "code>='q09' OR score<2"),
        ("intersect", "score<5 OR code>='q06'"),
        ("residual", "(bucket='d' AND active=0) OR (score<=4 AND active=1)"),
        ("narrow", "score BETWEEN 1 AND 3 AND bucket >= 'b'"),
        ("suffix", "code LIKE '%5' AND score<4"),
        ("prefix", "code LIKE 'q1%' AND score>1"),
        ("deferred", "score>=3 RETURNING code,score"),
        ("or-deferred", "score>=4 OR code<'q06' RETURNING code,score"),
    )
    for name,steps in delete_multi.histories(1024,"OFF"):
        if not name.endswith("-descending"):
            continue
        for label,predicate in predicates:
            stmt=compare.Step("PRAGMA secure_delete=OFF; DELETE FROM t WHERE "+predicate+";")
            yield name.removesuffix('descending')+label, [*steps[:2], stmt, steps[3]]


if __name__=="__main__":
    raise SystemExit(reopen_check.main('competing-more',histories(),'competing-more.json'))
