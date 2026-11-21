#!/usr/bin/env python3
"""Independent re-derivation of the observed-text table (doc section 3.1).

Joins three kinds of files already on disk:

  1. event-probe runs  data/work/por-text/<run>/events.json  (one record per
     walked cell: block, x, y, facing, status, note)
  2. text-gate outputs  data/work/por-text/<gate>/text-gate.json  (one entry per
     gate cell, keyed by run and index, carrying ``exact_strings``)
  3. the retail GEO block itself, read from the install with tools/por_map.py
     (``parse_dax`` / ``select_block`` / ``rle_decode`` / ``decode_gen1_geo``).

The plane-2 value of a cell is taken from the GEO block at ``y * 16 + x``, not
from the ``plane2=N`` text in the record's note. The note is compared and any
disagreement is reported.

Only ``same block`` evidence feeds the table: a gate cell counts when its ECL
block is the ECL block of the GEO block it was walked in (``ECL<n>.DAX/<id>``
for ``GEO<n>.DAX/<id>``). ``--with-oos`` adds the out-of-sample run as a
cross-block section; it never enters the per-block table.

Two rules for "specific" strings are computed side by side:

  literal  only the PRESS prompt is excluded (the rule the task states);
  doc      PRESS and "(WHAT DO YOU DO?)" are excluded (the rule the doc used).

Labels: the observed strings are ``[live]`` observations, and the mapping
from plane-2 value to text is a ``hypothesis``. Nothing here is playable.
``playable`` is always false.

Read-only on the install and on the run folders. Writes only under ``--out``.

Usage:
  python tools/por_observed_text_table.py --install "<install folder>" \
      [--data data/work/por-text] [--out data/work/por-observed-text-table] [--with-oos]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import por_map as pm  # noqa: E402  (tools/ on sys.path above)

SCHEMA = "openua.por-observed-text-table"
SCHEMA_VERSION = 1
TOOL = "tools/por_observed_text_table.py"
INSTALL_LABEL = "Pool of Radiance (POOLRAD)"
PLAYABLE = False
LABEL = "hypothesis"

PRESS = "PRESS <RETURN> OR BUTTON TO CONTINUE"
WHAT = "(WHAT DO YOU DO?)"
RULE_LITERAL = frozenset({PRESS})
RULE_DOC = frozenset({PRESS, WHAT})

THIN_BELOW = 3          # fewer specific-string ok cells than this is thin
GEO_COLS = 16           # GEO grid width (index = y * 16 + x)

# (run folder, gate folder, role). The gate folder must hold text-gate.json.
DEFAULT_RUNS = [
    ("ev-reload1", "gate-reload12", "reload"),
    ("ev-reload2", "gate-reload12", "reload"),
    ("ev-geo2-9", "gate-geo2-9-9-9", "same-block GEO2/9 (ECL2/9)"),
]
OOS_RUN = ("ev-oos-ceiling", "gate-oos-ecl2", "out-of-sample, other blocks")

# Numbers the doc states (section 3.1, premise, limits). Used only for the
# discrepancy list; nothing is computed from them.
DOC_EXPECTED = {
    "block": 20,
    "specific_values": [17, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137,
                        138, 139, 141, 142, 144, 146, 147, 148],
    "generic_only_values": [149],
    "no_ok_values": [140, 143],
    "conflict_values": [147],
    "thin_values": [17, 136, 139, 141, 142, 147, 148],
    "walked_geo2_20": 86,
    "walked_other_blocks": 27,
    "walked_total": 113,
    "nonzero_cells": 158,
    "zero_cells": 98,
    "census": {17: 1, 128: 16, 129: 6, 130: 4, 131: 6, 132: 4, 133: 2, 134: 4,
               135: 9, 136: 1, 137: 2, 138: 2, 139: 1, 141: 3, 142: 1, 144: 6,
               146: 72, 147: 1, 148: 1, 149: 13, 140: 1, 143: 2},
    "walked": {17: 1, 128: 16, 129: 6, 130: 4, 131: 6, 132: 4, 133: 2, 134: 4,
               135: 9, 136: 1, 137: 2, 138: 2, 139: 1, 141: 2, 142: 1, 144: 6,
               146: 17, 147: 1, 148: 1, 149: 13},
    "walked_other": {128: 7, 129: 6, 130: 7, 137: 7},
}

BLOCK_RE = re.compile(r"^GEO(\d+)\.DAX/(\d+)$")
PLANE2_RE = re.compile(r"plane2=(\d+)")


class TableError(Exception):
    pass


def block_parts(label: str) -> tuple[int, int]:
    m = BLOCK_RE.match(label or "")
    if not m:
        raise TableError("unrecognised block label: %r" % (label,))
    return int(m.group(1)), int(m.group(2))


def rel(path: Path) -> str:
    """Repo-relative path for output, never absolute."""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class GeoSource:
    """Plane-2 bytes of GEO blocks, read from the install through por_map."""

    def __init__(self, install: Path):
        self.install = install
        self._cache: dict[tuple[int, int], dict] = {}

    def plane2(self, geo_n: int, block_id: int) -> dict:
        key = (geo_n, block_id)
        if key not in self._cache:
            path = pm.resolve_geo(self.install, geo_n)
            data = path.read_bytes()
            entries, base = pm.parse_dax(data)
            te = pm.select_block(entries, block_id, None)
            start = base + te.data_offset
            comp = data[start:start + te.comp_size]
            raw = pm.rle_decode(comp, te.raw_size)
            cells = pm.decode_gen1_geo(raw)
            self._cache[key] = {
                "plane2": [c["planes"][2] for c in cells],
                "raw_sha256": hashlib.sha256(raw).hexdigest(),
                "file": path.name,
            }
        return self._cache[key]


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise TableError("missing input: %s" % rel(path))
    return json.loads(path.read_text(encoding="utf-8"))


def _gate_index(gate: dict) -> dict[tuple[str, int], dict]:
    idx: dict[tuple[str, int], dict] = {}
    for cell in gate.get("cells", []):
        key = (cell["run"], int(cell["index"]))
        if key in idx:
            raise TableError("duplicate gate cell %s#%s" % key)
        idx[key] = cell
    return idx


def collect(install: Path, data: Path, runs: list[tuple[str, str, str]]) -> dict:
    """Join records, gate cells and GEO plane-2 into one list of cell rows."""
    geo = GeoSource(install)
    rows: list[dict] = []
    inputs: list[dict] = []
    refusals: list[str] = []
    for run, gate_name, role in runs:
        ev_path = data / run / "events.json"
        gt_path = data / gate_name / "text-gate.json"
        events = _load_json(ev_path)
        gate = _load_json(gt_path)
        inputs.append({"path": rel(ev_path), "sha256": sha256_file(ev_path),
                       "role": role})
        inputs.append({"path": rel(gt_path), "sha256": sha256_file(gt_path),
                       "role": "gate for " + run})
        gidx = _gate_index(gate)
        for rec in events.get("records", []):
            geo_n, block_id = block_parts(rec["block"])
            src = geo.plane2(geo_n, block_id)
            x, y = int(rec["x"]), int(rec["y"])
            geo_value = src["plane2"][y * GEO_COLS + x]
            m = PLANE2_RE.search(rec.get("note") or "")
            note_value = int(m.group(1)) if m else None
            row = {
                "run": run, "index": int(rec["index"]), "block": rec["block"],
                "geo_n": geo_n, "block_id": block_id, "x": x, "y": y,
                "facing": int(rec["facing"]), "status": rec["status"],
                "reason": rec.get("reason"), "geo_plane2": geo_value,
                "note_plane2": note_value,
                "note_agrees": note_value == geo_value if note_value is not None else None,
                "strings": [], "ecl_block": None, "same_block": False,
                "gate_joined": False,
            }
            g = gidx.get((run, row["index"]))
            if rec["status"] == "ok":
                if g is None:
                    refusals.append("%s#%d ok record has no gate cell" % (run, row["index"]))
                else:
                    same = (g.get("block"), g.get("x"), g.get("y"), g.get("facing")) == \
                           (rec["block"], x, y, row["facing"])
                    if not same:
                        refusals.append("%s#%d gate cell disagrees with record" % (run, row["index"]))
                    elif not g.get("compared"):
                        refusals.append("%s#%d gate cell not compared" % (run, row["index"]))
                    else:
                        row["gate_joined"] = True
                        row["strings"] = list(dict.fromkeys(g.get("exact_strings") or []))
                        row["ecl_block"] = g.get("ecl_block")
                        row["same_block"] = row["ecl_block"] == "ECL%d.DAX/%d" % (geo_n, block_id)
            rows.append(row)
    return {"rows": rows, "inputs": inputs, "refusals": refusals, "geo": geo}


def _specific(strings: list[str], excluded: frozenset) -> list[str]:
    return [s for s in strings if s not in excluded]


def value_table(rows: list[dict], census: dict[int, int], only_same: bool) -> dict[int, dict]:
    """Per plane-2 value for one GEO block's rows (already filtered to the block)."""
    out: dict[int, dict] = {}
    values = sorted(set(census) | {r["geo_plane2"] for r in rows})
    for v in values:
        vr = [r for r in rows if r["geo_plane2"] == v and r["status"] == "ok"
              and (r["same_block"] or not only_same)]
        ok = len(vr)
        lit_cells = [r for r in vr if _specific(r["strings"], RULE_LITERAL)]
        doc_cells = [r for r in vr if _specific(r["strings"], RULE_DOC)]
        str_count: dict[str, int] = {}
        for r in vr:
            for s in _specific(r["strings"], RULE_LITERAL):
                str_count[s] = str_count.get(s, 0) + 1
        doc_strings = sorted({s for r in vr for s in _specific(r["strings"], RULE_DOC)})
        lit_strings = sorted(str_count)
        generic_only = ok > 0 and not lit_cells and any(PRESS in r["strings"] for r in vr)
        if ok == 0:
            status = "no-ok-cell"
        elif lit_cells:
            status = "specific"
        elif generic_only:
            status = "generic-only"
        else:
            status = "no-string"
        out[v] = {
            "value": v,
            "geo_cells": census.get(v, 0),
            "ok_cells": ok,
            "runs": sorted({r["run"] for r in vr}),
            "facings": sorted({r["facing"] for r in vr}),
            "status": status,
            "specific_cells": len(lit_cells),
            "strings": [{"text": s, "cells": str_count[s],
                         "generic_prompt": s == WHAT} for s in lit_strings],
            "conflict": len(lit_strings) > 1,
            "within_cell_conflict": any(len(_specific(r["strings"], RULE_LITERAL)) > 1 for r in vr),
            "thin": 0 < len(lit_cells) < THIN_BELOW,
            "generic_prompt_cells": sum(1 for r in vr if PRESS in r["strings"]),
            "doc_rule": {
                "specific_cells": len(doc_cells),
                "strings": doc_strings,
                "conflict": len(doc_strings) > 1,
                "within_cell_conflict": any(len(_specific(r["strings"], RULE_DOC)) > 1 for r in vr),
                "thin": 0 < len(doc_cells) < THIN_BELOW,
            },
            "no_string_cells": sum(1 for r in vr if not r["strings"]),
        }
    return out


def census_of(geo_plane2: list[int]) -> dict[int, int]:
    c: dict[int, int] = {}
    for v in geo_plane2:
        if v:
            c[v] = c.get(v, 0) + 1
    return c


def build(install: Path, data: Path, runs: list[tuple[str, str, str]],
          with_oos: bool = False) -> dict:
    joined = collect(install, data, runs)
    rows = joined["rows"]
    geo = joined["geo"]
    if with_oos:
        oos = collect(install, data, [OOS_RUN])
        joined["inputs"] += oos["inputs"]
        joined["refusals"] += oos["refusals"]
        rows = rows + oos["rows"]
    blocks = sorted({(r["geo_n"], r["block_id"]) for r in rows})
    per_block = {}
    for geo_n, bid in blocks:
        src = geo.plane2(geo_n, bid)
        brows = [r for r in rows if r["geo_n"] == geo_n and r["block_id"] == bid]
        census = census_of(src["plane2"])
        same_rows = [r for r in brows if r["same_block"]]
        vt = value_table(same_rows, census, only_same=True)
        per_block["GEO%d.DAX/%d" % (geo_n, bid)] = {
            "geo_file": src["file"],
            "geo_raw_sha256": src["raw_sha256"],
            "geo_cells": len(src["plane2"]),
            "nonzero_cells": sum(census.values()),
            "zero_cells": src["plane2"].count(0),
            "values": [vt[v] for v in sorted(vt)],
            "walked_same_block_ok": sum(1 for r in same_rows if r["status"] == "ok"),
            "note_mismatches": sum(1 for r in brows if r["note_agrees"] is False),
            "note_absent": sum(1 for r in brows if r["note_agrees"] is None),
            "failed_records": [
                {"run": r["run"], "index": r["index"], "x": r["x"], "y": r["y"],
                 "facing": r["facing"], "geo_plane2": r["geo_plane2"], "reason": r["reason"]}
                for r in brows if r["status"] != "ok"],
            "cross_block_ok": [],
        }
        if with_oos:
            other = [r for r in brows if not r["same_block"] and r["status"] == "ok"]
            per_block["GEO%d.DAX/%d" % (geo_n, bid)]["cross_block_ok"] = [
                {"run": r["run"], "index": r["index"], "x": r["x"], "y": r["y"],
                 "facing": r["facing"], "geo_plane2": r["geo_plane2"], "ecl_block": r["ecl_block"],
                 "strings": _specific(r["strings"], RULE_LITERAL)} for r in other]
    total_ok = sum(1 for r in rows if r["status"] == "ok")
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL,
        "playable": PLAYABLE, "label": LABEL,
        "install": INSTALL_LABEL,
        "runs": [{"run": r, "gate": g, "role": ro} for r, g, ro in runs]
                + ([{"run": OOS_RUN[0], "gate": OOS_RUN[1], "role": OOS_RUN[2]}] if with_oos else []),
        "inputs": joined["inputs"],
        "rules": {"literal": sorted(RULE_LITERAL), "doc": sorted(RULE_DOC),
                  "thin_below": THIN_BELOW,
                  "join": "(run, index) to gate cell; block/x/y/facing must agree"},
        "refusals": joined["refusals"],
        "records_total": len(rows),
        "ok_total": total_ok,
        "blocks": per_block,
        "checks": compare(per_block),
    }


def compare(per_block: dict) -> list[dict]:
    """Compare the GEO2/20 result with the numbers the doc states."""
    b = per_block.get("GEO2.DAX/20")
    if b is None:
        return [{"check": "GEO2.DAX/20 present", "doc": True, "computed": False, "match": False}]
    vals = b["values"]
    lit_spec = [v["value"] for v in vals if v["status"] == "specific"]
    doc_spec = [v["value"] for v in vals if v["doc_rule"]["specific_cells"] > 0]
    generic = [v["value"] for v in vals if v["status"] == "generic-only"]
    nook = [v["value"] for v in vals if v["status"] == "no-ok-cell"]
    conflict_lit = [v["value"] for v in vals if v["conflict"]]
    conflict_doc = [v["value"] for v in vals if v["doc_rule"]["conflict"]]
    thin_lit = [v["value"] for v in vals if v["thin"]]
    thin_doc = [v["value"] for v in vals if v["doc_rule"]["thin"]]
    census = {v["value"]: v["geo_cells"] for v in vals if v["geo_cells"]}
    walked = {v["value"]: v["ok_cells"] for v in vals if v["ok_cells"]}
    walked_spec = {v["value"]: v["specific_cells"] for v in vals if v["specific_cells"]}
    cross_spec = sum(1 for blk in per_block.values() for c in blk["cross_block_ok"]
                     if c["strings"])
    checks = [
        ("specific values, literal rule", DOC_EXPECTED["specific_values"], lit_spec),
        ("specific values, doc rule (PRESS and WHAT excluded)", DOC_EXPECTED["specific_values"], doc_spec),
        ("generic-only values", DOC_EXPECTED["generic_only_values"], generic),
        ("no-ok-cell values", DOC_EXPECTED["no_ok_values"], nook),
        ("conflict values, literal rule", DOC_EXPECTED["conflict_values"], conflict_lit),
        ("conflict values, doc rule", DOC_EXPECTED["conflict_values"], conflict_doc),
        ("thin values, literal rule", DOC_EXPECTED["thin_values"], thin_lit),
        ("thin values, doc rule", DOC_EXPECTED["thin_values"], thin_doc),
        ("GEO2/20 nonzero cells", DOC_EXPECTED["nonzero_cells"], b["nonzero_cells"]),
        ("GEO2/20 zero cells", DOC_EXPECTED["zero_cells"], b["zero_cells"]),
        ("GEO2/20 census per value", DOC_EXPECTED["census"], census),
        ("walked ok cells per value (same block)", DOC_EXPECTED["walked"], walked),
        ("walked specific-string cells, 19 values (doc: 86)", DOC_EXPECTED["walked_geo2_20"],
         sum(walked_spec.values())),
        ("walked ok cells, all values, same block (doc: 86 + 13 generic)",
         DOC_EXPECTED["walked_geo2_20"] + DOC_EXPECTED["walked"][149], b["walked_same_block_ok"]),
        ("walked specific-string cells per value (literal)",
         {k: DOC_EXPECTED["walked"][k] for k in DOC_EXPECTED["specific_values"]}, walked_spec),
        ("walked specific cells incl. other blocks (doc: 113)", DOC_EXPECTED["walked_total"],
         sum(walked_spec.values()) + cross_spec),
        ("note plane2 disagreements with GEO", 0, b["note_mismatches"]),
    ]
    cross = [c for blk in per_block.values() for c in blk["cross_block_ok"]]
    other_counts: dict[int, int] = {}
    for c in cross:
        other_counts[c["geo_plane2"]] = other_counts.get(c["geo_plane2"], 0) + 1
    other_counts = {k: other_counts[k] for k in sorted(other_counts)}
    # Doc claim: the four values also walked in other blocks gave the same string.
    same_string_bad = []
    for c in cross:
        if not c["strings"]:
            continue
        block_strs = {s["text"] for s in next(v for v in vals if v["value"] == c["geo_plane2"])["strings"]} \
            if any(v["value"] == c["geo_plane2"] for v in vals) else set()
        if set(c["strings"]) != block_strs:
            same_string_bad.append("%s#%d" % (c["run"], c["index"]))
    checks = checks + [
        ("walked ok cells in other blocks per value (oos run)", DOC_EXPECTED["walked_other"],
         other_counts),
        ("other-block strings equal the GEO2/20 string for that value", [], same_string_bad),
    ]
    out = []
    for name, doc, comp in checks:
        out.append({"check": name, "doc": doc, "computed": comp, "match": doc == comp})
    return out


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def _cell(text: str) -> str:
    return str(text).replace("|", r"\|").replace("\n", " ")


def render_md(doc: dict) -> str:
    lines = [
        "# Observed text table (independent re-derivation)",
        "",
        "Status: DERIVED TABLE, labels: %s. `playable: %s`." % (
            LABEL, "true" if doc["playable"] else "false"),
        "Install: %s. Runs: %s." % (
            doc["install"], ", ".join(r["run"] for r in doc["runs"])),
        "Rules: literal = only PRESS excluded; doc = PRESS and WHAT excluded. "
        "Thin = fewer than %d specific-string ok cells." % THIN_BELOW,
        "",
    ]
    for name, blk in doc["blocks"].items():
        lines += [
            "## %s (%s)" % (name, blk["geo_file"]),
            "",
            "GEO cells %d: nonzero %d, zero %d. Same-block ok records %d. Note-vs-GEO disagreements %d. "
            "Records with no plane2 in the note %d." % (
                blk["geo_cells"], blk["nonzero_cells"], blk["zero_cells"],
                blk["walked_same_block_ok"], blk["note_mismatches"], blk["note_absent"]),
            "",
            "| Value | GEO cells | ok cells | specific cells | strings (literal rule, cells) | runs | facings | status | conflict | thin | doc-rule strings |",
            "| ---: | ---: | ---: | ---: | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for v in blk["values"]:
            strs = "; ".join("%s (%d)%s" % (_cell(s["text"]), s["cells"],
                                             " [generic prompt]" if s["generic_prompt"] else "")
                             for s in v["strings"]) or "-"
            doc_strs = "; ".join(_cell(s) for s in v["doc_rule"]["strings"]) or "-"
            lines.append("| %d | %d | %d | %d | %s | %s | %s | %s | %s | %s | %s |" % (
                v["value"], v["geo_cells"], v["ok_cells"], v["specific_cells"], strs,
                ", ".join(v["runs"]) or "-", ", ".join(str(f) for f in v["facings"]) or "-",
                v["status"], "yes" if v["conflict"] else "no",
                "yes" if v["thin"] else "no", doc_strs))
        lines += ["", "Failed or abnormal records in this block:", ""]
        if blk["failed_records"]:
            for f in blk["failed_records"]:
                lines.append("- %s#%d (%d,%d) facing %d, GEO plane2 %d: %s" % (
                    f["run"], f["index"], f["x"], f["y"], f["facing"], f["geo_plane2"], f["reason"]))
        else:
            lines.append("- none")
        if blk["cross_block_ok"]:
            lines += ["", "Cross-block ok cells (not in the table above):", ""]
            for c in blk["cross_block_ok"]:
                lines.append("- %s#%d (%d,%d) facing %d, GEO plane2 %d, ECL %s: %s" % (
                    c["run"], c["index"], c["x"], c["y"], c["facing"], c["geo_plane2"],
                    c["ecl_block"], "; ".join(_cell(s) for s in c["strings"]) or "-"))
        lines.append("")
    lines += ["## Checks against the doc (GEO2/20)", "",
              "| Check | Doc | Computed | Match |", "| --- | --- | --- | --- |"]
    for c in doc["checks"]:
        lines.append("| %s | %s | %s | %s |" % (
            _cell(c["check"]), _cell(json.dumps(c["doc"], sort_keys=True)),
            _cell(json.dumps(c["computed"], sort_keys=True)), "yes" if c["match"] else "NO"))
    mism = [c for c in doc["checks"] if not c["match"]]
    lines += ["", "Discrepancies: %d of %d checks." % (len(mism), len(doc["checks"])), ""]
    if doc["refusals"]:
        lines += ["Refused joins:", ""] + ["- " + r for r in doc["refusals"]] + [""]
    lines += ["Inputs (sha256):", ""] + [
        "- %s (%s): %s" % (i["path"], i["role"], i["sha256"]) for i in doc["inputs"]] + [""]
    return "\n".join(lines)


def write_outputs(doc: dict, out: Path) -> tuple[Path, Path]:
    out.mkdir(parents=True, exist_ok=True)
    jp = out / "observed-text-table.json"
    mp = out / "observed-text-table.md"
    jp.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    mp.write_text(render_md(doc), encoding="utf-8")
    return jp, mp


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--install", required=True, help="retail install folder (read only)")
    ap.add_argument("--data", default=str(ROOT / "data" / "work" / "por-text"),
                    help="folder holding the run and gate folders")
    ap.add_argument("--out", default=str(ROOT / "data" / "work" / "por-observed-text-table"),
                    help="output folder (JSON and Markdown)")
    ap.add_argument("--with-oos", action="store_true",
                    help="also read ev-oos-ceiling as cross-block evidence (not in the table)")
    args = ap.parse_args(argv)
    install = Path(args.install)
    data = Path(args.data)
    if not install.is_dir():
        print("install folder not found", file=sys.stderr)
        return 2
    try:
        doc = build(install, data, DEFAULT_RUNS, with_oos=args.with_oos)
    except (TableError, pm.PorMapError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    jp, mp = write_outputs(doc, Path(args.out))
    mism = sum(1 for c in doc["checks"] if not c["match"])
    print("wrote %s and %s" % (rel(jp), rel(mp)))
    print("checks: %d, discrepancies: %d" % (len(doc["checks"]), mism))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
