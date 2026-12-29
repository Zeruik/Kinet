"""Standalone offline exchange entry point."""
import argparse
import json
from pathlib import Path
import runpy
import sys
from zipfile import ZipFile


def sample():
    from tools.exchange import inspect, digest
    parser = argparse.ArgumentParser(description="Write a fresh synthetic exchange")
    parser.add_argument("operation", choices=["sample"])
    parser.add_argument("name", choices=["walk", "cart", "expired"])
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    with ZipFile(sys.argv[0]) as archive:
        data, csv = [archive.read(f"samples/{args.name}/{file}") for file in ("manifest.json", "decisions.csv")]
    seal = digest(data)
    result = inspect(data, seal, csv)
    args.folder.mkdir()
    for name, payload in (("decisions.csv", csv), ("manifest.json", data)):
        with (args.folder/name).open("xb") as stream:
            stream.write(payload)
    print(json.dumps(dict(manifest_sha256=seal, windows=result["windows"], outcomes=result["outcomes"])))


if __name__ == "__main__":
    if sys.argv[1:2] == ["sample"]:
        try:
            sample()
        except (OSError, ValueError):
            sys.exit("Check the SDK and choose a new writable directory")
    else:
        runpy.run_module("tools.exchange", run_name="__main__")
