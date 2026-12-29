"""Hosted-only test of the unmodified MotriLoom Core v0.1.11 table reader."""
from hashlib import sha256
from pathlib import Path
import sys

PINS = {
    "__init__.py": "af607065678f8e1a941ef3f5a2f400705299bae42fbed42ec029ab0a66d248f4",
    "common.py": "8b6825474e4ec2397aa4ce31fafba07ac286cf65d5930e58f81633c6d6309a39",
    "tables.py": "711912086b76caa64114e6e3386e868a2a33c0f3b777ba75c1e46a272bbd9828",
}


def check(root):
    package = root/"motriloom"
    if {p.name: sha256(p.read_bytes()).hexdigest() for p in package.iterdir()} != PINS:
        raise ValueError("Unexpected public peer files")
    sys.path.append(str(root))
    from motriloom.tables import read_table, unit_of, clock_basis

    source = root/"decisions.csv"
    before = sha256(source.read_bytes()).hexdigest()
    table = read_table(source)
    stats = table.time_profile("decision_ns", "ns", "subject", "session", "experiment")
    assert stats["groups"] == 4 and not any(stats[k] for k in ("invalid","duplicates","reordered"))
    assert unit_of("decision_ns") == "ns" and unit_of("cx[m]") == "m"
    assert unit_of("ax[m/s^2]") == "m/s^2" and clock_basis({"visible":"visible_ns"}) == "mapped"
    assert len(table.rows) == 12 and len({r["subject"] for r in table.rows}) == 3
    for i, r in enumerate(table.rows):
        assert r["session"] == f"visit{i//3}"
        if i in (4,7,9):
            assert not r["visible_ns"] and not r["cx[m]"] and not r["ax[m/s^2]"]
        else:
            assert int(r["visible_ns"]) == int(r["decision_ns"]) - 9_000_000
            assert float(r["cx[m]"]) == (167 + 8*(i%3) + i//3)/200
    assert sha256(source.read_bytes()).hexdigest() == before
    print("MotriLoom v0.1.11 verified 12 rows, 3 subjects, 4 sessions, 3 gaps", stats)


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
