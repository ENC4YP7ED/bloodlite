#!/usr/bin/env python3
"""Compare prepared-row transcripts and exact in-memory b-tree bytes on two separate clients.

Usage after abi/build.sh:
  python3 tests/branch_compare.py SQLITE_CLI SQLITE_INCLUDE SQLITE_TEST_LIB build [--stress]

Each executable uses its own header and library.  The test-only reference CLI
also opens each matching candidate image read-only for a full integrity check.
"""
import argparse
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def cases(stress):
    if stress:
        for cols, mode, n in itertools.product((1,4,5,6,7,8,9,10,11,12,13,16),range(4),(420,480,600)):
            yield cols,mode,512,n,0
        # Samples immediately before and after the divider redistribution.
        for cols, mode, boundary in ((9,2,342),(10,2,316),(10,3,325)):
            for n in range(boundary-1,boundary+2):
                yield cols,mode,512,n,0
        # Repeat the last bound row with the same INTEGER PRIMARY KEY.
        for cols,mode,size in itertools.product((1,5,9,10),(1,3),(512,4096)):
            yield cols,mode,size,360,1
    else:
        for cols,mode,size in itertools.product((*range(1,11),12),range(4),(512,4096)):
            yield cols,mode,size,360,0


def build(src,include,lib,out):
    flags=[] if sys.platform=="win32" else ["-pthread","-lm"]
    if sys.platform.startswith("linux"):
        flags.append("-ldl")
    subprocess.run([os.environ.get("CC","cc"),"-std=c11","-O2","-I"+str(include.resolve()),
                    str(src),str(lib.resolve()),*flags,"-o",str(out)],check=True)


def run(exe,spec):
    r=subprocess.run([exe,*map(str,spec)],capture_output=True,timeout=30)
    text,header,body=r.stdout.partition(b"SQLite format 3\x00")
    return dict(exit=str(r.returncode).encode(),stdout=text,stderr=r.stderr,image=header+body)


def first(a,b):
    offset=next((k for k,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))
    return dict(offset=offset,expected=a[offset:offset+16].hex(),actual=b[offset:offset+16].hex(),
                expected_len=len(a),actual_len=len(b))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sqlite3",type=Path,help="Pinned reference CLI")
    parser.add_argument("oracle_header_dir",type=Path,help="Directory containing SQLite reference sqlite3.h")
    parser.add_argument("oracle_library",type=Path,help="Test-only library for the reference client")
    parser.add_argument("compat_dir",type=Path,help="Blood adapter output from abi/build.sh")
    parser.add_argument("--report",type=Path)
    parser.add_argument("--stress",action="store_true",help="Larger trees, split boundaries and rejected duplicate keys")
    a=parser.parse_args()
    src=Path(__file__).with_name("branch_probe.c").resolve()
    cli=a.sqlite3.resolve()
    identity=subprocess.check_output([cli,":memory:","SELECT sqlite_version(),sqlite_source_id()"]).strip()
    if not identity.startswith(b"3.55.0|"):
        parser.error("expected SQLite 3.55.0")
    failures=[]
    checked=0
    with tempfile.TemporaryDirectory() as work:
        root=Path(work)
        ext=".exe" if os.name=="nt" else ""
        version=root/"version.c"
        version.write_text('#include "sqlite3.h"\n#include <stdio.h>\nint main(void){printf("%s|%s",sqlite3_libversion(),sqlite3_sourceid());}\n')
        build(version,a.oracle_header_dir,a.oracle_library,root/("version"+ext))
        if subprocess.check_output([root/("version"+ext)])!=identity:
            parser.error("CLI and client reference builds differ")
        ref=root/("oracle"+ext)
        impl=root/("candidate"+ext)
        compat=a.compat_dir/"libbloodlite_compat.a"
        if a.oracle_library.samefile(compat):
            parser.error("two independent libraries required")
        build(src,a.oracle_header_dir,a.oracle_library,ref)
        build(src,a.compat_dir,compat,impl)
        image=root/"test.db"
        for spec in cases(a.stress):
            checked+=1
            r,c=run(ref,spec),run(impl,spec)
            if r["exit"]!=b"0" or r["stderr"] or not r["image"]:
                raise RuntimeError((spec,r["exit"],r["stderr"]))
            diffs={k:first(r[k],c[k]) for k in r if r[k]!=c[k]}
            if "image" in diffs:
                index=diffs["image"]["offset"]
                diffs["image"].update(page=index//spec[2]+1,in_page=index%spec[2])
            if not diffs:
                image.write_bytes(c["image"])
                p=subprocess.run([cli,"-readonly",image,"PRAGMA integrity_check; SELECT count(*) FROM q;"],
                                 capture_output=True,timeout=20)
                if (p.returncode,p.stdout.splitlines(),p.stderr)!=(0,[b"ok",str(spec[3]).encode()],b""):
                    diffs["integrity"]=[p.returncode,repr(p.stdout),repr(p.stderr)]
            if diffs:
                print(spec,diffs)
                failures.append(dict(spec=spec,differences=diffs))
    print(f"{checked-len(failures)}/{checked} exact prepared histories")
    if a.report:
        a.report.write_text(json.dumps(dict(reference=identity.decode(),histories=checked,
                                            failures=failures),indent=2)+"\n")
    return int(bool(failures))


if __name__=="__main__":
    raise SystemExit(main())

