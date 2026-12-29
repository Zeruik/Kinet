"""Optional offline cross-format checks against previously verified Kinet packages."""
from pathlib import Path
import hashlib
import subprocess
import sys
from zipfile import ZipFile

if not __debug__:
    raise SystemExit("Checks required")
cache,review,out=(Path(x).resolve() for x in sys.argv[1:])
out.mkdir()
py=[sys.executable,"-I","-S","-B","-X","utf8"]
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
def pinned(version,kind,pin):
    f=cache/("verified-v"+version)/("kinet-"+version+kind)
    assert sha(f)==pin
    return f


def call(cmd,fail=False):
    r=subprocess.run([*py,*cmd],cwd=out,capture_output=True,timeout=25)
    assert bool(r.returncode)==fail and b"Traceback" not in r.stderr,r.stderr[:180]


rdj=(review/"report.json").is_file()
report=review/("report.json" if rdj else "history.json")
archive=review/("archive.rn1" if rdj else "room.rn1")
before=[sha(x) for x in (report,archive)]
old=pinned("0.10.0","-sdk.zip","b695dd836c9fbb92247115880c082a260ce516a9dbfa30c8abb7c69f6ec8b1aa")
with ZipFile(old) as z:
    (out/"exchange.pyz").write_bytes(z.read("exchange.pyz"))
fake=out/"fake"
fake.mkdir()
(fake/"manifest.json").write_bytes(report.read_bytes())
(fake/"decisions.csv").write_bytes(archive.read_bytes())
call([out/"exchange.pyz","verify",fake,sha(report)],True)
climate=pinned("0.11.0",".pyz","d4c1e6bff777c1b81e287cf6df8e22246245445c8146165b16b845ac5a275d2b")
call([climate,"observations","demo",out/"climate"])
mapping=out/"climate/mapping.json"
for f in (archive,report):
    call([climate,"observations","review",f,mapping,sha(f),sha(mapping),out/"unexpected"],True)
    assert not (out/"unexpected").exists()
desk=pinned("0.12.0",".pyz","d2836026b1b79b5b6baf700b2c105a69533c415a3d0c4d1aef3203e419673a87")
call([desk,"desk","demo",out/"desk"])
call([desk,"desk","verify",out/"desk",sha(out/"desk/clocks.json"),"--receipt",report],True)
for f in (mapping,out/"desk/light.jsonl",out/"climate/observations.csv"):
    if rdj:
        slot=out/"ordinary"
        slot.mkdir(exist_ok=True)
        (slot/"events").write_bytes(f.read_bytes())
        (slot/"marks").write_bytes((review/"ordinary/marks").read_bytes())
        (out/"archive.rn1").write_bytes(archive.read_bytes())
        call([Path(__file__).with_name("rn_delivery.py").resolve(),out,"abcdef0123456789"*2,
              "ordinary",(review/"pin").read_text("ascii"),out/"unexpected","--history-only"],True)
    else:
        call([Path(__file__).with_name("rn_history.py").resolve(),"import",f,sha(f),out/"unexpected"],True)
    assert not (out/"unexpected").exists()
assert before==[sha(x) for x in (report,archive)]
print("RDJ1" if rdj else "RN1","historical boundary: exchange 0.10, climate 0.11, Desk 0.12 rejected wrong formats, originals retained")
