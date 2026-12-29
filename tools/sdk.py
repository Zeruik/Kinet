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
               ("consumer.py", "consumer.mjs", "replay.mjs", "replay_receipt.py", "sdk_demo.py",
                "interval_pair.mjs", "pair_policy.mjs", "exchange.mjs")}
    modules = {path: build._text(ROOT/path) for path in install.SOURCES if path.startswith("kinet/") and path.endswith(".py")}
    for name in ("interval_trial", "policy_trial", "roll_trial", "interval_pair", "pair_policy"):
        modules[f"tools/{name}.py"] = build._text(ROOT/f"tools/{name}.py")
    modules["tools/__init__.py"] = modules["examples/__init__.py"] = b""
    modules["examples/clock_window.py"] = build._text(ROOT/"examples/clock_window.py")
    modules["__main__.py"] = build._text(ROOT/"tools/pair_demo.py")
    entries["pair.pyz"] = build._archive(modules)
    from tools.audit import SAMPLES
    for name in ("research", "exchange"):
        modules[f"tools/{name}.py"] = build._text(ROOT/f"tools/{name}.py")
    modules["__main__.py"] = build._text(ROOT/"tools/exchange_entry.py")
    for path, expected in SAMPLES.items():
        data = install.read_file(ROOT/path)
        if sha256(data).hexdigest() != expected:
            raise ValueError("Unrecognized research fixture")
        modules["samples/"+path.removeprefix("examples/exchange/")] = data
    entries["exchange.pyz"] = build._archive(modules)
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
