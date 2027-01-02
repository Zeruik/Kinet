"""Kinet 0.12.1 offline release manager. No network, package manager or system registration."""

from __future__ import annotations

import argparse
import ast
from contextlib import contextmanager
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import sysconfig
import tempfile
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile

VERSION = "0.12.1"
SCHEMA = "kinet.install/1"
MIB = 1024 * 1024
LIMIT = 64 * MIB
HEX = re.compile(r"[0-9a-f]{64}")
SLOT = re.compile(r"0\.(?:1\.0|2\.[0123]|(?:[3456789]|10|11)\.0|12\.[01])(?:-windows-x64)?")
ARCHIVE = re.compile(r"kinet-(0\.(?:1\.0|2\.[0123]|(?:[3456789]|10|11)\.0|12\.[01]))-(portable|windows-x64)\.zip")
# Historical assets and the embedded runtime are immutable. New releases need
# their own independently reviewed digest, supplied by the operator.
DESK = {"tools/" + n for n in (
    "__init__.py", "desk.py", "desk_view.py", "desk_clock.py", "desk_clock_view.py",
    "desk_workbench.py", "desk_workbench_view.py", "desk_projection.mjs", "desk_workbench.mjs",
)}
PINS = {
    "0.12.0": "88c4d60eae68394e34f7d32c6d2f17cf027b92ca415dc471cdb76901527d0228",
    "0.12.0-windows-x64": "6f48480ac42350c6ceb183ff5db72af1dad4d0d7c451f650012b2394b760bc56",
    "0.11.0": "c63a893b5849ab4a441f09341b61a78115aa4b79e32c64a86e1a1929cff0f614",
    "0.11.0-windows-x64": "bcd0f91a4e99fd14cc154e74fdc332d3745b4281ad06771706c60a5603423745",
    "0.10.0": "a05af2815a2c8100898bc680432bb4b13bfb5df2c876de43be3777cca98fea1c",
    "0.10.0-windows-x64": "d012928bb59dfe62fb2f38e32eeb9ee991c64400c02ebe05c7e6ee4d5ce42ea5",
    "0.9.0": "d11d6bcceff3c85034aabda6f64c0c2a1f8e9deaea2b1509067b4c7096d75ee1",
    "0.9.0-windows-x64": "35e204d37e6da62184084829db45b9771ee948d333943c50b15a426db373ec8e",
    "0.8.0": "c0d8a79e7b70740a2b5aa70b2fb4104059437bcd079567782b3273c60707bc1b",
    "0.8.0-windows-x64": "3d2418c2050f7b5b6039fd95cae0a8c62ed636804b8ffa76a70cdc1769921b51",
    "0.7.0": "76d7103e03f5a3ef662ceae34a821a992efebe8b7f6f5710fc7cf8f8b658c3af",
    "0.7.0-windows-x64": "8e3ece1174a6c8c6568f78599d8a3b37c72bca83e42507c35fdd6d7d496f9d69",
    "0.6.0": "13f8f8efd2f947bedbf4190dd384b1dd0e1501fb81678736f781400734758625",
    "0.6.0-windows-x64": "8a1f0be854a9d884c1b10bbee949e6f79604dd529effbc7f854b205ef6d571bb",
    "0.5.0": "94a38d37ddc6e4bb69510f3cb76922b8cdede9eb9d020bb7d732d4312d0148ca",
    "0.5.0-windows-x64": "cd63a9e6ae1dcc764b38702b07c149fd8e7e134a1a28bb5025542e76762fe882",
    "0.4.0": "b4ec7b18806b7007486983331e0fb77926687433895a3097898d9d211af32521",
    "0.4.0-windows-x64": "4a8df21e2d06cd558c86f40d2ff1ccb0488e4979953e1467980db5e7ec00da3a",
    "0.3.0": "5aac05b894219f40e61a81252943bf8cc5ae16ec6e07b2e211ec18ba7ffcd88e",
    "0.3.0-windows-x64": "8e7767efc66fbc796fcaed6479c5e475db683564cd0fc7f3a6a07b8d321a6847",
    "0.2.3": "002176adfd5bf059cf891a6780ac9132a8a4f6ba1ae6efa6ee28da79b883ce9e",
    "0.2.3-windows-x64": "70fa3e569ba7decc19ff5b186d3312801a760319fd235b00adf7561a78379b2f",
    "0.2.2": "ae3ad93834f84382fe9cafd76b748941a10ec6cea04ac749b2816d753d31fce6",
    "0.2.2-windows-x64": "da91998f1bc21747323a34cf05396fe0df34fda5716f7abef7a133a152400cf9",
    "0.2.1": "cea66b34044c6b7fd7a8a18dbef167befa45ca64cf87ee0eb51036bbad0c2749",
    "0.2.1-windows-x64": "85ace89aadae0c89830310c496eb21e2a10e5ac0bd6e23747c14bd511b862363",
    "0.2.0": "8ad5cd6af1d11a46ae8fa7c0874de2eb6fc8e50ac6b4d72c5c8f776972b7376c",
    "0.2.0-windows-x64": "ee28c322d4d7651c1353cf53717040ab5ddd6ac8f04985ee9c3a39a9ac1376fa",
    "0.1.0": "dd141d19c1c0b2786d33cb70ecf8ed31e491f8b5dab2277d1c25966505b4d3c6",
    "0.1.0-windows-x64": "6931d20873a293d8cf0b92cfac9d66bb14d8ead52f82bb8415669592e7a9ad52",
}
RUNTIME_PIN = "4a42827139228a1026e099cabc5342e694f44ccd961addb18aa8c8f2f37c6f21"
COMMON = {"kinet.pyz", "START.md", "LICENSE", "NOTICE"}
PORTABLE = COMMON | {"kinet.cmd", "kinet.sh", "Kinet-Desktop.cmd", "Kinet-Desktop.sh"}
NATIVE = COMMON | {"Kinet.exe", "Kinet-Desktop.exe", "SHA256SUMS"}
APP = {"LICENSE", "NOTICE", "__main__.py", "kinet/__init__.py", "kinet/__main__.py",
       "kinet/cli.py", "kinet/core.py", "kinet/synthetic.py", "kinet/dataset.py",
       "kinet/learning.py", "kinet/runtime.py", "kinet/bench.py", "kinet/workspace.py",
       "kinet/server.py", "kinet/web/index.html", "kinet/web/app.js", "kinet/web/style.css",
       "kinet/web/locale.js", "kinet/web/plots.js", "kinet/web/mark.svg"}
DEMO = {"recording.json", "recording.csv", "dataset.json", "labels.json", "model.json",
        "metrics.json", "bundle.json", "window.json", "prediction.json"}
OPTIONS = ("menu", "shortcut", "associations", "protocol", "path", "startup")
STATE = ".kinet-state.json"
LOCK = ".kinet.lock"


def _hash(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def _json(value) -> bytes:
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def _check(ok, message: str) -> None:
    if not ok:
        raise ValueError(message)


def _path(path: Path) -> Path:
    """Local absolute path with no link/reparse point in any existing component."""
    path = Path(path)
    _check(".." not in path.parts, "parent segments are unsupported")
    path = path.absolute()
    if os.name == "nt":
        _check(re.fullmatch(r"(?:\\\\\?\\)?[A-Za-z]:", path.drive), "choose a local drive")
        _check(not any(s.endswith((" ", ".")) or ":" in s for s in path.parts[1:]),
               "ambiguous Windows path")
        # Use Win32 extended paths without changing machine policy.
        if not path.drive.startswith("\\\\?\\") and len(str(path)) > 145:
            path = Path("\\\\?\\" + str(path))
    for component in (*reversed(path.parents), path):
        try:
            info = component.lstat()
        except FileNotFoundError:
            continue
        _check(not stat.S_ISLNK(info.st_mode) and not
               getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
               "links and reparse points are not allowed")
    return path


def _read(path: Path, limit: int = LIMIT) -> bytes:
    path = _path(path)
    info = path.stat()
    _check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= limit,
           "expected a bounded regular file with no other links")
    with path.open("rb") as stream:
        _check(os.path.samestat(info, os.fstat(stream.fileno())), "file changed while opening")
        data = stream.read(info.st_size + 1)
    _check(len(data) == info.st_size, "file changed while reading")
    return data


def _write_new(path: Path, data: bytes) -> None:
    path = _path(path)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags, 0o700 if path.suffix in (".sh", ".pyz") else 0o600),
                   "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _checksums(raw: bytes) -> dict:
    hashes = {}
    for line in raw.decode("utf-8").splitlines():
        match = re.fullmatch(r"([a-fA-F0-9]{64}) [ *]([A-Za-z0-9_./+-]+)", line)
        _check(match and match[2] not in hashes, "invalid or duplicate checksum entry")
        hashes[match[2]] = match[1].lower()
    return hashes


def _zip(blob: bytes, *, app=False, native=False) -> dict[str, bytes]:
    result = {}
    with ZipFile(io.BytesIO(blob)) as package:
        _check(0 < len(package.infolist()) <= 128, "unexpected archive count")
        total = 0
        for member in package.infolist():
            name = member.filename
            if app:
                allowed = name in APP or name in DESK or re.fullmatch(
                    r"kinet/(?:[a-z_]{1,48}\.py|web/[a-z-]{1,48}\.(?:js|css|svg|html))", name)
            elif native:
                allowed = (name in NATIVE or name == "runtime/python.spdx.json" or
                           re.fullmatch(r"runtime/[A-Za-z0-9_-]+\.[A-Za-z0-9_]+", name))
            else:
                allowed = name in PORTABLE
            total += member.file_size
            _check(allowed and name not in result and member.orig_filename == name and
                   not member.flag_bits & 1 and stat.S_ISREG(member.external_attr >> 16) and
                   member.compress_type == (ZIP_DEFLATED if native else ZIP_STORED) and
                   member.file_size > 0 and total <= LIMIT, "invalid or duplicate archive member")
            result[name] = package.read(member)
    if app:
        _check(APP <= result.keys(), "incomplete Kinet application")
    return result


def _receipt(slot: str, entry: dict) -> None:
    """Validate all relative paths even when they came from the local journal."""
    _check(isinstance(slot, str) and SLOT.fullmatch(slot), "unsupported release slot")
    _check(type(entry) is dict and entry.keys() == {"sha256", "files"} and
           type(entry["sha256"]) is str and HEX.fullmatch(entry["sha256"]),
           "invalid release receipt")
    _check(slot not in PINS or PINS[slot] == entry["sha256"], "historical release digest mismatch")
    files = entry["files"]
    _check(type(files) is dict and all(type(v) is str and HEX.fullmatch(v)
                                      for v in files.values()), "invalid file receipt")
    if slot.endswith("-windows-x64"):
        runtime = {k: v for k, v in files.items() if k.startswith("runtime/")}
        _check(files.keys() - runtime.keys() == NATIVE and _hash(_json(runtime)) == RUNTIME_PIN,
               "unexpected native files or embedded runtime")
    else:
        _check(files.keys() == PORTABLE, "unexpected portable files")


def _validate_app(files: dict, version: str) -> None:
    app = _zip(files["kinet.pyz"], app=True)
    _check(all(app[name] == files[name] for name in ("LICENSE", "NOTICE")),
           "application and distribution notices differ")
    tree = ast.parse(app["kinet/__init__.py"])
    values = [ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
              and any(isinstance(t, ast.Name) and t.id == "__version__" for t in node.targets)]
    _check(values == [version], "application version differs from the archive name")
    _check(DESK.intersection(app) == (DESK if version in ("0.12.0", VERSION) else set()), "unexpected Desk payload")


def review(archive: Path, *, checksums: Path | None = None, digest: str | None = None):
    """Verify one explicitly trusted archive. No code execution or filesystem writes."""
    archive = _path(archive)
    match = ARCHIVE.fullmatch(archive.name)
    _check(match, "expected a Kinet 0.1.0, 0.2.0, 0.2.1, 0.2.2, 0.2.3, 0.3.0, 0.4.0, 0.5.0, 0.6.0, 0.7.0, 0.8.0, 0.9.0, 0.10.0, 0.11.0, 0.12.0 or 0.12.1 portable or Windows x64 ZIP")
    version, kind = match.groups()
    native = kind == "windows-x64"
    slot = version + ("-windows-x64" if native else "")
    _check((checksums is None) != (digest is None), "supply a trusted checksum file or SHA-256")
    if checksums is not None:
        digest = _checksums(_read(checksums, 256 * 1024)).get(archive.name)
    _check(isinstance(digest, str) and HEX.fullmatch(digest.lower()),
           "missing or invalid archive SHA-256")
    raw = _read(archive)
    actual = _hash(raw)
    _check(digest.lower() == actual, "archive SHA-256 mismatch")
    _check(slot not in PINS or actual == PINS[slot], "historical release digest mismatch")
    files = _zip(raw, native=native)
    hashes = {k: _hash(v) for k, v in files.items()}
    entry = {"sha256": actual, "files": hashes}
    _receipt(slot, entry)
    if native:
        _check(_checksums(files["SHA256SUMS"]) ==
               {k: v for k, v in hashes.items() if k != "SHA256SUMS"},
               "native package checksum mismatch")
    _validate_app(files, version)
    return slot, entry, files


def _compatible(slot: str) -> bool:
    return not slot.endswith("-windows-x64") or (
        os.name == "nt" and sysconfig.get_platform() == "win-amd64")


def plan(root: Path, archive: Path, *, options=(), **trust) -> dict:
    """A read-only preview. Integration choices are deliberately descriptive only."""
    root = _path(root)
    slot, entry, files = review(archive, **trust)
    _check(set(options) <= set(OPTIONS), "unsupported integration option")
    return {"operation": "preview", "slot": slot, "sha256": entry["sha256"],
            "target": str(root / "programs" / slot), "host_can_activate": _compatible(slot),
            "files": len(files), "payload_bytes": sum(map(len, files.values())),
            "integration": {"platform": "windows" if os.name == "nt" else "posix",
                            "applied": False, "requested": {k: k in options for k in OPTIONS}}}


def _initial() -> dict:
    return {"schema": SCHEMA, "installed": {}, "active": None, "previous": None, "pending": None}


def _state(root: Path) -> dict:
    payload = json.loads(_read(root / STATE, MIB))
    _check(type(payload) is dict and payload.keys() == {"state", "digest"} and
           _hash(_json(payload["state"])) == payload["digest"], "invalid manager state digest")
    state = payload["state"]
    _check(type(state) is dict and state.keys() == _initial().keys() and state["schema"] == SCHEMA
           and type(state["installed"]) is dict, "invalid manager state")
    installed = state["installed"]
    for slot, entry in installed.items():
        _receipt(slot, entry)
    for key in ("active", "previous"):
        value = state[key]
        _check(value is None or type(value) is str and value in installed, "unknown active version")
    pending = state["pending"]
    if pending is not None:
        _check(type(pending) is dict and pending.keys() == {"op", "slot", "stage", "entry"} and
               type(pending["stage"]) is str and
               re.fullmatch(r"\.tx-[0-9a-f]{32}", pending["stage"]), "invalid journal")
        _receipt(pending["slot"], pending["entry"])
        op, slot = pending["op"], pending["slot"]
        _check((op == "detach" and installed.get(slot) == pending["entry"]) or
               (op in ("add", "dispose") and slot not in installed), "inconsistent journal")
    return state


def _save(root: Path, state: dict) -> None:
    """One replace publishes the catalog, active selection and transaction intent."""
    path = _path(root / STATE)
    tmp = root / (".state-" + secrets.token_hex(16))
    try:
        _write_new(tmp, _json({"digest": _hash(_json(state)), "state": state}))
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def _locked(root: Path, *, create=False, recovering=False):
    root = _path(root)
    _check(root.parent != root, "choose a dedicated installation directory")
    if create:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
    marker = _path(root / STATE)
    if not marker.exists():
        _check(create and root.is_dir() and not {p.name for p in root.iterdir()} - {LOCK},
               "choose a new, empty or already managed root")
    lock = _path(root / LOCK)
    if lock.exists():
        info = lock.stat()
        _check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= 1,
               "invalid manager lock")
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(lock, flags, 0o600)
    try:
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("manager busy or filesystem does not support local locks") from exc
        if not marker.exists():
            _check(create and not {p.name for p in root.iterdir()} - {LOCK},
                   "installation root changed")
            _save(root, _initial())
        state = _state(root)
        _check(recovering or state["pending"] is None, "interrupted operation. Run recover first")
        for name in ("programs", "data", "config", "cache"):
            folder = _path(root / name)
            if create:
                folder.mkdir(mode=0o700, exist_ok=True)
            _check(folder.is_dir(), "incomplete manager layout. Repeat install to restore folders")
        yield root, state
    finally:
        # Closing the handle releases the kernel lock, including on process exit.
        os.close(fd)


def _verify(folder: Path, entry: dict, *, strict=True) -> None:
    files = entry["files"]
    for name, expected in files.items():
        _check(_hash(_read(folder / name)) == expected, "installed file changed")
    if strict:
        expected = {key.split("/")[0] for key in files}
        _check({p.name for p in folder.iterdir()} == expected, "unexpected files in program folder")
        if "runtime" in expected:
            _check({"runtime/" + p.name for p in (folder / "runtime").iterdir()} ==
                   {key for key in files if key.startswith("runtime/")},
                   "unexpected files in runtime folder")


def _prune_empty(folder: Path, entry: dict) -> bool:
    """Never recurse into a user directory. Keep any unrecognized objects."""
    directories = [folder]
    if "runtime/python.exe" in entry["files"]:
        directories.insert(0, folder / "runtime")
    for directory in directories:
        directory = _path(directory)
        if directory.is_dir() and not any(directory.iterdir()):
            directory.rmdir()
    return not folder.exists()


def _discard(stage: Path, entry: dict) -> bool:
    for name, digest in entry["files"].items():
        file = _path(stage / name)
        if file.exists() and _hash(_read(file)) == digest:
            file.unlink()
    return _prune_empty(stage, entry)


def _recover(root: Path, state: dict) -> dict:
    tx = state["pending"]
    if tx is None:
        return {"recovered": False, "active": state["active"]}
    slot, op, entry = tx["slot"], tx["op"], tx["entry"]
    folder = _path(root / "programs" / slot)
    stage = _path(root / "programs" / tx["stage"])
    retained = False
    if op == "add" and folder.exists() and not stage.exists():
        # Rename finished. Verify before adopting and leave the old version active.
        _verify(folder, entry)
        state["installed"][slot] = entry
    elif op == "detach":
        # Restore only missing, expected program files. A conflict requires review.
        for name, digest in entry["files"].items():
            src, dst = _path(stage / name), _path(folder / name)
            if src.exists():
                _check(not dst.exists() and _hash(_read(src)) == digest, "recovery path conflict")
                src.rename(dst)
        _verify(folder, entry, strict=False)
        retained = not _prune_empty(stage, entry)
    else:
        # Interrupted staging, or committed removal awaiting garbage collection.
        retained = not _discard(stage, entry)
        if op == "dispose":
            _prune_empty(folder, entry)
    state["pending"] = None
    _save(root, state)
    return {"recovered": True, "operation": op, "active": state["active"],
            "retained_stage": tx["stage"] if retained else None}


def recover(root: Path) -> dict:
    with _locked(root, recovering=True) as (base, state):
        return _recover(base, state)


@contextmanager
def _transaction(root: Path, state: dict, op: str, slot: str, entry: dict):
    stage = _path(root / "programs" / (".tx-" + secrets.token_hex(16)))
    state["pending"] = {"op": op, "slot": slot, "stage": stage.name, "entry": entry}
    _save(root, state)
    try:
        stage.mkdir(mode=0o700)
        if slot.endswith("-windows-x64"):
            (stage / "runtime").mkdir(mode=0o700)
        yield stage
    except BaseException:
        _recover(root, _state(root))
        raise


def status(root: Path) -> dict:
    """Read the last published generation without initializing a new manager."""
    root = _path(root)
    state = _state(root) if _path(root / STATE).exists() else _initial()
    pending = state["pending"]
    return {
        "schema": SCHEMA, "active": state["active"], "previous": state["previous"],
        "installed": {k: v["sha256"] for k, v in state["installed"].items()},
        "pending": pending["op"] if pending else None,
        "locations": {k: str(root / k) for k in ("programs", "data", "config", "cache")},
    }


def _stage_files(stage: Path, files: dict) -> None:
    for name, data in files.items():
        _write_new(stage / name, data)


def _install(root: Path, package, *, activate=False) -> dict:
    slot, entry, files = package
    with _locked(root, create=True) as (base, state):
        target = _path(base / "programs" / slot)
        installed = state["installed"]
        created = slot not in installed
        if created:
            _check(not target.exists(), "target already contains unmanaged files")
            with _transaction(base, state, "add", slot, entry) as stage:
                _stage_files(stage, files)
                _verify(stage, entry)
                _check(not _path(target).exists(), "target appeared while staging")
                stage.rename(target)
                state["pending"] = None
                installed[slot] = entry
                _save(base, state)
        else:
            _check(installed[slot] == entry, "same version has different contents")
            _verify(target, entry)
        result = {"slot": slot, "created": created, "active": state["active"]}
        if activate:
            result.update(_activate(base, state, slot))
        return result


def install(root: Path, archive: Path, *, activate=False, **trust) -> dict:
    return _install(root, review(archive, **trust), activate=activate)


def uninstall(root: Path, slot: str, *, deactivate=False) -> dict:
    with _locked(root) as (base, state):
        _check(slot in state["installed"], "select an installed slot")
        _check(slot != state["active"] or deactivate, "active version needs --deactivate")
        entry = state["installed"][slot]
        folder = _path(base / "programs" / slot)
        _verify(folder, entry, strict=False)
        with _transaction(base, state, "detach", slot, entry) as stage:
            for name, digest in entry["files"].items():
                file = _path(folder / name)
                _check(_hash(_read(file)) == digest, "uninstall source changed")
                file.rename(_path(stage / name))
            del state["installed"][slot]
            if state["active"] == slot:
                state["active"] = state["previous"] = None
            if state["previous"] == slot:
                state["previous"] = None
            state["pending"]["op"] = "dispose"
            _save(base, state)
            cleanup = _recover(base, state)
        return {"removed": slot, "active": state["active"], "kept_other_files": folder.exists(),
                "retained_stage": cleanup["retained_stage"]}


def _command(root: Path, state: dict, slot: str) -> list[str]:
    _check(slot in state["installed"], "select an installed slot")
    _check(_compatible(slot), "this host cannot activate that package")
    folder = _path(root / "programs" / slot)
    _verify(folder, state["installed"][slot])
    if slot.endswith("-windows-x64"):
        return [str(folder / "Kinet.exe")]
    return [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(folder / "kinet.pyz")]


def _env(root: Path, *, interactive=False) -> dict:
    # Probe processes use a small environment. Interactive launches retain the
    # desktop session and its locale. Neither path modifies the caller.
    if interactive:
        env = os.environ.copy()
    else:
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "LANG", "LC_ALL", "TZ")
               if k in os.environ}
    for name in ("data", "config", "cache"):
        env[f"KINET_{name.upper()}_DIR"] = str(root / name)
    for key in ("TEMP", "TMP", "TMPDIR"):
        env[key] = str(root / "cache")
    return env


def _probe(root: Path, command: list[str], *args: str):
    # Windows can open extended-length files but rejects long working directories.
    # Probe inputs and outputs always have absolute paths.
    result = subprocess.run([*command, *args], env=_env(root),
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    _check(result.returncode == 0, "application self-check failed")
    output = result.stdout.decode("utf-8").strip()
    return output if args == ("--version",) else json.loads(output)


def _accepted(result, version: str) -> None:
    _check(type(result) is dict and result.get("version") == version and
           result.get("verified") == len(DEMO) and type(result.get("source_id")) is str and
           HEX.fullmatch(result["source_id"]) and type(result.get("metrics")) is dict and
           type(result["metrics"].get("test_samples")) is int and
           result["metrics"]["test_samples"] > 0, "incomplete application self-check")


def _activate(root: Path, state: dict, slot: str) -> dict:
    command = _command(root, state, slot)
    version = slot.split("-")[0]
    _check(_probe(root, command, "--version") == "Kinet " + version, "version check failed")
    with tempfile.TemporaryDirectory(dir=root / "cache", prefix=".probe-") as scratch:
        demo = str(Path(scratch) / "demo")
        report = _probe(root, command, "demo", "--out", demo, "--seed", "42", "--sequences", "4",
                        "--seconds", "3")
        _accepted(report, version)
        _check(_probe(root, command, "verify", demo) == report, "self-check replay differed")
    # Never change the selection until all subprocesses have succeeded.
    _verify(root / "programs" / slot, state["installed"][slot])
    if state["active"] != slot:
        state["previous"], state["active"] = state["active"], slot
        _save(root, state)
    return {"active": slot, "previous": state["previous"], "verified": report["verified"],
            "source_id": report["source_id"]}


def activate(root: Path, slot: str) -> dict:
    with _locked(root) as (base, state):
        return _activate(base, state, slot)


def rollback(root: Path) -> dict:
    with _locked(root) as (base, state):
        _check(state["previous"] is not None, "no previous activation")
        return _activate(base, state, state["previous"])


def _argument(root: Path, value: str) -> str:
    if not value.startswith("@data/"):
        return value
    child = Path(value[6:])
    _check(child.parts and not child.anchor and ".." not in child.parts,
           "use @data/ followed by a relative path inside data")
    return str(_path(root / "data" / child))


def run(root: Path, args: list[str]) -> int:
    with _locked(root) as (base, state):
        command = _command(base, state, state["active"])
        expanded = [_argument(base, arg) for arg in args]
        return subprocess.run([*command, *expanded], env=_env(base, interactive=True)).returncode


def migrate(root: Path, demo: Path, *, name: str) -> dict:
    """Copy and re-verify a prior nine-artifact demo. Never mutate the source."""
    _check(re.fullmatch(r"\w[\w .-]{0,63}", name) and not name.endswith((" ", ".")) and
           not re.match(r"(?i)^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", name),
           "use a single new, portable project name of up to 64 characters")
    source = _path(demo)
    manifest = _read(source / "SHA256SUMS", MIB)
    expected = _checksums(manifest)
    _check(expected.keys() == DEMO, "expected a complete nine-file Kinet demo")
    with _locked(root) as (base, state):
        slot = state["active"]
        command = _command(base, state, slot)
        target = _path(base / "data" / name)
        _check(not target.exists(), "choose a new project name")
        with tempfile.TemporaryDirectory(dir=base / "data", prefix=".migration-") as tmp:
            candidate = Path(tmp) / "verified"
            candidate.mkdir(mode=0o700)
            for filename, digest in expected.items():
                data = _read(source / filename, 16 * MIB)
                _check(_hash(data) == digest, "source demo digest mismatch")
                _write_new(candidate / filename, data)
            _write_new(candidate / "SHA256SUMS", manifest)
            report = _probe(base, command, "verify", str(candidate))
            _accepted(report, slot.split("-")[0])
            _check(not _path(target).exists(), "project appeared while migrating")
            candidate.rename(target)
        return {"project": name, "verified": report["verified"], "source_id": report["source_id"]}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Kinet offline release manager")
    parser.add_argument("--version", action="version", version=f"Kinet lifecycle {VERSION}")
    parser.add_argument("--root", type=Path, required=True, help="dedicated local installation root")
    commands = parser.add_subparsers(dest="action", required=True)
    for verb, help_text in (("plan", "inspect only, no writes"), ("install", "stage a release")):
        sub = commands.add_parser(verb, help=help_text)
        sub.add_argument("archive", type=Path)
        trust = sub.add_mutually_exclusive_group(required=True)
        trust.add_argument("--checksums", type=Path, help="independently trusted SHA256SUMS")
        trust.add_argument("--sha256", dest="digest", help="independently trusted SHA-256")
        if verb == "plan":
            sub.add_argument("--option", action="append", default=[], choices=OPTIONS,
                             help="integration preview only, repeat for multiple choices")
        else:
            sub.add_argument("--activate", action="store_true", help="also run acceptance and select")
            sub.add_argument("--confirm", action="store_true", help="prompt before writing")
    commands.add_parser("status", help="show last committed selection, slots and pending recovery")
    commands.add_parser("recover", help="reconcile an interrupted install or uninstall")
    commands.add_parser("activate", help="test a slot and select it").add_argument("slot")
    commands.add_parser("rollback", help="retest and select the previous slot")
    execute = commands.add_parser("run", help="run active Kinet, expand @data/name")
    execute.add_argument("args", nargs=argparse.REMAINDER)
    remove = commands.add_parser("uninstall", help="remove only matching application files")
    remove.add_argument("slot")
    remove.add_argument("--deactivate", action="store_true", help="allow removing the active slot")
    copy = commands.add_parser("migrate", help="copy and re-verify an existing demo")
    copy.add_argument("demo", type=Path)
    copy.add_argument("--name", required=True, help="new directory under data")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    action, root = args.action, args.root
    try:
        _check(sys.version_info >= (3, 11), "use CPython 3.11 or newer")
        if action == "plan":
            result = plan(root, args.archive, options=args.option,
                          checksums=args.checksums, digest=args.digest)
        elif action == "install":
            package = review(args.archive, checksums=args.checksums, digest=args.digest)
            if args.confirm:
                print(f"Install {package[0]} in {root}? [y/N] ", file=sys.stderr, flush=True)
                if sys.stdin.readline().strip().lower() not in ("y", "yes"):
                    print("Cancelled before installation.", file=sys.stderr)
                    return 130
            result = _install(root, package, activate=args.activate)
        elif action == "run":
            return run(root, args.args[1:] if args.args[:1] == ["--"] else args.args)
        elif action == "activate":
            result = activate(root, args.slot)
        elif action == "uninstall":
            result = uninstall(root, args.slot, deactivate=args.deactivate)
        elif action == "migrate":
            result = migrate(root, args.demo, name=args.name)
        else:
            result = {"status": status, "recover": recover, "rollback": rollback}[action](root)
    except KeyboardInterrupt:
        print("Interrupted. Check status before retrying.", file=sys.stderr)
        return 130
    except (OSError, ValueError, BadZipFile, RuntimeError, SyntaxError, EOFError,
            subprocess.TimeoutExpired) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
        print(f"Kinet lifecycle: {reason}", file=sys.stderr)
        return 1
    print(_json(result).decode())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
