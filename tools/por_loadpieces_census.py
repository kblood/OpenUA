#!/usr/bin/env python3
"""Pool of Radiance LOAD_PIECES (ECL opcode 0x37) batch census: read-only.

Status: CENSUS-ONLY. This tool does NOT bind any PoR WALLDEF block to a wall
slot, does NOT change ``tools/por_walls.py`` bindings and does NOT claim a
playable module. It reads an explicit, user-supplied PoR DOS install read-only
and writes machine-readable and Markdown evidence for every opcode 0x37 that the
existing ECL framing decoder (``tools/por_ecl.py``) reaches in ECL1.DAX through
ECL8.DAX.

What it does, for every TOC entry of every ECL archive:
  * decodes the block with the existing DAX/RLE code and checks the ECL header;
  * walks the instruction stream from byte 22 in BOTH framings that
    ``por_ecl`` supports (``conservative`` and ``spec-menus``), so the two menu
    framings are reported side by side rather than merged;
  * records every decoded 0x37 with its archive, TOC index, block id, framing,
    instruction offset and the three operands exactly as decoded (operand code,
    high, val, word, size, offset);
  * records, for every walk, the stop (kind, offset, opcode, detail) and the
    undecoded tail (offset, length, SHA-256, and a count of tail bytes whose
    value is 0x37). A tail byte count is a raw byte count, not a decoded
    instruction, and is never used as evidence that a load exists;
  * states, per block, whether absence of 0x37 is established (the walk reached
    end-of-block) or not established (the walk stopped early).

Classification (mechanical, not semantic):
  * ``literal``: operand code 0x00 (value = high) or 0x02 (value = word), the two
    immediate codes in ``docs/engine/research/ecl-opcode-spec-for-asm.md`` 2.2.
  * ``string``: code 0x80 (only length and SHA-256 are kept, never text).
  * ``non-literal``: every other code (variable, runtime pointer or unknown).

CoK-spec hypothesis (labelled, never a verified PoR mapping):
  Where all three operands are literal, the CoK LOAD_PIECES dispatch rule is
  applied to the decoded values (var_3 = operand 0, var_2 = operand 1, var_1 =
  operand 2, from ``docs/engine/research/firstperson-wall-walk-cok.md`` 3.3).
  The two-set branch depends on runtime memory flags that a static decode
  cannot read, so both branches are written out, not one chosen. The result is
  ``status: hypothesis-unverified-for-por``. It is not a WALLDEF mapping.

Usage
  python3 tools/por_loadpieces_census.py --install "G:/Games/Pool of Radiance/POOLRAD" \
      -o data/work/por-loadpieces-census/retail

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_loadpieces.json        schema openua.por-loadpieces-census, playable: false
  por_loadpieces_report.md   human-readable coverage, occurrences and limits

Exit codes
  0  census written; every ECL archive present and every block decoded
  1  census written, but at least one archive is absent or a container, RLE,
     header or magic check failed (see "diagnostics"). Coverage is still
     reported; an incomplete walk is never read as absence.
  2  named refusal: bad install folder, ambiguous archive, unsafe output location

The source is opened "rb" and never written. Stdlib only, plus the helpers in
``tools/por_ecl.py``, ``tools/por_walls.py`` (archive lookup) and
``tools/por_convert.py`` (output guard).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Optional

import por_ecl as pe
from por_convert import PorSourceError, validate_output_dir
from por_map import PorMapError
from por_walls import resolve_archive

SCHEMA = "openua.por-loadpieces-census"
SCHEMA_VERSION = 1
STATUS = "census-only"
TOOL = "tools/por_loadpieces_census.py"

OPCODE = 0x37
MNEMONIC = "LOAD_PIECES"
ARCHIVE_STEM = "ECL"
ARCHIVES = tuple(range(1, 9))
FRAMINGS = pe.FRAMINGS
END_OF_BLOCK = "end-of-block"

LITERAL_CODE_VALUE = {0x00: "high", 0x02: "word"}
STRING_CODE = 0x80
SYMBOL_RESET = 0xFF
SYMBOL_DEFAULT = 0x7F
HYPOTHESIS_STATUS = "hypothesis-unverified-for-por"

CLASSIFICATION_BASIS = (
    "literal = operand code 0x00 (value = high) or 0x02 (value = word): the two "
    "immediate codes in docs/engine/research/ecl-opcode-spec-for-asm.md 2.2. "
    "string = code 0x80 (length and SHA-256 only). non-literal = any other code."
)
HYPOTHESIS_BASIS = (
    "CoK LOAD_PIECES dispatch from docs/engine/research/firstperson-wall-walk-cok.md 3.3 "
    "(var_3 = vm_GetCmdValue(1), var_2 = (2), var_1 = (3), i.e. decoded operand "
    "indices 0, 1, 2). Also stated in the LOAD_PIECES (0x37) entry of "
    "docs/engine/research/ecl-opcode-spec-for-asm.md. The two sources disagree on "
    "var_3 == 0x7F: CoK says LoadWalldef(set 1, block 0); the spec says the literal "
    "set id 0x7F. This census records the CoK reading only. The two-set branch needs "
    "runtime memory bytes 0x4BE7 and 0x4BE8, which a static decode cannot read, so "
    "both branches are written out."
)
NOT_CLAIMED = [
    "no WALLDEF block is bound to a PoR wall slot",
    "no change to tools/por_walls.py bindings",
    "no OpenUA or FRUA art, texture group or module is produced",
    "no reachability or route claim",
    "a 0x37 that is not decoded does not mean that no load occurs",
    "the linear walk is a framing hypothesis; only the prefix before a stop is decoded",
    "the spec-menus framing is a census result, not proof",
    "tail byte counts are raw bytes, not instructions",
]


class CensusError(Exception):
    """A named refusal for the whole census (bad install or arguments)."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hex(v: Optional[int]) -> Optional[str]:
    return None if v is None else "0x%02X" % v


# --------------------------------------------------------------------------
# Operand classification (mechanical)
# --------------------------------------------------------------------------


def classify_operand(od: dict) -> dict:
    """Return the decoded operand with a mechanical class. Operand fields are
    kept exactly as ``por_ecl.operand_dict`` produced them."""
    out = dict(od)
    code = od["code"]
    if code in LITERAL_CODE_VALUE:
        out["class"] = "literal"
        out["value"] = od[LITERAL_CODE_VALUE[code]]
    elif code == STRING_CODE:
        out["class"] = "string"
    else:
        out["class"] = "non-literal"
    return out


def cok_hypothesis(ops: list[dict]) -> dict:
    """CoK-spec LOAD_PIECES reading. Applied only when every operand is literal
    and every value fits the 8-bit symbol range. Labelled as a hypothesis."""
    classes = [o["class"] for o in ops]
    if any(c != "literal" for c in classes):
        return {"status": "not-computed",
                "reason": "operand class(es) %s; hypothesis needs three literal operands"
                          % ", ".join(classes)}
    values = [o["value"] for o in ops]
    if any(v > 0xFF for v in values):
        return {"status": "not-computed",
                "reason": "a literal value exceeds the 8-bit symbol range"}
    v3, v2, v1 = values
    result = {
        "status": HYPOTHESIS_STATUS,
        "basis": HYPOTHESIS_BASIS,
        "var_3": v3, "var_2": v2, "var_1": v1,
    }
    if v3 == SYMBOL_DEFAULT:
        result["branch"] = "var_3 == 0x7F (applies before any two-set test)"
        result["sets"] = {"1": "load-walldef-block-0", "2": "not-loaded", "3": "not-loaded"}
        return result
    result["branch"] = "runtime-dependent: normal three-set or two-set, chosen by memory 0x4BE7/0x4BE8"

    def normal(v: int) -> str:
        return "reset" if v == SYMBOL_RESET else "load-walldef-block-%d" % v

    def two_set(v: int) -> str:
        return "no-op" if v == SYMBOL_RESET else "load-walldef-block-%d" % v

    result["sets_if_normal_three_set"] = {"1": normal(v3), "2": normal(v2), "3": normal(v1)}
    result["sets_if_two_set"] = {"1": two_set(v3), "2": "skipped", "3": two_set(v1)}
    return result


# --------------------------------------------------------------------------
# Walk one block in one framing
# --------------------------------------------------------------------------


def walk_block_record(block: bytes, framing: str, archive: str, toc_index: int,
                      block_id: int) -> tuple[dict, list[dict]]:
    insts, _edges, stop = pe.walk_block(block, framing)
    decoded_end = pe.ECL_HEADER_LEN + sum(i.length for i in insts)
    tail = block[decoded_end:]
    complete = stop.kind == END_OF_BLOCK
    occurrences = []
    for i in insts:
        if i.opcode != OPCODE:
            continue
        ops = [classify_operand(o) for o in i.operands]
        occurrences.append({
            "archive": archive,
            "toc_index": toc_index,
            "block_id": block_id,
            "framing": framing,
            "instruction_offset": i.offset,
            "length": i.length,
            "mnemonic": i.mnemonic,
            "operands": ops,
            "hypothesis": cok_hypothesis(ops),
        })
    if occurrences:
        load_status = "present-in-decoded-prefix"
    elif complete:
        load_status = "absent-in-complete-walk"
    else:
        load_status = "not-established-walk-incomplete"
    record = {
        "framing": framing,
        "instructions": len(insts),
        "body_bytes": len(block) - pe.ECL_HEADER_LEN,
        "decoded_end": decoded_end,
        "complete": complete,
        "stop": {"kind": stop.kind, "offset": stop.offset, "opcode": _hex(stop.opcode),
                 "detail": stop.detail},
        "unsupported_tail": {
            "offset": decoded_end,
            "length": len(tail),
            "sha256": _sha(tail),
            "bytes_equal_0x37": tail.count(OPCODE),
            "note": "raw byte counts only; not decoded, no length or semantics guessed",
        },
        "load_pieces_count": len(occurrences),
        "load_pieces_status": load_status,
    }
    return record, occurrences


# --------------------------------------------------------------------------
# Archive and whole census
# --------------------------------------------------------------------------


def census_archive(path: Path, name: str) -> tuple[dict, list[dict], list[dict]]:
    """Return (archive record, occurrences, diagnostics) for one ECL DAX."""
    data = path.read_bytes()
    rec: dict = {"archive": name, "present": True, "file_bytes": len(data),
                 "file_sha256": _sha(data), "container": "ok", "blocks": []}
    diags: list[dict] = []
    occ_all: list[dict] = []
    try:
        entries, base = pe.parse_dax(data)
    except pe.EclError as exc:
        rec["container"] = "error"
        rec["container_error"] = str(exc)
        diags.append({"archive": name, "code": "container-error", "message": str(exc)})
        return rec, occ_all, diags
    for e in entries:
        start = base + e.data_offset
        comp = data[start:start + e.comp_size]
        brec: dict = {"toc_index": e.index, "block_id": e.block_id,
                      "data_offset": e.data_offset, "raw_size": e.raw_size,
                      "comp_size": e.comp_size}
        rec["blocks"].append(brec)
        try:
            block = pe.rle_decode(comp, e.raw_size)
        except pe.EclError as exc:
            brec["status"] = "rle-error"
            brec["error"] = str(exc)
            diags.append({"archive": name, "toc_index": e.index, "code": "rle-error",
                          "message": str(exc)})
            continue
        brec["decoded_sha256"] = _sha(block)
        if len(block) < 2 or int.from_bytes(block[0:2], "little") != pe.ECL_MAGIC:
            brec["status"] = "non-ecl"
            diags.append({"archive": name, "toc_index": e.index, "code": "non-ecl-block",
                          "message": "block does not start with the ECL magic word"})
            continue
        try:
            header = pe.parse_header(block)
        except pe.EclError as exc:
            brec["status"] = "header-error"
            brec["error"] = str(exc)
            diags.append({"archive": name, "toc_index": e.index, "code": "header-error",
                          "message": str(exc)})
            continue
        brec["status"] = "ok"
        brec["header_segments_all_expected"] = header["segment_all_expected"]
        brec["walks"] = {}
        for framing in FRAMINGS:
            wrec, occs = walk_block_record(block, framing, name, e.index, e.block_id)
            brec["walks"][framing] = wrec
            occ_all.extend(occs)
    return rec, occ_all, diags


def summarize(archives: list[dict]) -> dict:
    per_framing = {}
    for framing in FRAMINGS:
        walks = [b["walks"][framing] for a in archives for b in a["blocks"]
                 if b.get("status") == "ok" and framing in b.get("walks", {})]
        per_framing[framing] = {
            "blocks_walked": len(walks),
            "complete_walks": sum(1 for w in walks if w["complete"]),
            "stopped_walks": sum(1 for w in walks if not w["complete"]),
            "load_pieces_occurrences": sum(w["load_pieces_count"] for w in walks),
            "blocks_with_load_pieces": sum(1 for w in walks if w["load_pieces_count"]),
            "absence_established_blocks": sum(
                1 for w in walks if w["load_pieces_status"] == "absent-in-complete-walk"),
            "absence_not_established_blocks": sum(
                1 for w in walks if w["load_pieces_status"] == "not-established-walk-incomplete"),
            "unsupported_tail_bytes": sum(w["unsupported_tail"]["length"] for w in walks),
            "tail_bytes_equal_0x37": sum(w["unsupported_tail"]["bytes_equal_0x37"] for w in walks),
        }
    return {
        "archives_present": sum(1 for a in archives if a["present"]),
        "archives_absent": [a["archive"] for a in archives if not a["present"]],
        "blocks_total": sum(len(a["blocks"]) for a in archives),
        "blocks_ok": sum(1 for a in archives for b in a["blocks"] if b.get("status") == "ok"),
        "per_framing": per_framing,
        "absence_rule": ("A block with no LOAD_PIECES occurrence is evidence of absence only "
                         "when its walk reached end-of-block (load_pieces_status "
                         "absent-in-complete-walk). A stopped walk is not evidence."),
    }


def census(install: Path, out: Path) -> tuple[dict, int]:
    if not install.is_dir():
        raise CensusError("install folder not found")
    out = validate_output_dir(install, out)
    archives: list[dict] = []
    occurrences: list[dict] = []
    diagnostics: list[dict] = []
    for n in ARCHIVES:
        name = "%s%d.DAX" % (ARCHIVE_STEM, n)
        path = resolve_archive(install, ARCHIVE_STEM, n)
        if path is None:
            archives.append({"archive": name, "present": False, "blocks": []})
            diagnostics.append({"archive": name, "code": "archive-absent",
                                "message": "archive not found in install or POOLRAD"})
            continue
        rec, occs, diags = census_archive(path, name)
        archives.append(rec)
        occurrences.extend(occs)
        diagnostics.extend(diags)
    result = {
        "schema": SCHEMA,
        "version": SCHEMA_VERSION,
        "status": STATUS,
        "playable": False,
        "tool": TOOL,
        "scope": {"opcode": "0x%02X" % OPCODE, "mnemonic": MNEMONIC,
                  "archives": ["%s%d.DAX" % (ARCHIVE_STEM, n) for n in ARCHIVES],
                  "framings": list(FRAMINGS)},
        "classification_basis": CLASSIFICATION_BASIS,
        "hypothesis_basis": HYPOTHESIS_BASIS,
        "summary": summarize(archives),
        "archives": archives,
        "load_pieces": occurrences,
        "diagnostics": diagnostics,
        "not_claimed": NOT_CLAIMED,
    }
    return result, (1 if diagnostics else 0)


# --------------------------------------------------------------------------
# Markdown report
# --------------------------------------------------------------------------


def _fmt_operand(o: dict) -> str:
    if o["class"] == "literal":
        return "literal %d (code 0x%02X)" % (o["value"], o["code"])
    if o["class"] == "string":
        return "string len %d (code 0x80)" % o["string_len"]
    return "non-literal code 0x%02X" % o["code"]


def render_report(result: dict) -> str:
    s = result["summary"]
    lines: list[str] = []
    a = lines.append
    a("# Pool of Radiance LOAD_PIECES (0x37) census")
    a("")
    a("**Status: CENSUS-ONLY. `playable: false`.** Read-only evidence of where the")
    a("existing ECL framing decoder reaches opcode 0x37. No WALLDEF block is bound to")
    a("a wall slot. The CoK reading is a labelled hypothesis, not a PoR mapping.")
    a("")
    a("## Archives")
    a("")
    a("| Archive | Present | Bytes | SHA-256 | Container | Blocks |")
    a("|---|---|---|---|---|---|")
    for ar in result["archives"]:
        if not ar["present"]:
            a("| %s | no | - | - | - | - |" % ar["archive"])
            continue
        a("| %s | yes | %d | `%s` | %s | %d |" % (ar["archive"], ar["file_bytes"],
                                                 ar["file_sha256"], ar["container"],
                                                 len(ar["blocks"])))
    a("")
    a("## Coverage (absence is only established by a complete walk)")
    a("")
    a("| Framing | Blocks walked | Complete | Stopped | 0x37 decoded | Blocks with 0x37 | "
      "Absence established | Absence not established | Tail bytes | Tail bytes == 0x37 |")
    a("|---|---|---|---|---|---|---|---|---|---|")
    for fr in result["scope"]["framings"]:
        p = s["per_framing"][fr]
        a("| %s | %d | %d | %d | %d | %d | %d | %d | %d | %d |"
          % (fr, p["blocks_walked"], p["complete_walks"], p["stopped_walks"],
             p["load_pieces_occurrences"], p["blocks_with_load_pieces"],
             p["absence_established_blocks"], p["absence_not_established_blocks"],
             p["unsupported_tail_bytes"], p["tail_bytes_equal_0x37"]))
    a("")
    a("Per-block stops (framing: stop kind at offset):")
    a("")
    a("| Archive | TOC | Block | Status | Framing | Stop | Offset | Opcode | Load status |")
    a("|---|---|---|---|---|---|---|---|---|")
    for ar in result["archives"]:
        for b in ar["blocks"]:
            if b.get("status") != "ok":
                a("| %s | %d | %d | %s | - | - | - | - | - |"
                  % (ar["archive"], b["toc_index"], b["block_id"], b.get("status")))
                continue
            for fr in result["scope"]["framings"]:
                w = b["walks"][fr]
                a("| %s | %d | %d | ok | %s | %s | %d | %s | %s |"
                  % (ar["archive"], b["toc_index"], b["block_id"], fr,
                     w["stop"]["kind"], w["stop"]["offset"], w["stop"]["opcode"] or "-",
                     w["load_pieces_status"]))
    a("")
    a("## LOAD_PIECES occurrences (decoded prefix only)")
    a("")
    if not result["load_pieces"]:
        a("No opcode 0x37 was decoded. This is not evidence that no load occurs: see the")
        a("coverage table. Only blocks with a complete walk support an absence reading.")
    else:
        a("| Archive | TOC | Block | Framing | Offset | Operands (decoded) | CoK hypothesis |")
        a("|---|---|---|---|---|---|---|")
        for o in result["load_pieces"]:
            ops = "; ".join(_fmt_operand(x) for x in o["operands"])
            h = o["hypothesis"]
            if h["status"] == HYPOTHESIS_STATUS:
                hyp = "var_3=%d var_2=%d var_1=%d; %s" % (
                    h["var_3"], h["var_2"], h["var_1"],
                    "set1=block 0, others not loaded" if "sets" in h else
                    "branch depends on runtime flags")
            else:
                hyp = "not computed: %s" % h["reason"]
            a("| %s | %d | %d | %s | %d | %s | %s |"
              % (o["archive"], o["toc_index"], o["block_id"], o["framing"],
                 o["instruction_offset"], ops, hyp))
    a("")
    a("## Diagnostics")
    a("")
    if not result["diagnostics"]:
        a("None.")
    else:
        for d in result["diagnostics"]:
            where = d["archive"] + ("" if "toc_index" not in d else " TOC %d" % d["toc_index"])
            a("- %s: `%s`: %s" % (where, d["code"], d["message"]))
    a("")
    a("## Basis")
    a("")
    a("- Classification: %s" % result["classification_basis"])
    a("- CoK hypothesis: %s" % result["hypothesis_basis"])
    a("- Absence rule: %s" % s["absence_rule"])
    a("")
    a("## Not claimed")
    a("")
    for item in result["not_claimed"]:
        a("- %s" % item)
    a("")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def write_outputs(result: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_loadpieces.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (out / "por_loadpieces_report.md").write_text(
        render_report(result), encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Pool of Radiance LOAD_PIECES (0x37) census across ECL1..ECL8 (read-only).")
    ap.add_argument("--install", required=True,
                    help="PoR install folder (ECL<n>.DAX here or in its POOLRAD subfolder)")
    ap.add_argument("-o", "--out", required=True,
                    help="output folder (outside the install; inside the repo only under data/)")
    args = ap.parse_args(argv)
    out = Path(args.out)
    try:
        # census() validates the output location before it reads anything.
        result, code = census(Path(args.install), out)
        write_outputs(result, out)
    except (CensusError, PorSourceError, PorMapError, pe.EclError) as exc:
        print("por_loadpieces_census: error: %s" % exc, file=sys.stderr)
        return 2
    print("wrote %s and %s (%s, playable=false; %d LOAD_PIECES decoded; %d diagnostics)"
          % (out / "por_loadpieces.json", out / "por_loadpieces_report.md", STATUS,
             len(result["load_pieces"]), len(result["diagnostics"])))
    return code


if __name__ == "__main__":
    sys.exit(main())
