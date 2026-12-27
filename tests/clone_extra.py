#!/usr/bin/env python3
"""Exercise additional .clone layouts with different declaration widths."""
from clone_compare import compare
from pathlib import Path
import sys,json

def cases():
    for width in [512,1024,2048]:
        for series in range(6):
            rows=[f'pragma page_size={width};']
            for i in range(13+3*series):
                name = 'tab_'+('x'*(i%5))+str(i)
                unique=' unique' if series%2 and i%3==0 else ''
                rows.append(f'create table {name}(id integer primary key, title text{unique}, val integer);')
                rows.append(f"insert into {name} values(-50,'b',17),(200,'a',23);")
                if series>=2 and i%2:
                    rows.append(f'create index ix_{i} on {name}(val desc,title);')
            yield f'variable-{width}-{series}', ''.join(rows)

if __name__=='__main__':
    oracle,candidate=[Path(s).resolve() for s in sys.argv[1:3]]
    report=[compare(oracle,candidate,k,v) for k,v in cases()]
    if len(sys.argv)>3:
        Path(sys.argv[3]).write_text(json.dumps(report,indent=2)+'\n')
    hits=sum(x['match'] for x in report)
    print(f'{hits}/{len(report)} exact clone cases')
    sys.exit(hits!=len(report))
