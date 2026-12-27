"""Diagnostic offsets depend on whether a valid parameter command ran."""
import compare,reopen_check

def cases():
    for i,cmd in enumerate(("",".param list",".parameter clear",".param unset :name",".param init",".param set :x 7",".show",".param")):
        for j,q in enumerate(("select ?0;", "SELECT ?32767;", "SELECT ?0,1;")):
            yield f"offset-{i}-{j}",[compare.Step(cmd+"\n"+q+"\n",stdin=True,expected_exit=1)]
if __name__=="__main__":
    raise SystemExit(reopen_check.main("parameter-offsets",cases(),"parameter-offsets.json"))
