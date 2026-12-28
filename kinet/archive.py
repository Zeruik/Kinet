"""Offline, append-only archives of Kinet/1 recordings. See docs/ARCHIVE.md."""

from __future__ import annotations

from contextlib import ExitStack, closing
from functools import wraps
import hashlib
import itertools
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import zlib

from . import archive_store as store
from . import core
from .archive_store import SCHEMA, require


def _operation(method):
    """No successful seal after an input or I/O failure, even if caught by the caller."""
    @wraps(method)
    def guarded(self, *args, **kwargs):
        require(self.active, "Use a fresh archive writer context after a failure")
        try:
            return method(self, *args, **kwargs)
        except sqlite3.Error:
            self.active = False
            raise OSError("Temporary archive key store failed") from None
        except BaseException:
            self.active = False
            raise
    return guarded


class Writer:
    """Single-writer context. Explicitly end every run. Keep flush receipts externally."""

    def __init__(self, path: Path, *, codec="zlib", indexed=True):
        require(codec in ("raw", "zlib") and type(indexed) is bool, "Use raw or zlib")
        self.path = Path(path)
        self.codec = codec
        self.indexed = indexed
        self._offline_limit = None
        self.active = False
        self.header = None
        self._names = set()
        self._resources = ExitStack()

    def __enter__(self):
        require(not self.active, "Writer already active")
        root = store.directory(self.path, create=True)
        try:
            self.ledger = store.Ledger(root, self._resources, self.indexed)
            cache = root / "pending.sqlite"
            self._resources.callback(cache.unlink, missing_ok=True)
            self._keys = store.Counters(cache)
            self._resources.callback(self._keys.close)
            self.ledger.put({"type": "archive", "codec": self.codec, "schema": SCHEMA})
        except BaseException as exc:
            self._resources.close()
            if isinstance(exc, sqlite3.Error):
                raise OSError("Cannot open temporary archive key store") from None
            raise
        self.active = True
        return self

    def __exit__(self, kind, exc, traceback):
        try:
            if exc is None:
                require(self.active, "Archive interrupted by a prior operation failure")
                require(self.header is None, "Missing explicit run end. Recover the confirmed prefix")
                self.ledger.seal()
        finally:
            self.active = False
            self._resources.close()

    @_operation
    def begin(self, run_id: str, source: str, streams: dict):
        """Declare the immutable metadata for one run before appending packets."""
        self._begin(run_id, source, streams, ordered=True)

    def _begin(self, run_id, source, streams, *, ordered):
        header = {"type": "begin", "run_id": run_id, "source": source, "streams": streams,
                  "schema": core.SCHEMA, "ordered": ordered}
        store.check_begin(header)
        require(self.header is None and run_id not in self._names, "Repeated or nested run")
        require(len(self._names) < store.RUN_LIMIT, "Too many archive runs")
        self.header = store.decode(store.encode(header))
        self._names.add(run_id)
        self._canonical = store.Canonical(self.header)
        self._rows = []
        self._lines = bytearray()
        self._sequence = None
        self._sequences = self._blocks = self._retries = 0
        self.ledger.put(self.header)

    @_operation
    def append(self, packet: dict) -> bool:
        """Queue one raw v1 packet in receipt order. False means an identical retry."""
        require(self.header is not None, "Declare a run before appending")
        core.validate({"schema": core.SCHEMA, "source": self.header["source"],
                       "streams": self.header["streams"], "events": [packet]})
        return self._append(self._canonical.count, packet)

    def _append(self, ordinal, packet):
        raw = store.encode(packet)
        line = str(ordinal).encode("ascii") + b"\t" + raw + b"\n"
        require(len(line) <= store.ROW_BYTES, "Packet exceeds 8 KiB")
        seq = packet["seq"]
        if self._sequence != seq:
            require(self._sequence is None or self._sequence < seq, "Sequences must be in order")
            require(self._sequences < core.MAX_SEQUENCES, "Too many sequences")
            self.flush()
            self._keys.reset()
            self._sequence = seq
            self._sequences += 1
        if self._rows and (len(self._lines) + len(line) > store.BLOCK_BYTES
                           or len(self._rows) >= (self._offline_limit or store.BLOCK_EVENTS)
                           or (self._offline_limit is None
                               and time.monotonic() - self._since >= 0.25)):
            self.flush()
        if not self._rows:
            self._prior = self._keys.high.copy()
            if self._offline_limit is None:
                self._since = time.monotonic()
        tick = core._tick(packet, self.header["streams"][packet["stream"]])
        if not self._keys.add(packet, tick, hashlib.sha256(raw).digest()):
            self._retries += 1
            return False
        self._canonical.feed(raw)
        self._lines.extend(line)
        # Snapshot the validated scalar payload. Callers may reuse their input buffers.
        saved = {**packet, "values": packet["values"].copy(), "flags": packet["flags"].copy()}
        self._rows.append((ordinal, saved, raw))
        return True

    @_operation
    def flush(self) -> dict:
        """Sync a whole block and its receipt. Return cumulative confirmed counts."""
        require(self.header is not None, "No active run")
        log = self.ledger
        if not self._rows:
            return {"receipt": log.head, "events": log.events, "blocks": log.blocks}
        stored, codec = self._lines, "raw"
        if self.codec == "zlib":
            candidate = zlib.compress(stored, level=1)
            if len(candidate) < len(stored):
                stored, codec = candidate, "zlib"
        block = {
            "type": "block", "run_id": self.header["run_id"], "block": log.blocks + 1,
            "offset": log.data.tell(), "codec": codec, "sha256": store.checksum(stored),
            "raw": len(self._lines), "stored": len(stored), "prior": self._prior,
            **store.summarize(self._rows, self.header["streams"]),
        }
        result = log.put(block, stored)
        self._rows.clear()
        self._lines.clear()
        self._blocks += 1
        return result

    @_operation
    def end(self) -> dict:
        """Confirm the last block, canonical recording digest and run totals."""
        return self._end(self._canonical.result() if self.header is not None else None)

    def _end(self, source_id):
        require(self.header is not None and self._canonical.count, "Expected a nonempty run")
        self.flush()
        result = self.ledger.put({
            "type": "end", "run_id": self.header["run_id"], "events": self._canonical.count,
            "blocks": self._blocks, "source_id": source_id, "retries": self._retries,
        })
        self.header = None
        return {**result, "source_id": source_id, "retries": self._retries}

    @_operation
    def add_run(self, run_id: str, recording: dict):
        """Bounded import. Keep original row ordinals even for unsorted v1 data."""
        source_id = store.checksum(core.dumps(recording).encode("utf-8"))
        packets = recording["events"]
        ordered = all(core._arrival(a) < core._arrival(b) for a, b in itertools.pairwise(packets))
        self._begin(run_id, recording["source"], recording["streams"], ordered=ordered)
        items = enumerate(packets)
        if not ordered:
            items = sorted(items, key=lambda item: core._arrival(item[1]))
        for ordinal, packet in items:
            self._append(ordinal, packet)
        if ordered:
            require(source_id == self._canonical.result(), "Recording changed during ingestion")
        return self._end(source_id)


def create(path: Path, recordings, *, codec="zlib", indexed=True, block_events=None) -> dict:
    """Pack recordings. An explicit event cap replaces timed flush for offline imports only."""
    if block_events is not None:
        core._integer(block_events, "offline block events", 1, store.BLOCK_EVENTS)
    with Writer(path, codec=codec, indexed=indexed) as writer:
        writer._offline_limit = block_events
        for name, recording in recordings:
            writer.add_run(name, recording)
            del recording
    return inspect(path)


def ndjson(run_id: str, recording: dict):
    """Yield UTF-8 rows for a receipt-ordered v1 input. Reject lossy implicit reordering."""
    core.validate(recording)
    packets = recording["events"]
    require(all(core._arrival(a) < core._arrival(b) for a, b in itertools.pairwise(packets)),
            "Use create() for unordered v1 input")
    header = {k: recording[k] for k in ("schema", "source", "streams")}
    core._identifier(run_id, "run_id")
    yield store.encode({"kind": "begin", "run_id": run_id, **header}) + b"\n"
    for packet in packets:
        yield store.encode(packet) + b"\n"
    yield b'{"kind":"end"}\n'


def ingest(path: Path, source, *, codec="zlib", indexed=True, on_checkpoint=None) -> dict:
    """Ingest framed runs. Opt in to checkpoint controls with a synchronous callback."""
    require(on_checkpoint is None or callable(on_checkpoint), "Expected a checkpoint callback")
    last_ack = None
    require(callable(getattr(source, "readline", None)), "Expected a binary NDJSON stream")
    with Writer(path, codec=codec, indexed=indexed) as writer:
        while True:
            line = source.readline(store.ROW_BYTES + 1)
            require(isinstance(line, bytes), "Use a binary stream")
            if not line:
                break
            obj = store.decode(line)
            if obj.get("kind") == "begin":
                core._fields(obj, {"kind", "schema", "run_id", "source", "streams"}, "stream header")
                require(obj["schema"] == core.SCHEMA, "Unknown packet schema")
                writer.begin(obj["run_id"], obj["source"], obj["streams"])
            elif obj.get("kind") == "checkpoint":
                core._fields(obj, {"kind", "schema", "id"}, "checkpoint")
                require(on_checkpoint is not None and obj["schema"] == "kinet.checkpoint/1",
                        "Checkpoint requires kinet.checkpoint/1 and a receipt consumer")
                ident = core._integer(obj["id"], "checkpoint id", 1, 2**53 - 1)
                require(writer.header and writer._canonical.count, "Checkpoint needs an active nonempty run")
                if last_ack and ident <= last_ack["id"]:
                    require(ident == last_ack["id"] and writer.header["run_id"] == last_ack["run_id"]
                            and writer._canonical.count == last_ack["run_events"]
                            and writer.ledger.head == last_ack["receipt"],
                            "Stale checkpoint or changed prefix. Use a new checkpoint id")
                else:
                    last_ack = {**writer.flush(), "schema": "kinet.receipt/1", "id": ident,
                                "run_id": writer.header["run_id"], "run_events": writer._canonical.count}
                on_checkpoint(last_ack.copy())
            elif obj.get("kind") == "end":
                core._fields(obj, {"kind"}, "stream end")
                writer.end()
            else:
                writer.append(obj)
    return inspect(path)


def inspect(path: Path, *, deep=False, offset=0, limit=store.CATALOG_PAGE) -> dict:
    """Inspect receipts. In deep mode verify every block and fail on any corruption."""
    core._integer(offset, "offset", 0, store.RUN_LIMIT)
    core._integer(limit, "limit", 1, store.CATALOG_PAGE)
    require(type(deep) is bool, "Invalid verification mode")
    scan = store.Audit(store.directory(path), deep=deep, offset=offset, limit=limit)
    try:
        for _ in scan.scan():
            pass
    except ValueError as exc:
        if deep:
            raise
        return scan.summary(str(exc))
    return scan.summary()


def run_info(path: Path, run_id: str) -> dict:
    """Return one run's metadata independently of catalog pagination."""
    core._identifier(run_id, "run_id")
    scan = store.Audit(store.directory(path), run_id=run_id, limit=0)
    for _ in scan.scan():
        pass
    require(scan.catalog, "Unknown archive run")
    return scan.catalog[0]


def _selected(root, run_id):
    scan = store.Audit(root, run_id=run_id, limit=0)
    header, items = None, []
    for record, _, rows, _ in scan.scan():
        if record.get("run_id") == run_id:
            if record["type"] == "begin":
                header = {k: record[k] for k in ("schema", "source", "streams")}
            if rows:
                items.extend((ordinal, packet) for ordinal, packet, _ in rows)
    require(header is not None and items, "Unknown or empty archive run")
    return header, items, scan.catalog[0]


def read(path: Path, run_id: str) -> dict:
    """Return a single, sealed v1 recording in its original order."""
    core._identifier(run_id, "run_id")
    header, items, summary = _selected(store.directory(path), run_id)
    require(summary["sealed"], "Run has no end receipt. Query its recovered prefix instead")
    recording = {**header, "events": [packet for _, packet in sorted(items)]}
    require(store.checksum(core.dumps(recording).encode()) == summary["source_id"],
            "Round-trip digest mismatch")
    return recording


def _events(block, stored, header):
    high = block["prior"].copy()
    for _, packet, _ in store.decode_block(stored, block, header):
        stream = packet["stream"]
        meta = header["streams"][stream]
        n, previous = packet["n"], high.get(stream, -1)
        flags = packet["flags"].copy()
        if n < previous:
            flags.append("late")
        elif n > previous + 1:
            flags.append("gap")
        high[stream] = max(n, previous)
        yield {
            **meta, **packet, "flags": flags, "t_ns": core._tick(packet, meta),
            "units": meta["units"].copy(),
        }


def _sequential(root, run_id, seq, clock):
    header, items, _ = _selected(root, run_id)
    raw = [packet for _, packet in items if packet["seq"] == seq]
    require(raw, "Unknown archive sequence")
    events = core.events({**header, "events": raw})
    if clock == "received":
        events.sort(key=core._arrival)
    return events


def _lookup(root, run_id, seq, start, end, stream, clock, indexed):
    if indexed:
        size = store.regular(root / store.DATA).st_size
        store.regular(root / store.LOG)
        with ExitStack() as files:
            log = files.enter_context((root / store.LOG).open("rb"))
            seal = store.last_seal(log, size)
            try:
                file = root / store.INDEX
                require(store.regular(file).st_size == seal["blocks"] * store.ENTRY.size,
                        "Wrong index size")
                index = files.enter_context(file.open("rb"))
                require(store.file_digest(index, seal["blocks"] * store.ENTRY.size)
                        == seal["index_sha256"], "Index digest mismatch")
            except (OSError, ValueError):
                pass  # A damaged cache cannot suppress data. Scan the authoritative run.
            else:
                data = files.enter_context((root / store.DATA).open("rb"))
                matches = store.candidates(index, log, run_id, seq, start, end, stream, clock)
                for header, block in matches:
                    yield from _events(block, store.unpack(data, block), header)
                return
    yield from _sequential(root, run_id, seq, clock)


def query(path: Path, run_id: str, seq: str, start_ns: int, end_ns: int, *,
          stream=None, clock="received", indexed=True):
    """Yield normalized events in [start_ns, end_ns), ordered by the chosen clock."""
    core._identifier(run_id, "run_id")
    core._identifier(seq, "seq")
    core._integer(start_ns, "start_ns", 0, 2**63 - 1)
    core._integer(end_ns, "end_ns", start_ns, 2**63 - 1)
    require(stream is None or (isinstance(stream, str) and stream in core.UNITS), "Unknown stream")
    require(clock in ("capture", "received") and type(indexed) is bool, "Invalid archive query")
    root = store.directory(path)
    field = "t_ns" if clock == "capture" else "received_ns"
    rows = _lookup(root, run_id, seq, start_ns, end_ns, stream, clock, indexed)
    selected = (p for p in rows if start_ns <= p[field] < end_ns
                and (stream is None or p["stream"] == stream))
    with closing(rows):
        if clock == "capture":
            # Reception order may differ across blocks. This materializes at most one v1 sequence.
            yield from sorted(selected, key=lambda p: (p[field], p["stream"], p["n"]))
        else:
            yield from selected


def replay_window(path: Path, run_id: str, seq: str, start_ns: int, end_ns: int, *,
                  as_of_ns: int, stream=None, speed=0, cancel=None, indexed=True):
    """Replay [start, end) captures visible by as_of_ns, in received order.

    Kinet/1 assumes reception is predictor visibility. No data is imputed.
    The first matching arrival plays immediately. Set a threading.Event to
    interrupt positive-speed waits. Close the iterator when leaving early.
    """
    core._integer(start_ns, "start_ns", 0, 2**63 - 1)
    core._integer(end_ns, "end_ns", start_ns, 2**63 - 1)
    core._integer(as_of_ns, "as_of_ns", 0, 2**63 - 1)
    # Kinet/1 validation guarantees capture <= arrival <= capture + MAX_LATENCY_NS.
    stop = min(as_of_ns + 1, end_ns + core.MAX_LATENCY_NS, 2**63 - 1)
    rows = query(path, run_id, seq, start_ns, max(start_ns, stop),
                 stream=stream, clock="received", indexed=indexed)

    def selected():
        for packet in rows:
            if cancel is not None and cancel.is_set():
                return
            if start_ns <= packet["t_ns"] < end_ns:
                yield packet

    with closing(rows):
        yield from core.replay(selected(), speed, timeline="received", cancel=cancel)


class DeliveryGate:
    """Single-consumer, in-memory sequence of complete visibility cutoffs.

    The producer supplies (visibility_ns, raw Kinet/1 packet) pairs. Unknown
    timestamps carry no evidence. This interface never opens an archive.
    """

    def __init__(self, run_id, seq, predictor, streams):
        self._run = core._identifier(run_id, "run_id")
        self._seq = core._identifier(seq, "seq")
        self._predictor = core._identifier(predictor, "predictor")
        core._check_metadata(streams)
        self._streams = store.decode(store.encode(streams))
        self._seen = {}
        self._order = {s: [] for s in streams}
        self._high = {}
        self._cut = -1

    @property
    def watermark(self):
        return None if self._cut < 0 else self._cut

    def advance(self, as_of_ns, deliveries):
        """Validate then commit one complete cutoff. Return fresh events only."""
        from bisect import bisect_left

        core._integer(as_of_ns, "as_of_ns", max(0, self._cut), core._SAFE_INT)
        require(type(deliveries) is list and len(deliveries) <= core.MAX_EVENTS,
                "Expected a bounded list of deliveries")
        staged = {}
        ready = []
        for visible, packet in deliveries:
            if visible is None:
                continue
            core._integer(visible, "predictor_visible_ns", 0, as_of_ns)
            core.validate(dict(schema=core.SCHEMA, source="import",
                               streams=self._streams, events=[packet]))
            require(packet["seq"] == self._seq, "Wrong sequence")
            require(visible >= packet["received_ns"], "Delivery before reception")
            s, n = key = packet["stream"], packet["n"]
            identity = visible, store.checksum(store.encode(packet))
            previous = self._seen.get(key, staged.get(key))
            if previous is not None:
                require(previous == identity, "Conflicting delivery retry")
                continue
            require(visible > self._cut, "New delivery behind a completed cutoff")
            require(len(self._seen) + len(staged) < core.MAX_EVENTS, "Start a new sequence")
            staged[key] = identity
            meta = self._streams[s]
            ready.append({**meta, **packet, "run_id": self._run, "predictor": self._predictor,
                          "predictor_visible_ns": visible, "t_ns": core._tick(packet, meta),
                          "flags": packet["flags"].copy(), "units": meta["units"].copy(),
                          "values": packet["values"].copy()})

        # Keep only counters, capture ticks and retry digests between batches.
        # Validate neighbours in both directions even if the stream was reordered.
        additions = {}
        for p in ready:
            additions.setdefault(p["stream"], []).append((p["n"], p["t_ns"]))
        updates = {}
        for s, incoming in additions.items():
            history = self._order[s]
            incoming.sort()
            prior = -1
            for n, tick in incoming:
                pos = bisect_left(history, (n,))
                require(tick > prior and (not pos or history[pos-1][1] < tick)
                        and (pos == len(history) or tick < history[pos][1]),
                        "Clock reset or duplicate capture. Start a new sequence")
                prior = tick
            if history and incoming[0] < history[-1]:
                updates[s] = sorted(history + incoming)
        high = self._high.copy()
        _delivery_order(ready, high)
        for s, incoming in additions.items():
            if s in updates:
                self._order[s] = updates[s]
            else:
                self._order[s].extend(incoming)
        self._seen.update(staged)
        self._high = high
        self._cut = as_of_ns
        return ready


def _delivery_order(ready, high):
    ready.sort(key=lambda p: (p["predictor_visible_ns"], p["received_ns"], p["stream"], p["n"]))
    for packet in ready:
        s, n = packet["stream"], packet["n"]
        prev = high.get(s, -1)
        if n < prev:
            packet["flags"].append("late")
        elif n > prev + 1:
            packet["flags"].append("gap")
        high[s] = max(prev, n)


def _deliveries(queue, run_id, seq, predictor):
    core._fields(queue, {"schema", "source_id", "run_id", "seq", "predictor", "deliveries"},
                 "predictor queue")
    require(queue["schema"] == "kinet.visibility/1" and store._digest(queue["source_id"]),
            "Expected kinet.visibility/1 and a recording digest")
    for key, expected in (("run_id", run_id), ("seq", seq), ("predictor", predictor)):
        require(queue[key] == core._identifier(expected, key), "Wrong queue " + key)
    rows = queue["deliveries"]
    require(type(rows) is list and len(rows) <= core.MAX_EVENTS, "Invalid queue size")
    mapping = {}
    for row in rows:
        core._fields(row, {"stream", "n", "predictor_visible_ns"}, "delivery")
        stream = row["stream"]
        require(type(stream) is str and stream in core.UNITS, "Unknown delivery stream")
        key = stream, core._integer(row["n"], "n", 0, 2**32 - 1)
        visible = row["predictor_visible_ns"]
        if visible is not None:
            core._integer(visible, "predictor_visible_ns", 0, core._SAFE_INT)
        require(key not in mapping or mapping[key] == visible, "Conflicting delivery retry")
        mapping[key] = visible
    return mapping


def visibility_queue(path, run_id, seq, predictor, deliveries):
    """Validate a finite delivery log offline against one sealed Kinet/1 recording."""
    info = run_info(path, run_id)
    require(info["sealed"], "Queue binding needs a sealed run")
    queue = dict(schema="kinet.visibility/1", source_id=info["source_id"], run_id=run_id,
                 seq=seq, predictor=predictor, deliveries=deliveries)
    mapping = _deliveries(queue, run_id, seq, predictor)
    pending = mapping.copy()
    for p in query(path, run_id, seq, 0, 2**63 - 1):
        visible = pending.pop((p["stream"], p["n"]), None)
        require(visible is None or visible >= p["received_ns"], "Delivery before reception")
    require(not pending, "Unknown delivery key")
    queue["deliveries"] = [dict(stream=s, n=n, predictor_visible_ns=t)
                           for (s, n), t in sorted(mapping.items())]
    return queue


def replay_predictor(path, run_id, seq, start_ns, end_ns, *, predictor, queue, as_of_ns,
                     speed=0, cancel=None, indexed=True, after_ns=None):
    """Emit only explicitly delivered samples. No reception-time fallback or imputation."""
    core._integer(start_ns, "start_ns", 0, 2**63 - 1)
    core._integer(end_ns, "end_ns", start_ns, 2**63 - 1)
    core._integer(as_of_ns, "as_of_ns", 0, 2**63 - 1)
    if cancel is not None and cancel.is_set():
        return
    if after_ns is not None:
        core._integer(after_ns, "after_ns", 0, as_of_ns)
    times = _deliveries(queue, run_id, seq, predictor)
    # Bind against the verified ledger without decoding the whole run for each replay.
    scan = store.Audit(store.directory(path), limit=0)
    source = None
    for rec, _, _, _ in scan.scan():
        if cancel is not None and cancel.is_set():
            return
        if rec["type"] == "end" and rec["run_id"] == run_id:
            source = rec["source_id"]
    require(source == queue["source_id"], "Queue does not match a sealed recording")
    pending = {k: t for k, t in times.items() if t is not None and t <= as_of_ns}
    ready = []
    rows = query(path, run_id, seq, 0, min(as_of_ns + 1, 2**63 - 1), indexed=indexed)
    with closing(rows):
        for p in rows:
            if cancel is not None and cancel.is_set():
                return
            visible = pending.pop((p["stream"], p["n"]), None)
            if visible is None:
                continue
            require(visible >= p["received_ns"], "Delivery before reception")
            # Arrival gap/late flags may describe packets still hidden from this consumer.
            p["flags"] = [f for f in p["flags"] if f not in ("gap", "late")]
            p.update(predictor_visible_ns=visible, predictor=predictor, run_id=run_id)
            ready.append(p)
    require(not pending, "Missing or premature delivery")
    _delivery_order(ready, {})

    def selected():
        for packet in ready:
            if cancel is not None and cancel.is_set():
                return
            if (start_ns <= packet["t_ns"] < end_ns
                    and (after_ns is None or packet["predictor_visible_ns"] > after_ns)):
                yield packet

    yield from core.replay(selected(), speed, timeline="predictor", cancel=cancel)


def verify_receipt(path: Path, ack: dict) -> dict:
    """Match a saved block prefix, then finish validating the entire archive.

    The caller owns the transport ID. Only ledger data is verified here.
    """
    core._fields(ack, {"schema", "id", "run_id", "receipt", "blocks", "events", "run_events"},
                 "checkpoint receipt")
    require(ack["schema"] == "kinet.receipt/1" and store._digest(ack["receipt"]),
            "Expected kinet.receipt/1 with a SHA-256 digest")
    core._identifier(ack["run_id"], "run_id")
    core._integer(ack["id"], "checkpoint id", 1, 2**53 - 1)
    for field in ("blocks", "events", "run_events"):
        core._integer(ack[field], field, 1, core.MAX_EVENTS * store.RUN_LIMIT)
    scan = store.Audit(store.directory(path), deep=True, run_id=ack["run_id"], limit=0)
    matched = False
    for record, _, _, _ in scan.scan():
        if record["type"] == "block" and scan.head == ack["receipt"]:
            matched = (record["run_id"] == ack["run_id"] and scan.blocks == ack["blocks"]
                       and scan.events == ack["events"] and scan.current["events"] == ack["run_events"])
    require(matched, "Receipt does not match this verified archive prefix")
    run = scan.catalog[0]
    return {"schema": "kinet.reconciliation/1", "run_id": run["run_id"],
            "receipt": ack["receipt"], "confirmed_run_events": ack["run_events"],
            "verified_run_events": run["events"], "run_sealed": run["sealed"],
            "additional_run_events": run["events"] - ack["run_events"],
            "status": scan.seal["status"], "events": scan.events}


def recover(path: Path, output: Path) -> dict:
    """Verify and copy only the contiguous confirmed prefix to a new archive."""
    root = store.directory(path)
    require(not Path(output).absolute().is_relative_to(root), "Keep recovery outside the source")
    if Path(output).exists() or Path(output).is_symlink():
        raise FileExistsError("Recovery needs a new directory")
    scan = store.Audit(root, deep=True)
    reason = ""
    with ExitStack() as resources:
        frames = resources.enter_context(closing(scan.scan()))
        pending = []
        sink = None
        while True:
            try:
                record, stored, _, _ = next(frames)
            except StopIteration:
                break
            except ValueError as exc:
                reason = str(exc)
                break
            if sink is None:
                if record["type"] != "block":
                    pending.append(record)
                    continue
                sink = store.Ledger(store.directory(output, create=True), resources)
                for earlier in pending:
                    sink.put(earlier)
            sink.put(record, stored)
        require(sink is not None, "No complete verifiable block to recover")
        status = scan.seal["status"] if scan.seal else "incomplete"
        # A verified recovery copy already describes the original loss. Keep that
        # evidence only when the entire ledger, including its seal, was verified.
        report = scan.seal["recovery"] if status == "recovered" else {
            "source_status": status, "verified_receipt": scan.head,
            "verified_events": sink.events, "ignored_payload_bytes": scan.size - sink.data.tell(),
            "unknown_tail": status != "sealed", "reason": reason,
        }
        sink.seal(report)
    return inspect(output, deep=True)


def reindex(path: Path) -> dict:
    """Replace the derived index only after a full payload and receipt audit."""
    root = store.directory(path)
    target = root / store.INDEX
    if target.exists() or target.is_symlink():
        store.regular(target)
    scan = store.Audit(root, deep=True)
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as temp:
        staging = Path(temp.name)
        try:
            for _, _, _, entry in scan.scan():
                if entry is not None:
                    store.write(temp, entry)
            store.sync(temp)
        except BaseException:
            temp.close()
            staging.unlink(missing_ok=True)
            raise
    try:
        require(store.index_state(staging, scan.seal) == "verified", "Staged index failed verification")
        os.replace(staging, target)
    finally:
        staging.unlink(missing_ok=True)
    return scan.summary()
