#!/usr/bin/env python3
"""Pool of Radiance retail install -> per-file coverage matrix.

Status: INVENTORY ONLY. ``playable: false``. Nothing here is a conversion or a
runtime result. The matrix answers one planning question for every file in a
retail install: what do we know about it, what does the repo say about it, and
which milestone (docs/por-conversion-plan.md, M2-M6) is blocked by it.

What it does
  * Reads an install folder strictly read-only: the top level plus one level of
    subfolders. Every file is opened ``"rb"``; nothing is written, renamed,
    deleted or executed. Symlinks are recorded and never followed.
  * Hashes each file (SHA-256) and records its size and kind (DAX archive, DAT,
    EXE, OVR, CFG, other).
  * For each DAX archive, parses the container and decodes every block with the
    existing decoders imported from ``tools/por_map.py`` (``parse_dax``,
    ``rle_decode``, ``decode_gen1_geo``) and ``tools/por_8x8d.py``
    (``check_block``). A block that fails to decode is listed by id with the
    reason; the scan continues.
  * Attaches a static row from ``FAMILY_RULES``: the existing decoder/tool, its
    documented status (``decoded`` / ``framing-only`` / ``hypothesis`` /
    ``unknown``) with the doc that says so, the intended FRUA/OpenUA target, and
    the milestone. A target not established in the repo is written as
    ``not decided``. Nothing is marked ``verified`` here.
  * Writes ``por_coverage_matrix.json`` (machine-readable) and
    ``por_coverage_matrix.md`` (Markdown table) into an explicit output folder.

What it refuses
  * An output folder inside the install folder.
  * An output folder inside this repository unless it is under ``data/``
    (git-ignored). Retail-derived output never lands in tracked source.

Usage
  python3 tools/por_coverage_matrix.py --install "G:/Games/Pool of Radiance/POOLRAD" \
      --out data/work/por-coverage

Stdlib only, apart from the imports of sibling tools listed above.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

from por_convert import PorSourceError, validate_output_dir
from por_map import PorMapError, decode_gen1_geo, parse_dax, rle_decode
from por_8x8d import check_block

SCHEMA = "openua.por-coverage-matrix"
SCHEMA_VERSION = 1
STATUS = "inventory-only"
PLAYABLE = False
DEFAULT_INSTALL = Path("G:/Games/Pool of Radiance/POOLRAD")
REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = REPO_ROOT / "data" / "work" / "por-coverage"

STATUS_VALUES = ("decoded", "framing-only", "hypothesis", "unknown")
MILESTONES = ("M2", "M3", "M4", "M5", "M6")

# --------------------------------------------------------------------------
# Static knowledge table. Every row cites a doc in the repo. A file that
# matches no rule is "unknown / not decided / M6". Keep this table honest:
# change a status only when the cited doc changes.
# --------------------------------------------------------------------------

FAMILY_RULES = [
    {
        "pattern": r"GEO\d+\.DAX",
        "family": "GEO map block (Gen1 model)",
        "decoder": "tools/por_map.py decode_gen1_geo",
        "check": "gen1-geo",
        "status": "decoded",
        "status_doc": "docs/por-converter.md",
        "target": "geometry",
        "milestone": "M4",
        "notes": "Block layout decodes; compass labels not established; "
                 "block-to-area and start entry unresolved.",
    },
    {
        "pattern": r"WALLDEF\d+\.DAX",
        "family": "WALLDEF wall-definition bank",
        "decoder": "tools/por_walls.py census_walldef",
        "check": None,
        "status": "framing-only",
        "status_doc": "docs/por-converter.md",
        "target": "wall art",
        "milestone": "M2",
        "notes": "Records counted; WALLDEF slot -> 8X8D binding unresolved "
                 "(every reading fails its gate).",
    },
    {
        "pattern": r"8X8D\d\.DAX",
        "family": "8X8D 8x8 tile bank",
        "decoder": "tools/por_8x8d.py check_block",
        "check": "standard-frame-8x8",
        "status": "framing-only",
        "status_doc": "docs/por-8x8d-blocks.md",
        "target": "wall art",
        "milestone": "M2",
        "notes": "Standard-frame check; palette is assumed IBM EGA; no tile "
                 "bound to a slot; PoR item order unverified.",
    },
    {
        "pattern": r"ECL\d\.DAX",
        "family": "ECL event-script block",
        "decoder": "tools/por_ecl.py (framing); tools/por_ecl_text_diagnostic.py",
        "check": None,
        "status": "framing-only",
        "status_doc": "docs/por-ecl-decoder.md",
        "target": "event script",
        "milestone": "M5",
        "notes": "Instruction framing and candidate edges only; no opcode "
                 "semantics. The 0x80 6-bit text codec is static code evidence "
                 "(docs/por-ecl-codec-static-probe.md), not screen-verified: M3.",
    },
    {
        "pattern": r"GAME\.OVR",
        "family": "GAME.OVR overlay (program code)",
        "decoder": "static 8086 probes, e.g. tools/por_candidate_procs.py",
        "check": None,
        "status": "framing-only",
        "status_doc": "docs/por-area-evidence.md",
        "target": "n/a (program code)",
        "milestone": "M2",
        "notes": "Evidence source, not content. Holds the WALLDEF layout owner "
                 "and the GEO fill; no content decoded from it.",
    },
    {
        "pattern": r"START\.EXE",
        "family": "START.EXE (program code)",
        "decoder": "static probes, e.g. tools/por_int3f_handler.py",
        "check": None,
        "status": "framing-only",
        "status_doc": "docs/por-int3f-handler.md",
        "target": "n/a (program code)",
        "milestone": "M2",
        "notes": "Evidence source, not content. INT 3Fh vector sites located; "
                 "handler semantics not established.",
    },
    {
        "pattern": r"SAVGAM[AJ]\.DAT",
        "family": "saved-game snapshot (two pinned saves)",
        "decoder": "tools/por_save_state_probe.py",
        "check": None,
        "status": "hypothesis",
        "status_doc": "docs/por-save-state-probe.md",
        "target": "save/other",
        "milestone": "M6",
        "notes": "Byte observations and candidate fields only; not a save "
                 "schema; runtime_established false.",
    },
    {
        "pattern": r"CHRDAT[AJ]\d\.(SAV|ITM|SPC)",
        "family": "party character record",
        "decoder": "none",
        "check": None,
        "status": "unknown",
        "status_doc": "docs/por-save-state-probe.md",
        "target": "save/other (party state)",
        "milestone": "M6",
        "notes": "Character records; location fields not checked in the repo.",
    },
    {
        "pattern": r"ITEMS|ITEM\d\.DAX",
        "family": "item data / item graphics",
        "decoder": "none",
        "check": None,
        "status": "unknown",
        "status_doc": "-",
        "target": "item",
        "milestone": "M6",
        "notes": "Not started as a converter (docs/por-conversion-plan.md). "
                 "Role of each file not classified.",
    },
    {
        "pattern": r"MON\d(CHA|ITM|SPC)\.DAX",
        "family": "monster record / graphics / special",
        "decoder": "none",
        "check": None,
        "status": "unknown",
        "status_doc": "-",
        "target": "monster",
        "milestone": "M6",
        "notes": "Not started as a converter (docs/por-conversion-plan.md).",
    },
    {
        "pattern": r"POOL\.CFG",
        "family": "install configuration",
        "decoder": "none",
        "check": None,
        "status": "unknown",
        "status_doc": "-",
        "target": "not decided",
        "milestone": "M6",
        "notes": "Named in the DOS open log only.",
    },
    {
        "pattern": r"(PIC|CPIC|SPRIT|BODY|CBODY|HEAD|CHEAD|TITLE|ICON|BACPAC"
                   r"|COMSPR|DUNGCOM|RANDCOM|WILDCOM|SQRPACI|FINAL5)\d*\.DAX",
        "family": "picture / sprite / UI art bank",
        "decoder": "tools/dax container + RLE (this tool, via por_map)",
        "check": None,
        "status": "framing-only",
        "status_doc": "docs/dax-format.md",
        "target": "not decided",
        "milestone": "M6",
        "notes": "Container and RLE pass; pixel content not decoded for PoR. "
                 "dax-format.md section 4c: complex-frame variant unsolved "
                 "(CoK/DoK evidence).",
    },
    {
        "pattern": r".*\.DAX",
        "family": "unclassified DAX archive",
        "decoder": "tools/dax container + RLE (this tool, via por_map)",
        "check": None,
        "status": "framing-only",
        "status_doc": "docs/dax-format.md",
        "target": "not decided",
        "milestone": "M6",
        "notes": "Container and RLE only.",
    },
]

FALLBACK_ROW = {
    "family": "unclassified file",
    "decoder": "none",
    "check": None,
    "status": "unknown",
    "status_doc": "-",
    "target": "not decided",
    "milestone": "M6",
    "notes": "No rule in FAMILY_RULES.",
}

EXT_KIND = {".DAX": "DAX archive", ".DAT": "DAT", ".EXE": "EXE",
            ".OVR": "OVR", ".CFG": "CFG"}

# Ranked blockers, printed into the Markdown report header. The hand-written
# version lives in docs/por-coverage-matrix.md; keep the two in step.
BLOCKERS = [
    "M1 runtime ground truth is the root blocker: no original-screen or guest-RAM "
    "observation exists yet, so every 'hypothesis' row stays hypothesis (see "
    "docs/por-conversion-plan.md).",
    "M2 (wall art) is blocked by the WALLDEF -> 8X8D binding: WALLDEF and 8X8D "
    "decode structurally, but no slot is bound (docs/por-converter.md slice 4-8).",
    "M4 (slice) needs the GEO block -> area and start-entry binding; GEO blocks "
    "decode, but area binding and start entry are unresolved (docs/por-area-evidence.md).",
    "M3 (text) needs the ECL 0x80 codec checked against on-screen strings; the "
    "codec is static code evidence only (docs/por-ecl-codec-static-probe.md).",
    "M5 (events) needs ECL instruction semantics; ECL is framing-only "
    "(docs/por-ecl-decoder.md). Blocked by M1 and M3 for verification.",
    "M6 (rest) has no converter for monsters, items, party/character records, "
    "picture/sprite banks or saves; their roles are not decided.",
]


# --------------------------------------------------------------------------
# Inventory helpers
# --------------------------------------------------------------------------

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def kind_of(name: str) -> str:
    return EXT_KIND.get(Path(name).suffix.upper(), "other")


def match_rule(name: str) -> dict:
    upper = name.upper()
    for rule in FAMILY_RULES:
        if re.fullmatch(rule["pattern"], upper):
            return rule
    return FALLBACK_ROW


def _geo_check(raw: bytes) -> dict:
    try:
        cells = decode_gen1_geo(raw)
    except Exception as exc:  # per-block refusal, reported not raised
        return {"check": "gen1-geo", "ok": False,
                "detail": "%s: %s" % (type(exc).__name__, exc)}
    return {"check": "gen1-geo", "ok": len(cells) == 256,
            "detail": "%d cells" % len(cells)}


def _frame_check(raw: bytes) -> dict:
    hdr, reasons = check_block(raw)
    if hdr is None:
        return {"check": "standard-frame-8x8", "ok": False,
                "detail": ",".join(reasons) or "no header"}
    return {"check": "standard-frame-8x8", "ok": not reasons,
            "detail": ",".join(reasons) if reasons else
            "height %d, items %d" % (hdr["height"], hdr["item_count"])}


CHECKS = {"gen1-geo": _geo_check, "standard-frame-8x8": _frame_check}


def analyse_dax(data: bytes, rule: dict) -> dict:
    """Container parse and per-block RLE decode, plus the family check when the
    rule names one. Never raises on retail bytes: a failure is recorded."""
    result = {"container_ok": False, "container_error": None,
              "toc_entries": 0, "duplicate_block_ids": [],
              "blocks": [], "blocks_ok": 0, "blocks_failed": 0,
              "failing_block_ids": []}
    try:
        entries, base = parse_dax(data)
    except PorMapError as exc:
        result["container_error"] = str(exc)
        return result
    result["container_ok"] = True
    result["toc_entries"] = len(entries)
    counts = Counter(e.block_id for e in entries)
    result["duplicate_block_ids"] = sorted(b for b, n in counts.items() if n > 1)
    check = CHECKS.get(rule.get("check")) if rule.get("check") else None
    for e in entries:
        start = base + e.data_offset
        comp = data[start:start + e.comp_size]
        block = {"index": e.index, "block_id": e.block_id,
                 "data_offset": e.data_offset, "raw_size": e.raw_size,
                 "comp_size": e.comp_size, "decoded": False,
                 "decoded_size": None, "error": None, "family_check": None}
        try:
            raw = rle_decode(comp, e.raw_size)
            block["decoded"] = True
            block["decoded_size"] = len(raw)
            if check is not None:
                block["family_check"] = check(raw)
        except Exception as exc:  # per-block refusal, reported not raised
            block["error"] = "%s: %s" % (type(exc).__name__, exc)
        if block["decoded"]:
            result["blocks_ok"] += 1
        else:
            result["blocks_failed"] += 1
            result["failing_block_ids"].append(e.block_id)
        result["blocks"].append(block)
    return result


def _enumerate(install: Path) -> tuple[list[tuple[str, Path]], list[dict]]:
    """Top-level files plus files one level down. Returns (files, skipped)."""
    files: list[tuple[str, Path]] = []
    skipped: list[dict] = []
    for top in sorted(install.iterdir(), key=lambda p: p.name.upper()):
        if top.is_symlink():
            skipped.append({"path": top.name, "reason": "symlink not followed"})
        elif top.is_file():
            files.append((top.name, top))
        elif top.is_dir():
            for sub in sorted(top.iterdir(), key=lambda p: p.name.upper()):
                rel = "%s/%s" % (top.name, sub.name)
                if sub.is_symlink():
                    skipped.append({"path": rel, "reason": "symlink not followed"})
                elif sub.is_file():
                    files.append((rel, sub))
        else:
            skipped.append({"path": top.name, "reason": "not a regular file"})
    return files, skipped


def inventory_file(rel: str, path: Path) -> dict:
    name = rel.rsplit("/", 1)[-1]
    rule = match_rule(name)
    data = path.read_bytes()
    row = {
        "path": rel,
        "kind": kind_of(name),
        "size": len(data),
        "sha256": _sha256(data),
        "family": rule["family"],
        "decoder": rule["decoder"],
        "status": rule["status"],
        "status_doc": rule["status_doc"],
        "target": rule["target"],
        "milestone": rule["milestone"],
        "notes": rule["notes"],
        "dax": None,
    }
    if row["kind"] == "DAX archive":
        row["dax"] = analyse_dax(data, rule)
    return row


def build_matrix(install: Path) -> dict:
    if not install.is_dir():
        raise PorSourceError("install folder not found: %s" % install)
    files, skipped = _enumerate(install)
    rows = [inventory_file(rel, p) for rel, p in files]
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "playable": PLAYABLE,
        "install_label": install.name,
        "install_path": str(install),
        "scope": "top level + one level of subfolders; read-only",
        "files": rows,
        "skipped": skipped,
        "summary": summarize(rows),
    }


def summarize(rows: list[dict]) -> dict:
    daxes = [r["dax"] for r in rows if r["dax"] is not None]
    blocks_total = sum(len(d["blocks"]) for d in daxes)
    return {
        "files": len(rows),
        "bytes": sum(r["size"] for r in rows),
        "by_kind": dict(Counter(r["kind"] for r in rows)),
        "by_status": {s: sum(1 for r in rows if r["status"] == s)
                      for s in STATUS_VALUES},
        "by_milestone": {m: sum(1 for r in rows if r["milestone"] == m)
                         for m in MILESTONES},
        "dax_archives": len(daxes),
        "dax_container_failures": sum(1 for d in daxes if not d["container_ok"]),
        "blocks_total": blocks_total,
        "blocks_decoded": sum(d["blocks_ok"] for d in daxes),
        "blocks_failed": sum(d["blocks_failed"] for d in daxes),
        "family_checks_failed": sum(
            1 for d in daxes for b in d["blocks"]
            if b["family_check"] is not None and not b["family_check"]["ok"]),
    }


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

def _cell(text) -> str:
    return str(text).replace("|", "/").replace("\n", " ")


def _blocks_cell(row: dict) -> tuple[str, str]:
    dax = row["dax"]
    if dax is None:
        return "-", "-"
    if not dax["container_ok"]:
        return "container FAILED", "-"
    ok = "%d/%d" % (dax["blocks_ok"], dax["blocks_ok"] + dax["blocks_failed"])
    failing = ", ".join(str(b) for b in dax["failing_block_ids"]) or "none"
    return ok, failing


def render_markdown(doc: dict) -> str:
    s = doc["summary"]
    lines = [
        "# Pool of Radiance install: per-file coverage matrix (generated)",
        "",
        "Status: inventory only. playable: false.",
        "",
        "Generated by `tools/por_coverage_matrix.py`. Read-only over the install.",
        "Only names, sizes, hashes and block ids/sizes are recorded; no file contents.",
        "",
        "## Counts",
        "",
        "| Item | Value |",
        "| --- | --- |",
        "| Files | %d (%d bytes) |" % (s["files"], s["bytes"]),
        "| By kind | %s |" % ", ".join("%s %d" % kv for kv in sorted(s["by_kind"].items())),
        "| DAX archives | %d (container failures: %d) |" % (
            s["dax_archives"], s["dax_container_failures"]),
        "| DAX blocks decoded / failing / total | %d / %d / %d |" % (
            s["blocks_decoded"], s["blocks_failed"], s["blocks_total"]),
        "| Family checks failed | %d |" % s["family_checks_failed"],
        "| Rows by status | %s |" % ", ".join(
            "%s %d" % (k, v) for k, v in s["by_status"].items()),
        "| Rows by milestone | %s |" % ", ".join(
            "%s %d" % (k, v) for k, v in s["by_milestone"].items()),
        "",
        "## Files",
        "",
        "| File | Kind | Bytes | SHA-256 (first 16) | Blocks ok | Failing block ids "
        "| Family | Decoder (tool) | Status | Status doc | Target | Milestone | Notes |",
        "| --- | --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in doc["files"]:
        ok, failing = _blocks_cell(r)
        lines.append("| %s | %s | %d | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            _cell(r["path"]), _cell(r["kind"]), r["size"], r["sha256"][:16],
            ok, _cell(failing), _cell(r["family"]), _cell(r["decoder"]),
            _cell(r["status"]), _cell(r["status_doc"]), _cell(r["target"]),
            _cell(r["milestone"]), _cell(r["notes"])))
    if doc["skipped"]:
        lines += ["", "## Skipped", ""]
        lines += ["- %s: %s" % (_cell(x["path"]), x["reason"]) for x in doc["skipped"]]
    lines += ["", "## Ranked blockers", ""]
    lines += ["%d. %s" % (i + 1, b) for i, b in enumerate(BLOCKERS)]
    return "\n".join(lines) + "\n"


def write_outputs(doc: dict, out: Path) -> tuple[Path, Path]:
    out.mkdir(parents=True, exist_ok=True)
    jpath = out / "por_coverage_matrix.json"
    mpath = out / "por_coverage_matrix.md"
    jpath.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    mpath.write_text(render_markdown(doc), encoding="utf-8")
    return jpath, mpath


def run(install: Path, out: Path) -> dict:
    """Refuse a bad output folder first, then inventory and write both files."""
    install = Path(install)
    out = validate_output_dir(install, out)
    doc = build_matrix(install)
    write_outputs(doc, out)
    return doc


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Read-only per-file coverage matrix for a Pool of Radiance install.")
    ap.add_argument("--install", type=Path, default=DEFAULT_INSTALL,
                    help="install folder (default: %(default)s)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT,
                    help="output folder, must not be inside the install (default: %(default)s)")
    args = ap.parse_args(argv)
    try:
        doc = run(args.install, args.out)
    except PorSourceError as exc:
        print("por_coverage_matrix: %s" % exc, file=sys.stderr)
        return 2
    s = doc["summary"]
    print("files %d; DAX archives %d; blocks decoded %d, failing %d (of %d)" % (
        s["files"], s["dax_archives"], s["blocks_decoded"], s["blocks_failed"],
        s["blocks_total"]))
    print("wrote %s" % (args.out / "por_coverage_matrix.json"))
    print("wrote %s" % (args.out / "por_coverage_matrix.md"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
