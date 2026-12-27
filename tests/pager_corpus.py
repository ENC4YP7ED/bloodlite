"""Generate a separate reference file to exercise page reuse on other architectures."""
import compare,corpus,pager_compare
from pathlib import Path
import tempfile,os
def pages():
    for name,batches in pager_compare.cases():
        yield 'pager-'+name,[compare.Step(sql) for sql in batches]
if __name__=='__main__':
    import sys
    sys.argv[1]=str(Path(sys.argv[1]).resolve())
    original=Path.cwd()
    corpus.corpus=pages
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            corpus.main()
            (original/'reference-pages.json').write_bytes(Path('reference.json').read_bytes())
        finally:
            os.chdir(original)
