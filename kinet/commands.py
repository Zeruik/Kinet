"""Versioned recording tools, kept separate from the original flat CLI."""

from __future__ import annotations

import itertools
import math
from pathlib import Path
import sys
import time

from . import core
from .workspace import Workspace, decode, encode


def register(sub):
    sensor = sub.add_parser("senml", help="read bounded SenML JSON packs (Cel, %%RH and m/s2)")
    actions = sensor.add_subparsers(dest="operation", required=True)
    for name in ("inspect", "export", "replay", "imu", "window"):
        cmd = actions.add_parser(name)
        cmd.add_argument("file", type=Path)
        if name != "export":
            cmd.add_argument("--timing", type=Path, required=name != "inspect")
            cmd.add_argument("--timing-sha256", required=name != "inspect",
                             help="independently saved lowercase timing file digest")
        if name != "inspect":
            cmd.add_argument("-o", "--out", type=Path, required=True, help="new file only")
        if name in ("replay", "imu", "window"):
            cmd.add_argument("--as-of-ns", required=True, type=int, help="inclusive POSIX ns")
        if name in ("replay", "window"):
            cmd.add_argument("--after-ns", type=int, help="exclusive POSIX ns")
        if name == "imu":
            for key in ("x", "y", "device", "frame"):
                cmd.add_argument("--"+key, required=True)

    logs = sub.add_parser("journal", help="audit edits and restore local annotation history")
    actions = logs.add_subparsers(dest="operation", required=True)
    for name in ("init", "show", "apply", "undo", "redo", "recover"):
        cmd = actions.add_parser(name)
        cmd.add_argument("file", type=Path, help="source recording")
        cmd.add_argument("journal", type=Path, help="append-only .jsonl file")
        if name == "apply":
            cmd.add_argument("labels", type=Path, help="replacement Kinet labels snapshot")
        if name in ("apply", "undo", "redo", "show"):
            cmd.add_argument("--head", required=name != "show",
                             help="expected journal head from the previous command")
        if name in ("show", "recover"):
            cmd.add_argument("-o", "--out", type=Path, required=name == "recover",
                             help="new snapshot (show) or new valid prefix (recover)")

    boxes = sub.add_parser("inbox", help="commit and verify local delivery batches")
    actions = boxes.add_subparsers(dest="operation", required=True)
    for name in ("init", "commit", "read", "status", "stream", "reconcile"):
        cmd = actions.add_parser(name)
        cmd.add_argument("path", type=Path, help="dedicated inbox directory")
        if name == "reconcile":
            cmd.add_argument("--anchor", help="require a previously saved receipt in the chain")
        if name in ("commit", "reconcile"):
            cmd.add_argument("file", type=Path, help="kinet.inbox/1 JSON batch")
        if name == "read":
            cmd.add_argument("receipt", help="batch SHA-256")
        if name == "status":
            cmd.add_argument("--expected-head", help="require exact saved SHA-256 or fail")

    store = sub.add_parser("archive", help="record and seek append-only sensor archives")
    actions = store.add_subparsers(dest="operation", required=True)
    cmd = actions.add_parser("stream", help="write one receipt-ordered NDJSON run")
    cmd.add_argument("file", type=Path)
    cmd.add_argument("--run", default="run1")
    cmd.add_argument("-o", "--out", type=Path, help="new file, otherwise stdout")
    for name in ("storage", "pack", "ingest", "inspect", "query", "extract", "recover", "reindex", "verify-receipt", "bind", "predict"):
        cmd = actions.add_parser(name)
        cmd.add_argument("path", type=Path, help="archive directory")
        if name in ("pack", "ingest"):
            cmd.add_argument("--codec", choices=("raw", "zlib"), default="zlib")
        if name == "pack":
            cmd.add_argument("--block-events", type=int,
                             help="offline cap (1–1024) replacing timed flush for this pack")
            cmd.add_argument("recordings", type=Path, nargs="+")
            cmd.add_argument("--run", action="append",
                             help="repeat once per recording, default run1, run2, ...")
        if name == "ingest":
            cmd.add_argument("--input", type=Path, help="framed NDJSON, default stdin")
            cmd.add_argument("--receipts", action="store_true",
                             help="accept kinet.checkpoint/1 and emit NDJSON receipts and final summary")
        if name == "verify-receipt":
            cmd.add_argument("receipt", type=Path, help="one saved kinet.receipt/1 JSON object")
        if name == "storage":
            cmd.add_argument("--copy-to", type=Path, help="new archive directory, preview by default")
            cmd.add_argument("--confirm", action="store_true", help="create a verified synthetic copy")
        if name == "inspect":
            cmd.add_argument("--deep", action="store_true", help="verify every stored block")
        if name in ("query", "extract", "bind", "predict"):
            cmd.add_argument("run")
        if name in ("bind", "predict"):
            cmd.add_argument("seq")
            cmd.add_argument("predictor")
            cmd.add_argument("file", type=Path, help="delivery list for bind, bound queue for predict")
            if name == "bind":
                cmd.add_argument("-o", "--out", type=Path, required=True)
            else:
                cmd.add_argument("--as-of-ns", type=int, required=True, help="inclusive delivery cutoff")
                cmd.add_argument("--after-ns", type=int, help="exclusive previous completed cutoff")
                cmd.add_argument("--start-ns", type=int, default=0)
                cmd.add_argument("--end-ns", type=int, default=2**63-1)
                cmd.add_argument("--speed", type=float, default=0)
        if name == "query":
            cmd.add_argument("seq")
            cmd.add_argument("--stream", choices=list(core.UNITS))
            cmd.add_argument("--clock", choices=("received", "capture"), default="received")
            cmd.add_argument("--start-ns", type=int, default=0, help="inclusive")
            cmd.add_argument("--end-ns", type=int, default=2**63-1, help="exclusive")
            cmd.add_argument("--limit", type=int, default=100)
            cmd.add_argument("--no-index", action="store_true", help="reference scan")
            cmd.add_argument("--speed", type=float, default=0, help="0 = immediate, 1 = timed")
        if name in ("extract", "recover"):
            cmd.add_argument("-o", "--out", type=Path, required=True)

    clock = sub.add_parser("clock", help="estimate clock uncertainty from prior sync anchors")
    actions = clock.add_subparsers(dest="operation", required=True)
    cmd = actions.add_parser("inspect", help="verify originals and classify an optional cache file")
    cmd.add_argument("path", type=Path, help="directory of numbered inboxes and proofs")
    cmd.add_argument("--catalog", type=Path, required=True)
    cmd.add_argument("--catalog-sha256", required=True)
    cmd.add_argument("--as-of-ns", type=int, required=True)
    cmd.add_argument("--candidate", type=Path, help="one derived checkpoint to compare")
    cmd = actions.add_parser("recover", help="rebuild a pinned chain or verify its final segment")
    cmd.add_argument("path", type=Path, help="directory of numbered inboxes and proofs")
    cmd.add_argument("--catalog", type=Path, required=True)
    cmd.add_argument("--catalog-sha256", required=True)
    cmd.add_argument("--as-of-ns", type=int, required=True)
    cmd.add_argument("--resume", type=Path, help="exact preceding checkpoint, omit for full rebuild")
    cmd.add_argument("--checkpoint", type=Path, required=True, help="new output file")
    cmd = actions.add_parser("demo", help="generate synthetic inputs without hidden truth")
    cmd.add_argument("--scenario", default="clean")
    cmd.add_argument("--drift-ppm", type=int, default=250)
    cmd.add_argument("--seed", type=int, default=42)
    cmd.add_argument("-o", "--out", type=Path, required=True)
    cmd = actions.add_parser("run", help="emit causal decisions as JSON lines")
    cmd.add_argument("file", type=Path, help="NDJSON events and anchors")
    cmd.add_argument("-o", "--out", type=Path, help="optional new decision log")
    for name, help_text in (("window", "emit only confirmed cross-clock features"),
                            ("audit", "explain clock bounds offline without sensor values"),
                            ("prefix", "read a confirmed window from a pinned inbox receipt"),
                            ("roll", "seal a cross-segment clock checkpoint")):
        cmd = actions.add_parser(name, help=help_text)
        if name == "roll":
            cmd.add_argument("--previous", type=Path)
            cmd.add_argument("--previous-sha256")
            cmd.add_argument("--checkpoint", type=Path, required=True)
        if name in ("prefix", "roll"):
            cmd.add_argument("path", type=Path, help="Kinet inbox directory")
            cmd.add_argument("--receipt", required=True)
        else:
            cmd.add_argument("file", type=Path, help="Kinet/1 recording (JSON or CSV)")
        cmd.add_argument("--evidence", type=Path, required=True)
        cmd.add_argument("--evidence-sha256", required=True, help="independently retained evidence digest")
        cmd.add_argument("--seq", required=True)
        cmd.add_argument("--epoch", type=int, required=True)
        cmd.add_argument("--predictor", required=True)
        cmd.add_argument("--as-of-ns", type=int, required=True, help="decision on the reference clock")
        if name != "roll":
            cmd.add_argument("-o", "--out", type=Path, help="optional new JSON file")
    actions.add_parser("benchmark", help="measure on synthetic drift and outage scenarios")


def _journal(a):
    from .cli import emit, load, read, write
    from .journal import Journal

    ws = Workspace(load(a.file))
    op = a.operation
    if op == "recover":
        with a.journal.open("rb") as source:
            from .journal import MAX_BYTES
            raw = source.read(MAX_BYTES + 1)
        log = Journal.parse(ws.source_id, ws.by_seq, raw, prefix=True)
        write(a.out, log.export())
        emit({**log.summary(), "discarded_bytes": len(raw) - log.summary()["bytes"],
              "labels": len(log.labels)})
        return
    ws.bind_journal(a.journal, create=op == "init", expect_head=getattr(a, "head", None))
    if op == "apply":
        ws.replace_labels(decode(read(a.labels)), ws.revision)
    elif op in ("undo", "redo"):
        ws.journal.apply(op, ws.revision)
    elif op == "show" and a.out:
        write(a.out, ws.export("labels"))
    emit({**ws.journal.summary(), "source_id": ws.source_id,
          "labels": len(ws.labels), "recent": ws.journal.history(10)})


def _recordings(a):
    from .cli import load
    ids = a.run if a.run is not None else [f"run{i+1}" for i in range(len(a.recordings))]
    if len(ids) != len(a.recordings) or len(set(ids)) != len(ids):
        raise ValueError("Choose one distinct run identifier per recording.")
    for name in ids:
        core._identifier(name, "run")
    return ((name, load(file)) for name, file in zip(ids, a.recordings, strict=True))


def _play(rows, clock, speed, *, now=time.perf_counter_ns, sleep=time.sleep):
    """Schedule lazily against one origin. Processing time never adds to the period."""
    if not math.isfinite(speed) or (speed != 0 and not .01 <= speed <= 1000):
        raise ValueError("Choose 0 for immediate playback or a rate between 0.01 and 1000.")
    origin = None
    for row in rows:
        stamp = row["received_ns" if clock == "received" else "t_ns"]
        if origin is None:
            origin = stamp
            start = now()
        if speed:
            deadline = start + round((stamp - origin) / speed)
            while (delay := deadline - now()) > 0:
                sleep(delay / core.NS)
        yield row


def _archive(a):
    from . import archive
    from .cli import emit, kind, load, write

    op = a.operation
    if op == "stream":
        lines = archive.ndjson(a.run, load(a.file))
        if a.out:
            from .cli import write_lines
            emit({"lines": write_lines(a.out, lines, binary=True)})
        else:
            for raw in lines:
                sys.stdout.buffer.write(raw)
        return
    if op in ("bind", "predict"):
        from .cli import read
        data = decode(read(a.file))
        if op == "bind":
            if a.out.resolve().is_relative_to(a.path.resolve()):
                raise ValueError("Keep predictor queues outside the archive")
            queue = archive.visibility_queue(a.path, a.run, a.seq, a.predictor, data)
            write(a.out, encode(queue))
        else:
            for packet in archive.replay_predictor(a.path, a.run, a.seq, a.start_ns, a.end_ns,
                                                   predictor=a.predictor, queue=data,
                                                   as_of_ns=a.as_of_ns, after_ns=a.after_ns, speed=a.speed):
                print(encode(packet), end="", flush=True)
        return
    if op == "verify-receipt":
        from . import archive_store as store
        store.regular(a.receipt)
        with a.receipt.open("rb") as source:
            ack = store.decode(source.read(store.ROW_BYTES + 1))
        emit(archive.verify_receipt(a.path, ack))
        return
    if op == "storage":
        from . import storage
        plan = storage.preview(a.path, a.copy_to)
        if a.confirm:
            if plan["state"] != "copyReady":
                raise ValueError("Copy unavailable: " + plan["state"])
            storage.copy_verified(a.path, a.copy_to, plan["hashes"])
            plan = storage.preview(a.path, a.copy_to)
            if plan["state"] != "copyVerified":
                raise ValueError("Recheck both archives before use")
        emit(plan)
    elif op == "pack":
        emit(archive.create(a.path, _recordings(a), codec=a.codec, block_events=a.block_events))
    elif op == "ingest":
        def receipt(row):
            print(encode(row), end="", flush=True)

        def consume(stream):
            result = archive.ingest(a.path, stream, codec=a.codec,
                                    on_checkpoint=receipt if a.receipts else None)
            (receipt if a.receipts else emit)(result)

        if a.input:
            if not a.input.is_file():
                raise ValueError("Choose a regular NDJSON input file.")
            with a.input.open("rb") as stream:
                consume(stream)
        else:
            consume(sys.stdin.buffer)
    elif op == "inspect":
        emit(archive.inspect(a.path, deep=a.deep))
    elif op == "extract":
        recording = archive.read(a.path, a.run)
        write(a.out, core.dumps(recording, kind(a.out)))
        emit({"events": len(recording["events"]), "run_id": a.run})
    elif op == "query":
        if a.limit < 1 or a.start_ns < 0 or not a.start_ns < a.end_ns <= 2**63-1:
            raise ValueError("Use a positive limit and a nonempty half-open interval.")
        rows = archive.query(a.path, a.run, a.seq, a.start_ns, a.end_ns,
                             stream=a.stream, clock=a.clock, indexed=not a.no_index)
        for row in _play(itertools.islice(rows, a.limit), a.clock, a.speed):
            print(encode(row), end="", flush=True)
    elif op == "recover":
        emit(archive.recover(a.path, a.out))
    elif op == "reindex":
        emit(archive.reindex(a.path))


def _records(handle):
    while raw := handle.readline(8193):
        if len(raw) > 8192:
            raise ValueError("Clock input line exceeds 8 KiB.")
        yield decode(raw.decode("utf-8"))


def _clock(a):
    from . import clocks
    from .cli import emit, write
    if a.operation in ("window", "audit", "prefix", "roll", "recover", "inspect"):
        from . import archive_store, clock_window
        from .cli import kind

        def source(path, limit):
            file = archive_store.directory(path.parent) / path.name
            archive_store.regular(file)
            with file.open("rb") as f:
                return f.read(limit + 1)

        if a.operation == "inspect":
            emit(clock_window.inspect_history(
                a.path, source(a.catalog, clock_window.LIMIT), catalog_sha256=a.catalog_sha256,
                as_of_ns=a.as_of_ns,
                candidate=source(a.candidate, core.MAX_TEXT_BYTES) if a.candidate else None))
            return
        if a.operation == "recover":
            from hashlib import sha256
            result, data = clock_window.recover(
                a.path, source(a.catalog, clock_window.LIMIT), catalog_sha256=a.catalog_sha256,
                as_of_ns=a.as_of_ns, resume=source(a.resume, core.MAX_TEXT_BYTES) if a.resume else None)
            archive_store.directory(a.checkpoint.parent)
            write(a.checkpoint, data.decode("utf-8"))
            emit(dict(checkpoint_sha256=sha256(data).hexdigest(), count=len(result["rows"]),
                      mode="suffix" if a.resume else "full"))
            return
        options = dict(evidence=source(a.evidence, clock_window.LIMIT),
                       evidence_sha256=a.evidence_sha256, seq=a.seq, epoch=a.epoch,
                       predictor=a.predictor, as_of_ns=a.as_of_ns)
        if a.operation == "roll":
            from hashlib import sha256
            previous = source(a.previous, core.MAX_TEXT_BYTES) if a.previous else None
            result, data = clock_window.roll(a.path, a.receipt, previous=previous,
                                             previous_sha256=a.previous_sha256, **options)
            archive_store.directory(a.checkpoint.parent)
            write(a.checkpoint, data.decode("utf-8"))
            emit(dict(checkpoint_sha256=sha256(data).hexdigest(), count=len(result["rows"])))
            return
        if a.operation == "prefix":
            result = clock_window.prefix(a.path, a.receipt, **options)
        else:
            result = clock_window.window(source(a.file, core.MAX_TEXT_BYTES), kind=kind(a.file),
                                         audit=a.operation == "audit", **options)
        if a.out:
            archive_store.directory(a.out.parent)
            write(a.out, encode(result))
            emit(dict(schema=result["schema"], count=len(result["rows"])))
        else:
            emit(result)
        return
    if a.operation == "benchmark":
        emit(clocks.benchmark())
    elif a.operation == "demo":
        if a.scenario not in clocks.SCENARIOS:
            raise ValueError("Choose a scenario from " + ", ".join(clocks.SCENARIOS))
        records = clocks.demo(scenario=a.scenario, drift_ppm=a.drift_ppm, seed=a.seed)
        write(a.out, "".join(encode(r) for r in records))
        emit({"scenario": a.scenario, "records": len(records)})
    else:
        if not a.file.is_file():
            raise ValueError("Choose a regular input file.")
        with a.file.open("rb") as source:
            results = clocks.run(_records(source))
            if a.out:
                # Stream through a private staging file. The caller chooses
                # the output location expressly, never an input data field.
                from .cli import write_lines
                emit({"decisions": write_lines(a.out, results)})
            else:
                for row in results:
                    print(encode(row), end="", flush=True)


def _inbox(a):
    from . import inbox
    from .cli import emit, read

    if a.operation == "init":
        emit(inbox.create(a.path))
    elif a.operation == "stream":
        def requests():
            while True:
                raw = sys.stdin.buffer.readline(core.MAX_TEXT_BYTES + 1)
                if not raw:
                    return
                if len(raw) > core.MAX_TEXT_BYTES or not raw.endswith(b"\n"):
                    raise ValueError("Expected a complete LF-terminated batch of at most 16 MiB")
                yield decode(raw.decode("utf-8"))

        for receipt in inbox.commit_stream(a.path, requests()):
            print(encode(receipt), end="", flush=True)
    elif a.operation == "reconcile":
        emit(inbox.reconcile(a.path, decode(read(a.file)), anchor=a.anchor))
    elif a.operation == "commit":
        emit(inbox.commit(a.path, decode(read(a.file))))
    elif a.operation == "read":
        emit(inbox.read(a.path, a.receipt))
    else:
        emit(inbox.status(a.path, expected_head=a.expected_head))


def _senml(a):
    from . import archive_store, senml
    from .cli import emit, write, write_lines

    def source(path):
        file = archive_store.directory(path.parent) / path.name
        archive_store.regular(file)
        with file.open("rb") as f:
            return f.read(senml.LIMIT + 1)

    evidence = source(a.timing) if getattr(a, "timing", None) else None
    pin = getattr(a, "timing_sha256", None)
    pack = senml.loads(source(a.file), timing=evidence, expected_timing_sha256=pin)
    if a.operation == "inspect":
        emit(dict(schema="kinet.senml-inspection/1", source_sha256=pack.source_sha256,
                  timing_sha256=pack.timing_sha256, predictor=pack.predictor, clock="posix",
                  origin_ns=str(pack.origin_ns) if pack.origin_ns is not None else None,
                  sensors={r.name: r.unit for r in pack.readings}, records=len(pack.readings),
                  ignored_fields=pack.ignored,
                  unknown=sum(r.visible_ns is None for r in pack.readings)))
        return
    archive_store.directory(a.out.parent)
    if a.operation == "export":
        write(a.out, senml.export(pack).decode("ascii"))
    elif a.operation == "window":
        data = senml.window(pack, as_of_ns=a.as_of_ns, after_ns=a.after_ns,
                            expected_timing_sha256=pin)
        write(a.out, data.decode("ascii"))
    elif a.operation == "replay":
        write_lines(a.out, senml.replay(pack, as_of_ns=a.as_of_ns, after_ns=a.after_ns,
                                         expected_timing_sha256=pin))
    else:
        projection = senml.imu(pack, x=a.x, y=a.y, frame=a.frame, device=a.device,
                               as_of_ns=a.as_of_ns, expected_timing_sha256=pin)
        write(a.out, core.dumps(projection))


def dispatch(a):
    if a.command == "senml":
        return _senml(a)
    return {"inbox": _inbox, "journal": _journal, "archive": _archive, "clock": _clock}[a.command](a)
