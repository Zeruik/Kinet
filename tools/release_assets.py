"""Assemble the audited 0.12.1 asset set from a completed native build."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).absolute().parent.parent
sys.path.insert(0, str(ROOT))
from kinet import __version__, cli
from tools import build, install, sdk
from tools.windows import FILENAME, PINS, RUNTIME, runtime_files

STEM = f"kinet-{__version__}"
DEMO = f"{STEM}-demo.zip"
BOM = f"{STEM}.cdx.json"
PUBLIC = "https://github.com/Zeruik/Kinet"
EXPECTED_SOURCE = "72cf526d2d681fb499b0794959281c08071f6de89bc9962046e410688a28adf5"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def demo_archive(folder: Path) -> bytes:
    verified = cli.verify(install.checked(folder))
    if verified["source_id"] != EXPECTED_SOURCE:
        raise ValueError("Only the default synthetic source is releasable")
    files = {n: install.read_file(folder / n) for n in (*cli.DEMO_FILES, "SHA256SUMS")}
    files["LICENSE"] = install.read_file(ROOT / "examples" / "LICENSE")
    files["README.md"] = install.read_file(ROOT / "examples" / "DEMO.md")
    buf = io.BytesIO()
    with ZipFile(buf, "w") as archive:
        for name, data in sorted(files.items()):
            info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=6)
    return buf.getvalue()


def inventory():
    application = {
        "type": "application", "name": "Kinet", "version": __version__, "bom-ref": "kinet",
        "author": "TechABJ", "copyright": "Copyright (c) 2026 TechABJ",
        "licenses": [{"license": {"name": "Kinet project terms", "url": PUBLIC + "/blob/v" + __version__ + "/LICENSE"}}],
        "externalReferences": [{"type": "vcs", "url": PUBLIC}],
    }
    runtime = {
        "type": "platform", "name": "CPython", "version": "3.14.11", "bom-ref": "python-windows",
        "description": "Unmodified official embeddable distribution, Windows x64 package only",
        "licenses": [{"license": {"id": "PSF-2.0"}}],
        "hashes": [{"alg": "SHA-256", "content": PINS[RUNTIME]}],
        "externalReferences": [
            {"type": "distribution", "url": "https://www.python.org/ftp/python/3.14.11/" + RUNTIME},
            {"type": "bom", "url": "https://www.python.org/ftp/python/3.14.11/" + RUNTIME + ".spdx.json",
             "hashes": [{"alg": "SHA-256", "content": PINS[RUNTIME + ".spdx.json"]}]},
        ],
    }
    return {
        "bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
        "metadata": {"component": application},
        "components": [runtime,
                       {"type":"platform","name":"Local Web Crypto browser","scope":"optional","bom-ref":"browser"},
                       {"type":"platform","name":"CPython 3.11+ portable runtime","scope":"optional","bom-ref":"portable"},
                       {"type": "library", "name": "Kinet research exchange and replay SDK", "version": __version__,
                        "bom-ref": "sdk", "licenses": application["licenses"]},
                       {"type": "platform", "name": "Node.js", "scope": "optional", "bom-ref": "node",
                        "description": "User-provided Node.js 22+ for SDK and optional Desk replay"},
                       {"type": "platform", "name": "CPython", "scope": "optional", "bom-ref": "sdk-python",
                        "description": "User-provided Python 3.11+ with SQLite for the SDK"},
                        {"type": "data", "name": "Kinet synthetic examples",
                                "version": __version__, "bom-ref": "examples",
                                "licenses": [{"license": {"id": "MIT"}}]}],
        "dependencies": [{"ref": "kinet", "dependsOn": ["python-windows","browser","portable","node"]},
                         {"ref":"browser","dependsOn":[]},{"ref":"portable","dependsOn":[]},
                         {"ref": "python-windows", "dependsOn": []},
                         {"ref": "examples", "dependsOn": []},
                         {"ref": "sdk", "dependsOn": ["node", "sdk-python"]},
                         {"ref": "node", "dependsOn": []}, {"ref": "sdk-python", "dependsOn": []}],
    }


def assemble(out: Path, folder: Path, fixture: Path):
    out = install.checked(out)
    if ROOT not in out.parents or out.relative_to(ROOT).parts[0] not in ("dist", ".work"):
        raise ValueError("Use dist or .work")
    clean = build.artifacts(ROOT)
    files = {}
    for name, data in clean.items():
        if name != "SHA256SUMS":
            if data != install.read_file(out / name):
                raise ValueError("Rebuild the portable and native assets first")
            files[name] = data
    files["lifecycle.py"] = install.read_file(ROOT / "tools" / "lifecycle.py")
    files[FILENAME] = install.read_file(out / FILENAME)
    extras = runtime_files()
    extras.update({"kinet.pyz": clean[STEM + ".pyz"], "LICENSE": install.read_file(ROOT / "LICENSE"),
                   "NOTICE": install.read_file(ROOT / "NOTICE"),
                   "START.md": install.read_file(ROOT / "tools/windows/START.md")})
    with ZipFile(io.BytesIO(files[FILENAME])) as package:
        expected = set(extras) | {"Kinet.exe", "Kinet-Desktop.exe", "SHA256SUMS"}
        if sorted(package.namelist()) != sorted(expected):
            raise ValueError("Unexpected Windows distribution contents")
        if any(package.read(k) != data for k, data in extras.items()):
            raise ValueError("Windows payload differs from reviewed components")
        hashes = "".join(f"{sha(package.read(k))}  {k}\n" for k in sorted(expected - {"SHA256SUMS"}))
        if hashes.encode() != package.read("SHA256SUMS"):
            raise ValueError("Windows internal checksum mismatch")
    files[DEMO] = demo_archive(folder)
    files[sdk.NAME] = sdk.archive(fixture)
    files[BOM] = (json.dumps(inventory(), indent=2, sort_keys=True) + "\n").encode()
    files["SHA256SUMS"] = "".join(f"{sha(data)}  {name}\n" for name, data in sorted(files.items())).encode()
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        for name in (DEMO, sdk.NAME, BOM, "lifecycle.py", "SHA256SUMS"):
            staged = Path(tmp) / name
            staged.write_bytes(files[name])
            staged.replace(install.checked(out / name))
    install.verified_files(out / install.PORTABLE, out / "SHA256SUMS")
    print(files["SHA256SUMS"].decode(), end="")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "dist")
    p.add_argument("--demo", type=Path, required=True)
    p.add_argument("--fixture", type=Path, required=True)
    args = p.parse_args()
    assemble(args.out, args.demo, args.fixture)
