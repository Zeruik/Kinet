"""MIT · TechABJ · Synthetic offline persistence fixture, integer milliseconds."""
import csv
import json
from pathlib import Path


def score(rows):
    decision, = [r for r in rows if r["kind"] == "prediction"]
    target, = [r for r in rows if r["kind"] == "target"]
    keys = ("schema", "sequence", "clock_domain", "epoch", "provenance")
    if any(r[k] != decision[k] for r in rows for k in keys):
        raise ValueError("Mixed provenance or clock domain")
    cut = int(decision["capture_ms"])
    if int(target["capture_ms"]) <= cut:
        raise ValueError("Expected a future target")
    known = [r for r in rows if r["kind"] == "observation" and r["quality"] in ("valid", "late")
             and r["angle_deg"] and r["predictor_visible_ms"] and int(r["capture_ms"]) <= cut]
    visible = [r for r in known if int(r["predictor_visible_ms"]) <= cut]

    def error(samples):
        if not samples:
            return None
        last = max(samples, key=lambda r: int(r["capture_ms"]))
        return abs(float(last["angle_deg"]) - float(target["angle_deg"]))

    return {"visible_error_deg": error(visible), "leaky_capture_error_deg": error(known),
            "provenance": decision["provenance"]}


if __name__ == "__main__":
    with Path(__file__).with_suffix(".csv").open(encoding="utf-8", newline="") as handle:
        print(json.dumps(score(list(csv.DictReader(handle)))))
