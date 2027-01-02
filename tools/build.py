"""Build path-independent Kinet CLI and desktop artifacts without extra software."""

from __future__ import annotations

import argparse
import ast
import hashlib
import io
import os
from pathlib import Path
import stat
import sys
import tempfile
from zipfile import ZIP_STORED, ZipFile, ZipInfo

ROOT = Path(__file__).absolute().parent.parent
# Check the helper before importing it. Source data gets the same path checks
# through install.read_file below.
_helper = ROOT / "tools" / "install.py"
if _helper.resolve(strict=True) != _helper or _helper.stat().st_nlink != 1:
    raise SystemExit("Kinet build requires an unlinked installer source")
if __package__:
    from . import install
else:
    # Allows 'python -I -S tools/build.py' with no environment or site packages.
    sys.path.insert(0, str(ROOT / "tools"))
    import install

SOURCES = install.SOURCES
ENTRY = b"""import runpy
import sys
if sys.version_info < (3, 11):
    raise SystemExit("Kinet requires Python 3.11 or newer")
runpy.run_module("kinet", run_name="__main__", alter_sys=True)
"""

START = """# Kinet {version} by TechABJ © 2026 · zeruik@qq.com

Use CPython 3.11+ and a local browser. No package downloads or admin access
are required. Keep all files together. Run one of the following commands
from this folder. For a demo, invoke the CLI from a separate work folder
with the arguments demo --out "kinet demo". Choose a new output name.

请使用 CPython 3.11 或更新版本及本机浏览器。无需安装第三方依赖或使用管理员权限。
请保留此目录中的全部文件。在此目录执行下列命令。
运行示例时请从另一个工作目录调用命令行入口，使用 demo --out 参数指定新目录。

## History preview · 只读历史预检

    python3 -ISB kinet.pyz inspect pulse.csv --preflight
    python3 -ISB kinet.pyz replay pulse.csv --speed 0 --history kinet.history/1 EXPECTED_SHA256

Use an independent file digest. Exit 2 rejects input. On exit 3 discard all output.
历史采集不证明预测可见或交付。请独立核验文件摘要，退出码 3 时丢弃全部输出。
On Windows use py -3 instead of python3. Unsigned preview / 未签名预览。

## Timeline review · 三来源时间轴审核

From the installed folder choose a fresh data path outside the program.
请指定安装目录以外的新路径。生成合成示例并打开本地审核页面。

    python3 -I -S -B -X utf8 kinet.pyz desk studio "../desk-data" --open-browser

Without --open-browser open desk-data/review.html manually. Select validated.json
from the same folder. Confirm each available anchor, hold the mass reset at
3000 ms and confirm it at 4000 ms. Lock the last empty window. Save a receipt
before closing. Export features and retrospective evidence separately.
选择同目录 validated.json，逐窗确认锚点。3000 ms 的质量复位暂缓，
4000 ms 时确认复位。锁定最后的空窗。关闭前另存回执，特征与回顾报告分别导出。
从分歧前回执恢复可另存分支。回顾报告含迟到确认，禁止作为预测输入。

    python3 -I -S -B -X utf8 kinet.pyz desk import RAW CLOCK_SHA256 --out "../another-review"
    python3 -I -S -B -X utf8 kinet.pyz desk verify "../desk-data/raw" CLOCK_SHA256 --receipt RECEIPT
    python3 -I -S -B -X utf8 kinet.pyz desk export "../desk-data/raw" CLOCK_SHA256 --receipt RECEIPT --out "../checked"

Use the clock digest printed by studio for its own synthetic example only.
已有记录应独立核对 clocks.json 摘要。可选 Node 22 复算使用输出目录中的
desk_workbench.mjs 和 desk_projection.mjs。无需网络、外设或浏览器配置变更。

## Climate observations · 温湿度观测

Run from a terminal with a fresh data directory outside the installation.
请在终端指定安装目录之外的新数据目录。打开其中的 review.html，选择 observations.csv。

    python3 -I -S -B -X utf8 kinet.pyz observations studio "../climate-data"

Open review.html and select observations.csv. Restore with the original CSV and quality.json.
恢复时同时选择原 CSV 和 quality.json。请独立核实来源与参数。

## Windows · PowerShell

    .\\kinet.cmd --version
    .\\kinet.cmd demo --help
    .\\Kinet-Desktop.cmd

## Linux · Shell

    sh ./kinet.sh --version
    sh ./kinet.sh demo --help
    sh ./Kinet-Desktop.sh

The Windows launchers use the Python launcher (py -3). With another Python
installation, run python -I -S -B -X utf8 kinet.pyz --help or replace
--help with desktop. Stop the local server with Ctrl+C in the terminal.
This release uses synthetic data and has no hardware output.

Windows 启动器使用 py -3。也可用 python -I -S -B -X utf8 kinet.pyz --help
查看命令，或把 --help 改为 desktop。按终端中的 Ctrl+C 停止本机服务。
本版示例使用合成数据，不会控制硬件。
"""


def _text(path: Path) -> bytes:
    try:
        data = install.read_file(path).decode("utf-8").replace("\r\n", "\n")
    except FileNotFoundError:
        raise ValueError(f"missing required source file: {path.name}") from None
    if not data.strip() or "\x00" in data:
        raise ValueError(f"expected a non-empty text file: {path.name}")
    return data.encode("utf-8")


def _archive(entries: dict[str, bytes], *, executable: bool = False) -> bytes:
    # Stored bytes avoid compression library and OS differences across hosts.
    stream = io.BytesIO()
    if executable:
        stream.write(b"#!/usr/bin/env python3\n")
    with ZipFile(stream, "w", ZIP_STORED, allowZip64=False) as package:
        for name, content in sorted(entries.items()):
            info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            mode = 0o755 if name.endswith((".sh", ".pyz")) else 0o644
            info.external_attr = (stat.S_IFREG | mode) << 16
            package.writestr(info, content)
    return stream.getvalue()


def _launchers() -> dict[str, bytes]:
    result = {}
    for name, action in [("kinet", ""), ("Kinet-Desktop", "desktop ")]:
        batch = (
            "@echo off\r\n"
            "setlocal DisableDelayedExpansion\r\n"
            "set NoDefaultCurrentDirectoryInExePath=1\r\n"
            f'py -3 -I -S -B -X utf8 "%~dp0kinet.pyz" {action}%*\r\n'
            "exit /b %errorlevel%\r\n"
        )
        shell = (
            "#!/bin/sh\n"
            "set -eu\n"
            'case "$0" in */*) base=${0%/*} ;; *) base=. ;; esac\n'
            f'exec python3 -I -S -B -X utf8 "$base/kinet.pyz" {action}"$@"\n'
        )
        result[name + ".cmd"] = batch.encode("ascii")
        result[name + ".sh"] = shell.encode("ascii")
    return result


def artifacts(root: Path) -> dict[str, bytes]:
    """Read just the explicit public file list, ignoring caches and local work."""
    source = {name: _text(root / name) for name in SOURCES}
    for name, data in source.items():
        if name.endswith(".py"):
            compile(data, name, "exec")
    tree = ast.parse(source["kinet/__init__.py"])
    versions = [
        ast.literal_eval(node.value) for node in tree.body
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets
        )
    ]
    if versions != [install.VERSION]:
        raise ValueError("application and installer versions must match")
    notices = {name: _text(root / name) for name in ("LICENSE", "NOTICE")}
    app = _archive({**source, **notices, "__main__.py": ENTRY}, executable=True)
    files = {
        "kinet.pyz": app,
        **_launchers(),
        "START.md": START.format(version=install.VERSION).encode("utf-8"),
        **notices,
    }
    if set(files) != install.MEMBERS:
        raise ValueError("installer member list differs from builder")
    outputs = {
        f"{install.STEM}.pyz": app,
        install.PORTABLE: _archive(files),
        "install.py": _text(root / "tools" / "install.py"),
    }
    outputs["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(outputs.items())
    ).encode("ascii")
    return outputs


def build(root: Path, out: Path) -> Path:
    """Validate all outputs in private staging before replacing build artifacts."""
    root, out = install.checked(root), install.checked(out)
    if root not in out.parents or out.relative_to(root).parts[0] not in ("dist", ".work", "build"):
        raise ValueError("build under this project's dist, build or .work directory")
    outputs = artifacts(root)
    out.mkdir(parents=True, exist_ok=True)
    for name in outputs:
        previous = install.checked(out / name)
        if previous.exists() and not previous.is_file():
            raise ValueError("build output name is already a directory")
    with tempfile.TemporaryDirectory(dir=out, prefix=".kinet-build-") as stage:
        folder = Path(stage)
        for name, data in outputs.items():
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
            mode = 0o755 if name.endswith(".pyz") else 0o644
            with os.fdopen(os.open(folder / name, flags, mode), "wb") as stream:
                stream.write(data)
        install.verified_files(folder / install.PORTABLE, folder / "SHA256SUMS")
        # Publish the checksums last. Interrupted builds fail closed on verification.
        for name in outputs:
            (folder / name).replace(out / name)
    return out / "SHA256SUMS"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Kinet's portable release")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args(argv)
    try:
        if sys.version_info < (3, 11):
            raise ValueError("Python 3.11 or newer required")
        sums = build(ROOT, args.out)
    except KeyboardInterrupt:
        print("Kinet build interrupted. Run again to verify.", file=sys.stderr)
        return 130
    except (OSError, ValueError, SyntaxError, RuntimeError) as error:
        detail = f"file access error ({error.errno})" if isinstance(error, OSError) else str(error)
        print(f"Kinet build failed: {detail}", file=sys.stderr)
        return 1
    print(sums.read_text("ascii"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
