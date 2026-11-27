#!/usr/bin/env python3
"""ECL static events: every plane-2 value of a GEO block, with its static ON_GOTO text.

Status: STATIC ANALYSIS and a table. ``playable: false``. Nothing is run in the game.
Labels: observed text is OBSERVED (the observed-text tables); static text is STATIC
(``tools/ecl_ongoto_map.py`` chain finder and walk, reused unchanged); the proposal in
``docs/ecl-static-events.md`` is HYPOTHESIS.

For each GEO block (GEO2/20 and GEO1/18) and each nonzero plane-2 value ``v``:
  * cells: how many cells of the retail GEO block carry ``v`` (read only, through
    ``por_observed_text_table.GeoSource``, the same reader the observed tables use);
  * selector ``s = v & 0x7F`` and the ON_GOTO of the same-numbered ECL block;
  * observed text: the observed-text table, doc rule (PRESS and the WHAT prompt are not
    specific), as ``ecl_ongoto_map`` scores it;
  * static text under each IF branch rule, kept SEPARATE: ``skip-exit`` (the decisive
    rule of docs/ecl-ongoto-map.md), ``run`` and ``skip-all`` (sensitivity only). No
    rule is preferred and no "best" text is produced.
  * a status per rule.

Statuses (one per value per rule)
  OBSERVED+MATCH      one distinct observed string and the static text matches it
                      (first 40 characters, upper case, whitespace collapsed)
  OBSERVED+MISMATCH   one distinct observed string and the static text differs
  STATIC-ONLY         static text, but no single observed string for the value
  NO-TEXT             in range, the static walk reaches no string under this rule
  UNREACHABLE         selector ``s >= N`` (above the ON_GOTO range) or no established chain
  OBSERVED-CONFLICT   two or more distinct observed strings (added here: the brief's
                      five labels do not cover it); not scored

A value is AMBIGUOUS when its static outcome (text, or no text) differs between the
branch rules. Ambiguity is reported, not resolved.

CLI
  python3 tools/ecl_static_events.py --install DIR --out DIR
``--out`` must have a folder named ``data`` in its path and must be new or empty
(for example data/work/ecl-static-events/run-1). Output: ``ecl_static_events.json``
and ``ecl_static_events.md``. Stdlib only, plus the tools it imports.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ecl_ongoto_map as M  # noqa: E402
import por_ecl as E  # noqa: E402
import por_observed_text_table as T  # noqa: E402

SCHEMA = "openua.ecl-static-events"
SCHEMA_VERSION = 1
PLAYABLE = False
BLOCKS = ((2, 20), (1, 18))           # (GEO n, block id); the ECL block has the same numbers
RULES = ("skip-exit", "run", "skip-all")
RULE_ROLE = {
    "skip-exit": "decisive (pre-registered in docs/ecl-ongoto-map.md)",
    "run": "sensitivity (every guarded instruction runs)",
    "skip-all": "sensitivity (added after the run, not pre-registered)",
}
MATCH = "OBSERVED+MATCH"
MISMATCH = "OBSERVED+MISMATCH"
STATIC_ONLY = "STATIC-ONLY"
NO_TEXT = "NO-TEXT"
UNREACHABLE = "UNREACHABLE"
CONFLICT = "OBSERVED-CONFLICT"
STATUSES = (MATCH, MISMATCH, STATIC_ONLY, NO_TEXT, UNREACHABLE, CONFLICT)
HOOKABLE = (MATCH, MISMATCH, STATIC_ONLY)   # a static text exists and the value is in range
NOT_IN_TABLE = "not-in-table"


def _geo_key(geo_n: int, bid: int) -> str:
    return "GEO%d.DAX/%d" % (geo_n, bid)


def _sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------
# Observed side (OBSERVED): one record per value, from the two derived tables
# --------------------------------------------------------------------------


def _class_geo2(doc_strings: list, table_status: str) -> str:
    if len(doc_strings) == 1:
        return "single"
    if len(doc_strings) > 1:
        return "conflict"
    return "no-specific-text" if table_status == "specific" else table_status


def load_observed(geo2_path: Optional[Path], geo1_path: Optional[Path]) -> dict:
    """{(geo_n, block): {value: obs}} with obs = class, strings (scored), literal_strings,
    table_status, ok_cells. Distinct strings are counted here, not taken from the
    table's ``conflict`` flag (GEO1 value 128 has four strings and the flag is False)."""
    out: dict = {}
    if geo2_path is not None and geo2_path.is_file():
        d = json.loads(geo2_path.read_text(encoding="utf-8"))
        blk = d["blocks"][_geo_key(2, 20)]
        vals = {}
        for v in blk["values"]:
            doc = list(dict.fromkeys(v.get("doc_rule", {}).get("strings", [])))
            lit = list(dict.fromkeys(s["text"] for s in v.get("strings", [])))
            vals[v["value"]] = {"class": _class_geo2(doc, v["status"]), "strings": doc,
                                "literal_strings": lit, "table_status": v["status"],
                                "ok_cells": v.get("ok_cells", 0)}
        out[(2, 20)] = vals
    if geo1_path is not None and geo1_path.is_file():
        d = json.loads(geo1_path.read_text(encoding="utf-8"))
        if int(d["geo"]["block"]) != 18:
            raise M.ToolError("GEO1 observed table is not block 18")
        vals = {}
        for v in d["values"]:
            texts = list(dict.fromkeys(s["text"] for s in v.get("strings", [])))
            st = v["status"]
            if len(texts) > 1:
                cls = "conflict"
            elif len(texts) == 1 and st == "own-specific":
                cls = "single"
            else:
                cls = st
            vals[v["value"]] = {"class": cls, "strings": texts, "literal_strings": texts,
                                "table_status": st, "ok_cells": v.get("ok_cells", 0)}
        out[(1, 18)] = vals
    return out


# --------------------------------------------------------------------------
# Static side (STATIC): the ON_GOTO map under each branch rule
# --------------------------------------------------------------------------


def chain_for(dec: dict, vbase: int) -> tuple[Optional[dict], str]:
    """The one established ON_GOTO chain of a block, or None with the reason."""
    chains = M.find_chains(dec["insts"], vbase)
    est = [c for c in chains if c["chain"] != "not-established"]
    if len(est) != 1:
        return None, "%d established ON_GOTO chains (exactly 1 is needed)" % len(est)
    ch = est[0]
    return ch, "%s chain at 0x%04X, %d entries" % (ch["chain"], ch["offset"], len(ch["entries"]))


def rule_maps(dec: dict, chain: dict, vbase: int) -> dict:
    """{rule: entries} from ecl_ongoto_map.block_map. The walk reads the module global
    IF_RULE, so it is set per rule and restored afterwards."""
    saved = M.IF_RULE
    out = {}
    try:
        for rule in RULES:
            M.IF_RULE = rule
            out[rule] = M.block_map(dec, chain, vbase)
    finally:
        M.IF_RULE = saved
    return out


# --------------------------------------------------------------------------
# Rows and statuses
# --------------------------------------------------------------------------


def classify(obs: Optional[dict], static_text: Optional[str], reachable: bool) -> str:
    if not reachable:
        return UNREACHABLE
    if static_text is None:
        return NO_TEXT
    cls = obs["class"] if obs is not None else NOT_IN_TABLE
    if cls == "single":
        return MATCH if M.norm(static_text) == M.norm(obs["strings"][0]) else MISMATCH
    if cls == "conflict":
        return CONFLICT
    return STATIC_ONLY


def block_rows(census: dict, obs: dict, chain: Optional[dict], rule_entries: Optional[dict]) -> list[dict]:
    N = len(chain["entries"]) if chain is not None else 0
    rows = []
    for v in sorted(set(census) | set(obs)):
        s = v & M.MASK
        reachable = chain is not None and s < N
        static = {}
        for rule in RULES:
            if reachable:
                ent = rule_entries[rule][s]
                w = ent["walk"]
                static[rule] = {"text": w.get("text"), "walk_status": w["status"],
                                "target": ent.get("target_offset")}
            else:
                static[rule] = {"text": None, "walk_status": "unreachable", "target": None}
        o = obs.get(v)
        status = {r: classify(o, static[r]["text"], reachable) for r in RULES}
        keys = {M.norm(static[r]["text"]) for r in RULES}
        rows.append({
            "value": v, "selector": s, "cells": census.get(v, 0), "in_range": reachable,
            "observed": o, "static": static, "status": status,
            "ambiguous": bool(reachable and len(keys) > 1),
        })
    return rows


def _tally(rows: list[dict], rule: str) -> dict:
    values = {st: 0 for st in STATUSES}
    cells = {st: 0 for st in STATUSES}
    for r in rows:
        st = r["status"][rule]
        values[st] += 1
        cells[st] += r["cells"]
    static_only = [r["value"] for r in rows if r["status"][rule] == STATIC_ONLY]
    return {"values": values, "cells": cells,
            "hookable_values": sum(values[s] for s in HOOKABLE),
            "hookable_cells": sum(cells[s] for s in HOOKABLE),
            "scored_values": values[MATCH] + values[MISMATCH],
            "scored_matches": values[MATCH], "scored_mismatches": values[MISMATCH],
            "static_only_values": static_only,
            "static_only_cells": cells[STATIC_ONLY]}


def summarise(blocks: list[dict]) -> dict:
    per_rule = {rule: {b["geo"]: _tally(b["rows"], rule) for b in blocks} for rule in RULES}
    ambiguous = {}
    observed_single = {}
    pairs = (("skip-exit", "skip-all"), ("skip-exit", "run"), ("skip-all", "run"))
    for b in blocks:
        amb = [r for r in b["rows"] if r["ambiguous"]]
        amb_obs = [r for r in amb if r["observed"] is not None and r["observed"]["class"] == "single"]
        by_pair = {}
        for a, c in pairs:
            hit = [r for r in b["rows"] if r["in_range"] and
                   M.norm(r["static"][a]["text"]) != M.norm(r["static"][c]["text"])]
            by_pair["%s vs %s" % (a, c)] = {"values": [r["value"] for r in hit],
                                            "cells": sum(r["cells"] for r in hit)}
        agree = [r for r in b["rows"] if r["in_range"] and not r["ambiguous"]
                 and r["static"]["skip-exit"]["text"] is not None]
        agree_so = [r for r in agree if not (r["observed"] is not None and r["observed"]["class"] == "single")]
        ambiguous[b["geo"]] = {
            "values": [r["value"] for r in amb], "cells": sum(r["cells"] for r in amb),
            "all_rules_agree_text": {"values": [r["value"] for r in agree],
                                     "cells": sum(r["cells"] for r in agree)},
            "all_rules_agree_static_only": {"values": [r["value"] for r in agree_so],
                                            "cells": sum(r["cells"] for r in agree_so)},
            "observed_single_values": [r["value"] for r in amb_obs],
            "observed_single_cells": sum(r["cells"] for r in amb_obs),
            "by_pair": by_pair}
        single = [r for r in b["rows"] if r["observed"] is not None
                  and r["observed"]["class"] == "single"]
        observed_single[b["geo"]] = {"values": [r["value"] for r in single],
                                     "cells": sum(r["cells"] for r in single)}
    return {"per_rule": per_rule, "ambiguous": ambiguous, "observed_single": observed_single}


# --------------------------------------------------------------------------
# Install (read only) and driver
# --------------------------------------------------------------------------


def install_block(install: Path, geo_n: int, bid: int, geo: T.GeoSource, vbase: int) -> dict:
    src = geo.plane2(geo_n, bid)
    census = T.census_of(src["plane2"])
    ecl_path = E.resolve_source(None, str(install), geo_n)
    dax = ecl_path.read_bytes()
    entries, base = E.parse_dax(dax)
    entry = E.select_entry(entries, bid, None)
    try:
        dec = M.decode_entry(dax, entries, base, entry)
    except E.EclError as exc:
        return {"census": census, "chain": None, "chain_note": "decode refused: %s" % exc,
                "rule_entries": None, "geo_raw_sha256": src["raw_sha256"],
                "ecl_sha256": hashlib.sha256(dax).hexdigest(), "decoder_stop": None}
    chain, note = chain_for(dec, vbase)
    rule_entries = rule_maps(dec, chain, vbase) if chain is not None else None
    return {"census": census, "chain": chain, "chain_note": note, "rule_entries": rule_entries,
            "geo_raw_sha256": src["raw_sha256"], "ecl_sha256": hashlib.sha256(dax).hexdigest(),
            "decoder_stop": {"kind": dec["stop"].kind, "offset": dec["stop"].offset,
                             "undecoded_tail_bytes": dec["tail_len"]}}


def build(install: Path, geo2_path: Optional[Path], geo1_path: Optional[Path],
          vbase: int = M.VBASE) -> dict:
    obs_all = load_observed(geo2_path, geo1_path)
    geo = T.GeoSource(install)
    blocks = []
    for geo_n, bid in BLOCKS:
        ib = install_block(install, geo_n, bid, geo, vbase)
        obs = obs_all.get((geo_n, bid), {})
        rows = block_rows(ib["census"], obs, ib["chain"], ib["rule_entries"])
        ch = ib["chain"]
        blocks.append({
            "geo": _geo_key(geo_n, bid), "ecl": "ECL%d.DAX/%d" % (geo_n, bid),
            "geo_raw_sha256": ib["geo_raw_sha256"], "ecl_sha256": ib["ecl_sha256"],
            "nonzero_cells": sum(ib["census"].values()), "distinct_values": len(ib["census"]),
            "chain_note": ib["chain_note"],
            "on_goto": None if ch is None else {"kind": ch["chain"],
                                                "offset": "0x%04X" % ch["offset"],
                                                "entries": len(ch["entries"])},
            "decoder_stop": ib["decoder_stop"],
            "rows": rows,
        })
    return {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "playable": PLAYABLE,
            "labels": {"observed": "OBSERVED", "static": "STATIC", "proposal": "HYPOTHESIS"},
            "rules": {r: RULE_ROLE[r] for r in RULES},
            "reading": "0-based: entry s = plane2 & 0x7F (as docs/ecl-ongoto-map.md)",
            "vbase": "0x%04X" % vbase,
            "observed_tables": {
                "geo2": {"path": str(geo2_path), "sha256": _sha_file(geo2_path)}
                if geo2_path is not None and geo2_path.is_file() else None,
                "geo1": {"path": str(geo1_path), "sha256": _sha_file(geo1_path)}
                if geo1_path is not None and geo1_path.is_file() else None},
            "blocks": blocks, "summary": summarise(blocks)}


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------


def _t40(text: Optional[str]) -> str:
    if text is None:
        return "-"
    return (" ".join(text.upper().split())[:40]).replace("|", "/")


def _obs_cell(o: Optional[dict]) -> str:
    if o is None:
        return "not in table"
    if o["class"] == "single":
        return "single: " + _t40(o["strings"][0])
    if o["class"] == "conflict":
        return "conflict (%d strings)" % len(o["strings"])
    return o["class"]


def render_md(doc: dict) -> str:
    S = doc["summary"]
    L = ["# ECL static events (static table, per GEO block)", "",
         "Status: STATIC table. `playable: false`. Observed text is OBSERVED; static text is "
         "STATIC; the proposal in `docs/ecl-static-events.md` is HYPOTHESIS.",
         "Reading: 0-based, `s = plane2 & 0x7F`, entry `s` of the same-numbered ECL ON_GOTO "
         "(vbase %s, conditional as in `docs/ecl-ongoto-map.md`)." % doc["vbase"], "",
         "Branch rules, kept separate (none is preferred):"]
    for r in RULES:
        L.append("- `%s`: %s" % (r, RULE_ROLE[r]))
    L += ["", "## Blocks", "",
          "| block | nonzero cells | distinct values | chain | decoder stop |",
          "| --- | ---: | ---: | --- | --- |"]
    for b in doc["blocks"]:
        stop = b["decoder_stop"]
        stop_s = "%s at 0x%04X (%d tail bytes)" % (stop["kind"], stop["offset"], stop["undecoded_tail_bytes"]) \
            if stop else "-"
        L.append("| %s | %d | %d | %s | %s |" % (b["geo"], b["nonzero_cells"], b["distinct_values"],
                                                 b["chain_note"], stop_s))
    L += ["", "## Status counts (values / cells), per rule", "",
          "| block | rule | " + " | ".join(STATUSES) + " |",
          "| --- | --- | " + " | ".join("---:" for _ in STATUSES) + " |"]
    for b in doc["blocks"]:
        for r in RULES:
            t = S["per_rule"][r][b["geo"]]
            L.append("| %s | %s | " % (b["geo"], r) + " | ".join(
                "%d / %d" % (t["values"][s], t["cells"][s]) for s in STATUSES) + " |")
    L += ["", "## Hookable and ambiguous", "",
          "| block | rule | hookable values / cells | scored (match / mismatch) | "
          "STATIC-ONLY values / cells | ambiguous values / cells |",
          "| --- | --- | ---: | ---: | ---: | ---: |"]
    for b in doc["blocks"]:
        amb = S["ambiguous"][b["geo"]]
        for r in RULES:
            t = S["per_rule"][r][b["geo"]]
            L.append("| %s | %s | %d / %d | %d (%d / %d) | %d / %d | %d / %d |" % (
                b["geo"], r, t["hookable_values"], t["hookable_cells"], t["scored_values"],
                t["scored_matches"], t["scored_mismatches"], len(t["static_only_values"]),
                t["static_only_cells"], len(amb["values"]), amb["cells"]))
    L += ["", "Ambiguity by pair of rules (a value counts when the two static outcomes differ):", "",
          "| block | pair | values | cells |", "| --- | --- | ---: | ---: |"]
    for b in doc["blocks"]:
        for pair, d in S["ambiguous"][b["geo"]]["by_pair"].items():
            L.append("| %s | %s | %d | %d |" % (b["geo"], pair, len(d["values"]), d["cells"]))
    L += ["", "Strict rule (all three branch rules give the same text, in range): values / cells, "
          "and of those the STATIC-ONLY ones:", "",
          "| block | all-rules-agree text | of which STATIC-ONLY |", "| --- | ---: | ---: |"]
    for b in doc["blocks"]:
        a = S["ambiguous"][b["geo"]]
        L.append("| %s | %d / %d | %d / %d |" % (
            b["geo"], len(a["all_rules_agree_text"]["values"]), a["all_rules_agree_text"]["cells"],
            len(a["all_rules_agree_static_only"]["values"]), a["all_rules_agree_static_only"]["cells"]))
    for b in doc["blocks"]:
        L += ["", "## %s (ECL %s, %s)" % (b["geo"], b["ecl"], b["chain_note"]), "",
              "| value | sel | cells | observed | static skip-exit | static run | static skip-all "
              "| status skip-exit | status run | status skip-all | ambiguous |",
              "| ---: | ---: | ---: | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for r in b["rows"]:
            st = r["static"]
            L.append("| %d | %d | %d | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                r["value"], r["selector"], r["cells"], _obs_cell(r["observed"]),
                _t40(st["skip-exit"]["text"]), _t40(st["run"]["text"]), _t40(st["skip-all"]["text"]),
                r["status"]["skip-exit"], r["status"]["run"], r["status"]["skip-all"],
                "yes" if r["ambiguous"] else "no"))
    L += ["", "Texts are the first 40 characters, upper-cased, as the map tool compares them. "
          "The JSON holds the full static and observed strings."]
    return "\n".join(L) + "\n"


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def write_out(doc: dict, out: Path) -> None:
    (out / "ecl_static_events.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (out / "ecl_static_events.md").write_text(render_md(doc), encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="ECL static events: plane-2 values, static text per branch rule.")
    ap.add_argument("--install", required=True, help="POOLRAD folder (read only)")
    ap.add_argument("--out", required=True, help="new or empty output folder; must have a 'data' folder in its path")
    ap.add_argument("--observed-geo2", default=str(M.OBSERVED_GEO2))
    ap.add_argument("--observed-geo1", default=str(M.OBSERVED_GEO1))
    args = ap.parse_args(argv)
    try:
        install = Path(args.install)
        out = M.check_out(Path(args.out), install)
        if out.exists() and any(out.iterdir()):
            raise M.ToolError("output folder must be new or empty: %s" % out)
        doc = build(install, Path(args.observed_geo2), Path(args.observed_geo1))
        out.mkdir(parents=True, exist_ok=True)
        write_out(doc, out)
        for b in doc["blocks"]:
            t = doc["summary"]["per_rule"]["skip-exit"][b["geo"]]
            print("%s cells=%d values=%d skip-exit: hookable=%d static-only=%d" % (
                b["geo"], b["nonzero_cells"], b["distinct_values"],
                t["hookable_values"], len(t["static_only_values"])))
        return 0
    except (M.ToolError, E.EclError, OSError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
