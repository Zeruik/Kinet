"""Offline build of Kinet's Windows x64 launchers and embedded distribution.

Supply the official, pinned CPython zip and SPDX in .work/vendor/. No fetch,
installation, credentials, or project-tree scanning is performed here.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).absolute().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build
import install

RUNTIME = "python-3.14.11-embed-amd64.zip"
PINS = {
    RUNTIME: "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964",
    RUNTIME + ".spdx.json": "7183fc1df472e219e802993ea8d0bd71349e9abda58e4af4cee200f8d4c5b40a",
}
FILENAME = f"{install.STEM}-windows-x64.zip"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def runtime_files() -> dict[str, bytes]:
    vendor = ROOT / ".work" / "vendor"
    blobs = {}
    for name, digest in PINS.items():
        data = install.read_file(vendor / name)
        if sha(data) != digest:
            raise ValueError(f"{name} did not match its pinned SHA-256")
        blobs[name] = data
    inventory = blobs[RUNTIME + ".spdx.json"]
    if not any(p.get("name") == "CPython" and p.get("versionInfo") == "3.14.11"
               for p in json.loads(inventory)["packages"]):
        raise ValueError("Unexpected Python inventory")
    files = {"runtime/python.spdx.json": inventory}
    with ZipFile(io.BytesIO(blobs[RUNTIME])) as z:
        for name in z.namelist():
            if not re.fullmatch(r"[_a-zA-Z0-9-]+[.][_a-zA-Z0-9]+", name):
                raise ValueError("Unexpected runtime layout")
            files["runtime/" + name] = z.read(name)
    if not {"runtime/python.exe", "runtime/LICENSE.txt", "runtime/python314._pth"} <= files.keys():
        raise ValueError("Incomplete embedded runtime")
    return files


def launchers(stage: Path) -> dict[str, bytes]:
    source = ROOT / "tools" / "windows"
    for name in ("launcher.c", "kinet.rc"):
        (stage / name).write_bytes(install.read_file(source / name))
    (stage / "kinet.ico").write_bytes(install.read_file(ROOT / "assets" / "kinet.ico"))
    result = {}
    programs = {tool: shutil.which(tool) for tool in ("windres", "gcc", "objdump")}
    if not all(programs.values()):
        raise ValueError("A trusted local MinGW-w64 toolchain is required")

    def execute(tool, *args):
        return subprocess.run(
            [programs[tool], *args], cwd=stage, check=True, capture_output=True, timeout=60,
            env={**os.environ, "TMP": str(stage), "TEMP": str(stage), "TMPDIR": str(stage),
                 "SOURCE_DATE_EPOCH": "0"},
        ).stdout.decode("utf-8", errors="replace")

    if not execute("gcc", "-dumpmachine").strip().startswith("x86_64-w64-mingw32"):
        raise ValueError("Use the Windows x64 target")
    for filename in ("Kinet.exe", "Kinet-Desktop.exe"):
        flags = ["-DKINET_DESKTOP"] if "Desktop" in filename else []
        execute("windres", "--codepage=65001", *flags, "kinet.rc", "-O", "coff", "-o", "icon.o")
        execute("gcc", "-Os", "-Wall", "-Wextra", "-Werror", "-ffreestanding", "-nostdlib",
                "-Wl,-e,kinet_entry,--no-insert-timestamp,--nxcompat,--dynamicbase,--high-entropy-va",
                "-s", *flags, "launcher.c", "icon.o", "-lkernel32", "-o", filename)
        imports = re.findall(r"DLL Name:\s*(\S+)", execute("objdump", "-p", filename))
        if [name.lower() for name in imports] != ["kernel32.dll"]:
            raise ValueError("Unexpected launcher imports")
        result[filename] = install.read_file(stage / filename)
    return result


def package(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with ZipFile(buf, "w", allowZip64=False) as archive:
        for name in sorted(files):
            info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(info, files[name], compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(io.BytesIO(buf.getvalue())) as check:
        if check.namelist() != sorted(files) or any(check.read(k) != v for k,v in files.items()):
            raise ValueError("Packaging verification failed")
    return buf.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="also install a verified copy locally")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    if os.name != "nt":
        raise ValueError("Run the Windows package build on Windows")
    out = install.checked(args.out)
    data = runtime_files()
    build.build(ROOT, out)
    verified = install.verified_files(out / install.PORTABLE, out / "SHA256SUMS")
    data.update({k: verified[k] for k in ("kinet.pyz", "LICENSE", "NOTICE")})
    data["START.md"] = install.read_file(ROOT / "tools" / "windows" / "START.md")
    with tempfile.TemporaryDirectory(dir=out, prefix=".native-") as tmp:
        stage = Path(tmp)
        data.update(launchers(stage))
        data["SHA256SUMS"] = "".join(f"{sha(b)}  {name}\n" for name,b in sorted(data.items())).encode()
        blob = package(data)
        sums = install.read_file(out / "SHA256SUMS") + f"{sha(blob)}  {FILENAME}\n".encode()
        for name, content in ((FILENAME, blob), ("SHA256SUMS", sums)):
            (stage / name).write_bytes(content)
            (stage / name).replace(install.checked(out / name))
        print(f"{sha(blob)}  {FILENAME}")
    if args.install:
        target = install.checked(ROOT / "install" / FILENAME.removesuffix(".zip"))
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
                folder = Path(tmp) / "app"
                (folder / "runtime").mkdir(parents=True)
                for name, content in data.items():
                    (folder / name).write_bytes(content)
                folder.rename(target)
        if any(install.read_file(target / k) != b for k,b in data.items()):
            raise ValueError("Existing installation differs. Use a clean version directory.")
        print("Verified local installation: " + target.name)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        print(error.stderr.decode("utf-8", "replace"), file=sys.stderr)
        raise SystemExit("Native compilation failed.") from None
