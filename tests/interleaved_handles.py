"""Compare overlapping sessions with the pinned CLI and C library."""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path
from abi_compare import diff, sha
from exec_compare import build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('cli', 'headers', 'library', 'candidate'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--report', type=Path, required=True)
    opt = parser.parse_args()
    cli = opt.cli.resolve()
    version = subprocess.check_output([cli, ':memory:', 'SELECT sqlite_version(),sqlite_source_id()']).strip()
    if not version.startswith(b'3.55.0|'):
        raise RuntimeError('Expected SQLite 3.55.0')
    source = Path(__file__).with_suffix('.c').resolve()
    engine = opt.candidate.resolve() / 'libbloodlite_compat.a'
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        streams = []
        for tag, header, lib in [('oracle', opt.headers, opt.library), ('candidate', opt.candidate, engine)]:
            work = base / tag
            work.mkdir()
            build(source, header.resolve(), lib.resolve(), work / 'client')
            result = subprocess.run([work / 'client'], cwd=work, capture_output=True, timeout=30)
            images = work / 'images.bin'
            streams.append(dict(stdout=result.stdout, stderr=result.stderr, status=str(result.returncode).encode(),
                                images=images.read_bytes() if images.exists() else b''))
        ref, test = streams
        fields = {k:dict(bytes=len(ref[k]), reference=sha(ref[k]), candidate=sha(test[k]), difference=diff(ref[k],test[k])) for k in ref}
        report = dict(reference=version.decode(), client=sha(source.read_bytes()), library=sha(engine.read_bytes()),
                      lines=len(ref['stdout'].splitlines()), fields=fields, exact=ref==test, reopened=0)
        if ref==test and ref['status']==b'0' and not ref['stderr']:
            data = test['images']
            offset = 0
            while offset < len(data):
                header = data[offset:offset+100]
                pages = int.from_bytes(header[28:32], 'big')
                width = int.from_bytes(header[16:18], 'big')
                length = pages * (65536 if width==1 else width)
                if length<=0 or offset+length>len(data):
                    raise RuntimeError('Invalid database image boundary')
                image = base / 'check.db'
                image.write_bytes(data[offset:offset+length])
                check = subprocess.run([cli, '-readonly', image, 'PRAGMA integrity_check;SELECT count(*)=max(id) FROM r;'],
                                       capture_output=True, timeout=15)
                if (check.stdout, check.stderr, check.returncode)!=(b'ok\n1\n',b'',0) or image.read_bytes()!=data[offset:offset+length]:
                    raise RuntimeError('Reopen failed')
                report['reopened'] += 1
                offset += length
        opt.report.write_text(json.dumps(report,indent=2)+'\n')
        if not report['exact'] or report['lines']!=416 or report['reopened']!=44:
            raise SystemExit(json.dumps(report,indent=2))
        print('416 exact records and 44 byte-identical images reopened successfully')


if __name__=='__main__':
    main()
