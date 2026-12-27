"""Differential replay of single VALUES tuples, numbered slots and parser fallbacks."""
import exec_compare

def histories():
    for width in (1,2,4,5,7,8,9,16,24,59,60,61,64):
        for style in range(6):
            cols=",".join(f"column_{j} INTEGER" for j in range(width))
            slots=[["?","?1",f"?{width-j}","?0001",f"?{j+1}","?1" if j%2==0 else "?"][style] for j in range(width)]
            create=f"xCREATE TABLE tab({cols})"
            values=(",\n " if style%2 else ",").join(slots)
            stmt=("pinSErt  INTO tab\tvalues ( " if style%3 else "pINSERT INTO tab VALUES(")+values+")"
            stmt+=["",";"," ; SELECT 456;","\n","; -- rest","  "][style]
            yield f"width-{width}-{style}",[create,"@",stmt,"xBEGIN","b17","s","r","b-120","s","r","@",
                 "xROLLBACK","b192","s","r","b23","s","f","@","pSELECT * FROM tab ORDER BY rowid","s","s","s","f"]
    for i,expr in enumerate(("?1+?1", "coalesce(?1,4)", " ?1 /* tail */", "CAST(? AS INT)",
        "?1 || 'x'","?1,?1","?01",":key","?00001","?1+2*7","?1,2","?1 -- e\n")):
        fields="x,y" if expr in ("?1,?1","?1,2") else "x"
        yield f"expression-{i}",[f"xCREATE TABLE t({fields})",f"pINSERT INTO t VALUES({expr})","b5","s","f","@","pSELECT * FROM t","s","s","f"]
    for size in (512,4096,65536):
        for name in ("normal_7","夏","MiXeD"):
            yield f"{size}-{name}",[f"xPRAGMA page_size={size}",f"xCREATE TABLE {name}(x PRIMARY KEY, s TEXT)",
              f"pINSERT INTO {name} VALUES (?1,?1)","b82","s","r","b41","s","f","@",f"pSELECT * FROM {name} ORDER BY x","s","s","s","f"]

if __name__=="__main__":
    exec_compare.histories=histories
    raise SystemExit(exec_compare.main())
