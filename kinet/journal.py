"""Versioned, append-only annotation histories with optional local persistence."""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat

SCHEMA = "kinet.journal/1"
MAX_LABELS = 1000
MAX_BYTES = 8 * 1024 * 1024
MAX_REVISIONS = 2048
MAX_LINE = 1024 * 1024


def validate_labels(obj, source_id: str, by_seq: dict) -> list[dict]:
    if (type(obj) is not dict or set(obj) != {"schema", "source_id", "labels"}
            or obj["schema"] != "kinet.labels/1" or obj["source_id"] != source_id):
        raise ValueError("Use a Kinet label file from this recording.")
    rows = obj["labels"]
    if type(rows) is not list or len(rows) > MAX_LABELS:
        raise ValueError(f"Expected up to {MAX_LABELS} labels.")
    keys = {"seq", "start_ns", "end_ns", "text"}
    result = []
    seen = set()
    for row in rows:
        if type(row) is not dict or set(row) != keys:
            raise ValueError("Label needs seq, start_ns, end_ns and text.")
        seq, a, b, text = (row[k] for k in ("seq", "start_ns", "end_ns", "text"))
        if type(seq) is not str or seq not in by_seq:
            raise ValueError("Unknown label sequence.")
        frames = by_seq[seq]
        if (type(a) is not int or type(b) is not int
                or not frames[0]["t_ns"] <= a <= b <= frames[-1]["t_ns"]):
            raise ValueError("The selected interval is outside the sequence or reversed.")
        if (type(text) is not str or not 1 <= len(text.strip()) <= 100
                or not text.isprintable()):
            raise ValueError("Label must contain 1–100 printable characters.")
        ident = (seq, a, b, text.strip())
        if ident in seen:
            raise ValueError("That label already exists.")
        seen.add(ident)
        result.append(dict(row, text=text.strip()))
    return result


def _pack(value: dict) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                       separators=(",", ":")) + "\n").encode("utf-8")


def _seal(value: dict) -> dict:
    return {**value, "sha256": hashlib.sha256(_pack(value)).hexdigest()}


def _safe(path: Path) -> Path:
    if ".." in path.parts:
        raise ValueError("Use a journal path without parent segments.")
    path = path.absolute()
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            if part != path:
                raise ValueError("Choose an existing journal directory.") from None
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("Journal paths cannot include links.")
        if part == path and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            raise ValueError("Use a regular journal file without additional links.")
    return path


@contextmanager
def _locked(handle):
    """Protect compare-and-append across cooperating processes on this host."""
    if os.name == "nt":
        import msvcrt
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _sync(handle, payload: bytes):
    if handle.write(payload) != len(payload):
        raise OSError("Incomplete write. Reopen and inspect the journal.")
    handle.flush()
    os.fsync(handle.fileno())


def _splice(previous, current):
    """One minimal contiguous change, including a bulk snapshot import."""
    start = 0
    bound = min(len(previous), len(current))
    while start < bound and previous[start] == current[start]:
        start += 1
    common = 0
    while common < bound - start and previous[-1 - common] == current[-1 - common]:
        common += 1
    return {"at": start, "remove": previous[start:len(previous) - common],
            "insert": current[start:len(current) - common]}


class Journal:
    """Append-only linear audit. Undo and redo append references, never erase edits."""

    def __init__(self, source_id: str, by_seq: dict):
        if not isinstance(source_id, str) or not re.fullmatch(r"[0-9a-f]{64}", source_id):
            raise ValueError("Invalid journal source.")
        self.source_id = source_id
        self._by_seq = by_seq
        header = _seal({"schema": SCHEMA, "source_id": source_id})
        self._bytes = bytearray(_pack(header))
        self.head = header["sha256"]
        self.path = None
        self._labels = []
        self._events = []
        self._undo = []
        self._redo = []

    @property
    def revision(self):
        return len(self._events)

    @property
    def labels(self):
        return [row.copy() for row in self._labels]

    def summary(self):
        return {"head": self.head, "revision": self.revision, "can_undo": bool(self._undo),
                "can_redo": bool(self._redo), "persistent": self.path is not None,
                "bytes": len(self._bytes)}

    def history(self, limit=32):
        """Summarize edits without returning deleted text or filenames."""
        if type(limit) is not int or not 1 <= limit <= MAX_REVISIONS:
            raise ValueError("Invalid history length.")
        entries = []
        for ev in reversed(self._events[-limit:]):
            row = {k: ev[k] for k in ("revision", "action", "sha256", "parent")}
            if ev["action"] == "edit":
                row.update(added=len(ev["insert"]), removed=len(ev["remove"]))
            else:
                row["target"] = ev["target"]
            entries.append(row)
        return entries

    def export(self) -> str:
        return self._bytes.decode("utf-8")

    def _append_file(self, payload):
        with _safe(self.path).open("r+b", buffering=0) as handle, _locked(handle):
            if handle.read(len(self._bytes) + 1) != self._bytes:
                raise ValueError("Journal changed on disk. Reopen the session to inspect it.")
            handle.seek(0, os.SEEK_END)
            _sync(handle, payload)

    def apply(self, action: str, revision: int, snapshot=None, *, expected_line=None):
        if type(revision) is not int or revision != self.revision:
            raise ValueError("Labels changed. Reload before editing.")
        if revision >= MAX_REVISIONS:
            raise ValueError("History limit reached. Save the journal and start from a snapshot.")
        if action == "edit":
            rows = validate_labels(snapshot, self.source_id, self._by_seq)
            payload = _splice(self._labels, rows)
        elif action in ("undo", "redo"):
            stack = self._undo if action == "undo" else self._redo
            if not stack:
                raise ValueError("No change available in this direction.")
            ev = stack[-1]
            payload = {"target": ev["revision"]}
            before, after = ev["remove"], ev["insert"]
            if action == "undo":
                before, after = after, before
            at = ev["at"]
            if self._labels[at:at + len(before)] != before:
                raise ValueError("Inconsistent edit history.")
            rows = self._labels[:at] + after + self._labels[at + len(before):]
        else:
            raise ValueError("Unknown journal action.")
        event = _seal({"parent": self.head, "revision": revision + 1, "action": action, **payload})
        line = _pack(event)
        if expected_line is not None and line != expected_line:
            raise ValueError("Journal chain does not match the applied edit.")
        if len(line) > MAX_LINE or len(self._bytes) + len(line) > MAX_BYTES:
            raise ValueError("Journal size limit reached. Export before continuing.")
        if self.path is not None:
            self._append_file(line)
        self._bytes.extend(line)
        self._events.append(event)
        if action == "edit":
            self._undo.append(event)
            self._redo.clear()
        elif action == "undo":
            self._redo.append(self._undo.pop())
        else:
            self._undo.append(self._redo.pop())
        self._labels = rows
        self.head = event["sha256"]
        return {"revision": self.revision, "labels": self.labels}

    def _replay(self, line):
        if len(line) > MAX_LINE or not line.endswith(b"\n"):
            raise ValueError("Oversized or incomplete journal row.")
        try:
            event = json.loads(line.decode("utf-8"))
            action = event["action"]
            snapshot = None
            if action == "edit":
                at, remove, insert = event["at"], event["remove"], event["insert"]
                if (type(at) is not int or not 0 <= at <= len(self._labels)
                        or type(remove) is not list or type(insert) is not list
                        or self._labels[at:at+len(remove)] != remove):
                    raise ValueError("Invalid splice.")
                labels = self._labels[:at] + insert + self._labels[at+len(remove):]
                snapshot = {"schema": "kinet.labels/1", "source_id": self.source_id,
                            "labels": labels}
            # Re-encode and require the exact canonical bytes. This catches
            # duplicate fields, unknown metadata, bad hashes and wrong parents.
            self.apply(action, self.revision, snapshot, expected_line=line)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            raise ValueError(f"Invalid journal at revision {self.revision + 1}.") from None

    @classmethod
    def parse(cls, source_id, by_seq, raw: bytes, *, prefix=False, expect_head=None):
        if type(raw) is not bytes or len(raw) > MAX_BYTES:
            raise ValueError("Expected at most 8 MiB of journal data.")
        journal = cls(source_id, by_seq)
        if not raw.startswith(journal._bytes):
            raise ValueError("Invalid journal header or recording mismatch.")
        while len(journal._bytes) < len(raw):
            start = len(journal._bytes)
            end = raw.find(b"\n", start, start + MAX_LINE)
            try:
                if end < 0:
                    raise ValueError("Incomplete or oversized journal tail.")
                journal._replay(raw[start:end+1])
            except ValueError:
                if not prefix:
                    raise
                break
        if expect_head is not None and journal.head != expect_head:
            raise ValueError("Journal is missing changes or belongs to another history.")
        return journal

    @classmethod
    def open(cls, source_id, by_seq, path: Path, *, create=False, expect_head=None):
        path = _safe(path)
        if create:
            journal = cls(source_id, by_seq)
            # Create exclusively. A failed first write leaves a visibly invalid
            # file that can be inspected and never replaces an existing journal.
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
            with os.fdopen(os.open(path, flags, 0o600), "wb") as handle:
                _sync(handle, bytes(journal._bytes))
        else:
            with path.open("rb") as handle:
                raw = handle.read(MAX_BYTES + 1)
            journal = cls.parse(source_id, by_seq, raw, expect_head=expect_head)
        journal.path = path
        return journal
