"""Deterministic local candidate. No installers or downloaded runtimes."""
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_STORED
from hashlib import sha256
import json
import sys

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from tools.indoor import VERSION


def text(p):
    return (root/p).read_text("utf8").encode("utf8")


def archive(files):
    data=BytesIO()
    with ZipFile(data,"w") as z:
        for name,payload in sorted(files.items()):
            info=ZipInfo(name,(2026,1,1,0,0,0))
            info.create_system=3
            info.compress_type=ZIP_STORED
            info.external_attr=0o100644<<16
            z.writestr(info,payload)
    return data.getvalue()


def sha(b):
    return sha256(b).hexdigest()


files={"__main__.py":b"from tools.indoor import entry\nentry()\n","tools/__init__.py":b"",
       "tools/ordinary.jsonl":text("examples/indoor/ordinary.jsonl")}
for name in ("indoor","indoor_gui","indoor_save","rn_history","rn_delivery",
             "clock_evidence","evidence_book","evidence_book_gui"):
    path="tools/"+name+".py"
    files[path]=text(path)
notice=f"""Kinet Indoor {VERSION} · unsigned local development candidate
Copyright (c) 2026 TechABJ <zeruik@qq.com>
Original software under LICENSE, developed with automated assistance.
Synthetic room fixtures under EXAMPLE-LICENSE. No real or personal data.
Rove Observation Preview 1 and 2 by TechABJ (MIT) are format references.
No Rove implementation, third-party runtime, model, remote service or installer bundled.
Python 3.10+ standard library required. Optional Tk uses the installed Python distribution.
The optional Node oracle is a test tool outside this package. No certificate or identity claim.
""".encode()
payload={"Kinet-Indoor.pyz":archive(files),"NOTICE":notice,"LICENSE":text("LICENSE"),
         "EXAMPLE-LICENSE":text("examples/LICENSE"),"README.md":text("docs/INDOOR.md")}
for name in ("EVIDENCE-BOOK","CLOCK-EVIDENCE","ROVE-HISTORY","ROVE-DELIVERY"):
    payload["reference/"+name+".md"]=text("docs/"+name+".md")
components=[]
for name,b in sorted({**payload,**{"Kinet-Indoor.pyz!/"+k:v for k,v in files.items()}}.items()):
    license={"id":"MIT"} if name.endswith("ordinary.jsonl") or name=="EXAMPLE-LICENSE" else {"name":"Kinet original material - see LICENSE"}
    components.append({"type":"file","name":name,"hashes":[{"alg":"SHA-256","content":sha(b)}],
                       "licenses":[{"license":license}]})
sbom={"bomFormat":"CycloneDX","specVersion":"1.5","version":1,
      "metadata":{"component":{"type":"application","name":"Kinet Indoor","version":VERSION}},
      "components":components}
payload["SBOM.cdx.json"]=(json.dumps(sbom,sort_keys=True,indent=2)+"\n").encode()
payload["SHA256SUMS"]="".join(f"{sha(b)}  {k}\n" for k,b in sorted(payload.items())).encode()
result=archive(payload)
with Path(sys.argv[1]).open("xb") as f:
    f.write(result)
print(VERSION,len(result),sha(result))
