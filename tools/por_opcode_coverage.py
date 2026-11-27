#!/usr/bin/env python3
"""Pool of Radiance ECL opcode coverage table: read-only, playable: false.

Status: COVERAGE TABLE. ``playable: false``, ``runtime_verified: false``. Table half
of the M5 gate (per-area handled / unsupported / unknown). Assigns NO semantics.

Every instruction the decoder's linear walk (``tools/por_ecl.py`` ``walk_block``,
from byte 22) reaches in ECL1.DAX..ECL8.DAX, under both framings, goes into exactly
one class:

  translated               the converter (``tools/por_ecl_to_frua_events.py``
                           ``walk_framings``) emits a FRUA message candidate for it.
                           This means ONLY that the converter emits text. It does NOT
                           mean the behaviour matches the original game.
  observed-not-translated  the ledger (``docs/por-ecl-opcode-ledger.md``) has an
                           observed row for the opcode (Semantics starts "observed"
                           and Evidence cites a run) but nothing is emitted here.
  unsupported              decoder mnemonic present, no observation, nothing emitted.
  unknown                  no mnemonic (ledger '?'). Structurally zero: an unknown byte
                           ends the walk (unknown-opcode stop), so it is counted as a
                           walk stop and as uncovered bytes, not here.

Uncovered bytes (block body minus decoded instruction bytes) are a separate figure and
are never counted as handled. Each walk's stop reason is recorded per block.

FRUA area labels come from ``tools/por_game_module.py`` MODULE_TABLE, under the
hypothesis that ECL<n> is the PoR GEO<n> archive.

Checks (a failure gives exit 1; outputs are still written with the failure named):
per-block class sums; agreement with the converter's own walk; translated only for
PRINT/PRINTCLEAR; totals and per-opcode counts equal to ``build_census``; every walked
opcode has a ledger row with the decoder's mnemonic.

Usage
  python3 tools/por_opcode_coverage.py --install "G:/Games/Pool of Radiance" \\
      --out data/work/por-opcode-coverage/run1 [--ledger docs/por-ecl-opcode-ledger.md]

``--out`` must be a NEW or EMPTY folder under a folder named ``data`` and never inside
the install. Outputs (deterministic, no timestamps, no absolute paths, counts only):
  opcode-coverage.json   schema openua.por-opcode-coverage, version 1
  opcode-coverage.md     per-area table, walk stops, M4 slice, ECL1/18, checks, blocks

Exit codes: 0 all checks pass; 1 outputs written, a check failed; 2 named refusal
(nothing written).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_ecl as pe  # noqa: E402
import por_ecl_opcode_census as oc  # noqa: E402
import por_ecl_to_frua_events as ce  # noqa: E402
import por_game_module as pgm  # noqa: E402
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
from por_map import PorMapError  # noqa: E402
from por_walls import resolve_archive  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LEDGER = REPO_ROOT / "docs" / "por-ecl-opcode-ledger.md"
SCHEMA = "openua.por-opcode-coverage"
SCHEMA_VERSION = 1
STATUS = ("COVERAGE TABLE (handled / unsupported / unknown per area; "
          "playable: false; runtime_verified: false)")
TOOL = "tools/por_opcode_coverage.py"
ARCHIVE_STEM = "ECL"
AREAS = oc.AREAS
FRAMINGS = pe.FRAMINGS
ALL = "all"
TEXT_OPCODES = ce.TEXT_OPCODES
OUT_JSON = "opcode-coverage.json"
OUT_MD = "opcode-coverage.md"

CLS_TRANSLATED = "translated"
CLS_OBS = "observed-not-translated"
CLS_UNSUP = "unsupported"
CLS_UNKNOWN = "unknown"
CLASSES = (CLS_TRANSLATED, CLS_OBS, CLS_UNSUP, CLS_UNKNOWN)

CLASS_RULES = {
    CLS_TRANSLATED: "converter's own walk emits a FRUA message candidate: PRINT (0x11) or "
                    "PRINTCLEAR (0x12) whose first operand is an inline string (code 0x80). "
                    "Converter emits text; nothing more.",
    CLS_OBS: "ledger row is observed (Semantics starts 'observed', Evidence cites a run) but "
             "the converter emits nothing for this instruction (e.g. PRINT without an inline "
             "string, or a menu under spec-menus).",
    CLS_UNSUP: "decoder mnemonic present, no ledger observation, nothing emitted. Semantics "
               "unverified; not a claim that the opcode does nothing.",
    CLS_UNKNOWN: "no mnemonic in the decoder table. Structurally zero for walked instructions: "
                 "an unknown byte ends the walk and is counted as a walk stop.",
}
TRANSLATED_MEANING = ("'translated' means only that the converter emits FRUA message text from "
                      "the instruction. It does NOT mean the behaviour matches the original "
                      "game. Nothing here is runtime-verified.")
CAVEATS = [
    TRANSLATED_MEANING,
    "The two framings are separate walks. The same instruction can appear under both; never "
    "sum across framings.",
    "Walks are linear from byte 22: not control flow, not a count of what the game executes. "
    "conservative stops at menu opcodes 0x15 and 0x2B; spec-menus decodes them with an "
    "unproven count-driven framing.",
    "Observed rows rest on the ledger's evidence cells (one run each). They record ownership, "
    "not proven semantics.",
    "Unsupported means 'mnemonic present, no observation, nothing emitted'. It does not mean "
    "the opcode is unimportant or does nothing.",
    "FRUA area labels assume ECL<n> is GEO<n> (hypothesis, as in the converter's gate note). "
    "Block ids can repeat, so blocks are keyed by TOC index.",
    "Uncovered bytes are a separate figure and are never counted as handled.",
]
NOT_CLAIMED = [
    "no FRUA event, message or STRG entry is written by this tool",
    "no opcode is given semantics; 'translated' is a converter fact, not a behaviour claim",
    "no runtime verification and no playable module",
    "a count is an observation of the linear walk, not of what the game runs",
]


class Refusal(Exception):
    """A named refusal: nothing is written."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def op_label(op: int) -> str:
    return "0x%02X" % op


def _share(n: int, d: int) -> Optional[float]:
    return round(n / d, 6) if d else None


def _module_areas() -> dict:
    return {(geo, block): area for geo, block, area in pgm.MODULE_TABLE}


MODULE_AREA = _module_areas()


def frua_area(area: int, block_id: int) -> Optional[int]:
    return MODULE_AREA.get((area, block_id))


# --------------------------------------------------------------------------
# Ledger: observed opcodes (Semantics says observed AND Evidence cites a run)
# --------------------------------------------------------------------------


def load_ledger(path: Path) -> dict:
    if not path.is_file():
        raise Refusal("ledger file not found: %s" % path.name)
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise Refusal("ledger is not UTF-8") from exc
    rows: dict = {}
    in_table = False
    for line in text.splitlines():
        if line.startswith("## "):
            in_table = line.strip() == "## Opcode table"
            continue
        if not in_table or not line.startswith("| 0x"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 10:
            raise Refusal("ledger opcode row has fewer than 10 cells")
        try:
            op = int(cells[0], 16)
        except ValueError as exc:
            raise Refusal("ledger opcode cell is not a hex byte: %r" % cells[0]) from exc
        if op in rows:
            raise Refusal("ledger lists %s twice" % cells[0])
        semantics, evidence = cells[7], cells[8]
        rows[op] = {"mnemonic": cells[1], "semantics": semantics,
                    "observed": semantics.lower().startswith("observed") and bool(evidence)}
    if not rows:
        raise Refusal("ledger has no opcode rows under '## Opcode table'")
    return {"file": path.name, "sha256": _sha(raw), "rows": rows,
            "observed": sorted(op for op, r in rows.items() if r["observed"])}


# --------------------------------------------------------------------------
# Walk and classify one block under one framing
# --------------------------------------------------------------------------


def classify_block(block: bytes, framing: str, tmap: dict, conv: dict, observed: set) -> dict:
    insts, _edges, stop = pe.walk_block(block, framing)
    tr_offsets = {k[2] for k, r in tmap.items() if framing in r["framings"]}
    classes: Counter = Counter()
    ops: dict = {}
    for ins in insts:
        if ins.offset in tr_offsets:
            cls = CLS_TRANSLATED
        elif ins.opcode not in pe.OPCODES or not ins.mnemonic:
            cls = CLS_UNKNOWN
        elif ins.opcode in observed:
            cls = CLS_OBS
        else:
            cls = CLS_UNSUP
        classes[cls] += 1
        o = ops.setdefault(op_label(ins.opcode),
                           {"mnemonic": ins.mnemonic, "count": 0, "classes": Counter()})
        o["count"] += 1
        o["classes"][cls] += 1
    body = len(block) - pe.ECL_HEADER_LEN
    decoded = sum(i.length for i in insts)
    return {
        "instructions": len(insts),
        "classes": {c: classes.get(c, 0) for c in CLASSES},
        "opcodes": {lab: {"mnemonic": o["mnemonic"], "count": o["count"],
                          "classes": {c: o["classes"].get(c, 0) for c in CLASSES}}
                    for lab, o in sorted(ops.items())},
        "body_bytes": body,
        "decoded_bytes": decoded,
        "uncovered_bytes": body - decoded,
        "stop": {"kind": stop.kind, "offset": stop.offset,
                 "opcode": None if stop.opcode is None else op_label(stop.opcode)},
        "converter_instructions": conv["instructions"],
        "converter_translatable": conv["translatable_observed"] + conv["translatable_unobserved"],
    }


def walk_install(install: Path, observed: set) -> tuple[list[dict], list[dict]]:
    archives: list[dict] = []
    blocks: list[dict] = []
    for area in AREAS:
        name = "%s%d.DAX" % (ARCHIVE_STEM, area)
        try:
            path = resolve_archive(install, ARCHIVE_STEM, area)
        except PorMapError as exc:
            raise Refusal(str(exc)) from exc
        if path is None:
            raise Refusal("%s not found in the install or its POOLRAD folder" % name)
        data = path.read_bytes()
        try:
            entries, base = pe.parse_dax(data)
        except pe.EclError as exc:
            raise Refusal("%s container error: %s" % (name, exc)) from exc
        ids = Counter(e.block_id for e in entries)
        status_count: Counter = Counter()
        for e in entries:
            start = base + e.data_offset
            status, block = oc._decode_block(data[start:start + e.comp_size], e.raw_size)
            status_count[status] += 1
            repeated = ids[e.block_id] > 1
            brec = {"archive": name, "area": area, "toc_index": e.index,
                    "block_id": e.block_id, "frua_area": frua_area(area, e.block_id),
                    "block_id_repeated": repeated, "status": status, "framings": {}}
            if block is not None:
                tmap: dict = {}
                conv = ce.walk_framings(block, area, name, e, repeated, {}, tmap)
                brec["framings"] = {f: classify_block(block, f, tmap, conv[f], observed)
                                    for f in FRAMINGS}
            blocks.append(brec)
        archives.append({"archive": name, "area": area, "file_bytes": len(data),
                         "file_sha256": _sha(data), "toc_entries": len(entries),
                         "block_status": dict(sorted(status_count.items()))})
    return archives, blocks


# --------------------------------------------------------------------------
# Aggregation over a block predicate, one framing
# --------------------------------------------------------------------------


def aggregate(blocks: list[dict], framing: str, pred: Callable[[dict], bool]) -> dict:
    sel = [b for b in blocks if pred(b)]
    walked = [b for b in sel if b["status"] == "ok"]
    frs = [b["framings"][framing] for b in walked]
    classes: Counter = Counter()
    ops: dict = {}
    stops: Counter = Counter()
    stop_ops: Counter = Counter()
    instr = body = dec = 0
    for x in frs:
        instr += x["instructions"]
        body += x["body_bytes"]
        dec += x["decoded_bytes"]
        classes.update(x["classes"])
        for lab, o in x["opcodes"].items():
            acc = ops.setdefault(lab, {"mnemonic": o["mnemonic"], "count": 0,
                                       "classes": Counter()})
            acc["count"] += o["count"]
            acc["classes"].update(o["classes"])
        stops[x["stop"]["kind"]] += 1
        if x["stop"]["opcode"] is not None:
            stop_ops[x["stop"]["opcode"]] += 1
    unc = body - dec
    return {
        "blocks_walked": len(walked),
        "blocks_not_walked": len(sel) - len(walked),
        "instructions": instr,
        "classes": {c: classes.get(c, 0) for c in CLASSES},
        "class_share_of_instructions": {c: _share(classes.get(c, 0), instr) for c in CLASSES},
        "body_bytes": body,
        "decoded_bytes": dec,
        "uncovered_bytes": unc,
        "covered_share_of_body_bytes": _share(dec, body),
        "uncovered_share_of_body_bytes": _share(unc, body),
        "stop_reasons": dict(sorted(stops.items())),
        "stop_opcodes": dict(sorted(stop_ops.items())),
        "opcodes": {lab: {"mnemonic": a["mnemonic"], "count": a["count"],
                          "classes": {c: a["classes"].get(c, 0) for c in CLASSES}}
                    for lab, a in sorted(ops.items())},
    }


def area_scopes(blocks: list[dict]) -> dict:
    scopes: dict = {}
    for f in FRAMINGS:
        scopes[f] = {ALL: aggregate(blocks, f, lambda b: True)}
        for a in AREAS:
            scopes[f][str(a)] = aggregate(blocks, f, lambda b, a=a: b["area"] == a)
    return scopes


def focus_section(label: str, area: int, block_id: int, blocks: list[dict]) -> dict:
    def pred(b: dict) -> bool:
        return b["area"] == area and b["block_id"] == block_id
    sel = [b for b in blocks if pred(b)]
    return {
        "label": label,
        "archive": "%s%d.DAX" % (ARCHIVE_STEM, area),
        "block_id": block_id,
        "frua_area": frua_area(area, block_id),
        "present": bool(sel),
        "blocks": [{"toc_index": b["toc_index"], "status": b["status"],
                    "framings": {f: {"instructions": b["framings"][f]["instructions"],
                                     "stop": b["framings"][f]["stop"],
                                     "uncovered_bytes": b["framings"][f]["uncovered_bytes"]}
                                 for f in FRAMINGS} if b["status"] == "ok" else {}}
                   for b in sel],
        "framings": {f: aggregate(blocks, f, pred) for f in FRAMINGS},
    }


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------


def _check(cid: str, desc: str, compared: int, failures: list[str]) -> dict:
    return {"id": cid, "description": desc, "compared": compared,
            "status": "pass" if not failures else "fail",
            "failure_count": len(failures), "failures": failures[:20]}


def run_checks(blocks: list[dict], census: dict, ledger: dict, scopes: dict) -> list[dict]:
    walked = [b for b in blocks if b["status"] == "ok"]
    checks = []

    fails, n = [], 0
    for b in walked:
        for f in FRAMINGS:
            n += 1
            x = b["framings"][f]
            if sum(x["classes"].values()) != x["instructions"]:
                fails.append("%s toc %d %s" % (b["archive"], b["toc_index"], f))
    checks.append(_check("block-class-sums",
                         "per-block class counts sum to the walked instruction count", n, fails))

    fails, n = [], 0
    for b in walked:
        for f in FRAMINGS:
            n += 1
            x = b["framings"][f]
            ok = (x["instructions"] == x["converter_instructions"]
                  and x["classes"][CLS_TRANSLATED] == x["converter_translatable"]
                  and x["decoded_bytes"] <= x["body_bytes"])
            if not ok:
                fails.append("%s toc %d %s" % (b["archive"], b["toc_index"], f))
    checks.append(_check("converter-agreement",
                         "this walk agrees with the converter's walk (instructions, translated "
                         "count); decoded bytes do not exceed the body", n, fails))

    fails, n = [], 0
    for b in walked:
        for f in FRAMINGS:
            for lab, o in b["framings"][f]["opcodes"].items():
                if o["classes"][CLS_TRANSLATED]:
                    n += 1
                    if int(lab, 16) not in TEXT_OPCODES:
                        fails.append("%s %s" % (lab, f))
    checks.append(_check("translated-only-text-opcodes",
                         "translated instructions are only PRINT/PRINTCLEAR", n, fails))

    fails, n = [], 0
    for f in FRAMINGS:
        for key in [ALL] + [str(a) for a in AREAS]:
            n += 1
            ours = scopes[f][key]
            theirs = census["framings"][f]["scopes"][key]
            ref = {"blocks_walked": theirs["walk"]["blocks_walked"],
                   "instructions": theirs["walk"]["instructions"],
                   "stop_reasons": theirs["walk"]["stop_reasons"],
                   "body_bytes": theirs["coverage"]["body_bytes"],
                   "decoded_bytes": theirs["coverage"]["decoded_bytes"],
                   "opcodes": {lab: o["instructions"] for lab, o in theirs["opcodes"].items()}}
            mine = {"blocks_walked": ours["blocks_walked"],
                    "instructions": ours["instructions"],
                    "stop_reasons": ours["stop_reasons"],
                    "body_bytes": ours["body_bytes"],
                    "decoded_bytes": ours["decoded_bytes"],
                    "opcodes": {lab: o["count"] for lab, o in ours["opcodes"].items()}}
            for k in ref:
                if ref[k] != mine[k]:
                    fails.append("%s %s %s" % (f, key, k))
    checks.append(_check("census-totals",
                         "totals, stop reasons and per-opcode counts equal "
                         "tools/por_ecl_opcode_census.py (both framings, overall and per area)",
                         n, fails))

    walked_ops = set()
    for f in FRAMINGS:
        for b in walked:
            walked_ops.update(int(lab, 16) for lab in b["framings"][f]["opcodes"])
    missing = sorted(op_label(o) for o in walked_ops if o not in ledger["rows"])
    checks.append(_check("ledger-covers-walk", "every walked opcode has a ledger row",
                         len(walked_ops), missing))

    fails, n = [], 0
    for op, row in sorted(ledger["rows"].items()):
        if op in pe.OPCODES:
            n += 1
            if row["mnemonic"] != pe.OPCODES[op][0]:
                fails.append(op_label(op))
    checks.append(_check("ledger-mnemonics", "ledger mnemonic equals the decoder table name",
                         n, fails))
    return checks


# --------------------------------------------------------------------------
# Output location, run, CLI
# --------------------------------------------------------------------------


def check_out(install: Path, out: Path) -> Path:
    try:
        dst = validate_output_dir(install, out)
    except PorSourceError as exc:
        raise Refusal(str(exc)) from exc
    if "data" not in [p.name.lower() for p in dst.parents]:
        raise Refusal("output folder must sit under a folder named 'data' (git-ignored); "
                      "nothing written")
    if dst.exists():
        if not dst.is_dir():
            raise Refusal("output path exists and is not a folder; nothing written")
        if any(dst.iterdir()):
            raise Refusal("output folder exists and is not empty; choose a new folder; "
                          "nothing written")
    return dst


def run(install: Path, out: Path, ledger_path: Path = DEFAULT_LEDGER) -> tuple[dict, Path]:
    install = Path(install)
    if not install.is_dir():
        raise Refusal("install folder not found")
    dst = check_out(install, Path(out))
    ledger = load_ledger(Path(ledger_path))
    archives, blocks = walk_install(install, set(ledger["observed"]))
    try:
        census, _scopes = oc.build_census(install)
    except oc.CensusError as exc:
        raise Refusal(str(exc)) from exc
    scopes = area_scopes(blocks)
    checks = run_checks(blocks, census, ledger, scopes)
    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "checks_passed": all(c["status"] == "pass" for c in checks),
        "playable": False,
        "runtime_verified": False,
        "assigns_semantics": False,
        "translated_meaning": TRANSLATED_MEANING,
        "tool": TOOL,
        "areas": list(AREAS),
        "framings": list(FRAMINGS),
        "classes": {c: CLASS_RULES[c] for c in CLASSES},
        "denominators": {
            "instructions": "walked instructions (per framing, per scope)",
            "bytes": "block body bytes (block length minus the 22-byte header)",
        },
        "ledger": {"file": ledger["file"], "sha256": ledger["sha256"],
                   "rows": len(ledger["rows"]),
                   "observed_opcodes": [op_label(o) for o in ledger["observed"]]},
        "archives": archives,
        "scopes": scopes,
        "focus": [
            focus_section("M4 slice: ECL2 block 20 (FRUA area 10, hypothesis)", 2, 20, blocks),
            focus_section("ECL1 block 18 (FRUA area 5, hypothesis)", 1, 18, blocks),
        ],
        "checks": checks,
        "blocks": sorted(blocks, key=lambda b: (b["area"], b["toc_index"])),
        "caveats": CAVEATS,
        "not_claimed": NOT_CLAIMED,
    }
    return doc, dst


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="ECL opcode coverage table (read-only; playable: false)")
    ap.add_argument("--install", required=True,
                    help="Pool of Radiance folder (ECL<n>.DAX here or in POOLRAD); read only")
    ap.add_argument("--out", required=True, help="NEW or EMPTY folder under a folder named data")
    ap.add_argument("--ledger", default=str(DEFAULT_LEDGER),
                    help="opcode ledger markdown (default docs/por-ecl-opcode-ledger.md)")
    args = ap.parse_args(argv)
    try:
        doc, dst = run(Path(args.install), Path(args.out), Path(args.ledger))
    except Refusal as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    dst.mkdir(parents=True, exist_ok=True)
    (dst / OUT_JSON).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                                encoding="utf-8", newline="\n")
    (dst / OUT_MD).write_text(render_md(doc), encoding="utf-8", newline="\n")
    failed = [c["id"] for c in doc["checks"] if c["status"] != "pass"]
    print("opcode-coverage: %s and %s written; checks %d/%d passed%s"
          % (OUT_JSON, OUT_MD, len(doc["checks"]) - len(failed), len(doc["checks"]),
             "" if not failed else " (FAILED: %s)" % ", ".join(failed)))
    return 0 if not failed else 1


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------


def _pct(v: Optional[float]) -> str:
    return "n/a" if v is None else "%.1f%%" % (100.0 * v)


def _cls_row(scope: dict) -> list[str]:
    c = scope["classes"]
    return [str(c[CLS_TRANSLATED]), str(c[CLS_OBS]), str(c[CLS_UNSUP]), str(c[CLS_UNKNOWN])]


def _frua_list(area: int) -> str:
    vals = sorted(a for (g, _b), a in MODULE_AREA.items() if g == area)
    return ", ".join(str(v) for v in vals) or "-"


def _opcode_table(scope: dict, observed: set) -> list[str]:
    out = ["| Opcode | Mnemonic | Ledger | Count | Translated | Observed-not-translated "
           "| Unsupported | Unknown |", "|---|---|---|---:|---:|---:|---:|---:|"]
    for lab, o in scope["opcodes"].items():
        c = o["classes"]
        ledger = "observed" if int(lab, 16) in observed else "unverified"
        out.append("| %s | %s | %s | %d | %d | %d | %d | %d |" % (
            lab, o["mnemonic"], ledger, o["count"], c[CLS_TRANSLATED], c[CLS_OBS],
            c[CLS_UNSUP], c[CLS_UNKNOWN]))
    return out


def render_md(doc: dict) -> str:
    observed = {int(x, 16) for x in doc["ledger"]["observed_opcodes"]}
    passed = sum(1 for c in doc["checks"] if c["status"] == "pass")
    L: list[str] = []
    L.append("# Pool of Radiance ECL opcode coverage table")
    L.append("")
    L.append("**Status: coverage table. `playable: false`, `runtime_verified: false`, "
             "`assigns_semantics: false`.** Checks: %d of %d passed."
             % (passed, len(doc["checks"])))
    L.append("")
    L.append("> %s" % TRANSLATED_MEANING)
    L.append("")
    L.append("## Sources")
    L.append("")
    L.append("| Archive | TOC entries | Block status | File SHA-256 |")
    L.append("|---|---:|---|---|")
    for a in doc["archives"]:
        st = ", ".join("%s %d" % kv for kv in a["block_status"].items())
        L.append("| %s | %d | %s | `%s` |" % (a["archive"], a["toc_entries"], st, a["file_sha256"]))
    L.append("")
    L.append("Ledger `%s` (SHA-256 `%s`): %d opcode rows; observed: %s."
             % (doc["ledger"]["file"], doc["ledger"]["sha256"], doc["ledger"]["rows"],
                ", ".join(doc["ledger"]["observed_opcodes"]) or "none"))
    L.append("")
    L.append("## Classes")
    L.append("")
    L.append("| Class | Rule |")
    L.append("|---|---|")
    for c in CLASSES:
        L.append("| %s | %s |" % (c, CLASS_RULES[c]))
    L.append("")
    L.append("Denominators: instruction shares are % of walked instructions in the row; "
             "uncovered shares are % of block body bytes. Uncovered bytes are never handled.")
    L.append("")
    L.append("## Coverage per area")
    for f in FRAMINGS:
        L.append("")
        L.append("### %s" % f)
        L.append("")
        L.append("| Scope | FRUA areas (hypothesis) | Blocks walked | Not walked | Instructions "
                 "| Translated | Observed-not-translated | Unsupported | Unknown "
                 "| Translated (% of instr.) | Unsupported (% of instr.) | Body bytes "
                 "| Uncovered bytes (% of body bytes) |")
        L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        rows = [(str(a), _frua_list(a), doc["scopes"][f][str(a)]) for a in AREAS]
        rows.append(("all", "-", doc["scopes"][f][ALL]))
        for label, frua, s in rows:
            L.append("| %s | %s | %d | %d | %d | %s | %s | %s | %s | %s | %s | %d | %d (%s) |" % (
                label, frua, s["blocks_walked"], s["blocks_not_walked"], s["instructions"],
                *_cls_row(s),
                _pct(s["class_share_of_instructions"][CLS_TRANSLATED]),
                _pct(s["class_share_of_instructions"][CLS_UNSUP]),
                s["body_bytes"], s["uncovered_bytes"], _pct(s["uncovered_share_of_body_bytes"])))
    L.append("")
    L.append("## Walk stops")
    L.append("")
    reasons = sorted({r for f in FRAMINGS for r in doc["scopes"][f][ALL]["stop_reasons"]})
    L.append("| Stop reason (blocks) | " + " | ".join(FRAMINGS) + " |")
    L.append("|---|" + "---:|" * len(FRAMINGS))
    for r in reasons:
        L.append("| %s | %s |" % (r, " | ".join(
            str(doc["scopes"][f][ALL]["stop_reasons"].get(r, 0)) for f in FRAMINGS)))
    L.append("")
    stop_ops = sorted({o for f in FRAMINGS for o in doc["scopes"][f][ALL]["stop_opcodes"]})
    L.append("| Stop byte | Decoder name | " + " | ".join(FRAMINGS) + " |")
    L.append("|---|---|" + "---:|" * len(FRAMINGS))
    for o in stop_ops:
        name = pe.OPCODES[int(o, 16)][0] if int(o, 16) in pe.OPCODES else "not in decoder table"
        L.append("| %s | %s | %s |" % (o, name, " | ".join(
            str(doc["scopes"][f][ALL]["stop_opcodes"].get(o, 0)) for f in FRAMINGS)))
    L.append("")
    for fo in doc["focus"]:
        L.append("## %s" % fo["label"])
        L.append("")
        if not fo["present"]:
            L.append("Not present in the install.")
            L.append("")
            continue
        L.append("Archive %s, block id %d. TOC indices: %s."
                 % (fo["archive"], fo["block_id"],
                    ", ".join(str(b["toc_index"]) for b in fo["blocks"])))
        L.append("")
        for f in FRAMINGS:
            s = fo["framings"][f]
            L.append("### %s" % f)
            L.append("")
            L.append("Walked %d blocks, %d instructions: translated %d (%s of instr.), "
                     "observed-not-translated %d, unsupported %d (%s of instr.), unknown %d. "
                     "Uncovered %d of %d body bytes (%s). Stops: %s."
                     % (s["blocks_walked"], s["instructions"], s["classes"][CLS_TRANSLATED],
                        _pct(s["class_share_of_instructions"][CLS_TRANSLATED]),
                        s["classes"][CLS_OBS], s["classes"][CLS_UNSUP],
                        _pct(s["class_share_of_instructions"][CLS_UNSUP]),
                        s["classes"][CLS_UNKNOWN], s["uncovered_bytes"], s["body_bytes"],
                        _pct(s["uncovered_share_of_body_bytes"]),
                        ", ".join("%s %d" % kv for kv in s["stop_reasons"].items()) or "none"))
            L.append("")
            L.extend(_opcode_table(s, observed))
            L.append("")
    L.append("## Checks")
    L.append("")
    L.append("| Check | Status | Compared | Failures | Description |")
    L.append("|---|---|---:|---:|---|")
    for c in doc["checks"]:
        L.append("| %s | %s | %d | %d | %s |" % (c["id"], c["status"], c["compared"],
                                                 c["failure_count"], c["description"]))
    L.append("")
    L.append("## Blocks")
    L.append("")
    L.append("| Archive | TOC | Block id | FRUA area | Framing | Instructions | Translated "
             "| Obs-not-tr | Unsupported | Unknown | Body | Uncovered | Stop | Stop offset |")
    L.append("|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|---:|")
    for b in doc["blocks"]:
        if b["status"] != "ok":
            L.append("| %s | %d | %d | %s | (not walked: %s) | | | | | | | | | |" % (
                b["archive"], b["toc_index"], b["block_id"], b["frua_area"] or "-", b["status"]))
            continue
        for f in FRAMINGS:
            x = b["framings"][f]
            c = x["classes"]
            L.append("| %s | %d | %d | %s | %s | %d | %d | %d | %d | %d | %d | %d | %s | %d |" % (
                b["archive"], b["toc_index"], b["block_id"], b["frua_area"] or "-", f,
                x["instructions"], c[CLS_TRANSLATED], c[CLS_OBS], c[CLS_UNSUP], c[CLS_UNKNOWN],
                x["body_bytes"], x["uncovered_bytes"], x["stop"]["kind"], x["stop"]["offset"]))
    L.append("")
    L.append("## Caveats")
    L.append("")
    L.extend("- " + c for c in doc["caveats"])
    L.append("")
    L.append("Not claimed:")
    L.append("")
    L.extend("- " + c for c in doc["not_claimed"])
    L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    sys.exit(main())
