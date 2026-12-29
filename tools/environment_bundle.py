"""Bundle the verified portable app and offline acceptance procedure."""
from pathlib import Path
import hashlib
import io
import json
import sys
import zipfile

root=Path(__file__).resolve().parents[1]
app=Path(sys.argv[1]).read_bytes()
sha=lambda b:hashlib.sha256(b).hexdigest()
guide=(root/"docs/ENVIRONMENT-STUDIO.md").read_text("utf8").encode()
if ("| Environment.pyz | "+sha(app)+" |").encode() not in guide:
    raise ValueError("Build digest differs from verified guide")
payload={"Environment.pyz":app,"README.md":guide,
         "environment_install_trial.py":(root/"tools/environment_install_trial.py").read_text("utf8").encode()}
with zipfile.ZipFile(io.BytesIO(app)) as archive:
    for n in ("LICENSE","NOTICE","SBOM.cdx.json"):
        payload[n]=archive.read(n)
bom=json.loads(payload["SBOM.cdx.json"])
for name in ("README.md","environment_install_trial.py","Environment.pyz"):
    bom["components"].append(dict(name=name,type="file",hashes=[dict(alg="SHA-256",content=sha(payload[name]))],
                                  licenses=[dict(license=dict(name="Kinet original material - see LICENSE"))]))
payload["SBOM.cdx.json"]=(json.dumps(bom,indent=2,sort_keys=True)+"\n").encode()
payload["SHA256SUMS"]="".join(sha(b)+"  "+n+"\n" for n,b in sorted(payload.items())).encode()
data=io.BytesIO()
with zipfile.ZipFile(data,"w") as z:
    for k,b in sorted(payload.items()):
        item=zipfile.ZipInfo(k,(2026,1,1,0,0,0))
        item.create_system=3
        item.external_attr=0o100644<<16
        z.writestr(item,b)
with Path(sys.argv[2]).open("xb") as f:
    f.write(data.getvalue())
print(sha(data.getvalue()),len(data.getvalue()))
