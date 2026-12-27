"""Compare uninterrupted prepared writes across cursor and transaction changes."""
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
from prepared_pages import transcript, difference


def run():
    if len(sys.argv) != 5:
        raise SystemExit("packed_lease.py reference-include reference.so candidate-dir output.json")
    inc, so, product, dest = (Path(s).resolve() for s in sys.argv[1:])
    report = []
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        for tag, header, lib in (("oracle", inc, so),
                                 ("candidate", product, product / "libbloodlite_compat.a")):
            sp.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I" + str(header), str(Path(__file__).with_suffix(".c")), str(lib),
                    "-lpthread", "-ldl", "-lm", "-o", str(root/tag)], check=True)
        for i in range(30):
            left, right = (transcript(root/tag, str(i), root/(tag+str(i)))
                           for tag in ("oracle", "candidate"))
            if left["status"] != b"0" or left["stderr"] or "after.db" not in left:
                raise RuntimeError(f"oracle failed on {i}")
            errors = {p: difference(left.get(p), right.get(p))
                      for p in set(left) | set(right) if left.get(p) != right.get(p)}
            if errors:
                print(i, errors)
            report.append(dict(case=i, mismatches=errors,
                               hashes={k: hashlib.sha256(v).hexdigest() for k,v in left.items()}))
    dest.write_text(json.dumps(report,indent=2)+"\n")
    exact = sum(not r["mismatches"] for r in report)
    print(f"{exact}/{len(report)} exact prepared write histories")
    return int(exact != len(report))


if __name__ == "__main__":
    raise SystemExit(run())
