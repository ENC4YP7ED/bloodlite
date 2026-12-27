"""End-to-end C adapter test including reads, serialize and close."""
import hashlib, itertools, json, statistics, subprocess, sys, tempfile
from pathlib import Path
bins=[Path(v).resolve() for v in sys.argv[1:4]]
report=dict(binaries=[hashlib.sha256(b.read_bytes()).hexdigest() for b in bins],columns=['writes','read','total'],units='ns',series=[])
order=list(itertools.permutations(range(3)))
for n in [16,351,500,8192]:
    for query in ('count','sum','probe','interleave'):
        series=[[] for b in bins]
        reference=None
        for rep in range(-1,12):
            for idx in order[rep%6]:
                with tempfile.TemporaryDirectory() as tmp:
                    p=subprocess.run([bins[idx],query,str(n)],cwd=tmp,capture_output=True,timeout=30)
                    if p.returncode or p.stderr:
                        raise ValueError((n,query,idx,p.returncode,p.stderr[:120]))
                    data={k.name:k.read_bytes() for k in Path(tmp).iterdir()}
                    if reference is None:
                        reference=data
                    if set(data)!={"image.db","rows.bin"} or data!=reference: raise ValueError((query,n,idx,"different results"))
                    if rep>=0:series[idx].append(list(map(int,p.stdout.split())))
        m=[[statistics.median(c) for c in zip(*engine)] for engine in series]
        print(query,n,'total us',*[round(x[-1]/1000,1) for x in m],'gain',round(m[0][-1]/m[2][-1],2),'read us',*[round(x[1]/1000,1) for x in m],flush=True)
        report['series'].append(dict(n=n,query=query,values=series,median=m,files={k:hashlib.sha256(v).hexdigest() for k,v in reference.items()}))
Path(sys.argv[4]).write_text(json.dumps(report,indent=2)+'\n')
