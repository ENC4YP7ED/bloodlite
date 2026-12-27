"""Probe nested disjunctions after ALTER on full and partial secondary keys."""
import compare
import delete_multi
import reopen_check


def histories():
    predicates = (
        ('left', "((score<2 OR bucket='d') OR code>='q09') AND active=1"),
        ('right', "active=1 AND (code>='q09' OR (bucket='d' OR score<2))"),
        ('inner', "(active=1 AND (score<3 OR score>4)) OR bucket='e'"),
        ('outer', "((score=2 OR bucket='b') AND active=0) OR (score>=4 AND active=1)"),
        ('shared', "(score<=2 OR bucket='a' OR score>4) AND active=1 AND code<'q13'"),
        ('paired', "(score<=2 OR bucket='c') AND (active=1 OR code>='q09')"),
        ('overlap', "(score BETWEEN 1 AND 4 AND active=1) OR (bucket='b' AND code>'q02') OR score IN(2,5)"),
        ('deferred', "((score>=4 OR bucket='c') AND active=1) OR code<'q06' RETURNING code,score"),
    )
    for name, steps in delete_multi.histories(1024, 'OFF'):
        if not name.endswith('-descending') or '-first-' in name or '-text-' in name:
            continue
        for label, predicate in predicates:
            stmt = compare.Step("PRAGMA secure_delete=OFF; DELETE FROM t WHERE " + predicate + ";")
            yield name.removesuffix('descending') + label, [*steps[:2], stmt, steps[3]]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('nested-branches', histories(), 'nested-branches.json'))
