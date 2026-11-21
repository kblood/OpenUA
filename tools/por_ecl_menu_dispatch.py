#!/usr/bin/env python3
"""Pool of Radiance ECL menu dispatch check: read-only, HYPOTHESIS, playable: false.

Status: HYPOTHESIS. ``playable: false``, ``accepted: false``, ``runtime_verified: false``.

Hypothesis H (tested here, not established): after a menu opcode (0x15 VERTICAL_MENU
or 0x2B HORIZONTAL_MENU), the script dispatches on the chosen item with a branch whose
entry count equals the menu's item count. The branch is an ON_GOTO / ON_GOSUB, or an
IF / COMPARE chain.

Method. For every block of every ``ECL<n>.DAX`` in the install (read-only), the
spec-menus linear walk from byte 22 is taken from ``tools/por_ecl_menu_walk.py``
(``walk_view``). For each menu the next ``WINDOW`` (8) instructions of that linear walk
are inspected:

* whether a dispatch-like opcode appears (ON_GOTO, ON_GOSUB, GOTO, COMPARE, GETTABLE,
  IF_*);
* for the first ON_GOTO / ON_GOSUB in the window, its entry count (the count operand,
  index 1) against the menu's item count.

For context only, the nearest later ON_GOTO / ON_GOSUB anywhere later in the same linear
walk is recorded too. Nothing here follows a jump: a window is adjacency in the byte
stream, not control flow.

Verdict rule, fixed before the run:

* ``inconclusive``: no menu has an ON_GOTO / ON_GOSUB inside its window, so the count
  test cannot be applied.
* ``contradicted``: at least one menu's first in-window ON_* has an entry count that
  differs from its item count.
* ``supported``: at least one in-window match, and every in-window match has equal
  counts.

Each verdict is a statement about linear adjacency only. It is not a statement about
dispatch.

Inputs: ``--install DIR`` (the PoR install folder, or its POOLRAD subfolder), with
``--ecl N`` repeatable (default 1..8). The sources are opened read-only. Outputs go to
``-o OUT`` (under ``data/`` when inside the repository) as ``por_ecl_menu_dispatch.json``
(schema ``openua.por-ecl-menu-dispatch`` v1) and ``por_ecl_menu_dispatch.md``. Output has
no absolute paths and no timestamps.

Usage:
  python tools/por_ecl_menu_dispatch.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-menu-dispatch

Exit: 0 written; 2 named refusal (bad container, bad block, unsafe output, bad args).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import por_ecl as E  # noqa: E402
import por_ecl_menu_walk as W  # noqa: E402

SCHEMA = "openua.por-ecl-menu-dispatch"
SCHEMA_VERSION = 1
STATUS = "hypothesis"
WINDOW = 8
JSON_NAME = "por_ecl_menu_dispatch.json"
MD_NAME = "por_ecl_menu_dispatch.md"
ON_OPS = ("ON_GOTO", "ON_GOSUB")
DISPATCH_EXACT = {"ON_GOTO", "ON_GOSUB", "GOTO", "COMPARE", "GETTABLE"}
ALL_AREAS = tuple(range(1, 9))

NOT_CLAIMED = [
    "no control flow: a window is the next instructions of the linear walk, not a followed branch",
    "no dispatch: an ON_* in the window is not shown to be the menu's choice branch",
    "no meaning of any opcode, menu choice, or selector value",
    "no runtime reachability, no on-screen binding of an item to a branch",
    "no accepted or playable text, no FRUA event mapping, no module generation",
]

NOT_ESTABLISHED = [
    "that a menu is followed by its dispatch branch in the game's own code",
    "that an entry count equal to the item count is anything but a coincidence of two small numbers",
    "where a walk goes after a stop, or whether the bytes after a stop are code",
    "that the spec-menus count-driven framing is the game's framing (census-supported reading only)",
]

CAVEATS = [
    "Linear walks from byte 22 stop early (unknown opcode, truncated operand, or ambiguous count), "
    "so menus after the stop are not seen. Coverage is reported per block.",
    "A window is the next 8 instructions of a linear walk. A dispatch in a window may belong to "
    "another menu, a fall-through, or nothing; a window that misses a real dispatch looks the same "
    "as one with no dispatch.",
    "The entry count and item count are both small numbers. Equal counts can occur by chance, so "
    "a match is weak evidence and an unequal count is only a linear counter-example.",
    "Only ON_GOTO and ON_GOSUB carry a checkable entry count. IF_*, COMPARE, GETTABLE and GOTO "
    "are counted as present in a window, not as a count match.",
    "A 0x15 or 0x2B menu whose count operand is not a literal stops the walk (ambiguous-count), "
    "so its item count is unknown and it is not in the menu list.",
]


def _is_dispatch(mnemonic: str) -> bool:
    return mnemonic in DISPATCH_EXACT or mnemonic.startswith("IF_")


def _entry_count(inst: dict) -> int:
    """Entry count of an ON_GOTO / ON_GOSUB: the literal count operand (index 1)."""
    src = inst["operands"][1]
    count = src["word"] if src["code"] == "0x02" else src["high"]
    if count != len(inst["count_operands"]):
        raise E.EclError("internal: ON count %d does not match %d decoded entries"
                         % (count, len(inst["count_operands"])))
    return count


def _block_record(area: int, toc_index: int, block_id: int, raw_size: int) -> dict:
    return {"area": area, "toc_index": toc_index, "block_id": block_id, "raw_size": raw_size,
            "is_ecl": None, "reason": None, "stop_kind": None, "stop_offset": None,
            "instruction_count": 0, "menu_count": 0}


def analyse_block(block: bytes, rec: dict) -> list[dict]:
    """Fill ``rec`` for one decoded block and return its menu records."""
    try:
        E.parse_header(block)
    except E.EclError as exc:
        rec.update(is_ecl=False, reason=str(exc))
        return []
    view = W.walk_view(block, W.PRIMARY)
    insts = view["instructions"]
    rec.update(is_ecl=True, stop_kind=view["stop"]["kind"], stop_offset=view["stop"]["offset"],
               instruction_count=len(insts), menu_count=len(view["menus"]))
    pos_of = {i["offset"]: k for k, i in enumerate(insts)}
    out = []
    for m in view["menus"]:
        k = pos_of[m["offset"]]
        window = insts[k + 1:k + 1 + WINDOW]
        dispatch = sorted({i["mnemonic"] for i in window if _is_dispatch(i["mnemonic"])})
        first_on = next(((j, i) for j, i in enumerate(window) if i["mnemonic"] in ON_OPS), None)
        later_on = next(((j, i) for j, i in enumerate(insts[k + 1:], start=1)
                         if i["mnemonic"] in ON_OPS), None)
        item_count = m["item_count"]
        rows = {
            "area": rec["area"],
            "toc_index": rec["toc_index"],
            "block_id": rec["block_id"],
            "offset": m["offset"],
            "opcode_hex": m["opcode_hex"],
            "mnemonic": m["mnemonic"],
            "item_count": item_count,
            "count_matches_items": m["count_matches_items"],
            "window_size": len(window),
            "window_truncated": len(window) < WINDOW,
            "window": [{"offset": i["offset"], "mnemonic": i["mnemonic"]} for i in window],
            "dispatch_in_window": dispatch,
            "first_on_in_window": None,
            "equal_count": None,
            "nearest_later_on": None,
        }
        if first_on is not None:
            _, on = first_on
            ec = _entry_count(on)
            rows["first_on_in_window"] = {"offset": on["offset"], "mnemonic": on["mnemonic"],
                                          "entry_count": ec}
            rows["equal_count"] = ec == item_count
        if later_on is not None:
            steps, on = later_on
            ec = _entry_count(on)
            rows["nearest_later_on"] = {"offset": on["offset"], "mnemonic": on["mnemonic"],
                                        "entry_count": ec, "instructions_after": steps,
                                        "equal_count": ec == item_count}
        out.append(rows)
    return out


def _pairs(menus: list[dict]) -> list[dict]:
    c = Counter((m["item_count"], m["first_on_in_window"]["entry_count"])
                for m in menus if m["first_on_in_window"] is not None)
    return [{"item_count": a, "entry_count": b, "menus": n}
            for (a, b), n in sorted(c.items())]


def verdict(t: dict) -> tuple[str, str]:
    """Pre-registered verdict rule (see module docstring)."""
    if t["menus_with_on_in_window"] == 0:
        return ("inconclusive",
                "no menu has an ON_GOTO or ON_GOSUB inside its 8-instruction window, so the "
                "entry-count test cannot be applied")
    if t["on_in_window_unequal"] > 0:
        return ("contradicted",
                "%d of %d menus with an in-window ON_GOTO/ON_GOSUB have an entry count that differs "
                "from the item count (linear adjacency only)"
                % (t["on_in_window_unequal"], t["menus_with_on_in_window"]))
    return ("supported",
            "all %d menus with an in-window ON_GOTO/ON_GOSUB have an entry count equal to the item "
            "count (linear adjacency only; equal small counts can be chance)"
            % t["menus_with_on_in_window"])


def _totals(blocks: list[dict], menus: list[dict]) -> dict:
    ecl = [b for b in blocks if b["is_ecl"]]
    with_on = [m for m in menus if m["first_on_in_window"] is not None]
    eq = [m for m in with_on if m["equal_count"]]
    uneq = [m for m in with_on if not m["equal_count"]]
    dispatch_any = [m for m in menus if m["dispatch_in_window"]]
    dispatch_no_on = [m for m in dispatch_any if m["first_on_in_window"] is None]
    later = [m for m in menus if m["nearest_later_on"] is not None]
    early = [b for b in ecl if b["stop_kind"] != "end-of-block"]
    early_menus = [m for m in menus
                   if any(b["toc_index"] == m["toc_index"] and b["area"] == m["area"]
                          and b["stop_kind"] != "end-of-block" for b in ecl)]
    return {
        "areas": len({b["area"] for b in blocks}),
        "blocks_total": len(blocks),
        "ecl_blocks": len(ecl),
        "non_ecl_blocks": len(blocks) - len(ecl),
        "blocks_stopped_early": len(early),
        "blocks_walked_to_end": len(ecl) - len(early),
        "menus_total": len(menus),
        "menus_by_opcode": dict(sorted(Counter(m["mnemonic"] for m in menus).items())),
        "menus_in_blocks_stopped_early": len(early_menus),
        "menus_window_truncated": sum(1 for m in menus if m["window_truncated"]),
        "menus_with_dispatch_in_window": len(dispatch_any),
        "menus_with_dispatch_but_no_on_in_window": len(dispatch_no_on),
        "menus_without_dispatch_in_window": len(menus) - len(dispatch_any),
        "menus_with_on_in_window": len(with_on),
        "on_in_window_equal": len(eq),
        "on_in_window_unequal": len(uneq),
        "on_in_window_by_opcode": {
            op: {"menus": sum(1 for m in with_on if m["opcode_hex"] == op),
                 "equal": sum(1 for m in eq if m["opcode_hex"] == op),
                 "unequal": sum(1 for m in uneq if m["opcode_hex"] == op)}
            for op in sorted({m["opcode_hex"] for m in with_on})},
        "on_in_window_entry_minus_items": {
            str(k): v for k, v in sorted(Counter(
                m["first_on_in_window"]["entry_count"] - m["item_count"] for m in with_on).items())},
        "pairs_first_on_in_window": _pairs(menus),
        "menus_with_later_on_anywhere": len(later),
        "later_on_equal": sum(1 for m in later if m["nearest_later_on"]["equal_count"]),
    }


def _per_area(blocks: list[dict], menus: list[dict]) -> list[dict]:
    out = []
    for a in sorted({b["area"] for b in blocks}):
        bs = [b for b in blocks if b["area"] == a]
        ms = [m for m in menus if m["area"] == a]
        with_on = [m for m in ms if m["first_on_in_window"] is not None]
        out.append({
            "area": a,
            "blocks": len(bs),
            "ecl_blocks": sum(1 for b in bs if b["is_ecl"]),
            "menus": len(ms),
            "menus_with_on_in_window": len(with_on),
            "on_in_window_equal": sum(1 for m in with_on if m["equal_count"]),
            "on_in_window_unequal": sum(1 for m in with_on if not m["equal_count"]),
        })
    return out


def run(sources: list[tuple[int, str, bytes]]) -> dict:
    """sources: (area, file name, bytes) for each ECL<n>.DAX."""
    blocks: list[dict] = []
    menus: list[dict] = []
    src_meta = []
    for area, name, data in sources:
        src_meta.append({"area": area, "file": name,
                         "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)})
        entries, base = E.parse_dax(data)
        for e in entries:
            comp = data[base + e.data_offset:base + e.data_offset + e.comp_size]
            rec = _block_record(area, e.index, e.block_id, e.raw_size)
            try:
                block = E.rle_decode(comp, e.raw_size)
                menus.extend(analyse_block(block, rec))
            except E.EclError as exc:
                rec.update(is_ecl=False, reason="undecodable: %s" % exc)
            blocks.append(rec)
    totals = _totals(blocks, menus)
    result, why = verdict(totals)
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "playable": False,
        "accepted": False,
        "runtime_verified": False,
        "hypothesis": ("after a menu opcode (0x15 VERTICAL_MENU or 0x2B HORIZONTAL_MENU), the script "
                       "dispatches on the chosen item with a branch (ON_GOTO / ON_GOSUB, or an "
                       "IF/COMPARE chain) whose entry count equals the menu's item count"),
        "method": {"walk": "spec-menus linear walk from byte 22 (por_ecl_menu_walk.walk_view)",
                   "window": WINDOW,
                   "dispatch_opcodes": sorted(DISPATCH_EXACT) + ["IF_*"],
                   "count_test": "first ON_GOTO/ON_GOSUB in the window; entry count vs item count"},
        "verdict_rule": ("inconclusive if no menu has an in-window ON_*; contradicted if any "
                         "in-window ON_* count differs from its item count; supported otherwise"),
        "verdict": {"result": result, "basis": why},
        "sources": src_meta,
        "totals": totals,
        "per_area": _per_area(blocks, menus),
        "blocks": blocks,
        "menus": menus,
        "caveats": CAVEATS,
        "not_claimed": NOT_CLAIMED,
        "not_established": NOT_ESTABLISHED,
    }


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------


def _md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def render_md(doc: dict) -> str:
    t = doc["totals"]
    L: list[str] = []
    a = L.append
    a("# Pool of Radiance ECL menu dispatch check (%s)" % doc["schema"])
    a("")
    a("**Status: HYPOTHESIS. `playable: false`. `accepted: false`. `runtime_verified: false`.** "
      "Tests hypothesis H (menu item count = dispatch entry count) on linear windows only. "
      "No control flow, no semantics.")
    a("")
    a("**Hypothesis H.** " + doc["hypothesis"] + ".")
    a("")
    a("**Verdict: %s.** %s." % (doc["verdict"]["result"], doc["verdict"]["basis"]))
    a("")
    a("Verdict rule (fixed before the run): " + doc["verdict_rule"] + ".")
    a("")
    a("## Totals")
    a("")
    a("| quantity | value |")
    a("| --- | ---: |")
    for label, key in (
        ("areas (ECL archives)", "areas"),
        ("blocks", "blocks_total"),
        ("ECL blocks", "ecl_blocks"),
        ("non-ECL blocks", "non_ecl_blocks"),
        ("blocks whose linear walk stopped early", "blocks_stopped_early"),
        ("blocks walked to end of block", "blocks_walked_to_end"),
        ("menus (0x15 + 0x2B, spec-menus walk)", "menus_total"),
        ("menus in blocks that stopped early", "menus_in_blocks_stopped_early"),
        ("menus whose 8-instruction window is truncated", "menus_window_truncated"),
        ("menus with any dispatch-like opcode in window", "menus_with_dispatch_in_window"),
        ("menus with dispatch-like but no ON_* in window", "menus_with_dispatch_but_no_on_in_window"),
        ("menus with no dispatch-like opcode in window", "menus_without_dispatch_in_window"),
        ("menus with an ON_GOTO/ON_GOSUB in window", "menus_with_on_in_window"),
        ("  of which entry count == item count", "on_in_window_equal"),
        ("  of which entry count != item count", "on_in_window_unequal"),
        ("menus with a later ON_* anywhere in the walk (context)", "menus_with_later_on_anywhere"),
        ("  of which that later ON_* has entry count == item count", "later_on_equal"),
    ):
        a("| %s | %d |" % (label, t[key]))
    a("")
    a("Menus by opcode: " + ", ".join("%s %d" % kv for kv in t["menus_by_opcode"].items()) + ".")
    a("")
    a("## Distribution of (item count, entry count), first ON_* in window")
    a("")
    if not t["pairs_first_on_in_window"]:
        a("No menu has an ON_GOTO or ON_GOSUB in its window.")
    else:
        a("| item count | entry count | menus | equal |")
        a("| ---: | ---: | ---: | --- |")
        for p in t["pairs_first_on_in_window"]:
            a("| %d | %d | %d | %s |" % (p["item_count"], p["entry_count"], p["menus"],
                                       "yes" if p["item_count"] == p["entry_count"] else "no"))
    a("")
    a("Entry count minus item count (in-window matches): " + ", ".join(
        "%s: %d" % (k, v) for k, v in t["on_in_window_entry_minus_items"].items()) + ".")
    a("")
    a("By menu opcode (in-window matches): " + ", ".join(
        "%s %d menus, %d equal, %d unequal" % (k, v["menus"], v["equal"], v["unequal"])
        for k, v in t["on_in_window_by_opcode"].items()) + ".")
    a("")
    a("## Per area")
    a("")
    a("| area | blocks | ECL | menus | ON in window | equal | unequal |")
    a("| ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in doc["per_area"]:
        a("| ECL%d | %d | %d | %d | %d | %d | %d |" % (
            r["area"], r["blocks"], r["ecl_blocks"], r["menus"], r["menus_with_on_in_window"],
            r["on_in_window_equal"], r["on_in_window_unequal"]))
    a("")
    a("## Menus with an in-window ON_* whose count differs")
    a("")
    bad = [m for m in doc["menus"] if m["first_on_in_window"] and not m["equal_count"]]
    if not bad:
        a("None.")
    else:
        a("| area | block (toc) | menu @ | items | ON_* @ | entries | steps after menu |")
        a("| ---: | --- | ---: | ---: | ---: | ---: | ---: |")
        for m in bad:
            on = m["first_on_in_window"]
            a("| ECL%d | %d (%d) | %d | %d | %d (%s) | %d | %d |" % (
                m["area"], m["block_id"], m["toc_index"], m["offset"], m["item_count"],
                on["offset"], on["mnemonic"], on["entry_count"],
                next(k for k, w in enumerate(m["window"], 1) if w["offset"] == on["offset"])))
    a("")
    a("## Blocks")
    a("")
    a("| area | toc | block id | ECL | stop | stop @ | instructions | menus |")
    a("| ---: | ---: | ---: | --- | --- | ---: | ---: | ---: |")
    for b in doc["blocks"]:
        a("| ECL%d | %d | %d | %s | %s | %s | %d | %d |" % (
            b["area"], b["toc_index"], b["block_id"],
            "yes" if b["is_ecl"] else "no (%s)" % _md(b["reason"]),
            b["stop_kind"] or "-", "-" if b["stop_offset"] is None else b["stop_offset"],
            b["instruction_count"], b["menu_count"]))
    a("")
    a("## Menus (all, spec-menus walk)")
    a("")
    a("Window = the next %d instructions of the linear walk. `first ON_*` is the first ON_GOTO or "
      "ON_GOSUB in the window; `later ON_*` is the nearest one anywhere later in the walk (context only)."
      % WINDOW)
    a("")
    a("| area | toc | block | menu @ | op | items | window | dispatch in window | first ON_* | equal | later ON_* |")
    a("| ---: | ---: | ---: | ---: | --- | ---: | ---: | --- | --- | --- | --- |")
    for m in doc["menus"]:
        on = m["first_on_in_window"]
        lo = m["nearest_later_on"]
        a("| ECL%d | %d | %d | %d | %s %s | %d | %d%s | %s | %s | %s | %s |" % (
            m["area"], m["toc_index"], m["block_id"], m["offset"], m["opcode_hex"], m["mnemonic"],
            m["item_count"], m["window_size"], " (truncated)" if m["window_truncated"] else "",
            _md(", ".join(m["dispatch_in_window"]) or "none"),
            "-" if on is None else "@%d (%d entries)" % (on["offset"], on["entry_count"]),
            "-" if on is None else ("yes" if m["equal_count"] else "no"),
            "-" if lo is None else "@%d %d entries, %s, %d after" % (
                lo["offset"], lo["entry_count"], "equal" if lo["equal_count"] else "unequal",
                lo["instructions_after"])))
    a("")
    a("## Caveats")
    a("")
    for x in doc["caveats"]:
        a("- " + x)
    a("")
    a("## Not claimed")
    a("")
    for x in doc["not_claimed"]:
        a("- " + x)
    a("")
    a("## Not established")
    a("")
    for x in doc["not_established"]:
        a("- " + x)
    a("")
    return "\n".join(L) + "\n"


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Pool of Radiance ECL menu dispatch check (hypothesis, playable: false).")
    ap.add_argument("--install", required=True,
                    help="PoR install folder (ECL<n>.DAX here or in POOLRAD/)")
    ap.add_argument("--ecl", type=int, action="append", default=[],
                    help="ECL archive number (repeatable; default 1..8)")
    ap.add_argument("-o", "--out", required=True,
                    help="output folder (under data/ inside the repo)")
    args = ap.parse_args(argv)
    areas = args.ecl or list(ALL_AREAS)
    try:
        if any(not (1 <= n <= 8) for n in areas):
            raise E.EclError("--ecl must be in 1..8")
        sources = []
        out = None
        for n in areas:
            src = E.resolve_source(None, args.install, n)
            # Guard against the folder holding the source (POOLRAD), not just the file.
            out = E.validate_output_dir(src.parent, Path(args.out))
            sources.append((n, src.name, src.read_bytes()))
        if out is None:
            raise E.EclError("no ECL sources")
        doc = run(sources)
    except E.EclError as exc:
        print("por_ecl_menu_dispatch: error: %s" % exc, file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")
    t = doc["totals"]
    print("wrote %s and %s (%s, playable=false); menus %d, ON in window %d, equal %d, unequal %d; "
          "verdict %s" % (JSON_NAME, MD_NAME, STATUS, t["menus_total"], t["menus_with_on_in_window"],
                          t["on_in_window_equal"], t["on_in_window_unequal"], doc["verdict"]["result"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
