"""Measure the same pinned environmental selection in fresh processes."""
from pathlib import Path
import json
import subprocess
import sys
from time import perf_counter
import tracemalloc

base=Path(__file__).resolve().parent
sys.path.insert(0,str(base.parent))
from tools.environment_index import load,query,inspect,scan,check
from tools.environment_pages import sample

root=Path(sys.argv[1]).resolve()
store=root/"archive"
idx=root/"directory.json"
scope=("bench-a","day1","mass",49800,50800,50800)
if len(sys.argv)>2:
    pin,key,mode=sys.argv[2:]
    tracemalloc.start()
    index=load(idx,key,pin) if mode=="indexed" else None
    answer=query(store,pin,*scope,index)
    print(tracemalloc.get_traced_memory()[1])
    sys.exit()

root.mkdir()
pin=sample(root/"raw",16384)
for event in scan(store,pin,root/"raw","plain"):
    pass
py=[sys.executable,"-I","-S","-B"]
cli=py+[base/"environment_index.py"]
t=perf_counter()
key=json.loads(subprocess.check_output(cli+["inspect",store,pin,"--save",idx]))["checkpoint"]
print("build ms",round((perf_counter()-t)*1000,1),"bytes",idx.stat().st_size,pin,key,flush=True)
common=cli+["query",store,pin,*map(str,scope)]
expected=None
for fast in [False,True,True,False,True,False,False,True]:
    cmd=common+(["--index",idx,key] if fast else [])
    t=perf_counter()
    raw=subprocess.check_output(cmd)
    elapsed=(perf_counter()-t)*1000
    result=json.loads(raw)
    check(expected is None or expected==result["data"])
    expected=result["data"]
    print("indexed" if fast else "full",len(result["checked"]),len(expected["items"]),round(elapsed,1),flush=True)
for mode in ("full","indexed"):
    b=subprocess.check_output(py+[__file__,root,pin,key,mode])
    print(mode,"traced peak bytes",int(b))
