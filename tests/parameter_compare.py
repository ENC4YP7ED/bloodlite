#!/usr/bin/env python3
"""Compare .parameter commands, output, error bytes and the shell exit code."""
import subprocess,sys
cases=[
    ".parameter init\n.parameter set :x 42\nselect :x;",
    ".param set ?1 2\nselect ?;",
    ".param set :x \"'hello world'\"\n.parameter set ?2 1.5\n.parameter set $y null\n.param list\nselect :x, ?2, $y, :x;",
    ".parameter set :a 5\n.headers on\nselect :a,:b,?1,?2;",
    ".param set @x -20\n.param set :a 7\nselect @x+1,:a, @x, ?2;",
    ".param set :hello 11\n.param unset :hello\nselect :hello;",
    ".param set :a 10\n.param set :a 15\nselect :a;\n.param clear\nselect :a;",
    ".parameter set $var \"1+2\"\n.param list\nselect $var;",
    ".parameter set ?1 42\ncreate table t(v);\ninsert into t values (?);\nselect * from t;",
    ".param set :str \"'hi; drop table t;'\"\ncreate table t(v);\ninsert into t values(:str);\nselect * from t;"
]
def run(p,s):
    r=subprocess.run([p,':memory:'],input=(s+'\n').encode(),capture_output=True,timeout=10)
    return r.returncode,r.stdout,r.stderr
bad=0
for s in cases:
    left,right=[run(x,s) for x in sys.argv[1:3]]
    if left!=right:
        print("FAIL",repr(s),left,right)
        bad+=1
print(len(cases)-bad,'passed,',bad,'failed')
sys.exit(int(bad>0))
