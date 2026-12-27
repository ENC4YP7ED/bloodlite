"""Independent cold-start checks around the three CLI reply buffer boundaries."""
import compare
import reopen_check


def cases():
    seed="CREATE TABLE t(k INTEGER PRIMARY KEY,x BLOB);INSERT INTO t VALUES(1,'hello');"
    end="SELECT k,typeof(x),length(x) FROM t ORDER BY k;PRAGMA integrity_check;"
    for n in (8191,8192,8193,32766,32767,32768,32769,65535,65536,65537,131072,524288):
        command="SELECT '"+"v"*n+"';\n"
        yield f"constant-{n}", [compare.Step(seed),compare.Step(command,stdin=True),compare.Step(end)]
        command=("BEGIN;\nINSERT INTO t(x) VALUES(zeroblob("+str(n)+"));\n"
                 "SELECT hex(x) FROM t WHERE k=2;\nCOMMIT;\nSELECT changes(),total_changes(),last_insert_rowid();")
        yield f"write-{n}", [compare.Step(seed),compare.Step(command,stdin=True),compare.Step(end)]
        command="BEGIN;\nINSERT INTO t(x) VALUES(zeroblob("+str(n)+"));\nSELECT hex(x) FROM t;\nROLLBACK;\n"
        yield f"undo-{n}", [compare.Step(seed),compare.Step(command,stdin=True),compare.Step(end)]
    for count in (12,113,193,384):
        # Preserve every diagnostic, including line numbers, while returning
        # a large stdout stream and a committed image from the same call.
        command=("INSERT INTO t(x) VALUES(zeroblob(66000));\nSELECT hex(x) FROM t WHERE k=2;\n"
                 + "SELECT * FROM missing;\n"*count + "SELECT count(*) FROM t;\n")
        yield f"streams-{count}", [compare.Step(seed),compare.Step(command,stdin=True),compare.Step(end)]


if __name__=="__main__":
    raise SystemExit(reopen_check.main("elastic-reply",cases(),"elastic-reply.json"))
