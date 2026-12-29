"""Check the exact Git index and every reachable release snapshot before publishing.

This intentionally conservative check is not a substitute for manual review.
It reports rule names and file names, never matched material.
"""

import argparse
from hashlib import sha256
from pathlib import Path
import re
import struct
import subprocess
import zlib

ROOT = Path(__file__).absolute().parent.parent
CONTACT = "zeruik@qq.com"
NAME = "TechABJ"
ALLOWED = re.compile(
    r"(?:[.]gitattributes|[.]gitignore|LICENSE|NOTICE|README(?:[.]zh-CN)?[.]md|CHANGELOG[.]md|"
    r"SECURITY[.]md|SBOM[.]md|[.]github/workflows/verify[.]yml|"
    r"kinet/(?:[a-z_]+[.]py|web/[a-z-]+[.](?:html|css|js|svg))|"
    r"tools/(?:[a-z_-]+[.](?:mjs|py)|windows/(?:launcher[.]c|kinet[.]rc|START[.]md))|"
    r"tests/[a-z_]+[.]py|assets/kinet(?:-dark|-light)?(?:-16|-32|-64|-256)?[.](?:svg|png|ico)|"
    r"examples/(?:LICENSE|[A-Za-z_-]+[.](?:md|py|csv))|"
    r"docs/(?:[.]nojekyll|[A-Z-]+[.]md|index[.]html|site[.](?:js|css)|"
    r"images/[a-z-]+[.]png|evidence/[a-z-]+[.]json))"
)
EMAIL = re.compile(r"(?<![a-zA-Z0-9_.+-])[a-zA-Z0-9_.+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PATTERNS = {
    "machine-path": re.compile(r"(?i)(?:\b[a-z]:[\\/](?:[a-z0-9_. -]+[\\/])|/(?:home|Users|mnt/[a-z])/[^\s/]+/|file:/{3}|\\\\[^\\\s]+\\Users\\)"),
    "private-key": re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----"),
    "session-link": re.compile(r"127\.0\.0\.1:\d+/#[-_A-Za-z0-9]{12,}"),
    "secret": re.compile(r"\b(?:gh[pousr]_[a-zA-Z0-9_]{24,}|github_pat_[a-zA-Z0-9_]{24,}|"
                         r"AKIA[A-Z0-9]{16}|sk-[A-Za-z0-9_-]{20,}|xox[baprs]-[A-Za-z0-9-]{12,})\b"),
    "auth-in-url": re.compile(r"https?://[^/\s:@]+:[^@\s/]+@"),
    "assigned-secret": re.compile(r"""(?ix)(?:api[_-]?key|token|password|client_secret)\s*[:=]\s*['"][^'"\s]{16,}['"]"""),
    "unreviewed-author": re.compile(r"(?i)(?:co-authored-by|signed-off-by):\s*\S+"),
}


def git(*args, data=None):
    return subprocess.run(["git", *args], input=data, cwd=ROOT, check=True,
                          stdout=subprocess.PIPE).stdout


def png(raw):
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return False
    offset, seen = 8, set()
    while offset + 12 <= len(raw):
        n = struct.unpack_from(">I", raw, offset)[0]
        tag = raw[offset + 4:offset + 8]
        if tag not in (b"IHDR", b"IDAT", b"IEND", b"PLTE", b"tRNS", b"cHRM", b"gAMA", b"sRGB", b"pHYs"):
            return False
        end = offset + 8 + n
        if end + 4 > len(raw) or zlib.crc32(raw[offset+4:end]) != struct.unpack_from(">I", raw, end)[0]:
            return False
        seen.add(tag)
        offset = end + 4
        if tag == b"IEND":
            return offset == len(raw) and {b"IHDR", b"IDAT"} <= seen
    return False


def icon(raw):
    if len(raw) < 70 or struct.unpack_from("<HHH", raw) != (0, 1, 4):
        return False
    offset = 70
    for i, dimension in enumerate((16, 32, 64, 0)):
        width, height, _, _, _, _, size, pos = struct.unpack_from("<BBBBHHII", raw, 6 + i * 16)
        if width != dimension or height != dimension or pos != offset or not png(raw[pos:pos+size]):
            return False
        offset += size
    return offset == len(raw)


def inspect_text(text, forbidden=()):
    errors = [name for name, pattern in PATTERNS.items() if pattern.search(text)]
    if any(addr.lower() != CONTACT for addr in EMAIL.findall(text)):
        errors.append("unapproved-email")
    if any(term.casefold() in text.casefold() for term in forbidden):
        errors.append("private-term")
    if "\0" in text:
        errors.append("binary-in-text")
    return errors


# Only these reproducible synthetic bytes are eligible for the nested example paths.
SAMPLES = {
    "examples/tabletop/first/ticket.json": "85b37732f208413a55a6ccff72830941de6ac39e43667052eaf34ce88f50f6e6",
    "examples/tabletop/first/causal.json": "720d6b489ad8c3b34ccfd5a70692ce2bdf1f53d33264ce7091a4c93c91707751",
    "examples/tabletop/next/ticket.json": "1a675bbc7985a233f9f6add78cb69c7cecff7c54644e7865acd7fbed0d70cd48",
    "examples/tabletop/next/causal.json": "e0e5b7c5f2352b940e69d6977b023bae6e4ada13645e27c2c10eb2e144a93f81",
    "examples/tabletop/receipt.json": "dad266b1b6b297f84d467885ba4ddf81c298d9e050d6983af4c3ae537e8bdb68",
    "examples/indoor/ordinary.jsonl": "4f94a683cf086b256f2f30ec46003664bc2a2afbe1fb058555cdf5d5cc3e8804",
    "examples/exchange/expired/decisions.csv": "4706bd197a991fc88601939d0d9032072293229dd79fb591d4b4dd3ca31aab48",
    "examples/exchange/expired/manifest.json": "28ffbc39a5e09635431b78f217c83730f44839f05e0b7d945875bdc8326508e0",
    "examples/exchange/cart/decisions.csv": "473b881c9066f831f3bcd355ea3134ead5fff3144a9e53b702cfa536c56cc090",
    "examples/exchange/cart/manifest.json": "926bcade295760a824d544e4678322d1f80c662caa8ed3bbebcb8e78d7553884",
    "examples/exchange/walk/decisions.csv": "acf1c9fb020d785cbcb458ddbd82406e599f91c0a7b625d5efcac384ea0aee8f",
    "examples/exchange/walk/manifest.json": "eee159eac737854f75022dd5c7a7450d5ab0062adc9e4cf237fa49b1d5173b3d",
}


def inspect_file(path, raw, forbidden=()):
    if path in SAMPLES and sha256(raw).hexdigest() != SAMPLES[path]:
        return ["unexpected-sample"]
    if (path not in SAMPLES and not ALLOWED.fullmatch(path)) or len(raw) > 2_000_000:
        return ["unexpected-file"]
    if path.endswith(".png"):
        return [] if png(raw) else ["png-integrity-or-metadata"]
    if path.endswith(".ico"):
        return [] if icon(raw) else ["ico-integrity-or-metadata"]
    try:
        return inspect_text(raw.decode("utf-8"), forbidden)
    except UnicodeDecodeError:
        return ["unreviewed-encoding"]


def scan(args):
    errors, entries = [], {}
    for actor in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        if not git("var", actor).decode().startswith(f"{NAME} <{CONTACT}> "):
            errors.append(("local-identity", actor))

    def collect(rows, index=False):
        for row in rows.split(b"\0"):
            if not row:
                continue
            fields, name = row.split(b"\t", 1)
            name = name.decode("utf-8")
            mode, second, third = fields.decode().split()
            if mode not in ("100644", "100755") or (index and third != "0"):
                errors.append(("unsafe-mode", name))
            oid = second if index else third
            entries.setdefault(oid, set()).add(name)

    collect(git("ls-files", "--stage", "-z"), index=True)
    if not entries:
        errors.append(("no-indexed-files", "index"))
    commits = git("rev-list", "--all").decode().splitlines()
    for commit in commits:
        author, email, committer, mail, message = git(
            "show", "-s", "--format=%an%x00%ae%x00%cn%x00%ce%x00%B", commit
        ).decode().split("\0", 4)
        if (author,email,committer,mail) != (NAME, CONTACT, NAME, CONTACT):
            errors.append(("unexpected-author", commit[:10]))
        errors.extend((rule, commit[:10]) for rule in inspect_text(message, args.forbid))
        collect(git("ls-tree", "-r", "-z", commit))
    if entries:
        objects = git("cat-file", "--batch", data=("\n".join(entries)+"\n").encode())
        pos = 0
        for sha, paths in entries.items():
            end = objects.index(b"\n", pos)
            oid, kind, length = objects[pos:end].decode().split()
            if oid != sha or kind != "blob":
                raise ValueError("Unexpected git object")
            raw = objects[end+1:end+1+int(length)]
            pos = end + int(length) + 2
            for path in sorted(paths):
                errors.extend((rule, path) for rule in inspect_file(path, raw, args.forbid))
    if git("diff", "--name-only"):
        errors.append(("unstaged-changes", "worktree"))
    if git("ls-files", "--others", "--exclude-standard"):
        errors.append(("unreviewed-files", "worktree"))
    for rule, path in errors:
        print(f"BLOCK {rule} · {path}")
    print(f"{len(entries)} unique objects, {len(commits)} commits, {len(errors)} findings")
    return int(bool(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forbid", action="append", default=[],
                        help="additional private string to exclude without echoing it")
    raise SystemExit(scan(parser.parse_args()))
