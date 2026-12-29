"""Optional local regression against previously authenticated public release caches."""
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
import subprocess
import sys

if not __debug__:
    raise SystemExit("Validation must be enabled")
old, new, review, work = map(lambda x:Path(x).resolve(),sys.argv[1:])
python = [sys.executable,"-I","-B","-S","-X","utf8"]
root = work/"安装 Kinet"
work.mkdir()
def digest(p):
    return sha256(p.read_bytes()).hexdigest()


for folder,pin in [(old,"07e06052e66af3e7ec05c58e8c6d04dc9a8c9202c4a676b847d891d75c7fad8b"),
                   (new,"a0360b8188b56653b7f63fe1fcb2892e3a3e4d3e00975b4505dcd2ef8ab1382f")]:
    manifest = folder/"SHA256SUMS"
    assert digest(manifest)==pin
    for line in manifest.read_text("ascii").splitlines():
        h,n = line.split("  ")
        assert n==Path(n).name and digest(folder/n)==h


def call(*args,fail=False):
    proc = subprocess.run([*python,new/"lifecycle.py","--root",root,*args],capture_output=True,timeout=120)
    if bool(proc.returncode)!=fail:
        raise RuntimeError(proc.stderr.decode("utf8","replace")[:300])
    if fail:
        assert b"Traceback" not in proc.stderr
    return proc.stdout


def launch(*args,**kwargs):
    return call("run","--",*args,**kwargs)


wrong = work/"wrong"
wrong.mkdir()
source = review/"source.json"
receipt = review/"expected.json"
for p,name in [(source,"decisions.csv"),(receipt,"manifest.json")]:
    (wrong/name).write_bytes(p.read_bytes())
before = {p:digest(p) for p in (source,receipt)}
for folder,v in [(old,"0.10.0"),(new,"0.11.0")]:
    with ZipFile(folder/f"kinet-{v}-sdk.zip") as z:
        tool = work/(v+".pyz")
        tool.write_bytes(z.read("exchange.pyz"))
    proc = subprocess.run([*python,tool,"verify",wrong,digest(receipt)],capture_output=True)
    assert proc.returncode and b"Traceback" not in proc.stderr
    call("install",folder/f"kinet-{v}-portable.zip","--checksums",folder/"SHA256SUMS","--activate")
    assert v.encode() in launch("--version")
    if folder==old:
        saved = root/"data"/"review.json"
        saved.parent.mkdir(exist_ok=True)
        saved.write_bytes(receipt.read_bytes())
    assert digest(saved)==before[receipt]
    print("Active",v,"exchange rejected renamed assistant",flush=True)

climate = work/"climate"
launch("observations","demo",climate)
csv = climate/"observations.csv"
mapping = climate/"mapping.json"
launch("observations","review",csv,mapping,digest(csv),digest(mapping),work/"ok")
launch("observations","review",csv,receipt,digest(csv),digest(receipt),work/"bad",fail=True)
assert not (work/"bad").exists()
call("rollback")
assert b"0.10.0" in launch("--version")
call("uninstall","0.11.0")
call("uninstall","0.10.0","--deactivate")
assert digest(saved)==before[receipt] and all(digest(k)==v for k,v in before.items())
print("0.11 climate accepted demo, rejected assistant. Rollback and removal preserved receipts.")
