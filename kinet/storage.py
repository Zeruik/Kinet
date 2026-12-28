"""Explicit synthetic archive copies. Never select or modify a default location."""
from contextlib import closing
import errno
import hashlib
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile
import threading

from . import archive_store as store
from .archive_store import require

FILES = (store.DATA, store.LOG, store.INDEX)
RESERVE = 1024 * 1024


def volume(folder):
    kind = "unknownVolume"
    if sys.platform == "win32":
        try:
            import ctypes
            drive = ctypes.windll.kernel32.GetDriveTypeW(folder.anchor)
            kind = {2: "removableVolume", 3: "fixedVolume", 4: "networkVolume"}.get(drive, kind)
        except (ImportError, OSError, AttributeError):
            pass
    elif sys.platform == "linux":
        wsl = "microsoft" in platform.release().lower()
        kind = "mountedHint" if wsl and folder.parts[1:2] == ("mnt",) else "linuxVolume"
    return {"kind": kind, "free": shutil.disk_usage(folder).free}


def _check(cancel):
    if cancel and cancel.is_set():
        raise InterruptedError("Copy cancelled")


def _digest(path, cancel=None, output=None):
    size = store.regular(path).st_size
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        require(os.path.samestat(path.lstat(), os.fstat(stream.fileno())), "Archive file changed")
        remaining = size
        while remaining:
            _check(cancel)
            data = stream.read(min(remaining, store.BLOCK_BYTES))
            require(data, "File truncated")
            if output is not None:
                require(output.write(data) == len(data), "Short write")
            digest.update(data)
            remaining -= len(data)
        require(not stream.read(1), "Archive file grew")
    return digest.hexdigest()


def verify(root, cancel=None):
    scan = store.Audit(root, deep=True)
    synthetic = True
    with closing(scan.scan()) as rows:
        for record, *_ in rows:
            _check(cancel)
            if record["type"] == "begin" and record["source"] != "synthetic":
                synthetic = False
    info = scan.summary()
    require(info["status"] == "sealed" and info["runs"] > 0 and info["index"] == "verified",
            "A sealed archive with a verified index is required")
    hashes = {key: _digest(root / key, cancel) for key in FILES}
    return synthetic, hashes


def target_for(source, target):
    path = Path(target).absolute()
    require(path.name and path.name not in (".", "..") and ".." not in path.parts
            and not path.is_relative_to(source), "Choose a new folder outside the archive")
    if os.name == "nt":
        require(len(path.drive) == 2 and path.drive[1] == ":", "Choose a local drive")
        require(not path.is_reserved() and all(part == part.rstrip(". ") and ":" not in part
                for part in path.parts[1:]), "Invalid target name")
    parent = store.directory(path.parent)
    return parent / path.name


def preview(source, target=None):
    root = store.directory(source)
    source_volume = volume(root)
    info = {"volume": source_volume, "state": "noTarget"}
    if target is not None:
        target = target_for(root, target)
        dest_volume = volume(target.parent)
        require(dest_volume["kind"] != "networkVolume", "Choose a local destination")
        info.update(target=dest_volume, name=target.name,
                    same_device=root.stat().st_dev == target.parent.stat().st_dev)
    try:
        synthetic, hashes = verify(root)
    except (ValueError, OSError):
        return dict(info, state="invalidSource")
    size = sum(store.regular(root / key).st_size for key in FILES)
    info.update(size=size, required=size + RESERVE, hashes=hashes)
    if not synthetic:
        info["state"] = "syntheticOnly"
    elif target is not None:
        if os.path.lexists(target):
            info["state"] = "copyConflict"
            try:
                dest = store.directory(target)
                if verify(dest) == (True, hashes):
                    info["state"] = "copyVerified"
            except (ValueError, OSError):
                pass
        else:
            info["state"] = "copyReady" if info["target"]["free"] >= info["required"] else "noSpace"
    return info


def _link_publish(stage, target, hashes, cancel):
    """For filesystems without renameat2. Never replace a directory or file."""
    target.mkdir(mode=0o700)
    identity = target.stat()
    owned = {}
    try:
        for key in (store.DATA, store.INDEX, store.LOG):
            _check(cancel)
            require(os.path.samestat(identity, store.directory(target).stat()), "Target changed")
            item = stage / key
            info = store.regular(item)
            os.link(item, target / key, follow_symlinks=False)
            owned[key] = info
            item.unlink()
        require(verify(target, cancel) == (True, hashes), "Destination changed")
        _check(cancel)
    except BaseException:
        if os.path.samestat(identity, store.directory(target).stat()):
            for key, info in reversed(owned.items()):
                file = target / key
                if os.path.lexists(file) and os.path.samestat(info, file.lstat()):
                    file.unlink()
            if not any(target.iterdir()):
                target.rmdir()
        raise


def _publish(stage, target, hashes, cancel):
    if os.name == "nt":
        stage.rename(target)  # Windows fails if the destination exists.
    elif sys.platform == "linux":
        import ctypes
        rename = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
        if rename is None:
            raise OSError("Atomic no-replace rename unavailable")
        if rename(-100, os.fsencode(stage), -100, os.fsencode(target), 1):
            code = ctypes.get_errno()
            if code in (errno.EINVAL, errno.EOPNOTSUPP, errno.ENOSYS):
                return _link_publish(stage, target, hashes, cancel)
            raise OSError(code, "Could not publish without replacement")
    else:
        raise OSError("Atomic publication unsupported")


def copy_verified(source, target, hashes, cancel=None):
    _check(cancel)
    root = store.directory(source)
    dest = target_for(root, target)
    require(volume(dest.parent)["kind"] != "networkVolume", "Choose a local destination")
    parent = dest.parent.stat()
    require(not os.path.lexists(dest), "Destination exists")
    required = sum(store.regular(root / key).st_size for key in FILES) + RESERVE
    require(shutil.disk_usage(dest.parent).free >= required, "Insufficient free space")
    stage = Path(tempfile.mkdtemp(prefix=".kinet-copy-", dir=dest.parent))
    identity = stage.stat()
    try:
        for key in FILES:
            _check(cancel)
            with (stage / key).open("xb") as output:
                require(_digest(root / key, cancel, output) == hashes[key], "Source changed")
                store.sync(output)
        require(verify(stage, cancel) == (True, hashes), "Copy verification failed")
        require(all(_digest(store.directory(root) / key, cancel) == hashes[key] for key in FILES),
                "Source changed")
        require(os.path.samestat(parent, store.directory(dest.parent).stat())
                and os.path.samestat(identity, store.directory(stage).stat()), "Folder changed")
        _check(cancel)
        _publish(stage, dest, hashes, cancel)
    finally:
        if os.path.lexists(stage) and os.path.samestat(identity, store.directory(stage).stat()):
            for key in FILES:
                (stage / key).unlink(missing_ok=True)
            stage.rmdir()


class Job:
    def __init__(self, source, target, hashes):
        self.cancel = threading.Event()
        self.state = "copying"

        def worker():
            try:
                copy_verified(source, target, hashes, self.cancel)
                self.state = "copyVerified"
            except InterruptedError:
                self.state = "copyCancelled"
            except Exception:
                self.state = "copyFailed"

        threading.Thread(target=worker, daemon=False).start()
