"""Hosted-only smoke test for unmodified MotriLoom Core v0.1.8 CSV reader files."""
from hashlib import sha256
from pathlib import Path
import sys

PINS = {
    "__init__.py": "5c217579005050eb95b3a1c06ba17d4cb2b0eca148cadafdc06948b48b8f8f30",
    "common.py": "8b6825474e4ec2397aa4ce31fafba07ac286cf65d5930e58f81633c6d6309a39",
    "tables.py": "214e87db4ece9a8f4dcf796426d3ff8bddb3e318526e3767da593d11d0e4b9ba",
}


def check(root):
    package = root / "motriloom"
    if {f.name for f in package.iterdir()} != set(PINS):
        raise ValueError("Unexpected peer files")
    for name, digest in PINS.items():
        if sha256((package / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Public peer source mismatch")
    sys.path.append(str(root))
    from motriloom.tables import read_table, unit_of

    for stream, start, field, scale in (("imu", 3996, "ax_m_s2", 1000), ("vision", 496, "cx_m", 100)):
        table = read_table(root / (stream + ".csv"))
        stats = table.time_profile("timestamp_ns", "ns", "subject", "session", "experiment")
        assert stats["groups"] == 1 and not any(stats[k] for k in ("duplicates", "invalid", "reordered"))
        assert unit_of("timestamp_ns") == "ns" and len(table.rows) == 4
        for n, row in enumerate(table.rows, start):
            assert int(row["source_n"]) == n and float(row[field]) == n / scale
            assert int(row["capture_lo_ns"]) <= int(row["timestamp_ns"]) < int(row["visible_ns"]) == 23010000000
        print("MotriLoom v0.1.8 read_table", stream, len(table.rows), stats)


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
