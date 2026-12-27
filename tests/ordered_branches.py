"""Indexed writes with disjunctions, residual tests and competing key widths."""
import compare
import delete_multi
import reopen_check


def histories():
    cases = (
        ('three', "score<2 OR bucket='d' OR code>='q09'"),
        ('reverse', "code>='q09' OR bucket='d' OR score<2"),
        ('overlap', "(score>=4 AND active=0) OR bucket='b' OR score<3"),
        ('twin', "bucket='c' OR score=3 OR bucket='d'"),
        ('span', "score<2 OR score>4"),
        ('between', "score BETWEEN 2 AND 4 OR bucket='a'"),
        ('membership', "score IN(1,4,5) OR bucket='b'"),
        ('group', "active=1 AND (bucket='e' OR score<5)"),
        ('residual', "(score>3 OR bucket='d') AND active=0"),
        ('partial', "(active=1 AND score>=4) OR bucket='a' OR (active=1 AND score=2)"),
        ('local', "(bucket='a' AND score>=3) OR (score<=4 AND active=0)"),
        ('middle', "bucket>='a' AND score>=2 AND code<='q10'"),
        ('width', "bucket<'d' AND score>=2"),
        ('inverted', "score>=2 AND bucket<'d'"),
        ('echo', "score<2 OR bucket='c' OR score>3 RETURNING code,score"),
        ('update', "score<2 OR bucket='c' OR score>3"),
    )
    for name, steps in delete_multi.histories(1024, "OFF"):
        if not name.endswith("-descending"):
            continue
        setup=steps[0].sql
        if '-two-' in name:
            setup=setup.replace('rating DESC,code)', 'rating DESC,code,active,body)')
        if '-partial-' in name:
            setup=setup.replace('bucket,code DESC)', 'bucket,code DESC,active,body)')
        for label,predicate in cases:
            action="UPDATE t SET body='longer replacement'" if label=='update' else "DELETE FROM t"
            statement=compare.Step("PRAGMA secure_delete=OFF; "+action+" WHERE "+predicate+";")
            yield name.removesuffix('descending')+label,[compare.Step(setup),steps[1],statement,steps[3]]


if __name__=="__main__":
    raise SystemExit(reopen_check.main('ordered-branches',histories(),'ordered-branches.json'))
