"""Install the offline climate source tool in a new, side-by-side directory."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import tempfile

FILES = ("LICENSE", "NOTICE", "docs/OBSERVATIONS.md", "tools/observations.py",
         "kinet/__init__.py", "kinet/observations.py", "kinet/observation_view.py",
         "kinet/web/observation-core.js", "kinet/web/observation-editor.js")


def install(dest):
    src = Path(__file__).resolve().parents[1]
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("Choose a new version directory")
    sums = {}
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        stage = Path(temp)/"climate"
        for name in FILES:
            file = src/name
            if not file.is_file() or file.is_symlink():
                raise ValueError("Incomplete source")
            raw = file.read_bytes()
            target = stage/name
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(raw)
            if raw != target.read_bytes():
                raise OSError("Copy differs")
            sums[name] = sha256(raw).hexdigest()
        (stage/"files.json").write_text(json.dumps(sums,sort_keys=True), encoding="ascii")
        if dest.exists() or dest.is_symlink():
            raise FileExistsError("Destination changed")
        stage.rename(dest)
    return sums


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target",type=Path)
    try:
        print(json.dumps(install(parser.parse_args().target)))
    except (ValueError,OSError) as exc:
        parser.error("Installation refused. Check source, parent and new destination.")
