#!/usr/bin/env python3
"""Build a common client twice. The SQLite inputs here are only for the test oracle."""
from pathlib import Path
import argparse,hashlib,json,subprocess,tempfile,os
def sha(data):
    return hashlib.sha256(data).hexdigest()
def diff(a,b):
    if a==b:return None
    i=next((k for k,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))
    return dict(offset=i,expected=a[i:i+48].hex(),actual=b[i:i+48].hex())
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sqlite3",type=Path,help="Pinned CLI")
    parser.add_argument("oracle_header_dir",type=Path)
    parser.add_argument("oracle_library",type=Path,help="Test-only library built from the same reference version")
    parser.add_argument("compat_dir",type=Path,help="Contains sqlite3.h and libbloodlite_compat.a from abi/build.sh")
    parser.add_argument("--save",type=Path)
    parser.add_argument("--report",type=Path)
    parser.add_argument("--bound",action="store_true",help="Probe reusable plans, statement completion, and typed bindings")
    parser.add_argument("--wide",action="store_true",help="Compare native UTF-16 metadata, bindings, text, SQL tails and encoding")
    parser.add_argument("--prepared",action="store_true",help="Exercise retained bindings, rowid and payload boundaries, reset and savepoints")
    a=parser.parse_args()
    client=Path(__file__).with_name("prepared_insert_probe.c" if a.prepared else "wide_probe.c" if a.wide else "bound_probe.c" if a.bound else "abi_probe.c").resolve()
    cli=a.sqlite3.resolve()
    source_id=subprocess.check_output([cli,":memory:","SELECT sqlite_version(),sqlite_source_id()"]).strip()
    if not source_id.startswith(b"3.55.0|"):raise RuntimeError("expected SQLite 3.55.0")
    with tempfile.TemporaryDirectory() as work:
        root=Path(work)
        def compile_client(header,lib,out,src):
            subprocess.run([os.environ.get("CC","cc"),"-std=c11","-O2","-I"+str(header.resolve()),str(src),
                str(lib.resolve()),"-lpthread","-ldl","-lm","-o",str(root/out)],check=True)
        version=root/"version.c"
        version.write_text('#include "sqlite3.h"\n#include <stdio.h>\nint main(void){printf("%s|%s",sqlite3_libversion(),sqlite3_sourceid());}\n')
        compile_client(a.oracle_header_dir,a.oracle_library,"version",version)
        assert subprocess.check_output([root/"version"])==source_id
        compile_client(a.oracle_header_dir,a.oracle_library,"oracle",client)
        compat=a.compat_dir/"libbloodlite_compat.a"
        compile_client(a.compat_dir,compat,"candidate",client)
        outputs=[]
        for name in ("oracle","candidate"):
            directory=root/(name+"-db")
            directory.mkdir()
            r=subprocess.run([root/name,"out.db"],cwd=directory,capture_output=True,timeout=40)
            image=directory/"out.db"
            result=dict(stdout=r.stdout,stderr=r.stderr,exit=str(r.returncode).encode(),database=image.read_bytes() if image.exists() else b"")
            outputs.append(result)
            if r.returncode==0 and image.is_file():
                reopen=subprocess.run([cli,"-readonly",image,"PRAGMA integrity_check;SELECT count(*) FROM r;"],capture_output=True,timeout=15)
                assert (reopen.returncode,reopen.stdout,reopen.stderr)==(0,b"ok\n192\n",b"") and image.read_bytes()==result["database"]
        left,right=outputs
        if left["exit"]!=b"0" or not left["database"]:raise RuntimeError(left["stderr"])
        report=dict(reference=source_id.decode(),oracle_sha256=sha(a.oracle_library.read_bytes()),library_sha256=sha(compat.read_bytes()),
             client_sha256=sha(client.read_bytes()),lines=left["stdout"].count(b"\n"),fields={})
        for k in left:
            report["fields"][k]=dict(bytes=len(left[k]),reference=sha(left[k]),candidate=sha(right[k]),difference=diff(left[k],right[k]))
        report["exact"]=left==right
        if a.save:
            a.save.mkdir(exist_ok=True,parents=True)
            for k,v in left.items():(a.save/(("prepared-" if a.prepared else "wide-" if a.wide else "bound-" if a.bound else "abi-")+k+".bin")).write_bytes(v)
        if a.report:a.report.write_text(json.dumps(report,indent=2)+"\n")
        if left!=right:raise SystemExit(json.dumps(report,indent=2))
        print(f"Native C client matched {report['lines']} lines, {len(left['stdout'])} stdout bytes, {len(left['stderr'])} stderr bytes, status {left['exit'].decode()}, {len(left['database'])} database bytes. Reopen and integrity passed.")
if __name__=="__main__":main()
