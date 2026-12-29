"""Bounded offline feature windows with independent clock and delivery evidence."""

from hashlib import sha256

from . import clocks, core
from .workspace import decode

LIMIT = 2 * 1024 * 1024
MAX_ROWS = 4096


def _domain(obj):
    return (core._identifier(obj["device"], "device"),
            core._identifier(obj["clock"], "clock"))


def _parse(raw, digest):
    if not isinstance(raw, bytes) or len(raw) > LIMIT or raw.count(b"{") > MAX_ROWS + 128:
        raise ValueError("Expected bounded clock evidence")
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Clock evidence digest mismatch")
    return decode(raw.decode("utf-8"))


def _proof(raw, digest, seq, predictor, epoch, recording):
    obj = _parse(raw, digest)
    core._fields(obj, {"schema", "unit", "reference", "seq", "epoch", "predictor", "processor",
                       "recording_sha256", "anchors", "receipts"}, "clock evidence")
    core._identifier(obj["reference"], "reference")
    core._integer(obj["epoch"], "epoch", 0, 2**32 - 1)
    if (obj["schema"], obj["unit"], obj["seq"], obj["predictor"], obj["epoch"]) != (
            "kinet.clock-evidence/1", "ns", seq, predictor, epoch):
        raise ValueError("Wrong schema, units, sequence, predictor or reset epoch")
    if obj["recording_sha256"] != sha256(recording).hexdigest():
        raise ValueError("Evidence belongs to another recording")
    core._fields(obj["processor"], {"device", "clock"}, "processor")
    return obj


def _models(rows, domains, epoch, now):
    if not isinstance(rows, list) or len(rows) > clocks.MAX_DOMAINS * clocks.MAX_ANCHORS:
        raise ValueError("Expected a bounded anchor list")
    groups = {key: [] for key in domains}
    seen = set()
    for row in rows:
        clocks._check(row)
        key = _domain(row)
        if row["kind"] != "anchor" or key not in groups or row["epoch"] != epoch:
            raise ValueError("Wrong anchor domain or reset epoch")
        identity = key, row["id"]
        if identity in seen:
            raise ValueError("Repeated anchor ID")
        seen.add(identity)
        if row["received_ns"] <= now:
            groups[key].append(row)
    models = {}
    for key, anchors in groups.items():
        if len(anchors) > clocks.MAX_ANCHORS:
            raise ValueError("Use at most eight anchors per domain per window")
        anchors.sort(key=lambda a: (a["received_ns"], a["ordinal"], a["id"]))
        model = clocks._Fit(anchors, 500) if anchors else None
        if model and not model.vertices:
            raise ValueError("Conflicting clock anchors. Check drift or start a new epoch")
        models[key] = model, [a["id"] for a in anchors]
    return models


def _receipts(rows, packets, epoch):
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ValueError("Expected a bounded receipt list")
    result = {}
    for row in rows:
        core._fields(row, {"stream", "n", "epoch", "ready_ns", "visible_ns"}, "receipt")
        key = (core._identifier(row["stream"], "stream"),
               core._integer(row["n"], "n", 0, 2**32 - 1))
        if (core._integer(row["epoch"], "epoch", 0, 2**32 - 1) != epoch
                or key in result or key not in packets):
            raise ValueError("Repeated, unmatched or retired receipt")
        ready, visible = row["ready_ns"], row["visible_ns"]
        if ready is not None:
            core._integer(ready, "ready_ns", 0, core._SAFE_INT)
        if visible is not None:
            core._integer(visible, "visible_ns", 0, core._SAFE_INT)
            if ready is None or visible < ready:
                raise ValueError("Delivery requires prior feature completion")
        result[key] = ready, visible
    return result


def _project(model, stamp, now):
    if stamp is None:
        return None, "unknown"
    if model is None:
        return None, "no_anchor"
    # A local timestamp may still be in the future. Never clip its upper
    # endpoint to the decision or to a packet arrival.
    low, high = model.bounds(stamp)
    if low < 0 or high > core._SAFE_INT:
        return None, "outside_reference"
    if low > now:
        return [low, high], "future"
    estimate = model.estimate(stamp, now)
    return [low, high], estimate["reason"]


def _decision(packet, stages, now):
    if packet["flags"]:
        return "source_flag"
    for stage, (_, reason) in zip(("capture", "ready", "visible"), stages):
        if reason != "qualified":
            return stage + "_" + reason
    capture, ready, visible = (bounds for bounds, _ in stages)
    rx = packet["received_ns"]
    if capture[1] > rx or rx > ready[0]:
        return "uncertain_order"
    # Ready and delivery are ordered readings on the same monotonic clock.
    if visible[1] > now:
        return "uncertain_cutoff"
    if now - capture[0] > clocks.TTL_NS[packet["stream"]]:
        return "age_limit"
    return "confirmed"


def window(recording, evidence, *, evidence_sha256, seq, predictor, epoch, as_of_ns,
           kind="json", audit=False):
    """Return only proven features by default. Diagnostic mode is offline only."""
    now = core._integer(as_of_ns, "as_of_ns", 0, core._SAFE_INT)
    core._integer(epoch, "epoch", 0, 2**32 - 1)
    core._identifier(seq, "seq")
    core._identifier(predictor, "predictor")
    if type(audit) is not bool or not isinstance(recording, bytes) or len(recording) > core.MAX_TEXT_BYTES:
        raise ValueError("Expected bounded recording bytes and boolean audit mode")
    obj = _proof(evidence, evidence_sha256, seq, predictor, epoch, recording)
    data = core.loads(recording.decode("utf-8"), kind)
    packets = {(p["stream"], p["n"]): p for p in data["events"] if p["seq"] == seq}
    if not 1 <= len(packets) <= MAX_ROWS:
        raise ValueError("Expected 1 to 4096 packets in the selected sequence")
    meta = data["streams"]
    domains = {_domain(meta[s]) for s, _ in packets}
    return _evaluate(obj, packets, meta, domains, now, audit)


def _evaluate(obj, packets, meta, domains, now, audit):
    epoch, seq, predictor = obj["epoch"], obj["seq"], obj["predictor"]
    processor = _domain(obj["processor"])
    domains = domains | {processor}
    fits = _models(obj["anchors"], domains, epoch, now)
    receipts = _receipts(obj["receipts"], packets, epoch)
    results = []
    for key, packet in sorted(packets.items()):
        stream, n = key
        source = _domain(meta[stream])
        ready, visible = receipts.get(key, (None, None))
        stages = [_project(fits[source][0], packet["source_ns"], now),
                  _project(fits[processor][0], ready, now),
                  _project(fits[processor][0], visible, now)]
        status = _decision(packet, stages, now)
        if not audit and status != "confirmed":
            continue
        row = dict(stream=stream, n=n, device=source[0], clock=source[1],
                   source_ns=packet["source_ns"], received_ns=packet["received_ns"],
                   capture_ns=stages[0][0], ready_ns=stages[1][0], visible_ns=stages[2][0],
                   capture_anchors=fits[source][1], processor_anchors=fits[processor][1])
        if audit:
            row.update(status=status, processor_ready_ns=ready, processor_visible_ns=visible)
        else:
            row.update(values=packet["values"], units=meta[stream]["units"], frame=meta[stream]["frame"])
        results.append(row)
    return dict(schema="kinet.clock-audit/1" if audit else "kinet.clock-window/1",
                seq=seq, epoch=epoch, predictor=predictor, reference=obj["reference"],
                processor=obj["processor"], as_of_ns=now, rows=results)


def prefix(path, receipt, evidence, *, evidence_sha256, seq, predictor, epoch, as_of_ns):
    """Join two stages at one externally retained inbox receipt, never at implicit HEAD."""
    obj = _parse(evidence, evidence_sha256)
    return _join(path, receipt, obj, seq, predictor, epoch, as_of_ns)[0]


def _join(path, receipt, obj, seq, predictor, epoch, as_of_ns):
    from . import inbox

    core._fields(obj, {"schema", "unit", "reference", "seq", "epoch", "predictor", "processor",
                       "run_id", "receipt", "anchors", "receipts"}, "clock prefix")
    for name in ("reference", "seq", "predictor", "run_id"):
        core._identifier(obj[name], name)
    core._integer(obj["epoch"], "epoch", 0, 2**32 - 1)
    core._integer(epoch, "epoch", 0, 2**32 - 1)
    now = core._integer(as_of_ns, "as_of_ns", 0, core._SAFE_INT)
    if (obj["schema"], obj["unit"], obj["seq"], obj["predictor"], obj["epoch"], obj["receipt"]) != (
            "kinet.clock-prefix/1", "ns", seq, predictor, epoch, receipt):
        raise ValueError("Mismatched prefix evidence")
    core._fields(obj["processor"], {"device", "clock"}, "processor")
    identity, cutoff, packets, delivered = inbox._clock_prefix(path, receipt, MAX_ROWS)
    if (identity["run_id"], identity["seq"], identity["predictor"], cutoff) != (
            obj["run_id"], seq, predictor, now):
        raise ValueError("Wrong run, sequence, predictor or receipt cutoff")
    streams = identity["streams"]
    domains = {_domain(meta) for meta in streams.values()}
    # Upstream evidence can reach the consumer after the actual data.
    # A later proof must not retroactively authorize a historical decision.
    proofs = obj["receipts"]
    if not isinstance(proofs, list) or len(proofs) > MAX_ROWS:
        raise ValueError("Expected bounded prefix receipts")
    known = {}
    for proof in proofs:
        core._fields(proof, {"stream", "n", "epoch", "ready_ns", "visible_ns", "known_ns"},
                     "prefix receipt")
        stamp = proof.pop("known_ns")
        key = (core._identifier(proof["stream"], "stream"),
               core._integer(proof["n"], "n", 0, 2**32 - 1))
        if stamp is not None:
            known[key] = core._integer(stamp, "known_ns", 0, core._SAFE_INT)
    result = _evaluate(obj, packets, streams, domains, now, False)
    result.update(schema="kinet.confirmed-prefix/1", run_id=obj["run_id"])
    confirmed = []
    for row in result["rows"]:
        batch, stamp = delivered[row["stream"], row["n"]]
        # The producer's local availability interval must finish before the
        # independently observed downstream delivery on the reference timeline.
        seen = known.get((row["stream"], row["n"]))
        if (seen is not None and row["visible_ns"][1] <= seen <= now
                and row["visible_ns"][1] <= stamp <= now):
            row["evidence_known_ns"] = seen
            row["upstream_visible_ns"] = row.pop("visible_ns")
            row.update(batch=batch, predictor_visible_ns=stamp)
            confirmed.append(row)
    result["rows"] = confirmed
    return result, identity, packets, delivered


def roll(path, receipt, evidence, *, evidence_sha256, seq, predictor, epoch, as_of_ns,
         previous=None, previous_sha256=None):
    """Seal one bounded inbox segment. Keep the returned checkpoint bytes and digest together."""
    from .workspace import encode

    obj = _parse(evidence, evidence_sha256)
    # The independently pinned producer proof names its predecessor. A caller
    # cannot substitute an older, but otherwise valid, checkpoint.
    if not isinstance(obj, dict) or obj.get("schema") != "kinet.clock-roll/1" or "previous" not in obj:
        raise ValueError("Expected rolling clock evidence")
    if obj.pop("previous") != previous_sha256 or (previous is None) != (previous_sha256 is None):
        raise ValueError("Wrong segment predecessor")
    obj["schema"] = "kinet.clock-prefix/1"
    result, identity, packets, delivered = _join(path, receipt, obj, seq, predictor, epoch, as_of_ns)
    identity.update(reference=result["reference"], processor=result["processor"], epoch=epoch)
    high, retained, index, last = {}, [], 1, -1
    if previous is not None:
        if (not isinstance(previous, bytes) or len(previous) > core.MAX_TEXT_BYTES
                or sha256(previous).hexdigest() != previous_sha256):
            raise ValueError("Checkpoint digest mismatch")
        prior = decode(previous.decode("utf-8"))
        core._fields(prior, {"schema", "identity", "index", "previous", "high",
                             "receipt", "proof_sha256", "window"}, "checkpoint")
        if prior["schema"] != "kinet.clock-checkpoint/1" or prior["identity"] != identity:
            raise ValueError("Changed clock, epoch or source. Start a separate chain")
        last = prior["window"]["as_of_ns"]
        if as_of_ns <= last:
            raise ValueError("Segment cutoffs must strictly increase")
        index = prior["index"] + 1
        high = prior["high"]
        retained = [row for row in prior["window"]["rows"]
                    if as_of_ns - row["capture_ns"][0] <= clocks.TTL_NS[row["stream"]]]
    for key, packet in sorted(packets.items()):
        stream, n = key
        if delivered[key][1] <= last:
            raise ValueError("Delivery behind sealed boundary")
        counter, stamp = high.get(stream, (-1, -1))
        if n <= counter or packet["source_ns"] <= stamp:
            raise ValueError("Overlapping counter or clock reset across segments")
        high[stream] = [n, packet["source_ns"]]
    for row in result["rows"]:
        row["segment"] = index
    if len(retained) + len(result["rows"]) > MAX_ROWS:
        raise ValueError("Active window exceeds 4096 rows")
    result.update(schema="kinet.rolling-window/1", rows=retained + result["rows"])
    state = dict(schema="kinet.clock-checkpoint/1", identity=identity, index=index,
                 previous=previous_sha256, high=high, receipt=receipt,
                 proof_sha256=evidence_sha256, window=result)
    data = encode(state).encode("utf-8")
    if len(data) > core.MAX_TEXT_BYTES:
        raise ValueError("Checkpoint exceeds 16 MiB")
    return result, data


def recover(root, catalog, *, catalog_sha256, as_of_ns, resume=None):
    """Replay a pinned catalog or verify its last segment from a pinned predecessor.

    The catalog is a trusted, externally retained description of one exact cut.
    A shortcut verifies the suffix only. No path comes from the catalog.
    """
    from . import archive_store as store

    root = store.directory(root)
    manifest = _parse(catalog, catalog_sha256)
    core._fields(manifest, {"schema", "seq", "epoch", "predictor", "segments"}, "catalog")
    segments = manifest["segments"]
    if (manifest["schema"] != "kinet.clock-catalog/1" or type(segments) is not list
            or not 1 <= len(segments) <= 4096):
        raise ValueError("Expected a catalog of 1 to 4096 sealed segments")
    last = -1
    for entry in segments:
        core._fields(entry, {"receipt", "as_of_ns", "proof_sha256", "checkpoint_sha256"}, "segment")
        last = core._integer(entry["as_of_ns"], "cutoff", last + 1, core._SAFE_INT)
        if not all(store._digest(entry[k]) for k in ("receipt", "proof_sha256", "checkpoint_sha256")):
            raise ValueError("Invalid segment digest")
    if core._integer(as_of_ns, "as_of_ns", 0, core._SAFE_INT) != last:
        raise ValueError("Catalog does not end at the requested cutoff")
    index = 0
    previous = pin = None
    if resume is not None:
        if len(segments) < 2 or not isinstance(resume, bytes) or len(resume) > core.MAX_TEXT_BYTES:
            raise ValueError("Expected a bounded predecessor")
        index = len(segments) - 1
        pin = segments[index - 1]["checkpoint_sha256"]
        if sha256(resume).hexdigest() != pin:
            raise ValueError("Stale or corrupt predecessor. Rebuild without resume")
        previous = resume
    for number in range(index, len(segments)):
        entry = segments[number]
        source = root / f"proof-{number:04d}.json"
        size = store.regular(source).st_size
        if size > LIMIT:
            raise ValueError("Clock proof exceeds size limit")
        with source.open("rb") as f:
            evidence = f.read(size + 1)
        if len(evidence) != size:
            raise ValueError("Clock proof length changed during recovery")
        view, previous = roll(root / f"box-{number:04d}", entry["receipt"], evidence,
                              evidence_sha256=entry["proof_sha256"], seq=manifest["seq"],
                              predictor=manifest["predictor"], epoch=manifest["epoch"],
                              as_of_ns=entry["as_of_ns"], previous=previous, previous_sha256=pin)
        pin = sha256(previous).hexdigest()
        if pin != entry["checkpoint_sha256"]:
            raise ValueError("Rebuilt checkpoint differs from the trusted catalog")
    return view, previous


def inspect_history(root, catalog, *, catalog_sha256, as_of_ns, candidate=None):
    """Check all originals before advising on one optional derived cache file."""
    window, state = recover(root, catalog, catalog_sha256=catalog_sha256, as_of_ns=as_of_ns)
    entries = _parse(catalog, catalog_sha256)["segments"]
    role, digest, matched = "not-supplied", None, None
    if candidate is not None:
        if not isinstance(candidate, bytes) or len(candidate) > core.MAX_TEXT_BYTES:
            raise ValueError("Expected a bounded checkpoint")
        digest = sha256(candidate).hexdigest()
        role = "unrecognized"
        for i, entry in enumerate(entries):
            if entry["checkpoint_sha256"] == digest:
                matched = entry["as_of_ns"]
                role = ("current" if i == len(entries) - 1 else
                        "predecessor" if i == len(entries) - 2 else "historical")
                break
    return dict(schema="kinet.clock-inspection/1", catalog_sha256=catalog_sha256,
                as_of_ns=as_of_ns, verified_segments=len(entries), count=len(window["rows"]),
                checkpoint_sha256=sha256(state).hexdigest(), candidate_sha256=digest,
                role=role, candidate_as_of_ns=matched, can_resume=role == "predecessor")
