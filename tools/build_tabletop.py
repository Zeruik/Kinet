"""Rebuild the offline Kinet Tabletop source candidate, including this builder."""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.0.0-rc.1"
MODULES = """__init__ build_tabletop tabletop tabletop_gui tabletop_trial desk_dataset
desk_dataset_gui desk_dataset_sample desk_workbench desk_clock desk desk_view indoor_save"""
FILES = ["LICENSE", "examples/LICENSE", "docs/TABLETOP-RECEIVER.md",
         "docs/TABLETOP-PACKAGE.md", "docs/DESK-DATASET.md", "examples/tabletop/receipt.json"]
FILES += ["tools/" + m + ".py" for m in MODULES.split()]
FILES += ["tools/" + m + ".mjs" for m in ("tabletop", "desk_dataset", "desk_projection")]
FILES += [f"examples/tabletop/{rev}/{k}.json" for rev in ("first", "next") for k in ("ticket", "causal")]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def build():
    payload = {}
    for path in FILES:
        data = (ROOT / path).read_bytes()
        if not path.endswith(".json"):
            data = data.replace(b"\r\n", b"\n")
        elif b"\r" in data:
            raise ValueError("Use exact LF fixture bytes")
        payload[path] = data
    payload["README.md"] = b"# Kinet Tabletop " + VERSION.encode() + b"\n\n[Start here / Guide](docs/TABLETOP-PACKAGE.md)\n"
    payload["NOTICE"] = f"""Kinet Tabletop {VERSION} / unsigned offline source candidate
Copyright (c) 2026 TechABJ <zeruik@qq.com>
Original work with automated development assistance. See LICENSE.
Only examples/ is MIT licensed. Synthetic data only. No bundled dependencies.
Uses separately installed Python standard library, optional Tk and Node built-ins.
No model, runtime, remote service or third-party importer included.
""".encode()
    files = []
    for name, data in sorted(payload.items()):
        rights = {"id": "MIT"} if name.startswith("examples/") else {"name": "Kinet original material - see LICENSE"}
        files.append({"name": name, "type": "file", "licenses": [{"license": rights}],
                      "hashes": [{"alg": "SHA-256", "content": digest(data)}]})
    sbom = {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
            "metadata": {"component": {"type": "application", "name": "Kinet Tabletop", "version": VERSION}},
            "components": files}
    payload["SBOM.cdx.json"] = (json.dumps(sbom, sort_keys=True, indent=2) + "\n").encode()
    payload["SHA256SUMS"] = "".join(f"{digest(b)}  {k}\n" for k, b in sorted(payload.items())).encode()
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        for name, data in sorted(payload.items()):
            entry = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data)
    return stream.getvalue()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("new_zip", type=Path)
    args = cli.parse_args()
    raw = build()
    with args.new_zip.open("xb") as f:
        f.write(raw)
    print(VERSION, len(raw), digest(raw))
