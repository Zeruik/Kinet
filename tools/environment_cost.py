"""Small paired trials. Time fresh processes separately from Python heap tracing."""
from pathlib import Path
import json
import subprocess
import sys
import time
import tracemalloc

base=Path(__file__).resolve().parent
sys.path.insert(0,str(base.parent))
from tools.environment_pages import sample, scan

if __name__=="__main__":
    if len(sys.argv)==5:
        folder,pin,mode=sys.argv[2:]
        root=Path(folder)
        tracemalloc.start()
        for event in scan(root/mode,pin,root/"raw",mode):
            pass
        print(tracemalloc.get_traced_memory()[1])
        sys.exit()
    root=Path(sys.argv[1]).resolve()
    root.mkdir()
    pin=sample(root/"raw",8192)
    py=[sys.executable,"-I","-S","-B"]
    result=None
    for i,mode in enumerate(["plain","zlib","zlib","plain","zlib","plain","plain","zlib"]):
        store=root/str(i)
        cmd=py+[base/"environment_pages.py"]
        start=time.perf_counter()
        b=subprocess.check_output(cmd+["import",store,pin,root/"raw",mode])
        middle=time.perf_counter()
        view=subprocess.check_output(cmd+["asof",store,pin,"bench-a","day1","50000"])
        end=time.perf_counter()
        if json.loads(b.splitlines()[-1])["rows"]!=8192 or (result and result!=view):
            raise ValueError("mismatch")
        result=view
        print(mode,sum(p.stat().st_size for p in store.iterdir()),
              round(1000*(middle-start),1),round(1000*(end-middle),1),flush=True)
    for mode in ["plain","zlib"]:
        heap=subprocess.check_output(py+[__file__,"heap",root,pin,mode])
        print(mode,"traced peak bytes",int(heap))
    print(pin)
