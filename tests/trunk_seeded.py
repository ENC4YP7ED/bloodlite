#!/usr/bin/env python3
"""Exercise externally generated SQLite files, including legacy trunk boundaries."""
import json, tempfile, argparse
from pathlib import Path
from trunk_compare import command, inspect, compare, blob

def seeds():
    for width in [512,1024]:
        group=width//4-7
        create=f"PRAGMA page_size={width}; CREATE TABLE t(v);"
        for pages in [group+9,group*2+9]:
            seed=create+blob(width,pages)+"DELETE FROM t;"
            for shift in [-6,-1,1,6]:
                yield f"legacy-{width}-{pages}-{shift}",seed,width,shift,["PRAGMA user_version=9;","CREATE TABLE u(x);","DROP TABLE u;","VACUUM;"]
        for n in [group+9,2*group+13,4*group+19]:
            rows=",".join(f"(zeroblob({width-105}))" for _ in range(n))
            seed=create+"INSERT INTO t VALUES "+rows+";"
            for secure in ["OFF","ON","FAST"]:
                for stmt in ["DELETE FROM t;","DROP TABLE t;"]:
                    yield f"tree-{width}-{n}-{secure}-{stmt[:3]}",seed,width,0,[f"PRAGMA secure_delete={secure};"+stmt,"PRAGMA freelist_count;","CREATE TABLE u(x);","DROP TABLE u;"]

def repartition(image,width,shift):
    # Repartition the oldest two groups while keeping every page claimed.
    groups=inspect(image)
    first,second=groups[-1],groups[-2]
    off1,off2=(first[0]-1)*width,(second[0]-1)*width
    data=bytearray(image)
    refs=image[off1+8:off1+8+first[1]*4]+image[off2+8:off2+8+second[1]*4]
    cut=first[1]+shift
    assert 0<cut<=width//4-2 and 0<=len(refs)//4-cut<=width//4-2
    data[off1+4:off1+8]=cut.to_bytes(4,"big")
    data[off2+4:off2+8]=(len(refs)//4-cut).to_bytes(4,"big")
    data[off1+8:off1+8+cut*4]=refs[:cut*4]
    data[off2+8:off2+8+len(refs)-4*cut]=refs[cut*4:]
    inspect(data)
    return bytes(data)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("reference",type=Path)
    parser.add_argument("subject",type=Path)
    parser.add_argument("--report",type=Path)
    args=parser.parse_args()
    traces=list(seeds())
    failures=[]
    exact=0
    for name,sql,width,shift,steps in traces:
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            seed=folder/"seed.db"
            result=command(args.reference.resolve(),seed,sql)
            assert result[0]==0,result
            data=seed.read_bytes()
            if shift:data=repartition(data,width,shift)
            a=folder/(name+".ref")
            b=folder/(name+".db")
            a.write_bytes(data)
            b.write_bytes(data)
            check=command(args.reference.resolve(),a,"PRAGMA integrity_check;")
            assert check==(0,b"ok\n",b""),check
            failure=compare(folder,name,steps,args.reference.resolve(),args.subject.resolve())
            if failure:
                failures.append(failure)
                if len(failures)<=8:print(failure,flush=True)
                exact+=failure["step"]
            else:exact+=len(steps)
    total=sum(len(t[4]) for t in traces)
    print(f"{len(traces)-len(failures)}/{len(traces)} trace(s) and {exact}/{total} steps exact")
    if args.report:
        args.report.write_text(json.dumps(dict(traces=len(traces),steps=total,passed=exact,failures=failures),indent=2))
    raise SystemExit(int(bool(failures)))

if __name__=="__main__":main()
