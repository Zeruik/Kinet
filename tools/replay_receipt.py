"""Verify a Node validation receipt against a separately pinned Kinet checkpoint."""
import argparse
from hashlib import sha256
import json
from pathlib import Path


def _unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate key")
    return obj


def verify(checkpoint, checkpoint_sha256, receipt):
    """Return the exact receipt byte digest to persist with successful local work."""
    if (len(checkpoint) > 16 * 1024**2 or len(receipt) > 65536 or
            sha256(checkpoint).hexdigest() != checkpoint_sha256):
        raise ValueError("size or checkpoint digest")
    state = json.loads(checkpoint.decode("utf8"), object_pairs_hook=_unique)
    window = state["window"]
    if state["schema"] != "kinet.clock-checkpoint/1" or window["schema"] != "kinet.rolling-window/1":
        raise ValueError("unsupported producer")
    expected = dict(schema="kinet.replay-receipt/1", index=state["index"],
                    as_of_ns=window["as_of_ns"], identity=state["identity"], high=state["high"],
                    checkpoint_sha256=checkpoint_sha256, previous=state["previous"],
                    inbox_receipt=state["receipt"], proof_sha256=state["proof_sha256"],
                    count=len(window["rows"]))
    actual = json.loads(receipt.decode("utf8"), object_pairs_hook=_unique)

    def normalized(obj):
        # JavaScript prints integral doubles without a decimal point.
        if isinstance(obj, dict):
            return {k: normalized(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [normalized(v) for v in obj]
        if isinstance(obj, float) and obj.is_integer() and abs(obj) <= 2**53 - 1:
            return int(obj)
        return obj

    if not isinstance(actual, dict):
        raise ValueError("invalid receipt")
    for obj in (actual, expected):
        if "identity" in obj:
            obj["identity"] = normalized(obj["identity"])
    if json.dumps(actual, sort_keys=True, allow_nan=False) != json.dumps(expected, sort_keys=True, allow_nan=False):
        raise ValueError("receipt mismatch")
    return sha256(receipt).hexdigest()


def bounded(path, limit):
    with path.open("rb") as f:
        return f.read(limit + 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("pin")
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        print(verify(bounded(args.checkpoint, 16 * 1024**2), args.pin, bounded(args.receipt, 65536)))
    except (ValueError, TypeError, KeyError, OSError, RecursionError):
        parser.error("invalid checkpoint or receipt")
