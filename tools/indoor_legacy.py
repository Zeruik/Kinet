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


old=pinned("0.10.0","-sdk.zip","b695dd836c9fbb92247115880c082a260ce516a9dbfa30c8abb7c69f6ec8b1aa")
with ZipFile(old) as z:
    (out/"exchange.pyz").write_bytes(z.read("exchange.pyz"))
climate=pinned("0.11.0",".pyz","d4c1e6bff777c1b81e287cf6df8e22246245445c8146165b16b845ac5a275d2b")
call([climate,"observations","demo",out/"climate"])
mapping=out/"climate/mapping.json"
desk=pinned("0.12.0",".pyz","d2836026b1b79b5b6baf700b2c105a69533c415a3d0c4d1aef3203e419673a87")
call([desk,"desk","demo",out/"desk"])

app=review/"Kinet-Indoor.pyz"
assert sha(app)=="c6511261d48166e60fc226b4f9f2385a36d315280a43ec591746b9515c0ad4e7"
for name in ["plain","slot","withdrawn","features"]:
    report=review/name
    before=sha(report)
    fake=out/name
    fake.mkdir()
    (fake/"manifest.json").write_bytes(report.read_bytes())
    (fake/"decisions.csv").write_bytes((review/"features").read_bytes())
    call([out/"exchange.pyz","verify",fake,sha(report)],True)
    call([climate,"observations","review",report,mapping,sha(report),sha(mapping),out/"unexpected"],True)
    call([desk,"desk","verify",out/"desk",sha(out/"desk/clocks.json"),"--receipt",report],True)
    assert before==sha(report)
for src in (mapping,out/"desk/clocks.json",out/"climate/observations.csv"):
    before=sha(src)
    call([app,"history",src,before,out/"unexpected","--history-only"],True)
    call([app,"book","lock",src,before,"0123456789abcdef"*2,"desk-a","6000000",out/"unexpected","--accept-bounds"],True)
    assert before==sha(src)
assert not (out/"unexpected").exists()
print("12 legacy refusals and 6 candidate refusals, unchanged sources")
