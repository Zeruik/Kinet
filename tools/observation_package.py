"""Exercise actual offline release slots. Only synthetic inputs and pinned old ZIPs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PY = [sys.executable,"-I","-S","-B","-X","utf8"]


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def exercise(root, old, dist, native, browser):
    suffix = "-windows-x64" if native else ""
    kind = suffix or "-portable"
    prev, current = "0.10.0"+suffix, "0.12.1"+suffix
    slots = root/("升级 测试"+kind)
    source = root/"input"/"observations.csv"
    expected = root/"expected"
    before = {f:sha(f) for d in [root/"input",expected,root/"review"] for f in d.iterdir()}
    archive = dist/("kinet-0.12.1"+kind+".zip")
    prior = old/("kinet-0.10.0"+kind+".zip")

    def manager(*args, cancel=False, reject=False):
        p = subprocess.run([*PY,ROOT/"tools/lifecycle.py","--root",slots,*args],
                           input=b"n\n" if cancel else b"",capture_output=True,timeout=150)
        if reject:
            assert p.returncode and b"Traceback" not in p.stderr
        elif cancel:
            assert p.returncode in (130,2) and b"Cancelled before installation" in p.stderr
        else:
            assert not p.returncode,p.stderr.decode("utf8","replace")[:400]
        return p.stdout.strip()

    run = ("run","--")
    climate = (*run,"observations")
    manager("install",prior,"--sha256",sha(prior),"--activate")
    assert manager(*run,"--version")==b"Kinet 0.10.0"
    manager(*climate,"--help",reject=True)
    data = slots/"data"
    original = data/"original.csv"
    original.write_bytes(source.read_bytes())
    new = ("install",archive,"--checksums",dist/"SHA256SUMS")
    manager(*new,"--confirm",cancel=True)
    assert not (slots/"programs"/current).exists()
    assert manager(*run,"--version")==b"Kinet 0.10.0"
    manager(*new,"--activate")
    assert manager(*run,"--version")==b"Kinet 0.12.1"
    program = slots/"programs"/current/"kinet.pyz"
    assert sha(program)==sha(dist/"kinet-0.12.1.pyz")
    studio = root/("studio"+kind)
    manager(*climate,"studio",studio)
    assert sha(studio/"review.html")==sha(root/"review"/"review.html")
    manager(*climate,"studio",studio,reject=True)
    receipt = expected
    if browser:
        receipt = root/("received"+kind)
        receipt.mkdir()
        env = dict(os.environ,KINET_REVIEW=str(studio/"review.html"), KINET_RECEIVED=str(receipt),
                   KINET_PYTHON=sys.executable)
        subprocess.run(["node",ROOT/"tools/ui-smoke.mjs",program,"observations"],
                       env=env,check=True,timeout=140)
    files = [receipt/name for name in ("mapping.json","quality.json","features.jsonl")]
    pins = [sha(source),sha(expected/"mapping.json")]
    result = json.loads(manager(*climate,"verify",original,*files,*pins))
    assert result["features_sha256"]==sha(expected/"features.jsonl")
    manager(*climate,"verify",original,*files[:2],root/"review"/"features.jsonl",*pins,reject=True)
    restored = data/"restored"
    manager(*climate,"review",original,files[0],*pins,restored)
    for f in files[1:]:
        assert sha(f)==sha(restored/f.name)
    keep = {f:sha(f) for f in [original,*restored.iterdir()]}
    manager("rollback")
    assert manager(*run,"--version")==b"Kinet 0.10.0"
    manager(*climate,"--help",reject=True)
    manager("activate",current)
    assert json.loads(manager(*climate,"verify",original,*files,*pins))==result
    manager("rollback")
    manager("uninstall",current)
    manager("uninstall",prev,"--deactivate")
    assert all(sha(f)==h for f,h in {**before,**keep}.items())
    print("Package verified",kind,f"{prev} -> cancel -> {current} -> {prev} -> {current} -> rollback + uninstall",
          result["verified"],sha(archive),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("root","old","dist"):
        p.add_argument(name,type=Path)
    p.add_argument("--native",action="store_true")
    p.add_argument("--browser",action="store_true")
    exercise(**vars(p.parse_args()))
