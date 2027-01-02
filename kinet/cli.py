"""Offline terminal interface. Inputs are local files, outputs are opt-in."""

from __future__ import annotations

import argparse
import errno
import hashlib
import itertools
import math
import os
import stat
import sys
import tempfile
from pathlib import Path

from . import __version__, commands, core, dataset, learning, runtime, synthetic
from .workspace import HZ, MAX_BYTES, STREAMS, Workspace, decode, encode

DEMO_FILES = (
    "recording.json", "recording.csv", "labels.json", "dataset.json", "model.json",
    "metrics.json", "bundle.json", "window.json", "prediction.json",
)


def read(path: Path) -> str:
    if not path.is_file():
        raise ValueError("Expected a regular input file.")
    with path.open("rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Inputs must be at most 16 MiB.")
    return data.decode("utf-8-sig")


def kind(path: Path) -> str:
    suffix = path.suffix.lower().lstrip(".")
    if suffix not in ("json", "csv"):
        raise ValueError("Use a .json or .csv recording.")
    return suffix


def load(path: Path) -> dict:
    return core.loads(read(path), kind(path))


def write(path: Path, text: str) -> None:
    """Commit complete output with no overwrite, even under concurrent writers."""
    raw = text.encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise ValueError("Output exceeds 16 MiB. Use a shorter recording.")
    write_lines(path, (raw,), binary=True)


def write_lines(path: Path, records, *, binary=False) -> int:
    """Publish a new file only after all streaming inputs were accepted."""
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            for row in records:
                raw = row if binary else encode(row).encode("utf-8")
                if f.write(raw) != len(raw):
                    raise OSError("Incomplete file write.")
                count += 1
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        if os.name == "nt":
            tmp.rename(path)
        else:
            os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return count


def sample(args):
    return synthetic.generate(seed=args.seed, sequences=args.sequences, seconds=args.seconds)


def emit(value):
    print(encode(value, pretty=True), end="")


def demo(args):
    dest = args.out
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("Choose a new demo directory.")
    ws = Workspace(sample(args))
    window, truth = next(dataset.windows(ws.data, "test"))
    end = window[-1]
    prediction = runtime.predict(ws.training["bundle"], window)
    label = {"seq": end["seq"], "start_ns": window[0]["t_ns"],
             "end_ns": end["t_ns"], "text": "Inference window"}
    ws.replace_labels({**ws.label_file(), "labels": [label]}, 0)
    results = {
        "recording.json": ws.json, "recording.csv": ws.export("csv"),
        "labels.json": ws.export("labels"), "dataset.json": ws.export("dataset"),
        "model.json": ws.export("model"), "metrics.json": ws.export("metrics"),
        "bundle.json": ws.export("bundle"), "window.json": encode(window, pretty=True),
        "prediction.json": encode({"delta_m": prediction, "target_m": truth}, pretty=True),
    }
    dest.parent.mkdir(parents=True, exist_ok=True)
    # The staging area contains only files created in this invocation.
    with tempfile.TemporaryDirectory(dir=dest.parent) as staging:
        root = Path(staging) / "demo"
        for name in DEMO_FILES:
            write(root / name, results[name])
        sums = "".join(f"{hashlib.sha256((root / n).read_bytes()).hexdigest()}  {n}\n"
                       for n in DEMO_FILES)
        write(root / "SHA256SUMS", sums)
        verified = verify(root)
        if dest.exists() or dest.is_symlink():
            raise FileExistsError("Choose a new demo directory.")
        root.rename(dest)
    emit(verified)


def verify(root: Path) -> dict:
    """Verify both content hashes and derivation from the original capture."""
    checks = []
    for name in DEMO_FILES:
        path = root / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
            raise ValueError("Missing, linked or oversized demo artifact.")
        checks.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {name}\n")
    manifest = root / "SHA256SUMS"
    if manifest.is_symlink() or read(manifest) != "".join(checks):
        raise ValueError("Demo file checksum mismatch.")
    ws = Workspace(load(root / "recording.json"))
    if core.dumps(load(root / "recording.csv"), "json") != ws.json:
        raise ValueError("CSV and JSON represent different recordings.")
    ws.replace_labels(decode(read(root / "labels.json")), 0)
    supplied = decode(read(root / "dataset.json"))
    dataset.validate(supplied)
    producer = supplied["version"]
    if dataset.with_producer_for_replay(ws.data, producer) != supplied:
        raise ValueError("Dataset does not match the recording.")
    model = dataset.with_producer_for_replay(learning.fit(supplied), producer)
    bundle = dataset.with_producer_for_replay(runtime.convert(model), producer)
    expected = {"model": model, "bundle": bundle, "metrics": learning.evaluate(model, supplied)}
    for name, value in expected.items():
        actual = decode(read(root / (name + ".json")))
        if name == "model":
            learning.validate(actual)
        if name == "bundle":
            runtime.validate(actual)
        if encode(value) != encode(actual):
            raise ValueError("Training artifacts could not be reproduced.")
    window, target = next(dataset.windows(supplied, "test"))
    if ws.labels != [{"seq": window[-1]["seq"], "start_ns": window[0]["t_ns"],
                      "end_ns": window[-1]["t_ns"], "text": "Inference window"}]:
        raise ValueError("Demo label does not match the held-out window.")
    stored = decode(read(root / "window.json"))
    if stored != window:
        raise ValueError("Saved input is not the first held-out example.")
    delta = runtime.predict(bundle, stored)
    if (decode(read(root / "prediction.json")) != {"delta_m": delta, "target_m": target}
            or math.dist(delta, learning.predict(model, window)) > 1e-9):
        raise ValueError("Offline inference or reference comparison failed.")
    return {"verified": len(DEMO_FILES), "version": __version__, "source_id": ws.source_id,
            "events": len(ws.events), "frames": len(ws.frames), "producer": producer, "metrics": expected["metrics"]}


HISTORY = "kinet.history/1"


def _history_input(path: Path, expected: str | None = None):
    """Validate the same bounded, read-only snapshot that is hashed and replayed."""
    from . import archive_store as store

    fmt = kind(path)
    path = store.directory(path.parent) / path.name
    info = store.regular(path)
    if info.st_size > MAX_BYTES:
        raise ValueError("Inputs must be at most 16 MiB.")
    with path.open("rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError("Recording changed before reading.")
        raw = stream.read(info.st_size + 1)
    after = store.regular(path)
    if (not os.path.samestat(info, after) or not info.st_size == len(raw) == after.st_size
            or info.st_mtime_ns != after.st_mtime_ns or info.st_ctime_ns != after.st_ctime_ns):
        raise ValueError("Recording changed while reading.")
    digest = hashlib.sha256(raw).hexdigest()
    if expected is not None and expected != digest:
        raise ValueError("Recording SHA-256 mismatch. Check the original file and trusted digest.")
    recording = core.loads(raw.decode("utf-8"), fmt)
    identity = {
        "recording_schema": recording["schema"], "source": recording["source"],
        "source_id": hashlib.sha256(core.dumps(recording).encode("utf-8")).hexdigest(),
        "file_sha256": digest, "timeline": "capture",
        "predictor_visible_ns": None, "predictor_delivery_ns": None,
    }
    return recording, identity, len(raw)


def preflight(path: Path) -> dict:
    """Report v1 history eligibility without allocating an alignment or reading labels."""
    recording, identity, size = _history_input(path)
    streams = recording["streams"]
    groups = {}
    for packet in recording["events"]:
        seq, stream = packet["seq"], packet["stream"]
        if seq not in groups:
            groups[seq] = {"seq": seq, "counts": dict.fromkeys(streams, 0),
                           "last_capture_ns": 0, "last_received_ns": 0}
        row = groups[seq]
        row["counts"][stream] += 1
        row["last_capture_ns"] = max(row["last_capture_ns"], core._tick(packet, streams[stream]))
        row["last_received_ns"] = max(row["last_received_ns"], packet["received_ns"])
    for row in groups.values():
        row["frames"] = core._frame_count(row["last_capture_ns"], HZ)
    total = sum(row["frames"] for row in groups.values())
    return {
        **identity, "schema": "kinet.preflight/1", "history_schema": HISTORY,
        "bytes": size, "format": kind(path), "events": len(recording["events"]),
        "streams": streams, "sequences": [groups[key] for key in sorted(groups)],
        "alignment": {"hz": HZ, "frames": total, "limit": core.MAX_FRAMES,
                      "within_limit": total <= core.MAX_FRAMES},
    }


class _HistoryOutputError(Exception):
    """Failure of the actual history/preflight stdout write or flush."""


def _windows_pipe_error(exc, output):
    # The Windows CRT can translate a lost pipe reader to EINVAL. Never
    # infer this from an input error, a redirected file or errno alone.
    if sys.platform != "win32" or exc.errno != errno.EINVAL or output is not sys.__stdout__:
        return False
    try:
        fd = output.fileno()
        return fd == 1 and stat.S_ISFIFO(os.fstat(fd).st_mode)
    except (OSError, ValueError, AttributeError):
        return False


def _history_output(text):
    output = sys.stdout
    try:
        output.write(text)
        output.flush()
    except OSError as exc:
        interrupted = isinstance(exc, BrokenPipeError) or _windows_pipe_error(exc, output)
        raise _HistoryOutputError(output, interrupted, exc.errno) from exc


def filter_events(args):
    identity = None
    if args.history is not None:
        schema, expected = args.history
        if schema != HISTORY:
            raise ValueError(f"Unsupported history version. Expected {HISTORY}.")
        if len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected):
            raise ValueError("Use the original file SHA-256 (64 lowercase hex digits).")
        recording, identity, _ = _history_input(args.file, expected)
        if args.seq is not None:
            core._identifier(args.seq, "seq")
        if args.stream and set(args.stream) - recording["streams"].keys():
            raise ValueError("The recording does not declare all requested streams.")
        events = core.events(recording)
    else:
        events = core.events(load(args.file))
    if not math.isfinite(args.speed) or args.speed < 0:
        raise ValueError("Speed must be finite and nonnegative.")
    if args.start_ns < 0 or args.end_ns < args.start_ns or args.limit < 1:
        raise ValueError("Check the interval or event limit.")
    selected = [e for e in events if (not args.seq or e["seq"] == args.seq)
                and (not args.stream or e["stream"] in args.stream)
                and args.start_ns <= e["t_ns"] <= args.end_ns]
    if not selected:
        raise ValueError("No events matched the filters.")
    for e in core.replay(selected[:args.limit], speed=args.speed):
        row = e if identity is None else {**identity, "schema": HISTORY, "event": e}
        if identity is None:
            print(encode(row), end="", flush=True)
        else:
            _history_output(encode(row))


def run(args):
    action = args.command
    if action in ("journal", "archive", "clock", "inbox", "senml"):
        commands.dispatch(args)
    elif action == "demo":
        demo(args)
    elif action == "verify":
        emit(verify(args.directory))
    elif action == "record":
        result = load(args.input) if args.input else sample(args)
        write(args.out, core.dumps(result, kind(args.out)))
        emit({"events": len(result["events"]), "format": kind(args.out)})
    elif action == "replay":
        filter_events(args)
    elif action == "align":
        frames = core.align(load(args.file), hz=args.hz)
        write(args.out, "".join(encode(f) for f in frames))
        emit({"aligned": len(frames), "hz": args.hz})
    elif action == "inspect" and args.preflight:
        _history_output(encode(preflight(args.file), pretty=True))
    elif action in ("inspect", "label", "search"):
        if action == "search" and args.text is not None:
            if not args.text.strip():
                raise ValueError("Use nonblank --text or omit it to search frames without a text filter.")
            if args.labels is None:
                raise ValueError("Text search requires --labels FILE. Recordings contain no annotations.")
        try:
            ws = Workspace(load(args.file))
        except core.AlignmentLimit as exc:
            raise ValueError(f"{exc} Use inspect --preflight for read-only recording checks.") from None
        if args.labels:
            ws.replace_labels(decode(read(args.labels)), 0)
        if action == "inspect":
            summary = ws.summary()
            summary["label_snapshot"] = "loaded" if args.labels else "not-loaded"
            emit(summary)
        elif action == "label":
            item = {"seq": args.seq, "text": args.text, "start_ns": args.start_ns,
                    "end_ns": args.end_ns if args.end_ns is not None else args.start_ns}
            rows = [*ws.labels, item]
            ws.replace_labels({**ws.label_file(), "labels": rows}, ws.revision)
            write(args.out, ws.export("labels"))
            emit({"labels": len(ws.labels)})
        else:
            group = ws.group(args.seq) if args.seq else ws.frames
            rows = (f for f in group if not args.flag or args.flag in f["flags"])
            if args.text is not None:
                labels = [a for a in ws.labels if args.text.casefold() in a["text"].casefold()]
                rows = (f for f in rows if any(a["seq"] == f["seq"] and
                        a["start_ns"] <= f["t_ns"] <= a["end_ns"] for a in labels))
            if args.limit < 1:
                raise ValueError("Use a positive limit.")
            for row in itertools.islice(rows, args.limit):
                print(encode({k: v for k, v in row.items() if k != "gray8"}), end="")
    elif action == "dataset":
        ws = Workspace(load(args.file))
        if args.groups:
            ws.assign_groups(decode(read(args.groups)))
        if args.journal:
            ws.bind_journal(args.journal, expect_head=args.head)
        elif args.head:
            raise ValueError("Supply a journal with the expected head.")
        data = ws.derived_data(pin_journal=args.journal is not None)
        write(args.out, encode(data))
        emit({k: data[k] for k in ("schema", "source_id", "split", "counts", "sha256")})
    elif action in ("train", "convert"):
        data = decode(read(args.file))
        result = learning.fit(data) if action == "train" else runtime.convert(data)
        write(args.out, encode(result))
        emit({"schema": result["schema"], "sha256": result["sha256"]})
    elif action == "evaluate":
        emit(learning.evaluate(decode(read(args.model)), decode(read(args.data))))
    elif action == "infer":
        emit({"delta_m": runtime.predict(decode(read(args.bundle)), decode(read(args.window)))})
    elif action == "benchmark":
        from . import bench
        emit(bench.measure())
    elif action == "desktop":
        from . import server
        if args.archive:
            if args.file or not args.run:
                raise ValueError("Choose --archive DIRECTORY --run ID without a recording file.")
            from . import archive
            recording = archive.read(args.archive, args.run)
        else:
            if args.run or args.copy_to:
                raise ValueError("A run ID or copy target requires --archive.")
            recording = load(args.file) if args.file else sample(args)
        server.serve(recording, args.port, not args.no_browser,
                     journal=args.new_journal or args.journal, create=bool(args.new_journal),
                     archive_path=args.archive, run_id=args.run, copy_to=args.copy_to)


def parser():
    p = argparse.ArgumentParser(prog="kinet", description="Kinet · offline replay and learning")
    p.add_argument("--version", action="version", version=f"Kinet {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("desk", help="Offline three-source clock review, receipts and causal export")
    sub.add_parser("observations", help="Offline climate CSV studio, review and verification")

    def output(cmd):
        cmd.add_argument("-o", "--out", type=Path, required=True, help="new file or directory")

    def source(cmd):
        cmd.add_argument("--seed", type=int, default=42)
        cmd.add_argument("--sequences", type=int, default=10)
        cmd.add_argument("--seconds", type=float, default=6.0, help="per sequence")

    def one(name, text):
        cmd = sub.add_parser(name, help=text)
        cmd.add_argument("file", type=Path)
        return cmd

    cmd = sub.add_parser("demo", help="generate, learn, export, verify and save a complete run")
    source(cmd)
    output(cmd)
    cmd = sub.add_parser("verify", help="recompute and verify a saved demo")
    cmd.add_argument("directory", type=Path)
    cmd = sub.add_parser("record", help="generate a capture or transcode a local recording")
    cmd.add_argument("--input", type=Path, help="existing Kinet CSV or JSON")
    source(cmd)
    output(cmd)
    cmd = one("inspect", "validate and summarize a capture and optional label snapshot")
    mode = cmd.add_mutually_exclusive_group()
    mode.add_argument("--labels", type=Path, help="verify and load a matching kinet.labels/1 file")
    mode.add_argument("--preflight", action="store_true",
                      help="read-only kinet.preflight/1, raw file SHA-256 and frame budget, no labels")
    cmd = one("replay", "play back timestamped events as JSON lines")
    cmd.add_argument("--history", nargs=2, metavar=("SCHEMA", "FILE_SHA256"),
                     help=f"{HISTORY} and exact file SHA-256. Capture order, delivery unknown.")
    cmd.add_argument("--speed", type=float, default=1.0, help="rate multiplier, 0 = immediate")
    cmd.add_argument("--seq")
    cmd.add_argument("--stream", action="append", choices=STREAMS)
    cmd.add_argument("--start-ns", type=int, default=0)
    cmd.add_argument("--end-ns", type=int, default=2**63-1)
    cmd.add_argument("--limit", type=int, default=core.MAX_EVENTS)
    cmd = one("align", "export causal frames to JSON lines")
    cmd.add_argument("--hz", type=int, default=HZ)
    output(cmd)
    cmd = one("label", "add an interval to a new label sidecar")
    cmd.add_argument("--labels", type=Path, help="optional previous sidecar")
    cmd.add_argument("--seq", required=True)
    cmd.add_argument("--text", required=True)
    cmd.add_argument("--start-ns", type=int, required=True)
    cmd.add_argument("--end-ns", type=int)
    output(cmd)
    cmd = one("search", "find frames by sequence, quality flag or label text")
    cmd.add_argument("--seq")
    cmd.add_argument("--flag")
    cmd.add_argument("--text", help="nonblank label substring, requires --labels FILE")
    cmd.add_argument("--labels", type=Path, help="matching kinet.labels/1 snapshot")
    cmd.add_argument("--limit", type=int, default=50)
    cmd = one("dataset", "derive a 20 Hz dataset with a sequence or subject holdout")
    cmd.add_argument("--groups", type=Path, help="source-bound pseudonymous group manifest")
    cmd.add_argument("--journal", type=Path, help="bind a verified annotation history")
    cmd.add_argument("--head", help="expected journal head")
    output(cmd)
    output(one("train", "fit a temporal ridge predictor"))
    cmd = sub.add_parser("evaluate", help="score a model against the constant-velocity baseline")
    cmd.add_argument("model", type=Path)
    cmd.add_argument("data", type=Path)
    output(one("convert", "export a portable software model"))
    cmd = sub.add_parser("infer", help="predict displacement from a five-frame JSON window")
    cmd.add_argument("bundle", type=Path)
    cmd.add_argument("window", type=Path)
    sub.add_parser("benchmark", help="measure replay, inference and alignment")
    cmd = sub.add_parser("desktop", help="open the local workbench")
    cmd.add_argument("file", type=Path, nargs="?")
    cmd.add_argument("--port", type=int, default=0)
    cmd.add_argument("--no-browser", action="store_true")
    journals = cmd.add_mutually_exclusive_group()
    journals.add_argument("--journal", type=Path, help="resume a verified label journal")
    journals.add_argument("--new-journal", type=Path, help="create a new persistent journal")
    cmd.add_argument("--copy-to", type=Path, help="optional new archive folder for explicit copies")
    cmd.add_argument("--archive", type=Path, help="open an existing archive read-only")
    cmd.add_argument("--run", help="sealed run to load from --archive")
    source(cmd)
    commands.register(sub)
    return p


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    args_in = sys.argv[1:] if argv is None else argv
    if args_in and args_in[0] == "desk":
        from tools.desk_workbench import main as desk
        try:
            desk(args_in[1:])
        except (ValueError, OSError, TypeError, KeyError, IndexError, RecursionError):
            print("Desk refused. Check inputs, evidence, decisions and a fresh output path.", file=sys.stderr)
            return 2
        return 0
    if args_in and args_in[0] == "observations":
        from .observations import main as climate
        climate(args_in[1:])
        return 0
    args = parser().parse_args(args_in)
    try:
        run(args)
    except FileExistsError:
        print("Kinet: output already exists. Choose a new destination.", file=sys.stderr)
        return 2
    except _HistoryOutputError as failure:
        output, interrupted, number = failure.args
        # Avoid a second flush of the failed buffer at interpreter shutdown.
        # Embedded callers own their streams and descriptors.
        if argv is None and output is sys.__stdout__:
            with open(os.devnull, "wb") as sink:
                os.dup2(sink.fileno(), output.fileno())
        if interrupted:
            print("Kinet: output interrupted, discard incomplete history or preflight.", file=sys.stderr)
            return 3
        print(f"Kinet: file or local service error ({number}). Check access and paths.",
              file=sys.stderr)
        return 2
    except BrokenPipeError:
        if getattr(args, "preflight", False) or getattr(args, "history", None) is not None:
            print("Kinet: input or service pipe failed.", file=sys.stderr)
            return 2
        return 0
    except OSError as exc:
        print(f"Kinet: file or local service error ({exc.errno}). Check access and paths.",
              file=sys.stderr)
        return 2
    except (ValueError, OverflowError, RecursionError) as exc:
        print(f"Kinet: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0
