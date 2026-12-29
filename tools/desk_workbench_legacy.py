"""Optional offline boundary test. Supply verified old caches and a completed trial."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import subprocess
import sys

if not __debug__:
    raise SystemExit("Validation must be enabled")
old,new,trial = [Path(s).resolve() for s in sys.argv[1:]]
python = [sys.executable,"-I","-B","-S","-X","utf8"]
wrong = trial/"old-input"
wrong.mkdir()
receipt = (trial/"5.json").read_bytes()
(wrong/"manifest.json").write_bytes(receipt)
(wrong/"decisions.csv").write_bytes((trial/"export/features.jsonl").read_bytes())
h = lambda b:sha256(b).hexdigest()
for folder,v,pin in [(old,"0.10.0","b695dd836c9fbb92247115880c082a260ce516a9dbfa30c8abb7c69f6ec8b1aa"),
                     (new,"0.11.0","4d6776fcb08369efc5e54ef42dc30be31c2d957b1150968b4c94a17db4bdd65e")]:
    sdk=folder/f"kinet-{v}-sdk.zip"
    assert h(sdk.read_bytes())==pin
    verifier=trial/(v+".pyz")
    with ZipFile(sdk) as z:
        with verifier.open("xb") as f:
            f.write(z.read("exchange.pyz"))
    cmd=[*python,verifier,"verify",wrong,h(receipt)]
    p=subprocess.run(cmd,capture_output=True)
    assert p.returncode and b"Traceback" not in p.stderr and p.stderr
    print(v,"exchange refused receipt")
app=new/"kinet-0.11.0.pyz"
assert h(app.read_bytes())=="d4c1e6bff777c1b81e287cf6df8e22246245445c8146165b16b845ac5a275d2b"
cmd=[*python,app,"observations"]
climate=trial/"climate"
subprocess.run([*cmd,"demo",climate],check=True,capture_output=True)
csv=climate/"observations.csv"
p=subprocess.run([*cmd,"review",csv,trial/"5.json",h(csv.read_bytes()),h(receipt),trial/"bad-mapping"],capture_output=True)
assert p.returncode and p.stderr and b"Traceback" not in p.stderr and not (trial/"bad-mapping").exists()
assert (trial/"5.json").read_bytes()==receipt
print("0.11 climate refused receipt, original intact")
