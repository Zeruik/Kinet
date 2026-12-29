"""Reproducible, interpreter-free consumer kit. Only allow the sealed synthetic set."""
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kinet import __version__
from tools import build, install
from tools.sdk_demo import PINS

NAME = f"kinet-{__version__}-sdk.zip"


def archive(folder):
    entries = {name: build._text(ROOT / "tools" / name) for name in
               ("consumer.py", "consumer.mjs", "replay.mjs", "replay_receipt.py", "sdk_demo.py")}
    for name, src in (("README.md", "docs/SDK.md"), ("LICENSE", "LICENSE"),
                      ("NOTICE", "NOTICE"), ("EXAMPLES-LICENSE", "examples/LICENSE")):
        entries[name] = build._text(ROOT / src)
    for index, pin in enumerate(PINS):
        data = install.read_file(folder / f"state-{index}")
        if sha256(data).hexdigest() != pin:
            raise ValueError("unrecognized sample")
        entries[f"cut-{index+1}.json"] = data
    entries["SHA256SUMS"] = "".join(f"{sha256(b).hexdigest()}  {k}\n"
                                     for k, b in sorted(entries.items())).encode()
    return build._archive(entries)
