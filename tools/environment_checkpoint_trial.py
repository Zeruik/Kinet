"""Stop a synthetic K57 import between syncing a temporary page and publishing it."""
from pathlib import Path
import os
import subprocess
import sys

if not __debug__:
    sys.exit("assertions required")
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base.parent))
from tools.environment_pages import sample,scan
from tools.environment_index import inspect,load,query
from tools.desk import pack,sha

root=Path(sys.argv[1]).resolve()
raw=root/"source"
store=root/"store"
if len(sys.argv)>2:
    from unittest.mock import patch

    real=os.fsync

    def stop_after_sync(fd):
        real(fd)
        if (store/"0000.page").exists():
            os._exit(73)

    with patch("os.fsync",stop_after_sync):
        list(scan(store,sys.argv[2],raw,"plain"))
    sys.exit("missing interruption")

root.mkdir()
pin=sample(raw,1025)
before=(raw/"raw.jsonl").read_bytes()
cmd=[sys.executable,"-I","-S","-B",__file__,root,pin]
assert subprocess.run(cmd,timeout=30).returncode==73
prefix=root/"prefix.json"
state=inspect(store,pin,prefix)
assert state["temporary_files"]==1 and state["verified"]==256 and state["state"]=="partial"
assert not (store/"0001.page").exists()
kept=(store/"0000.page").read_bytes()
assert list(scan(store,pin,raw,"plain"))[-1]["rows"]==1025
assert kept==(store/"0000.page").read_bytes()
assert (raw/"raw.jsonl").read_bytes()==before
complete=root/"complete.json"
done=inspect(store,pin,complete,load(prefix,state["checkpoint"],pin))
assert done["verified"]==1025 and done["temporary_files"]==1
index=load(complete,done["checkpoint"],pin)
scope=("bench-a","day1","surface",0,1000,1000)
early=query(store,pin,*scope,index)["data"]
# Generate a distinct valid snapshot. The final observation changes.
alt=root/"changed"
newpin=sample(alt,1025,future=500)
assert newpin!=pin
other=root/"other"
list(scan(other,newpin,alt,"plain"))
new=root/"new.json"
key=inspect(other,newpin,new)["checkpoint"]
changed=load(new,key,newpin)
assert pack(early)==pack(query(other,newpin,*scope,changed)["data"])
later=("bench-a","day1","surface",10240,10240,11000)
assert query(store,pin,*later,index)["data"]!=query(other,newpin,*later,changed)["data"]
print("after sync before publication",state["verified"],done["verified"],"early",sha(pack(early)))
