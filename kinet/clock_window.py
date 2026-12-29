"""Bounded offline feature windows with independent clock and delivery evidence."""

from hashlib import sha256

from . import clocks, core
from .workspace import decode

LIMIT = 2 * 1024 * 1024
MAX_ROWS = 4096


def _domain(obj):
    return (core._identifier(obj["device"], "device"),
            core._identifier(obj["clock"], "clock"))


def _proof(raw, digest, seq, predictor, epoch, recording):
    if not isinstance(raw, bytes) or len(raw) > LIMIT or raw.count(b"{") > MAX_ROWS + 128:
        raise ValueError("Expected bounded clock evidence")
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Clock evidence digest mismatch")
    obj = decode(raw.decode("utf-8"))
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
    processor = _domain(obj["processor"])
    domains = {_domain(meta[s]) for s, _ in packets} | {processor}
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
