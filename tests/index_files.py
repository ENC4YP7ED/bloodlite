"""The index_shuffle key orders as real files. Restart after the first commit
and after the edit, including unmodified controls. The pager differs from the
in-memory C API so the two comparisons must be scored independently.
"""
import compare
import reopen_check
import index_shuffle


def cases():
    for name, actions in index_shuffle.histories():
        cut=actions.index("xBEGIN")+2
        setup=";".join(s[1:] for s in actions[:cut])+";COMMIT;"
        edit=actions[cut]
        resume=actions[1][1:]+";"
        if edit!="xCOMMIT":
            resume+=edit[1:]+";"
        resume+="SELECT count(*),sum(v),min(s),max(s) FROM t;"
        yield name, [compare.Step(setup), compare.Step(resume),
                     compare.Step("PRAGMA integrity_check;SELECT k,s,v FROM t ORDER BY k;")]


if __name__=="__main__":
    raise SystemExit(reopen_check.main("index-files",cases(),"index-files.json"))
