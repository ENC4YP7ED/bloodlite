"""Record with the external test shell, then replay unchanged on each host."""
from pathlib import Path
import hashlib
import json
import sys
import cmd_order


def fingerprint(result):
    if isinstance(result, bytes):
        return [len(result), hashlib.sha256(result).hexdigest()]
    if isinstance(result, dict):
        return {key: fingerprint(item) for key, item in result.items()}
    return result


def entries(exe):
    for index, args in enumerate(cmd_order.cases()):
        yield {"id":index, "argv":[a for a in args if isinstance(a,str)],
               "input":args[-1].decode() if isinstance(args[-1],bytes) else None,
               "result":fingerprint(cmd_order.run(exe,args))}


if __name__ == "__main__":
    exe, suite = map(Path, sys.argv[1:3])
    actual = list(entries(str(exe.resolve())))
    if sys.argv[3:] == ["--record"]:
        with suite.open("x", encoding="utf-8") as file:
            json.dump(actual, file, ensure_ascii=True, separators=(",",":"))
    else:
        expected = json.loads(suite.read_text(encoding="utf-8"))
        issues = [i for i,(x,y) in enumerate(zip(expected, actual, strict=True)) if x!=y]
        print(len(expected)-len(issues), "of", len(expected), "matched including streams, files and restarts")
        if issues:
            print("Differing case numbers", issues[:24])
            sys.exit(1)
