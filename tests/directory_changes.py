"""Vary directory page widths and secure deletion across each reopen."""
import compare, reopen_check
from alter_sequence import histories as original

def histories():
    for name,steps in original():
        if '-branch-' not in name or name.split('-')[-1] not in ('drop','predrop','index'): continue
        for width in (512,1024,4096):
            for mode in ('OFF','ON','FAST'):
                pad='p'*(width-148)
                setup=steps[0].sql.replace('p'*876,pad).replace('page_size=1024',f'page_size={width};PRAGMA secure_delete={mode}')
                script=[setup]+[f'PRAGMA secure_delete={mode};'+x.sql for x in steps[1:]]
                yield f"{width}-{mode}-{name}", [compare.Step(q) for q in script]
if __name__=='__main__':
    raise SystemExit(reopen_check.main('directory changes',histories(),'directory-changes.json'))
