"""Independent deterministic prepared C API comparisons, using only public headers."""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile

CASES = ('small', 'split', 'prefix', 'rollback', 'mixed', 'limits', 'signed',
         'nulls', 'out_of_order', 'reset', 'overflow', 'schema', 'savepoint', 'update',
         'replace_schema', 'second_writer', 'page_boundary', 'negative_auto',
         'outlier', 'mixed_reuse', 'reprepare', 'active_read')
CASES += tuple(f'packed-{n}-{op}' for n in range(2, 10)
               for op in ('short', 'limits', 'rollback', 'reorder', 'partial', 'large'))


def compile_client(include, library, destination):
    sp.run(['cc', '-std=c11', '-O3', '-Wall', '-Wextra', '-Werror', '-I'+str(include),
            str(Path(__file__).with_suffix('.c')), str(library),
            '-lpthread', '-ldl', '-lm', '-o', str(destination)], check=True)


def transcript(binary, case, folder):
    folder.mkdir()
    proc = sp.run([binary, case], cwd=folder, capture_output=True, timeout=15)
    return dict(status=str(proc.returncode).encode(), stdout=proc.stdout, stderr=proc.stderr,
                **{f.name:f.read_bytes() for f in folder.glob('*.db')})


def difference(left, right):
    if left == right:
        return None
    if left is None or right is None:
        return {'missing':'reference' if left is None else 'candidate'}
    pos = next((i for i,(l,r) in enumerate(zip(left,right)) if l!=r), min(len(left),len(right)))
    return {'at':pos, 'sizes':[len(left),len(right)],
            'reference':repr(left[max(0,pos-40):pos+40]),
            'candidate':repr(right[max(0,pos-40):pos+40])}


def main():
    if len(sys.argv)!=5:
        raise SystemExit('Usage: prepared_pages.py reference-include reference.so candidate-dir output.json')
    inc,so,candidate,out = map(lambda s:Path(s).resolve(),sys.argv[1:])
    report = {}
    with tempfile.TemporaryDirectory() as work:
        root=Path(work)
        compile_client(inc,so,root/'ref')
        compile_client(candidate,candidate/'libbloodlite_compat.a',root/'candidate')
        for case in CASES:
            a,b = (transcript(root/name,case,root/(name+'-'+case)) for name in ('ref','candidate'))
            if a['status']!=b'0' or a['stderr'] or 'after.db' not in a:
                raise RuntimeError(f'Reference failed on {case}')
            mismatches={}
            for part in sorted(set(a)|set(b)):
                diff=difference(a.get(part),b.get(part))
                if diff is not None:
                    mismatches[part]=diff
            report[case]=mismatches
            if mismatches:
                print(case, ' '.join(f"{p}@{d.get('at')}" for p,d in mismatches.items()))
                if 'stdout' in mismatches:
                    print(mismatches['stdout'])
    out.write_text(json.dumps(report,indent=2)+'\n')
    passed=sum(not v for v in report.values())
    print(f'{passed}/{len(report)} exact prepared-page cases')
    return int(passed!=len(report))


if __name__=='__main__':
    raise SystemExit(main())
