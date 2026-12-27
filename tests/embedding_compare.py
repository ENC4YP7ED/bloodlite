#!/usr/bin/env python3
"""Exercise the native interface through a separate Blood workspace member."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

consumer = """namespace probe
pub fn main() fails { bloodlite.Problem, std.sys.IoError } {
    let image=try { run()? } catch { p=> { dbg(p.message.clone()); fail p } }
    provide {std.sys.Host} {
        std.sys.Stdio.write_out(std.enc.hex_str_in(image,.Upper))?
    }
}
fn run() -> Vec<u8> fails {bloodlite.Problem} {
    let db=bloodlite.Connection.new()
    db.exec("CREATE TABLE t(id INTEGER PRIMARY KEY, label TEXT, payload BLOB, n REAL)")?
    db.exec("BEGIN")?
    let s=db.prepare("INSERT INTO t VALUES(?1,:tag,@data,?) RETURNING id")?
    let data:Vec<u8> = [0,255,41,128]
    s.bind_named(":tag",bloodlite.Value.from_text("Olivia's note"))?
    s.bind(3,bloodlite.Value.from_blob(data))?
    s.bind(4,bloodlite.Value.from_real(1.0000000000000002))?
    for id in 1..161 {
        s.bind(1,bloodlite.Value.from_int(id.to_i64()))?
        assert s.step(mut db)? && s.column(0)?.num==id.to_i64()
        s.reset()
    }
    db.exec("COMMIT")?
    db.exec("CREATE INDEX idx ON t(label)")?
    db.exec("BEGIN")?
    db.exec("PRAGMA user_version=9")?
    db.snapshot()
}
"""

def main():
    if len(sys.argv)!=3:
        raise SystemExit("usage: embedding_compare.py /path/to/sqlite3 /path/to/bloodlite/package")
    cli=Path(sys.argv[1]).resolve()
    src=Path(sys.argv[2]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        (base/"probe/src").mkdir(parents=True)
        shutil.copytree(src/"src",base/"bloodlite/src")
        shutil.copy2(src/"package.blood",base/"bloodlite")
        (base/"workspace.blood").write_text('Workspace {members:["bloodlite","probe"]}\n')
        (base/"probe/package.blood").write_text('Package {name:"probe",deps:[Dep {name:"bloodlite"}]}\n')
        (base/"probe/src/probe.blood").write_text(consumer)
        output=subprocess.check_output(["blood","run","probe.main"],cwd=base,timeout=120)
        actual=bytes.fromhex(output.decode())
        sql=["CREATE TABLE t(id INTEGER PRIMARY KEY, label TEXT, payload BLOB, n REAL);", "BEGIN;"]
        sql.extend(f"INSERT INTO t VALUES({n},'Olivia''s note',X'00FF2980',1.0000000000000002);" for n in range(1,161))
        sql.extend(["COMMIT;", "CREATE INDEX idx ON t(label);"])
        subprocess.run([cli,"-batch","-bail","expected.db"],cwd=base,input="\n".join(sql).encode(),check=True)
        expected=(base/"expected.db").read_bytes()
        (base/"actual.db").write_bytes(actual)
        verified=subprocess.check_output([cli,"actual.db","PRAGMA integrity_check;SELECT COUNT(*) FROM t;"],cwd=base)
        assert verified.splitlines()==[b"ok",b"160"],verified
        assert actual==expected,(len(actual),len(expected),next((n for n,(x,y) in enumerate(zip(actual,expected)) if x!=y),None))
        print(f"Native consumer: 160 parameterized inserts, integrity ok, {len(actual)} bytes exact")
if __name__=="__main__":
    main()
