#!/usr/bin/env python3
"""G-ART A8 (P8 research): art-related file-name formats in the FRUA executables.

Status: STATIC, read only. playable: false. Nothing is run, nothing is written to an
install. Stdlib only.

What it does:
  * reads each named executable (default: CKIT.EXE, INSTALL.EXE, SOUND.EXE from the FRUA
    install) as bytes and extracts every printable-ASCII run of at least --min-len bytes,
    with its file offset (MEAS: the bytes are read from the file in this run);
  * keeps the runs that look like an art file name or a file-name format (a `%` format
    or a library extension .TLB/.CTL/.DAT/.GLB/.DSN/.LBM/.PCX/.ADV/.XMI/.FON) or that name an
    art family (PIC, CPIC, SPRI, BIGP, BACK, DUNGCOM, WILDCOM, RANDCOM, CBODY, COMSPR, TITLE,
    ALWAYS, ITEM, ICON, HEAD, BODY, 8X8, WALL, FRAME, MENU, GEN, MONST, TOPVIEW, FINAL, SQRPAC,
    BACPAC, SKY);
  * classifies each kept run by family and by kind: `format` (contains a `%` conversion),
    `file` (a literal NAME.EXT), or `family` (a bare family word, e.g. an identifier);
  * writes JSON to stdout, or to --out. --out must not sit inside an install folder.

Labels: every classification here is a NAME-BASED reading. A string that matches is a
candidate for what the engine reads; whether DOS reads it that way is an OBSERVED question
(docs/gfx-a4b-dos-resolver.md, docs/gfx-a4e-combat-palette-dos.md) and is not decided here.

Usage:
  python tools/gfx_a8_strings.py                       # default FRUA install, JSON to stdout
  python tools/gfx_a8_strings.py --frua "G:/Games/Unlimited Adventures" \
      --out data/work/gfx-a8/strings/strings.json

Exit codes: 0 written; 1 usage or environment error (missing exe, bad path); 2 refused
(output inside an install folder).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

SCHEMA = "openua.gfx-a8-strings"
SCHEMA_VERSION = 1
DEFAULT_FRUA = os.environ.get("OPENUA_FRUA_DOS") or "G:/Games/Unlimited Adventures"
DEFAULT_EXES = ("CKIT.EXE", "INSTALL.EXE", "SOUND.EXE")
DEFAULT_MIN_LEN = 4
MAX_RUN = 200  # longer runs are kept but truncated in the report

# Art family -> regex (case-insensitive, searched in the run). Order is the report order.
# Each entry names the FRUA library or per-id file family the string can build, so the
# report can be read against docs/gfx-frua-portrait-targets.md section 1.
FAMILIES = [
    ("PIC", r"pic(%c|[a-f]|%s)"),
    ("CPIC", r"cpic"),
    ("SPRIT", r"spri"),
    ("BIGPIC", r"bigp"),
    ("BACK", r"back(?![a-z])|back\d|back%|back\.(tlb|ctl)"),
    ("DUNGCOM", r"dung ?com"),
    ("WILDCOM", r"wild ?com"),
    ("RANDCOM", r"rand ?com"),
    ("CBODY", r"cbod"),
    ("COMSPR", r"comspr"),
    ("TITLE", r"title"),
    ("ALWAYS", r"always"),
    ("ITEM", r"item"),
    ("ICON", r"icon"),
    ("HEAD", r"head"),
    ("BODY", r"(?<!c)body"),
    ("8X8D", r"8x8d"),
    ("WALL", r"wall"),
    ("FRAME", r"frame"),
    ("MENU", r"menu"),
    ("GEN", r"gen\.(tlb|ctl|glb|dat)"),
    ("MONST", r"monst"),
    ("TOPVIEW", r"topview"),
    ("FINAL", r"final"),
    ("SQRPAC", r"sqrpac"),
    ("BACPAC", r"bacpac"),
    ("SKY", r"\bsky"),
]
FAMILY_RE = [(name, re.compile(rx, re.IGNORECASE)) for name, rx in FAMILIES]

# A literal file name with an extension the FRUA install or its docs use.
EXT_RE = re.compile(r"\.(tlb|ctl|dat|glb|dsn|lbm|pcx|adv|fon|xmi|voc|exe|cfg|txt|ad|sav)\b", re.IGNORECASE)
PCT_RE = re.compile(r"%[-+ #0]*\d*(?:\.\d+)?[dscux]")

# Families the study asks about (docs/gfx-a8-other-classes.md). A family with zero hits in
# every printable run of every executable has no literal or format string in the binary:
# that is MEAS, and it is evidence (not proof) that no FRUA code path builds that name.
INTEREST_FAMILIES = ["HEAD", "CHEAD", "BODY", "CBODY", "ICON", "ITEM", "TITLE", "FINAL",
                     "RANDCOM", "SQRPAC", "BACPAC", "DUNGCOM", "WILDCOM", "COMSPR", "SPRIT",
                     "CPIC", "PIC", "BIGPIC", "BACK", "ALWAYS", "TOPVIEW"]

# Structural checks used by the report (kept separate from the family table so that a
# change to a family regex does not change what counts as a format).
FORMAT_LIB_RE = re.compile(r"(%[-+ #0]*\d*[dscux].*\.(tlb|ctl|glb|dat)|\.(tlb|ctl|glb|dat).*%)", re.IGNORECASE)


def inside(path: Path, folder: Path) -> bool:
    try:
        path.resolve().relative_to(folder.resolve())
        return True
    except ValueError:
        return False


def printable_runs(data: bytes, min_len: int):
    """Yield (offset, text) for every printable-ASCII run of at least min_len bytes."""
    pattern = re.compile(rb"[\x20-\x7e]{%d,}" % min_len)
    for m in pattern.finditer(data):
        yield m.start(), m.group().decode("ascii")


def identifier_like(text: str) -> bool:
    """True for a run with no interior whitespace: a name or a format, not a sentence."""
    t = text.strip()
    return bool(t) and not re.search(r"\s", t)


def families_of(text: str) -> list[str]:
    """Families a run names. Prose (any interior space) names none, so 'beheaded' and
    'Combat icon' do not count as HEAD or ICON; the family table is otherwise unchanged."""
    if not identifier_like(text):
        return []
    return [name for name, rx in FAMILY_RE if rx.search(text)]


def kind_of(text: str) -> str | None:
    """format: has a % conversion; file: a literal NAME.EXT; family: neither."""
    if PCT_RE.search(text):
        return "format"
    if EXT_RE.search(text):
        return "file"
    return None


def keep(text: str) -> bool:
    """Keep a run if it is a format or file name, or names an art family."""
    if PCT_RE.search(text) and (EXT_RE.search(text) or families_of(text)):
        return True
    if EXT_RE.search(text):
        return True
    fams = families_of(text)
    # A bare family word is only kept when it is short enough to be an identifier or a
    # name, not a sentence: this drops prose (e.g. "The title screen is ...").
    return bool(fams) and len(text) <= 40 and " " not in text.strip()


def family_hits(data_runs: list[str]) -> dict:
    """Count, per interest family, the printable runs (all, not only kept) that name it.
    Uses families_of, so prose never counts."""
    out = {fam: 0 for fam in INTEREST_FAMILIES}
    for t in data_runs:
        for fam in families_of(t):
            if fam in out:
                out[fam] += 1
    return out


def classify_exe(path: Path, min_len: int) -> dict:
    data = path.read_bytes()
    runs_total = 0
    kept = []
    all_texts = []
    for off, text in printable_runs(data, min_len):
        runs_total += 1
        all_texts.append(text)
        if not keep(text):
            continue
        k = kind_of(text)
        fams = families_of(text)
        kept.append({
            "offset": off,
            "offset_hex": "0x%x" % off,
            "text": text[:MAX_RUN],
            "kind": k or "family",
            "families": fams,
            "is_format_library": bool(FORMAT_LIB_RE.search(text)),
        })
    return {
        "name": path.name,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "printable_runs": runs_total,
        "kept": len(kept),
        "family_hits_all_runs": family_hits(all_texts),
        "strings": kept,
    }


def summarise(files: list[dict]) -> dict:
    by_family: dict[str, dict] = {}
    for f in files:
        for s in f["strings"]:
            for fam in s["families"] or ["(unclassified)"]:
                row = by_family.setdefault(fam, {"count": 0, "formats": [], "files": [], "literal": []})
                row["count"] += 1
                if s["kind"] == "format" and s["text"] not in row["formats"]:
                    row["formats"].append(s["text"])
                if s["kind"] == "file" and s["text"] not in row["literal"]:
                    row["literal"].append(s["text"])
                if f["name"] not in row["files"]:
                    row["files"].append(f["name"])
    for row in by_family.values():
        row["formats"].sort()
        row["literal"].sort()
    return dict(sorted(by_family.items()))


def build_report(frua: Path, exe_names, min_len: int) -> dict:
    files = []
    missing = []
    for name in exe_names:
        p = frua / name
        if not p.is_file():
            missing.append(name)
            continue
        files.append(classify_exe(p, min_len))
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": "tools/gfx_a8_strings.py",
        "status": "STATIC name extraction, read only. playable: false.",
        "playable": False,
        "labels": {
            "MEAS": "read from the executable bytes in this run",
            "HYPOTHESIS": "a name-based reading; DOS use is decided by a DOS run, not here",
        },
        "install": str(frua),
        "min_len": min_len,
        "missing": missing,
        "by_family": summarise(files),
        "absent_families": absent_families(files),
        "files": [{k: v for k, v in f.items() if k != "strings"} for f in files],
        "strings": [dict(s, file=f["name"]) for f in files for s in f["strings"]],
    }


def absent_families(files: list[dict]) -> list[str]:
    """Interest families with zero hits in every printable run of every executable read."""
    total = {fam: 0 for fam in INTEREST_FAMILIES}
    for f in files:
        for fam, n in f["family_hits_all_runs"].items():
            total[fam] += n
    return [fam for fam in INTEREST_FAMILIES if total[fam] == 0]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Extract art-related file-name formats from the FRUA executables (read only).")
    ap.add_argument("--frua", default=DEFAULT_FRUA, help="FRUA install folder (read only)")
    ap.add_argument("--exe", action="append", default=None, help="executable name in the install (repeatable)")
    ap.add_argument("--min-len", type=int, default=DEFAULT_MIN_LEN)
    ap.add_argument("--out", default=None, help="write JSON here (must not be inside the install)")
    args = ap.parse_args(argv)

    frua = Path(args.frua)
    if not frua.is_dir():
        print("FRUA install folder not found: %s" % frua, file=sys.stderr)
        return 1
    exe_names = tuple(args.exe) if args.exe else DEFAULT_EXES
    if args.min_len < 3:
        print("--min-len must be at least 3", file=sys.stderr)
        return 1

    if args.out:
        out = Path(args.out)
        if inside(out, frua):
            print("refused: output is inside the FRUA install: %s" % out, file=sys.stderr)
            return 2

    report = build_report(frua, exe_names, args.min_len)
    if not report["files"]:
        print("no executable found in %s (wanted %s)" % (frua, ", ".join(exe_names)), file=sys.stderr)
        return 1
    text = json.dumps(report, indent=2, ensure_ascii=True) + "\n"
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="ascii")
        print("wrote %s (%d kept strings)" % (out, len(report["strings"])))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
