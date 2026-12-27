"""Recreate the original Kinet vector marks, then pack browser-rendered PNGs."""

import argparse
import struct
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
SIZES = (16, 32, 64, 256)
PALETTES = {
    "dark": ("#101C31", "#36D4CC", "#B9FCF4", "#F1F6FC"),
    "light": ("#F2F7FA", "#007E7E", "#075659", "#101C31"),
}

# Purpose-drawn lettering. The first diagonal shares the mark's motion angle.
NAME = """<path d="M77 13h8v18l16-18h10L93 33l19 22h-11L85 36v19h-8z
M115 25h8v30h-8zM119 11a4.7 4.7 0 1 1 0 9.4 4.7 4.7 0 1 1 0-9.4
M130 25h7.5v4Q141 24 148 24c8 0 12 5 12 13v18h-8V39q0-8-6-8c-5 0-8 3-8 9v15h-8z
M196 42h-22q1 7 9 7 5 0 9-4l4 5q-5 6-14 6c-10 0-16-6-16-16 0-9 6-16 15-16 10 0 16 7 15 18
M174 36.5h14q-1-6-7-6t-7 6
M203 17h8v8h9v7h-9v12q0 5 4 5 2 0 4-1l2 6q-3 2-8 2c-7 0-10-4-10-11V32h-5v-7h5z"
fill-rule="evenodd"/>"""


def vectors():
    ASSETS.mkdir(exist_ok=True)
    source = (ROOT / "kinet/web/mark.svg").read_text("utf-8")
    ElementTree.fromstring(source)
    drawing = source.split(">", 1)[1].split("</svg>", 1)[0].strip()
    for theme, (bg, main, accent, text) in PALETTES.items():
        mark = drawing.replace("#36D4CC", main).replace("#B9FCF4", accent)
        for size in SIZES:
            body = mark
            if size == 16:
                # Remove the subordinate trace and open up the junction at favicon scale.
                body = f"""<path d="M11 48V16m0 18h12L45 13M23 34l21 18M33 24l8 12h12"
stroke="{main}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>
<circle cx="46" cy="13" r="5" fill="{accent}"/><circle cx="45" cy="52" r="5" fill="{accent}"/>"""
            icon = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 64 64" fill="none">
  <title>Kinet · TechABJ</title>
  <rect width="64" height="64" rx="14" fill="{bg}"/>
  <g transform="translate(3.2 3.2) scale(.9)">{body}</g>
</svg>
"""
            ElementTree.fromstring(icon)
            (ASSETS / f"kinet-{theme}-{size}.svg").write_bytes(icon.encode())
        wordmark = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 230 64" width="345" height="96" fill="none">
  <title>Kinet · TechABJ</title>
  {mark}
  <g fill="{text}">{NAME}</g>
</svg>
"""
        ElementTree.fromstring(wordmark)
        (ASSETS / f"kinet-{theme}.svg").write_bytes(wordmark.encode())


def pack(folder):
    entries = []
    for theme in PALETTES:
        for size in SIZES:
            name = f"kinet-{theme}-{size}.png"
            data = (folder / name).read_bytes()
            if (not data.startswith(b"\x89PNG\r\n\x1a\n") or
                    struct.unpack(">II", data[16:24]) != (size, size)):
                raise ValueError("Invalid raster or mismatched dimensions")
            (ASSETS / name).write_bytes(data)
            if theme == "dark":
                entries.append((size, data))
    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    for size, data in entries:
        header += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    (ASSETS / "kinet.ico").write_bytes(header + b"".join(data for _, data in entries))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pack", type=Path)
    args = parser.parse_args()
    vectors()
    if args.pack:
        pack(args.pack)
