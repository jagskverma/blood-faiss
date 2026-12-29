"""Generate a temporary Blood lab with stage timers. No product code changes."""
from pathlib import Path
from sys import argv

src, dest = map(Path, argv[1:3])
s = src.read_text()
def insert(target, replacement):
    global s
    assert s.count(target)==1, target
    s = s.replace(target,replacement)

insert('    let bn=norms', '''    let t0=std.sys.Clock.now()
    let bn=norms''')
insert('    let r=0u64\n    while r<nq', '''    let t1=std.sys.Clock.now()
    let gemm_ns=0u64
    let scan_ns=0u64
    let r=0u64
    while r<nq''')
insert('            Accelerate.gemm', '''            let a=std.sys.Clock.now()
            Accelerate.gemm''')
insert('            for i in 0..m {', '''            let b=std.sys.Clock.now()
            gemm_ns+=b-a
            for i in 0..m {''')
insert('            s+=n\n', '''            scan_ns+=std.sys.Clock.now()-b
            s+=n
''')
insert('        r+=m\n    }\n}', '''        r+=m
    }
    std.sys.Stdio.eprintln("$nq,$d,$k,${t1-t0},$gemm_ns,$scan_ns")
}''')
s=s.replace('needs { Accelerate }','needs { Accelerate,std.sys.Clock,std.sys.Stdio }')
dest.write_text(s)
