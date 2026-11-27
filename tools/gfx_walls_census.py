#!/usr/bin/env python3
"""gfx_walls_census.py -- LOAD_PIECES (0x37) census under the corrected PoR ECL framing.

Task (G-ART P5a): the earlier census (tools/por_loadpieces_census.py) walked each block in
the two old framings, and both stopped early (conservative: 29 of 29 walks stopped;
spec-menus: 28 of 29). Its verdicts "WALLDEF5 block 25 absent" and "no LOAD_PIECES in
ECL7" therefore rested on a misframed walk. This tool re-walks ECL1..ECL8 with the framing
fitted in docs/por-ecl-framing-fit.md (vbase 0x98FE, ECL_CLOCK 0x34 with ONE operand, the
rest of upstream's GEN1 table) and reports every reachable LOAD_PIECES occurrence.

It is a thin wrapper: the walker, the table and the block loader come from
tools/por_ecl_framing_fit.py (read-only); nothing is edited there.

Mapping (same hypothesis as the old census, labelled): the three literal operands of a
LOAD_PIECES are the block ids of WALLDEF{n}.DAX for set 1, set 2 and set 3, where n is the
ECL archive number (ECL5 -> WALLDEF5). Area n uses ECL n (por-wallset-match section 3,
assumption). The render search (docs/gfx-a3c-area-sets.md section 1) is the independent
check of that mapping.

Status: STATIC, read-only on the install (--out must not be inside it). playable: false.
Labels in the report: MEAS (decoded from the install), HYPOTHESIS (the set mapping above).

Usage:
    python tools/gfx_walls_census.py --out data/work/gfx-p5/census
    python tools/gfx_walls_census.py --install "G:\\Games\\Pool of Radiance\\POOLRAD" --out DIR \
        --old data/work/por-loadpieces-census/retail/por_loadpieces.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_ecl as P  # noqa: E402
import por_ecl_framing_fit as F  # noqa: E402

SCHEMA = "openua.gfx-walls-census"
SCHEMA_VERSION = 1
DEFAULT_INSTALL = r"G:\Games\Pool of Radiance\POOLRAD"
LOAD_PIECES = 0x37
LITERAL_CODES = (0x00, 0x02)
VBASE = F.VBASE_POR
TABLE = F.POR_FITTED_TABLE

# Area -> ECL block the wall-set table uses (docs/por-wallset-match.md section 4, both framings
# agree on these for areas 1, 2, 3, 6, 8; area 4 is the table's conservative pick).
TABLE_BLOCK = {1: 18, 2: 20, 3: 14, 4: 2, 6: 1, 8: 13}
# Render winners (docs/gfx-a3c-area-sets.md section 1): exhaustive triple search against the
# PoR survey views. None = the set is unconstrained by the survey.
RENDER_WINNER = {1: (1, 3, 5), 2: (2, 4, 1), 3: (1, 3, 5), 4: (1, 5, 9), 6: (2, 6, None), 8: (9, 20, 23)}
AREAS = (1, 2, 3, 4, 5, 6, 7, 8)


def literal(operand: tuple) -> Optional[int]:
    code, val = operand
    return val if code in LITERAL_CODES else None


def triple_of(args: list) -> Optional[tuple]:
    vals = [literal(a) for a in args]
    if any(v is None for v in vals):
        return None
    return tuple(vals)


def walldef_blocks(install: Path, n: int) -> Optional[list]:
    """Block ids present in WALLDEF{n}.DAX, or None when the file is absent (read-only)."""
    path = install / ("WALLDEF%d.DAX" % n)
    if not path.exists():
        return None
    entries, _base = P.parse_dax(path.read_bytes())
    return sorted(e.block_id for e in entries)


def census_block(block, table: dict = TABLE, vbase: int = VBASE) -> dict:
    """Walk one ECL block from its five entries and collect the LOAD_PIECES occurrences."""
    w = F.walk(block.raw, table, vbase)
    ov = w.overlap_bytes(len(block.raw))
    bt = w.bad_targets()
    occ = []
    for off in sorted(w.seen):
        op, size, args = w.seen[off]
        if op != LOAD_PIECES:
            continue
        occ.append({
            "offset": off,
            "length": size,
            "operands": [{"code": c, "value": v} for c, v in args],
            "triple": triple_of(args),
        })
    return {
        "source": block.source,
        "block_id": block.block_id,
        "length": len(block.raw),
        "covered": w.covered,
        "halts": [{"offset": o, "byte": b, "reason": r} for o, b, r in w.halts],
        "overlap_bytes": ov,
        "bad_targets": bt,
        "clean": not w.halts and ov == 0 and bt == 0,
        "load_pieces": occ,
    }


def run(install: Path, log=None) -> dict:
    blocks = F.load_install(install)
    rows = [census_block(b) for b in blocks]
    walldef = {n: walldef_blocks(install, n) for n in range(1, 9)}
    occurrences = []
    for r in rows:
        n = int(r["source"][3])          # "ECLn.DAX"
        for o in r["load_pieces"]:
            present = None
            if o["triple"] is not None and walldef[n] is not None:
                present = [b in walldef[n] for b in o["triple"] if b is not None]
            occurrences.append({
                "archive": r["source"], "block_id": r["block_id"], "offset": o["offset"],
                "triple": list(o["triple"]) if o["triple"] else None,
                "literal": o["triple"] is not None,
                "present_in_walldef": present,
                "all_present": (present is not None and all(present)),
            })
    areas = {}
    for n in AREAS:
        here = [o for o in occurrences if o["archive"] == "ECL%d.DAX" % n]
        triples = {}
        for o in here:
            key = tuple(o["triple"]) if o["triple"] else None
            triples.setdefault(key, []).append(o["block_id"])
        areas[n] = {
            "walldef_present": walldef[n] is not None,
            "walldef_blocks": walldef[n],
            "load_pieces_occurrences": len(here),
            "triples": [{"triple": list(k) if k else None, "in_blocks": sorted(set(v)),
                         "all_present": (k is not None and walldef[n] is not None
                                         and all(b in walldef[n] for b in k if b is not None))}
                        for k, v in sorted(triples.items(), key=lambda kv: str(kv[0]))],
            "table_block": TABLE_BLOCK.get(n),
            "render_winner": list(RENDER_WINNER[n]) if n in RENDER_WINNER else None,
        }
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "playable": False,
        "framing": {"table": "upstream gen1 with ECL_CLOCK (0x34) = 1 operand", "vbase": "0x%04X" % VBASE},
        "blocks": [{k: v for k, v in r.items() if k != "load_pieces"} | {"load_pieces": len(r["load_pieces"])}
                   for r in rows],
        "occurrences": occurrences,
        "areas": areas,
        "walldef_blocks": {str(n): v for n, v in walldef.items()},
        "hypothesis": "operand k (k = 1..3) is the WALLDEF{n} block of set k; n = ECL archive number",
    }


def old_summary(path: Path) -> dict:
    """The old census's occurrences per archive (framing, block, literal triple), for the comparison."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    out = {}
    for o in doc.get("load_pieces", []):
        triple = []
        for op in o.get("operands", []):
            triple.append(op.get("value") if op.get("class") == "literal" else None)
        key = o["archive"]
        out.setdefault(key, []).append({"framing": o.get("framing"), "block_id": o.get("block_id"),
                                        "triple": triple if all(t is not None for t in triple) else None})
    return out


def render_markdown(res: dict, old: Optional[dict]) -> str:
    L = []
    a = L.append
    a("# LOAD_PIECES census under the corrected ECL framing (gfx P5a)")
    a("")
    a("Status: STATIC. `playable: false`. Framing: %s, vbase %s. Walker and table from "
      "`tools/por_ecl_framing_fit.py` (read-only)." % (res["framing"]["table"], res["framing"]["vbase"]))
    a("Set mapping is a HYPOTHESIS: operand k is the WALLDEF{n} block of set k (see section 3).")
    a("")
    a("## 1. Blocks walked (MEAS)")
    a("")
    a("| block | blocks covered | halts | overlap | bad targets | clean | LOAD_PIECES |")
    a("|---|---:|---:|---:|---:|---|---:|")
    for b in res["blocks"]:
        a("| %s#%d | %d / %d | %d | %d | %d | %s | %d |" % (
            b["source"], b["block_id"], b["covered"], b["length"], len(b["halts"]),
            b["overlap_bytes"], b["bad_targets"], "yes" if b["clean"] else "no", b["load_pieces"]))
    a("")
    a("## 2. Per archive: LOAD_PIECES triples against WALLDEF{n} (MEAS)")
    a("")
    a("| area | ECL block (table) | WALLDEF{n} blocks | triples found (blocks) | all present | render winner |")
    a("|---:|---:|---|---|---|---|")
    for n in AREAS:
        s = res["areas"][n]
        trip = "; ".join("%s (ECL block %s)" % (
            "/".join(str(x) if x is not None else "-" for x in t["triple"]) if t["triple"] else "non-literal",
            ",".join(str(x) for x in t["in_blocks"])) for t in s["triples"]) or "none"
        present = ", ".join(str(x) for x in (s["walldef_blocks"] or [])) or "FILE ABSENT"
        allp = ", ".join("yes" if t["all_present"] else "no" for t in s["triples"]) or "-"
        win = "/".join(str(x) if x is not None else "-" for x in s["render_winner"]) if s["render_winner"] else "-"
        a("| %d | %s | %s | %s | %s | %s |" % (n, s["table_block"] or "-", present, trip, allp, win))
    a("")
    if old is not None:
        a("## 3. Comparison with the old census (MEAS)")
        a("")
        a("| archive | old occurrences (framing: block -> triple) | new occurrences (block -> triple) |")
        a("|---|---|---|")
        for n in AREAS:
            name = "ECL%d.DAX" % n
            olds = old.get(name, [])
            news = [o for o in res["occurrences"] if o["archive"] == name]
            os_ = "; ".join("%s %d -> %s" % (x["framing"], x["block_id"],
                                              "/".join(str(v) for v in x["triple"]) if x["triple"] else "?")
                            for x in olds) or "none"
            ns = "; ".join("%d -> %s" % (x["block_id"],
                                         "/".join(str(v) for v in x["triple"]) if x["triple"] else "?")
                           for x in news) or "none"
            a("| %s | %s | %s |" % (name, os_, ns))
        a("")
    a("## 4. Reading")
    a("")
    a("A triple is `all present` when every literal block id exists in WALLDEF{n}.DAX (MEAS). "
      "An archive whose WALLDEF file is absent cannot be built from. Render winners are from "
      "`docs/gfx-a3c-area-sets.md`.")
    a("")
    return "\n".join(L) + "\n"


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--install", default=DEFAULT_INSTALL)
    ap.add_argument("--out", required=True)
    ap.add_argument("--old", default=None, help="old por_loadpieces.json for the comparison table")
    args = ap.parse_args(argv)
    install = Path(args.install)
    out = Path(args.out)
    if install.resolve() in out.resolve().parents or out.resolve() == install.resolve():
        print("refusing: --out is inside the install", file=sys.stderr)
        return 2
    res = run(install)
    old = old_summary(Path(args.old)) if args.old else None
    out.mkdir(parents=True, exist_ok=True)
    (out / "gfx_walls_census.json").write_text(json.dumps(res, indent=1, sort_keys=True), encoding="utf-8")
    (out / "gfx_walls_census.md").write_text(render_markdown(res, old), encoding="utf-8")
    print(json.dumps({"occurrences": len(res["occurrences"]),
                      "areas": {n: [t["triple"] for t in res["areas"][n]["triples"]] for n in AREAS}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
