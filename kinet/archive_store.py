"""Kinet archive storage primitives. Only the payload and receipts are authoritative."""

from __future__ import annotations

from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import struct
import tempfile
import threading
import zlib

from . import core

SCHEMA = "kinet.archive/1"
LOG = "receipts.jsonl"
DATA = "blocks.bin"
INDEX = "index.kix"
ROW_BYTES = 8192
BLOCK_BYTES = 256 * 1024
BLOCK_EVENTS = 1024
RUN_LIMIT = 4096
CATALOG_PAGE = 32
# run, sequence, received and capture ranges, stream mask, two receipt offsets.
ENTRY = struct.Struct(">64s64sQQQQBQQ")
MASK = {name: 1 << i for i, name in enumerate(sorted(core.UNITS))}
START = "0" * 64


def require(ok, reason: str):
    if not ok:
        raise ValueError(reason)


def directory(path, *, create=False) -> Path:
    root = Path(path)
    require(".." not in root.parts, "Use a direct archive path without parent traversal")
    root = root.absolute()
    for item in (*reversed(root.parents), root):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        require(not _linked(info), "Linked archive directories are unsupported")
    if create:
        root.mkdir(parents=True, exist_ok=False)
    require(root.is_dir(), "Expected an archive directory")
    return root


def _linked(info) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def regular(file: Path):
    info = file.lstat()
    require(not _linked(info) and stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
            "Expected a regular, unlinked archive file")
    return info


class _Codec(threading.local):
    """Keep the strict JSON scanner and canonical encoder private to each thread."""

    def __init__(self):
        self.reader = json.JSONDecoder(object_pairs_hook=core._unique,
                                       parse_constant=core._number, parse_float=core._number,
                                       parse_int=core._number)
        self.writer = json.JSONEncoder(sort_keys=True, allow_nan=False, separators=(",", ":"))


_codec = _Codec()


def encode(obj) -> bytes:
    try:
        return _codec.writer.encode(obj).encode("ascii")
    except (TypeError, RecursionError, UnicodeError, ValueError):
        raise ValueError("Unsupported JSON in archive") from None


def decode(raw: bytes) -> dict:
    require(0 < len(raw) <= ROW_BYTES, "Archive row exceeds 8 KiB or is empty")
    try:
        obj = _codec.reader.decode(raw.decode("utf-8"))
    except (RecursionError, ValueError):
        raise ValueError("Malformed archive JSON row") from None
    require(type(obj) is dict, "Archive rows must be objects")
    return obj


def checksum(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _digest(value) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(c in "0123456789abcdef" for c in value))


def sync(file):
    file.flush()
    os.fsync(file.fileno())


def write(file, data: bytes):
    if file.write(data) != len(data):
        raise OSError("Short archive write")


def file_digest(file, limit: int) -> str:
    file.seek(0)
    digest = hashlib.sha256()
    while limit:
        data = file.read(min(limit, BLOCK_BYTES))
        require(data, "Truncated archive data")
        digest.update(data)
        limit -= len(data)
    return digest.hexdigest()


def receipt(record: dict, previous: str) -> tuple[bytes, str]:
    body = {"prev": previous, "record": record}
    digest = checksum(encode(body))
    row = encode({**body, "digest": digest}) + b"\n"
    require(len(row) <= ROW_BYTES, "Oversized receipt")
    return row, digest


def read_receipt(file, previous=None) -> tuple[dict, bytes, str]:
    line = file.readline(ROW_BYTES + 1)
    require(line and line.endswith(b"\n"), "Missing archive seal or interrupted receipt")
    obj = decode(line)
    core._fields(obj, {"prev", "record", "digest"}, "receipt")
    record = obj["record"]
    require(type(record) is dict and isinstance(record.get("type"), str), "Malformed receipt")
    require(_digest(obj["prev"]) and (previous is None or obj["prev"] == previous),
            "Receipt chain mismatch")
    canonical, digest = receipt(record, obj["prev"])
    require(line == canonical, "Invalid receipt checksum or noncanonical receipt")
    return record, line, digest


def index_entry(record, begin_offset, block_offset) -> bytes:
    return ENTRY.pack(
        record["run_id"].encode("ascii"), record["seq"].encode("ascii"),
        *record["received"], *record["capture"],
        sum(MASK[s] for s in record["streams"]), begin_offset, block_offset,
    )


def check_begin(record: dict):
    core._fields(record, {"type", "run_id", "schema", "source", "streams", "ordered"}, "run")
    core._identifier(record["run_id"], "run_id")
    require(record["type"] == "begin" and record["schema"] == core.SCHEMA
            and record["source"] in ("import", "synthetic")
            and type(record["ordered"]) is bool, "Unsupported recording profile")
    core._check_metadata(record["streams"])


def check_block(record: dict, header: dict):
    core._fields(record, {"type", "run_id", "seq", "block", "offset", "raw", "stored",
                          "codec", "sha256", "events", "received", "capture", "streams",
                          "prior"}, "block")
    require(record["type"] == "block" and record["run_id"] == header["run_id"]
            and record["codec"] in ("raw", "zlib") and _digest(record["sha256"]),
            "Invalid block descriptor")
    core._identifier(record["seq"], "seq")
    core._integer(record["block"], "block", 1, RUN_LIMIT * core.MAX_EVENTS)
    core._integer(record["offset"], "offset", 0, 2**63 - 1)
    core._integer(record["events"], "events", 1, BLOCK_EVENTS)
    core._integer(record["raw"], "raw length", 1, BLOCK_BYTES)
    core._integer(record["stored"], "stored length", 1, BLOCK_BYTES)
    for field in ("received", "capture"):
        pair = record[field]
        require(isinstance(pair, list) and len(pair) == 2, "Invalid time range")
        low = core._integer(pair[0], "first tick", 0, core.MAX_DURATION_NS + core.MAX_LATENCY_NS)
        core._integer(pair[1], "last tick", low, core.MAX_DURATION_NS + core.MAX_LATENCY_NS)
    streams, prior = record["streams"], record["prior"]
    require(isinstance(streams, list) and streams and all(
        isinstance(k, str) and k in header["streams"] for k in streams)
        and streams == sorted(set(streams)), "Unsupported or repeated block stream")
    require(type(prior) is dict and prior.keys() <= header["streams"].keys(),
            "Invalid prior counters")
    for value in prior.values():
        core._integer(value, "prior packet number", 0, 2**32 - 1)


def unpack(data, record) -> bytes:
    data.seek(record["offset"])
    stored = data.read(record["stored"])
    require(len(stored) == record["stored"] and checksum(stored) == record["sha256"],
            "Truncated block or invalid payload checksum")
    return stored


def raw_bytes(stored: bytes, record: dict) -> bytes:
    size = record["raw"]
    if record["codec"] == "zlib":
        decoder = zlib.decompressobj()
        try:
            raw = decoder.decompress(stored, size + 1)
        except zlib.error:
            raise ValueError("Malformed compressed block") from None
        require(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail,
                "Overlong, incomplete or trailing compressed block data")
    else:
        raw = stored
    require(len(raw) == size, "Wrong decoded block length")
    return raw


class Canonical:
    """Incrementally hash the exact v1 serialization, including its terminal LF."""

    def __init__(self, header):
        self.digest = hashlib.sha256(b'{"events":[')
        self.suffix = b"]," + encode({k: header[k] for k in ("schema", "source", "streams")})[1:] + b"\n"
        self.size = len(b'{"events":[') + len(self.suffix)
        self.count = 0

    def feed(self, packet_bytes: bytes):
        self.size += len(packet_bytes) + bool(self.count)
        require(self.size <= core.MAX_TEXT_BYTES, "Recording exceeds the v1 byte budget")
        require(self.count < core.MAX_EVENTS, "Recording exceeds the v1 packet budget")
        if self.count:
            self.digest.update(b",")
        self.digest.update(packet_bytes)
        self.count += 1

    def result(self):
        copy = self.digest.copy()
        copy.update(self.suffix)
        return copy.hexdigest()


class Counters:
    """Per-sequence deduplication and monotone calibration checks, including late n."""

    def __init__(self, filename):
        self.db = sqlite3.connect(filename, isolation_level=None)
        # Disposable key store. Only the two archive files participate in recovery.
        self.db.executescript("""
            PRAGMA temp_store=MEMORY;
            PRAGMA cache_size=-2048;
            PRAGMA journal_mode=OFF;
            PRAGMA synchronous=OFF;
            CREATE TABLE keys(stream TEXT, n INTEGER, tick INTEGER, digest BLOB,
                              PRIMARY KEY(stream,n)) WITHOUT ROWID;
            BEGIN;
        """)
        self.reset()

    def close(self):
        self.db.close()

    def reset(self):
        self.db.execute("DELETE FROM keys")
        self.high = {}
        self.last = None

    def add(self, packet, tick: int, digest: bytes) -> bool:
        stream, n = packet["stream"], packet["n"]
        high = self.high.get(stream, -1)
        key = (stream, n)
        if n <= high:
            nxt = self.db.execute(
                "SELECT n,tick,digest FROM keys WHERE stream=? AND n>=? ORDER BY n LIMIT 1",
                key,
            ).fetchone()
            if nxt[0] == n:
                require(digest == nxt[2], "Conflicting retry for an existing packet number")
                return False
            require(tick < nxt[1], "Clock reversal before a higher packet number")
        order = core._arrival(packet)
        require(self.last is None or order > self.last, "Stream input must be in receipt order")
        prev = self.db.execute(
            "SELECT tick FROM keys WHERE stream=? AND n<? ORDER BY n DESC LIMIT 1", key,
        ).fetchone()
        require(prev is None or prev[0] < tick, "Clock reset or duplicate capture time")
        self.db.execute("INSERT INTO keys VALUES (?,?,?,?)", (stream, n, tick, digest))
        self.high[stream] = max(high, n)
        self.last = order
        return True


def summarize(rows, streams: dict) -> dict:
    """Rows contain (original ordinal, raw packet, canonical packet bytes)."""
    capture = [core._tick(p, streams[p["stream"]]) for _, p, _ in rows]
    return {
        "seq": rows[0][1]["seq"],
        "received": [rows[0][1]["received_ns"], rows[-1][1]["received_ns"]],
        "capture": [min(capture), max(capture)],
        "events": len(rows), "streams": sorted({p["stream"] for _, p, _ in rows}),
    }


def decode_block(stored, block, header) -> list:
    raw = raw_bytes(stored, block)
    require(raw.endswith(b"\n") and raw.count(b"\n") == block["events"],
            "Block event count mismatch")
    rows = []
    for line in raw.split(b"\n")[:-1]:
        pos, sep, payload = line.partition(b"\t")
        require(sep and pos.isdigit() and len(pos) <= 5 and len(line) < ROW_BYTES,
                "Malformed packet ordinal")
        number = core._integer(int(pos), "ordinal", 0, core.MAX_EVENTS - 1)
        packet = decode(payload)
        require(encode(packet) == payload and packet.get("seq") == block["seq"],
                "Noncanonical or mixed-sequence packet")
        rows.append((number, packet, payload))
    core.validate({**{k: header[k] for k in ("schema", "source", "streams")},
                   "events": [p for _, p, _ in rows]})
    require(all(block[k] == v for k, v in summarize(rows, header["streams"]).items()),
            "Incorrect block summary")
    return rows


class Ledger:
    """Common append-only commit path for a new recording and prefix recovery."""

    def __init__(self, root: Path, resources: ExitStack, indexed=True):
        self.log = resources.enter_context((root / LOG).open("xb"))
        self.data = resources.enter_context((root / DATA).open("xb"))
        self.index = resources.enter_context((root / INDEX).open("xb")) if indexed else None
        self.log_hash = hashlib.sha256()
        self.index_hash = hashlib.sha256()
        self.head = START
        self.events = self.runs = self.blocks = 0

    def put(self, record: dict, stored=None):
        kind = record["type"]
        row, head = receipt(record, self.head)
        if kind == "archive":
            self.codec = record["codec"]
        elif kind == "begin":
            self.begin_offset = self.log.tell()
            self.runs += 1
        elif kind == "block":
            require(record["offset"] == self.data.tell(), "Unexpected payload offset")
            write(self.data, stored)
            sync(self.data)
            entry = index_entry(record, self.begin_offset, self.log.tell())
            self.index_hash.update(entry)
            if self.index is not None:
                write(self.index, entry)
        write(self.log, row)
        sync(self.log)
        self.log_hash.update(row)
        self.head = head
        if kind == "block":
            self.events += record["events"]
            self.blocks += 1
        return {"receipt": head, "events": self.events, "blocks": self.blocks}

    def seal(self, recovery=None):
        require(self.events > 0, "Cannot seal an empty archive")
        if self.index is not None:
            sync(self.index)
        self.put({
            "type": "seal", "schema": SCHEMA, "codec": self.codec,
            "status": "sealed" if recovery is None else "recovered",
            "events": self.events, "runs": self.runs, "blocks": self.blocks,
            "payload_bytes": self.data.tell(),
            "ledger_sha256": self.log_hash.hexdigest(),
            "index_sha256": self.index_hash.hexdigest(), "recovery": recovery,
        })


def check_seal(record, size, log_digest):
    core._fields(record, {"type", "schema", "codec", "status", "events", "runs", "blocks",
                          "payload_bytes", "ledger_sha256", "index_sha256", "recovery"}, "seal")
    require(record["type"] == "seal" and record["schema"] == SCHEMA
            and record["codec"] in ("raw", "zlib")
            and record["status"] in ("sealed", "recovered")
            and _digest(record["index_sha256"])
            and record["ledger_sha256"] == log_digest,
            "Missing or invalid archive seal")
    core._integer(record["runs"], "runs", 1, RUN_LIMIT)
    core._integer(record["events"], "events", 1, RUN_LIMIT * core.MAX_EVENTS)
    core._integer(record["blocks"], "blocks", 1, record["events"])
    require(type(record["payload_bytes"]) is int and record["payload_bytes"] == size,
            "Payload size disagrees with archive seal")
    report = record["recovery"]
    if record["status"] == "sealed":
        require(report is None, "Unexpected recovery report")
    else:
        core._fields(report, {"source_status", "verified_receipt", "verified_events",
                              "ignored_payload_bytes", "unknown_tail", "reason"}, "recovery report")
        require(report["source_status"] in ("sealed", "incomplete", "recovered")
                and _digest(report["verified_receipt"]) and type(report["verified_events"]) is int
                and report["verified_events"] == record["events"]
                and type(report["unknown_tail"]) is bool and type(report["reason"]) is str,
                "Bad recovery report")
        core._integer(report["ignored_payload_bytes"], "unused bytes", 0, 2**63 - 1)


def index_state(file: Path, seal: dict) -> str:
    try:
        if regular(file).st_size != seal["blocks"] * ENTRY.size:
            return "invalid"
        with file.open("rb") as stream:
            return "verified" if file_digest(stream, seal["blocks"] * ENTRY.size) == seal["index_sha256"] else "invalid"
    except FileNotFoundError:
        return "missing"
    except (OSError, ValueError):
        return "invalid"


class Audit:
    """Read the receipt chain, optionally verifying bodies without loading a collection."""

    def __init__(self, root, *, deep=False, run_id=None, offset=0, limit=CATALOG_PAGE):
        self.root = root
        self.size = regular(root / DATA).st_size
        regular(root / LOG)
        self.deep = deep
        self.target = run_id
        self.page = range(offset, offset + limit)
        self.events = self.blocks = self.runs = self.committed = self.sealed_runs = 0
        self.codec = self.header = self.seal = self.current = None
        self.catalog = []
        self.run_ids = set()
        self.head = START
        self.index_hash = hashlib.sha256()
        self.log_hash = hashlib.sha256()
        self.unordered = {}

    def _begin(self, header, pos):
        check_begin(header)
        name = header["run_id"]
        require(self.header is None and name not in self.run_ids and self.runs < RUN_LIMIT,
                "Nested, repeated or excessive archive runs")
        self.header = header
        self.begin_offset = pos
        self.run_ids.add(name)
        self.verify = self.deep or self.target == name
        self.last_seq = None
        self.canonical = Canonical(header)
        self.current = {
            "run_id": name, "events": 0, "blocks": 0, "sealed": False, "source_id": None,
            "source": header["source"], "sequences": [], "retries": 0,
        }
        if self.runs in self.page or self.target == name:
            self.catalog.append(self.current)
        self.runs += 1

    def _block(self, block, pos, data, keys):
        require(self.header is not None, "Block outside a run")
        check_block(block, self.header)
        count = self.current["events"] + block["events"]
        require(count <= core.MAX_EVENTS and block["block"] == self.blocks + 1
                and block["offset"] == self.committed
                and block["offset"] + block["stored"] <= self.size
                and (block["codec"] == "raw" or self.codec == "zlib"),
                "Inconsistent, missing or truncated block")
        seq = block["seq"]
        seqs = self.current["sequences"]
        new_seq = seq != self.last_seq
        if new_seq:
            require((self.last_seq is None or self.last_seq < seq)
                    and len(seqs) < core.MAX_SEQUENCES, "Invalid sequence order or count")
        else:
            require(block["received"][0] >= seqs[-1]["max_received_ns"], "Arrival order violation")
        stored, rows = None, None
        if self.verify:
            stored = unpack(data, block)
            rows = decode_block(stored, block, self.header)
            if new_seq:
                keys.reset()
            require(block["prior"] == keys.high, "Block counter history mismatch")
            for ordinal, packet, raw in rows:
                tick = core._tick(packet, self.header["streams"][packet["stream"]])
                require(keys.add(packet, tick, hashlib.sha256(raw).digest()),
                        "Unexpected duplicate stored packet")
                if self.header["ordered"]:
                    require(ordinal == self.canonical.count, "Invalid input ordinal")
                else:
                    require(ordinal not in self.unordered, "Duplicate input ordinal")
                    self.unordered[ordinal] = raw
                self.canonical.feed(raw)
        if new_seq:
            seqs.append({"seq": seq, "events": 0, "max_received_ns": 0, "max_capture_ns": 0})
            self.last_seq = seq
        summary = seqs[-1]
        summary["events"] += block["events"]
        summary["max_received_ns"] = block["received"][1]
        summary["max_capture_ns"] = max(summary["max_capture_ns"], block["capture"][1])
        self.current["events"] = count
        self.current["blocks"] += 1
        self.blocks += 1
        self.events += block["events"]
        self.committed += block["stored"]
        entry = index_entry(block, self.begin_offset, pos)
        self.index_hash.update(entry)
        return stored, rows, entry

    def _end(self, record):
        core._fields(record, {"type", "run_id", "events", "blocks", "source_id", "retries"}, "end")
        require(self.header is not None and record["run_id"] == self.header["run_id"]
                and self.current["events"] > 0 and _digest(record["source_id"]),
                "Invalid or empty run end")
        for key in ("events", "blocks"):
            require(type(record[key]) is int and record[key] == self.current[key],
                    "Run totals mismatch")
        core._integer(record["retries"], "retries", 0, 2**63 - 1)
        if self.verify:
            if self.unordered:
                self.canonical = Canonical(self.header)
                for idx in range(record["events"]):
                    require(idx in self.unordered, "Missing input ordinal")
                    self.canonical.feed(self.unordered[idx])
                self.unordered.clear()
            require(self.canonical.result() == record["source_id"], "Recording digest mismatch")
        self.current.update(sealed=True, source_id=record["source_id"], retries=record["retries"])
        self.sealed_runs += 1
        self.header = None

    def scan(self):
        with ExitStack() as resources:
            log = resources.enter_context((self.root / LOG).open("rb"))
            data = resources.enter_context((self.root / DATA).open("rb"))
            keys = None
            if self.deep or self.target is not None:
                keys = Counters(":memory:")
                resources.callback(keys.close)
            while True:
                pos = log.tell()
                record, line, head = read_receipt(log, self.head)
                kind = record["type"]
                stored = rows = entry = None
                if not pos:
                    core._fields(record, {"type", "schema", "codec"}, "archive")
                    require(kind == "archive" and record["schema"] == SCHEMA
                            and record["codec"] in ("raw", "zlib"), "Unknown archive format")
                    self.codec = record["codec"]
                elif kind == "begin":
                    self._begin(record, pos)
                elif kind == "block":
                    stored, rows, entry = self._block(record, pos, data, keys)
                elif kind == "end":
                    self._end(record)
                elif kind == "seal":
                    check_seal(record, self.size, self.log_hash.hexdigest())
                    if record["status"] == "recovered":
                        report = record["recovery"]
                        require(report["verified_receipt"] == self.head
                                and report["unknown_tail"] == (report["source_status"] != "sealed"),
                                "Recovery report disagrees with receipt chain")
                    require(not log.read(1) and self.committed == self.size
                            and (self.header is None or record["status"] == "recovered")
                            and record["codec"] == self.codec and record["runs"] == self.runs
                            and record["blocks"] == self.blocks and record["events"] == self.events
                            and record["index_sha256"] == self.index_hash.hexdigest(),
                            "Archive totals or index projection mismatch")
                    self.seal = record
                    return
                else:
                    raise ValueError("Unknown or misplaced receipt type")
                self.log_hash.update(line)
                self.head = head
                yield record, stored, rows, entry

    def summary(self, reason=None):
        seal = self.seal
        return {
            "schema": SCHEMA, "codec": self.codec, "events": self.events,
            "runs": self.runs, "sealed_runs": self.sealed_runs, "blocks": self.blocks,
            "payload_bytes": self.committed, "catalog": self.catalog,
            "status": seal["status"] if seal else "incomplete",
            "recovery": seal["recovery"] if seal else None,
            "index": index_state(self.root / INDEX, seal) if seal else "unverified",
            "issue": reason,
        }


def last_seal(log, payload_size):
    end = log.seek(0, os.SEEK_END)
    log.seek(max(0, end - ROW_BYTES - 1))
    tail = log.read(ROW_BYTES + 1)
    pos = end - len(tail) + tail.rfind(b"\n", 0, -1) + 1
    log.seek(pos)
    record, _, _ = read_receipt(log)
    check_seal(record, payload_size, file_digest(log, pos))
    return record


def candidates(index, log, name, seq, start, end, stream, clock):
    """Seek into the verified ledger using a digest-bound sparse block directory."""
    key = name.encode("ascii")
    sequence = seq.encode("ascii")
    found_run = found_seq = False
    header = None
    index.seek(0)
    while line := index.read(ENTRY.size):
        require(len(line) == ENTRY.size, "Index changed during read")
        run, topic, r0, r1, t0, t1, mask, run_pos, block_pos = ENTRY.unpack(line)
        if run.rstrip(b"\0") != key:
            continue
        found_run = True
        if topic.rstrip(b"\0") != sequence:
            continue
        found_seq = True
        first, last = (r0, r1) if clock == "received" else (t0, t1)
        if first >= end or last < start or (stream is not None and not (mask & MASK[stream])):
            continue
        if header is None:
            log.seek(run_pos)
            header, _, _ = read_receipt(log)
            check_begin(header)
            require(header["run_id"] == name, "Index pointed to the wrong run")
        log.seek(block_pos)
        block, _, _ = read_receipt(log)
        check_block(block, header)
        require(line == index_entry(block, run_pos, block_pos), "Index disagrees with receipt")
        yield header, block
    require(found_run and found_seq, "Unknown archive run or sequence")
