"""Kinet portable installer. Standard library only, no subprocesses or network."""

from __future__ import annotations

import argparse
import hashlib
import io
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from zipfile import BadZipFile, ZIP_STORED, ZipFile

VERSION = "0.12.1"
STEM = f"kinet-{VERSION}"
PORTABLE = f"{STEM}-portable.zip"
MEMBERS = {
    "kinet.pyz", "kinet.sh", "kinet.cmd", "Kinet-Desktop.cmd", "Kinet-Desktop.sh",
    "START.md", "LICENSE", "NOTICE",
}
PYTHON = (
    "__init__", "__main__", "cli", "core", "synthetic", "dataset", "learning",
    "runtime", "bench", "workspace", "server", "journal", "commands", "clocks", "archive", "archive_store", "storage", "quality", "inbox", "senml", "clock_window", "observations", "observation_view",
)
WEB = ("index.html", "style.css", "app.js", "plots.js", "locale.js", "review.js", "timing.js", "mark.svg", "observation-core.js", "observation-editor.js")
SOURCES = tuple(f"kinet/{name}.py" for name in PYTHON) + tuple(f"kinet/web/{name}" for name in WEB)
SOURCES += tuple("tools/" + name for name in (
    "__init__.py", "desk.py", "desk_view.py", "desk_clock.py", "desk_clock_view.py",
    "desk_workbench.py", "desk_workbench_view.py", "desk_projection.mjs", "desk_workbench.mjs",
))
APP_MEMBERS = {*SOURCES, "__main__.py", "LICENSE", "NOTICE"}
MAX_BYTES = 64 * 1024 * 1024


def checked(path: Path) -> Path:
    """Reject links, including Windows junctions, in any existing component."""
    if ".." in path.parts:
        raise ValueError("use an absolute path or a relative path without '..'")
    path = path.absolute()
    for part in [*reversed(path.parents), path]:
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("links and reparse points are not supported")
    return path


def destination(path: Path) -> Path:
    """Opt in only for this long, local Windows path. Keep system policy intact."""
    if ".." in path.parts:
        raise ValueError("use a path without parent segments")
    path = path.absolute()
    if (os.name == "nt" and len(str(path)) > 190
            and re.fullmatch(r"[a-zA-Z]:", path.drive)):
        if any(s.endswith((" ", ".")) or ":" in s for s in path.parts[1:]):
            raise ValueError("ambiguous Windows path component")
        path = Path("\\\\?\\" + str(path))
    return checked(path)


def read_file(path: Path, limit: int = MAX_BYTES) -> bytes:
    path = checked(path)
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
        raise ValueError("expected a single, regular file within the size limit")
    with path.open("rb") as handle:
        data = handle.read(info.st_size + 1)
    if len(data) != info.st_size:
        raise ValueError("file changed while reading")
    return data


def _expected(manifest: Path, name: str) -> str:
    matches = []
    for line in read_file(manifest, 256 * 1024).decode("utf-8").splitlines():
        fields = re.fullmatch(r"([0-9a-fA-F]{64}) [ *]([a-zA-Z0-9_.+-]+)", line)
        if not fields:
            raise ValueError("invalid SHA256SUMS line")
        if fields[2] == name:
            matches.append(fields[1].lower())
    if len(matches) != 1:
        raise ValueError("SHA256SUMS must have exactly one entry for this archive")
    return matches[0]


def _contents(blob: bytes, allowed: set[str]) -> dict[str, bytes]:
    result = {}
    with ZipFile(io.BytesIO(blob)) as package:
        if len(package.infolist()) != len(allowed):
            raise ValueError("unexpected number of files")
        total = 0
        for member in package.infolist():
            name = member.filename
            total += member.file_size
            if (member.orig_filename != name or name not in allowed or name in result or
                    member.compress_type != ZIP_STORED or member.flag_bits & 1 or
                    not stat.S_ISREG(member.external_attr >> 16) or member.is_dir() or
                    member.file_size <= 0 or total > MAX_BYTES):
                raise ValueError("invalid or duplicate package entry")
            result[name] = package.read(member)
    return result


def verified_files(archive: Path, sums: Path) -> dict[str, bytes]:
    """Read once and verify before inspecting ZIP metadata or creating a target."""
    if archive.name != PORTABLE:
        raise ValueError(f"expected {PORTABLE}")
    digest = _expected(sums, archive.name)
    blob = read_file(archive)
    if hashlib.sha256(blob).hexdigest() != digest:
        raise ValueError("SHA-256 mismatch. Verify the download against a trusted release")
    files = _contents(blob, MEMBERS)
    # Verify, but never extract or execute, the inner archive at install time.
    inner = _contents(files["kinet.pyz"], APP_MEMBERS)
    if any(inner[name] != files[name] for name in ("LICENSE", "NOTICE")):
        raise ValueError("application notices differ from the portable package")
    return files


def install(archive: Path, checksums: Path, target: Path) -> bool:
    """Return True for a new install, False for an already verified copy."""
    files = verified_files(archive, checksums)
    target = destination(target)
    if target.exists():
        if (target.is_dir() and {p.name for p in target.iterdir()} == MEMBERS and
                all(read_file(target / name, len(data)) == data for name, data in files.items())):
            return False
        raise ValueError("destination differs. Choose a new --target directory")
    target.parent.mkdir(parents=True, exist_ok=True)
    checked(target.parent)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".kinet-stage-") as stage:
        candidate = Path(stage) / "app"
        candidate.mkdir()
        # Use only the fixed list, never archive filenames as extraction paths.
        for name in sorted(MEMBERS):
            file = candidate / name
            # Apply permissions at creation and respect the user's umask. Some
            # mounted filesystems permit writes but refuse a subsequent chmod.
            mode = 0o755 if name.endswith((".sh", ".pyz")) else 0o644
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
            with os.fdopen(os.open(file, flags, mode), "wb") as stream:
                stream.write(files[name])
            if read_file(file, len(files[name])) != files[name]:
                raise ValueError("verification after writing failed")
        if checked(target).exists():
            raise ValueError("destination appeared during installation")
        candidate.rename(target)
    return True


def uninstall(archive: Path, checksums: Path, target: Path) -> bool:
    """Remove only an intact, matching portable package. Preserve unrelated data."""
    files = verified_files(archive, checksums)
    target = destination(target)
    if not target.is_dir():
        raise ValueError("choose the installed version directory explicitly")
    # A mismatched or incomplete tree is left intact for manual inspection.
    for name, expected in files.items():
        if read_file(target / name, len(expected)) != expected:
            raise ValueError("modified file detected. No installation files removed")
    stage = Path(tempfile.mkdtemp(dir=target.parent, prefix=".kinet-remove-"))
    try:
        for name, expected in files.items():
            source = checked(target / name)
            if read_file(source, len(expected)) != expected:
                raise ValueError("installation changed during removal")
            source.rename(stage / name)
    except BaseException:
        for name in files:
            saved = stage / name
            if saved.exists() and not (target / name).exists():
                saved.rename(checked(target / name))
        if not any(stage.iterdir()):
            stage.rmdir()
        raise
    # This is a fixed allowlist. Never recurse through an installation directory.
    for name, expected in files.items():
        saved = checked(stage / name)
        if read_file(saved, len(expected)) != expected:
            raise ValueError("staged files changed. Retained for manual review")
        saved.unlink()
    stage.rmdir()
    if not any(target.iterdir()):
        target.rmdir()
        return True
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"Install Kinet {VERSION} without global changes")
    folder = Path(__file__).absolute().parent
    if folder.name == "tools" and not (folder / PORTABLE).exists():
        folder = folder.parent / "dist"
    parser.add_argument("archive", type=Path, nargs="?", default=folder / PORTABLE)
    parser.add_argument("--checksums", type=Path, help="trusted SHA256SUMS beside the archive")
    parser.add_argument("--target", type=Path)
    parser.add_argument("--uninstall", action="store_true",
                        help="remove only this intact portable release at the specified target")
    args = parser.parse_args(argv)
    try:
        if sys.version_info < (3, 11):
            raise ValueError("Python 3.11 or newer required")
        sums = args.checksums or args.archive.with_name("SHA256SUMS")
        if args.uninstall:
            if args.target is None:
                raise ValueError("--uninstall needs the explicit --target version directory")
            empty = uninstall(args.archive, sums, args.target)
            print(f"Kinet {VERSION} removed." + ("" if empty else " Other files were retained."))
            return 0
        if args.target is None:
            args.target = Path("install") / STEM
        created = install(args.archive, sums, args.target)
    except KeyboardInterrupt:
        print("Kinet installation interrupted. Run again to verify.", file=sys.stderr)
        return 130
    except (OSError, ValueError, BadZipFile, RuntimeError, EOFError) as error:
        detail = f"file access error ({error.errno})" if isinstance(error, OSError) else str(error)
        print(f"Kinet installation failed: {detail}", file=sys.stderr)
        return 1
    print(f"Kinet {VERSION} {'installed' if created else 'already verified'} in {args.target}")
    resolved = destination(args.target)
    if os.name == "nt" and len(str(resolved / "Kinet-Desktop.cmd")) >= 260:
        print("Use the extended Python path for long installations. Command wrappers may be limited.")
        print(f'py -3 -I -S -B -X utf8 "{resolved / "kinet.pyz"}" desktop')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
