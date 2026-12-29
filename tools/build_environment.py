"""Build a portable, deterministic zipapp with stdlib only. No system installation."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile,ZipInfo

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from tools.environment_studio import VERSION
from tools.indoor_save import save

names=("__init__ desk desk_view indoor_save environment_pages environment_gui "
       "environment_index environment_browser environment_result environment_studio").split()
files={"tools/"+n+".py":(root/"tools"/(n+".py")).read_text("utf8").encode() for n in names}
files["__main__.py"]=b"from tools.environment_studio import entry\nentry()\n"
files["LICENSE"]=(root/"LICENSE").read_text("utf8").encode()
files["NOTICE"]=(f"Kinet Environment {VERSION} (unsigned local development build)\n"
                 "Copyright 2026 TechABJ <zeruik@qq.com>. See LICENSE. Automated development assistance.\n"
                 "Synthetic generator only. No external runtime, model or third-party library included.\n"
                 "Requires separately installed Python 3.10+ with optional Tk for GUI.\n").encode()
components=[dict(type="file",name=k,hashes=[dict(alg="SHA-256",content=sha256(b).hexdigest())],
                 licenses=[dict(license=dict(name="Kinet original material - see LICENSE"))])
            for k,b in sorted(files.items())]
sbom=dict(bomFormat="CycloneDX",specVersion="1.5",version=1,components=components,
          metadata=dict(component=dict(type="application",name="Kinet Environment",version=VERSION)))
files["SBOM.cdx.json"]=(json.dumps(sbom,sort_keys=True,indent=2)+"\n").encode()
stream=BytesIO()
with ZipFile(stream,"w") as z:
    for name,b in sorted(files.items()):
        info=ZipInfo(name,(2026,1,1,0,0,0))
        info.create_system=3
        info.external_attr=0o100644<<16
        z.writestr(info,b)
data=stream.getvalue()
save(Path(sys.argv[1]),data)
print(sha256(data).hexdigest())
