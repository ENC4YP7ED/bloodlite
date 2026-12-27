"""Cross-page probes for physical write selection after ALTER."""
import compare
import delete_multi
import reopen_check


def histories():
    for width,mode in ((512,'FAST'),(4096,'ON')):
        for name, steps in delete_multi.histories(width,mode):
            if not name.endswith("-descending"):
                continue
            for label,predicate in (
                ('repeat', 'score>=5 OR score<=1'),
                ('overlap', "score<=2 OR bucket='c' OR score>=4"),
                ('nested', "active=1 AND (bucket='c' OR score<5)"),
                ('member', "score IN(1,3,6) OR bucket='b'"),
                ('mixed', "score BETWEEN 1 AND 3 OR (bucket='e' AND active=1)"),
                ('prefix', "code>'q02' AND bucket<='b' AND score>=4"),
            ):
                scope=steps[0].sql
                if '-two-' in name:
                    scope=scope.replace('rating DESC,code)', 'rating DESC,code,active,body)')
                stmt=compare.Step(f"PRAGMA secure_delete={mode}; DELETE FROM t WHERE {predicate};")
                yield name.removesuffix('descending')+label,[compare.Step(scope),steps[1],stmt,steps[3]]


if __name__=="__main__":
    raise SystemExit(reopen_check.main('ordered-branch-pages',histories(),'ordered-branch-pages.json'))
