#!/usr/bin/env python3
"""Observed-text table for GEO1/18 with the entry-event rule (task T3.17).

Re-derives the GEO1/18 observed table from files on disk, independently of
``tools/por_observed_text_table.py`` (which covers GEO2/20). Joins:

  1. event-probe runs  data/work/por-text/<run>/events.json   (one record per cell)
  2. text-gate outputs data/work/por-text/<gate>/text-gate.json (exact strings)
  3. the retail GEO1 block, read from the install with tools/por_map.py
     (plane 2 of the cell at ``y * 16 + x``, not the ``plane2=N`` note)
  4. the RAM dump of each step: the byte at linear 0x1B4B1 (hypothesis: the
     plane-2 event byte the script reads), from the record's ``after`` dump.

Entry-event rule (hypothesis, plan T3.16). The first step after a fresh area
entry runs the entry event (value 128: the plaza text) instead of the stepped
cell's own event. Each ok record is classified:

  ENTRY     text is exactly the value-128 text (ENTRY_TEXT), the after-byte is
            0x80 and the cell's own plane-2 is not 0x80. Its own event is masked.
  OWN       the after-byte equals the cell's own plane-2 byte. Its text is the
            cell's own event text (empty text is allowed).
  other     anything else (UNCLASSIFIED); reported, never counted.

A plane-2 128 cell whose after-byte is 0x80 and whose text is the plaza text is
OWN by the byte rule, but its text is the entry text. It is flagged, because the
two events cannot be told apart in that step.

The table counts ok records in the same block only (gate ECL block ECL1.DAX/18).
Failed records are listed, never counted. The PRESS prompt is generic and is
excluded from every text set.

Labels: the mapping from plane-2 value to text is a ``hypothesis``. Nothing here
is playable; ``playable`` is always false. Read-only on the install and on the
run folders. Writes only under ``--out``.

Usage:
  python tools/por_observed_text_table_a1.py --install "<install folder>" \
      [--data data/work/por-text] [--out data/work/por-observed-text-table-a1]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import por_map as pm  # noqa: E402  (tools/ on sys.path above)

SCHEMA = "openua.por-observed-text-table-a1"
SCHEMA_VERSION = 1
TOOL = "tools/por_observed_text_table_a1.py"
INSTALL_LABEL = "Pool of Radiance (POOLRAD)"
PLAYABLE = False
LABEL = "hypothesis"

GEO_N = 1
BLOCK_ID = 18
GEO_LABEL = "GEO1.DAX/18"
ECL_LABEL = "ECL1.DAX/18"
GEO_COLS = 16              # GEO grid width (index = y * 16 + x)
BYTE_ADDR = 0x1B4B1        # linear RAM address read from each step's dump
ENTRY_VALUE = 128          # plane-2 value whose event is the area-entry event
PRESS = "PRESS <RETURN> OR BUTTON TO CONTINUE"
# Value-128 text (plan T3.16 / T3.5d): the four exact strings of the plaza event.
ENTRY_TEXT = frozenset({
    "THE PLAZA AHEAD IS CROWDED WITH MONSTERS. HOW WILL YOU PROCEDE?",
    "STRIDE BOLDLY FORWARD!",
    "SNEAK, REMAINING UNSEEN",
    "DISGUISE PARTY AS MONSTERS.",
})
THIN_BELOW = 3             # fewer specific-text OWN walks than this is thin

# (run folder, gate folder, role). The gate folder must hold text-gate.json.
RUNS = [
    ("ev-geo1-18", "gate-geo1-18-ecl1", "reload before each cell (30 cells)"),
    ("ev-t316", "gate-t316", "no reload between cells (8 cells, 6 processed)"),
    ("ev-t318", "gate-t318", "patched ECL1/18 save, Enter after-keys (11 cells, 2 ok, 1 failed)"),
]

# Numbers the plan states (T3.5d, T3.16). Compared, never used to compute.
PLAN_T316_CELLS = {
    1: {"value": 1, "class": "ENTRY", "after_byte": 0x80, "text": "ENTRY-SET", "status": "ok"},
    2: {"value": 3, "class": "OWN", "after_byte": 0x03,
        "text": "OVER THIS DOOR IS A CRUDE SIGN SAY", "status": "ok"},
    3: {"value": 5, "class": "OWN", "after_byte": 0x05,
        "text": "THIS IS A SMALL SHRINE. SYMBOLS OF", "status": "ok"},
    4: {"value": 11, "class": "OWN", "after_byte": 0x0B, "text": None, "status": "ok"},
    5: {"value": 128, "class": "OWN", "after_byte": 0x80, "text": None, "status": "ok"},
    6: {"value": 130, "class": "OWN", "after_byte": 0x82,
        "text": "YOU OPENED THE DOOR INTO A DRUNK B", "status": "failed"},
}
PLAN_GEO1_18_VALUES = [1, 3, 5, 11, 128, 130, 132, 134, 135, 136, 137, 138]

# Live observations of ev-t318 (2026-11-21), the cells the note records. Compared
# like the plan cells, never used to compute. texts: the exact strings expected
# (frozenset; PRESS excluded).
LIVE_T318_CELLS = {
    1: {"value": 128, "class": "OWN", "after_byte": 0x80, "status": "ok",
        "texts": ENTRY_TEXT},
    2: {"value": 1, "class": "OWN", "after_byte": 0x01, "status": "ok",
        "texts": frozenset()},
    3: {"value": 134, "class": "OWN", "after_byte": 0x86, "status": "failed",
        "reason": "abnormal-stuck",
        "texts": frozenset({"A ROBED ORC IS SITTING HERE. WHAT DO YOU DO?",
                            "WHAT DO YOU DO?"})},
}

PLANE2_RE = re.compile(r"plane2=(\d+)")


class TableError(Exception):
    pass


def rel(path: Path) -> str:
    """Repo-relative path for output, never absolute."""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise TableError("missing input: %s" % rel(path))
    return json.loads(path.read_text(encoding="utf-8"))


class GeoSource:
    """Plane-2 bytes of the GEO1/18 block, read from the install through por_map."""

    def __init__(self, install: Path):
        self.install = install

    def load(self) -> dict:
        path = pm.resolve_geo(self.install, GEO_N)
        data = path.read_bytes()
        entries, base = pm.parse_dax(data)
        te = pm.select_block(entries, BLOCK_ID, None)
        start = base + te.data_offset
        comp = data[start:start + te.comp_size]
        raw = pm.rle_decode(comp, te.raw_size)
        cells = pm.decode_gen1_geo(raw)
        return {
            "plane2": [c["planes"][2] for c in cells],
            "raw_sha256": hashlib.sha256(raw).hexdigest(),
            "file": path.name,
        }


def _read_dump(run_dir: Path, meta: dict | None) -> int | None:
    """Byte at BYTE_ADDR of the RAM dump named by an event-record step, or None."""
    ram = (meta or {}).get("ram") or {}
    if not ram.get("file"):
        return None
    path = run_dir / ram["file"]
    if not path.is_file():
        raise TableError("missing RAM dump: %s" % rel(path))
    data = path.read_bytes()
    if ram.get("sha256") and hashlib.sha256(data).hexdigest() != ram["sha256"]:
        raise TableError("RAM dump differs from its record sha256: %s" % rel(path))
    if len(data) <= BYTE_ADDR:
        raise TableError("RAM dump too short for 0x%X: %s" % (BYTE_ADDR, rel(path)))
    return data[BYTE_ADDR]


def classify(after: int | None, own: int, texts: list[str], joined: bool) -> str:
    """ENTRY / OWN / UNCLASSIFIED for one step (see the module docstring)."""
    if after is None:
        return "no-dump"
    if not joined:
        return "unjoined"
    if after == own:
        return "OWN"
    if own != ENTRY_VALUE and after == ENTRY_VALUE and frozenset(texts) == ENTRY_TEXT:
        return "ENTRY"
    return "UNCLASSIFIED"


def _row(run: str, rec: dict, run_dir: Path, g: dict | None, plane2: list[int],
         refusals: list[str]) -> dict:
    index = int(rec["index"])
    tag = "%s#%d" % (run, index)
    status = rec["status"]
    block = rec["block"]
    x, y, facing = int(rec["x"]), int(rec["y"]), int(rec["facing"])
    m = PLANE2_RE.search(rec.get("note") or "")
    note_value = int(m.group(1)) if m else None
    own = plane2[y * GEO_COLS + x]

    after = _read_dump(run_dir, rec.get("after"))
    after_keys = _read_dump(run_dir, rec.get("after_keys"))

    joined = False
    same = False
    generic = False
    texts: list[str] = []
    ecl = None
    if g is not None:
        if (g.get("block"), g.get("x"), g.get("y"), g.get("facing")) != (block, x, y, facing):
            refusals.append(tag + ": gate cell disagrees with record")
        elif not g.get("compared"):
            if status in ("ok", "failed"):
                refusals.append(tag + ": gate cell not compared")
        else:
            joined = True
            raw = list(dict.fromkeys(g.get("exact_strings") or []))
            generic = PRESS in raw
            texts = sorted(s for s in raw if s != PRESS)
            ecl = g.get("ecl_block")
            same = ecl == ECL_LABEL
    elif status in ("ok", "failed"):
        refusals.append(tag + ": has no gate cell")

    if status == "not-run":
        cls = "not-run"
    elif block != GEO_LABEL:
        cls = "refused"
        refusals.append(tag + ": block is not %s" % GEO_LABEL)
    else:
        cls = classify(after, own, texts, joined)
    if status == "ok" and joined and not same:
        refusals.append(tag + ": gate ECL block is %s, not %s" % (ecl, ECL_LABEL))
    return {
        "run": run, "index": index, "block": block, "x": x, "y": y, "facing": facing,
        "status": status, "reason": rec.get("reason"),
        "geo_plane2": own, "note_plane2": note_value,
        "note_agrees": (note_value == own) if note_value is not None else None,
        "after_byte": after, "after_keys_byte": after_keys,
        "gate_joined": joined, "ecl_block": ecl, "same_block": same,
        "generic_prompt": generic, "texts": texts,
        "class": cls,
        "ok_walk": status == "ok" and joined and same and block == GEO_LABEL,
        "own_byte_after_keys": (after_keys == own) if after_keys is not None else None,
    }


def collect(install: Path, data: Path) -> dict:
    geo = GeoSource(install).load()
    plane2 = geo["plane2"]
    rows: list[dict] = []
    inputs: list[dict] = []
    refusals: list[str] = []
    for run, gate_name, role in RUNS:
        run_dir = data / run
        ev_path = run_dir / "events.json"
        gt_path = data / gate_name / "text-gate.json"
        events = _load_json(ev_path)
        gate = _load_json(gt_path)
        inputs.append({"path": rel(ev_path), "sha256": sha256_file(ev_path), "role": role})
        inputs.append({"path": rel(gt_path), "sha256": sha256_file(gt_path),
                       "role": "gate for " + run})
        gidx: dict[int, dict] = {}
        for c in gate.get("cells", []):
            if c.get("run") != run:
                continue
            key = int(c["index"])
            if key in gidx:
                raise TableError("duplicate gate cell %s#%d" % (run, key))
            gidx[key] = c
        for rec in events.get("records", []):
            rows.append(_row(run, rec, run_dir, gidx.get(int(rec["index"])), plane2, refusals))
    return {"rows": rows, "inputs": inputs, "refusals": refusals, "geo": geo, "plane2": plane2}


def census_of(plane2: list[int]) -> dict[int, int]:
    c: dict[int, int] = {}
    for v in plane2:
        if v:
            c[v] = c.get(v, 0) + 1
    return c


def value_rows(rows: list[dict], census: dict[int, int]) -> list[dict]:
    values = sorted(set(census) | {r["geo_plane2"] for r in rows})
    out = []
    for v in values:
        vr = [r for r in rows if r["geo_plane2"] == v and r["ok_walk"]]
        own = [r for r in vr if r["class"] == "OWN"]
        ent = [r for r in vr if r["class"] == "ENTRY"]
        unc = [r for r in vr if r["class"] not in ("OWN", "ENTRY")]
        own_spec = [r for r in own if r["texts"]]
        own_generic = [r for r in own if r["generic_prompt"] and not r["texts"]]
        own_none = [r for r in own if not r["texts"] and not r["generic_prompt"]]
        str_cells: Counter = Counter(s for r in own for s in r["texts"])
        text_sets = {tuple(r["texts"]) for r in own_spec}
        if not vr:
            status = "no-ok-walk"
        elif own_spec:
            status = "own-specific"
        elif own_generic:
            status = "own-generic-only"
        elif own:
            status = "own-no-text"
        elif ent:
            status = "entry-masked-only"
        else:
            status = "unclassified-only"
        failed_own = [r for r in rows if r["geo_plane2"] == v and r["class"] == "OWN"
                      and r["status"] != "ok"]
        out.append({
            "value": v,
            "geo_cells": census.get(v, 0),
            "ok_walks": len(vr),
            "own_walks": len(own),
            "entry_masked_walks": len(ent),
            "unclassified_walks": len(unc),
            "own_specific_walks": len(own_spec),
            "strings": [{"text": s, "cells": n} for s, n in sorted(str_cells.items())],
            "entry_text_in_own": sum(1 for r in own if frozenset(r["texts"]) == ENTRY_TEXT),
            "own_no_text_walks": len(own_none),
            "own_generic_only_walks": len(own_generic),
            "status": status,
            "conflict": len(text_sets) > 1,
            "thin": 0 < len(own_spec) < THIN_BELOW,
            "runs": sorted({r["run"] for r in vr}),
            "failed_own_walks": [{"run": r["run"], "index": r["index"], "reason": r["reason"],
                                  "texts": r["texts"]} for r in failed_own],
        })
    return out


def run_summary(rows: list[dict]) -> list[dict]:
    out = []
    for run, _gate, role in RUNS:
        rr = [r for r in rows if r["run"] == run]
        out.append({
            "run": run, "role": role, "records": len(rr),
            "ok": sum(1 for r in rr if r["status"] == "ok"),
            "failed": sum(1 for r in rr if r["status"] == "failed"),
            "not_run": sum(1 for r in rr if r["status"] == "not-run"),
            "ok_walks": sum(1 for r in rr if r["ok_walk"]),
            "own_ok": sum(1 for r in rr if r["ok_walk"] and r["class"] == "OWN"),
            "entry_masked_ok": sum(1 for r in rr if r["ok_walk"] and r["class"] == "ENTRY"),
            "entry_masked_failed": sum(1 for r in rr if r["status"] != "ok" and r["class"] == "ENTRY"),
            "own_failed": sum(1 for r in rr if r["status"] == "failed" and r["class"] == "OWN"),
            "unclassified": sum(1 for r in rr if r["class"] == "UNCLASSIFIED"),
        })
    return out


def findings(rows: list[dict], values: list[dict], census: dict[int, int]) -> list[str]:
    ok = [r for r in rows if r["ok_walk"]]
    ent = [r for r in ok if r["class"] == "ENTRY"]
    out = [
        "ENTRY-masked ok walks (own event not in the table): %d of %d ok walks."
        % (len(ent), len(ok)),
    ]
    for r in rows:
        if r["class"] == "ENTRY" and r["own_byte_after_keys"]:
            out.append("%s#%d: own plane-2 %d; after-keys byte is %d (equal to own). "
                       "The text of that step was not gated." % (
                           r["run"], r["index"], r["geo_plane2"], r["after_keys_byte"]))
    n128 = sum(1 for r in rows if r["class"] == "OWN" and r["geo_plane2"] == ENTRY_VALUE
               and frozenset(r["texts"]) == ENTRY_TEXT)
    out.append("Value 128 OWN walks carrying the entry text: %d (cannot be told apart "
               "from the entry event in that step)." % n128)
    n_other = sum(1 for r in ok if r["class"] == "OWN" and r["geo_plane2"] != ENTRY_VALUE
                  and frozenset(r["texts"]) == ENTRY_TEXT)
    out.append("OWN walks for other values carrying the entry text: %d." % n_other)
    cand = [r for r in rows if r["gate_joined"] and r["after_byte"] == ENTRY_VALUE
            and r["geo_plane2"] != ENTRY_VALUE and frozenset(r["texts"]) != ENTRY_TEXT]
    out.append("Steps with after-byte 0x80 and own plane-2 not 128, whose text is not the "
               "entry text: %d." % len(cand))
    no_own = [v["value"] for v in values if v["own_walks"] == 0 and v["geo_cells"]]
    out.append("Census values with no OWN ok walk (their own event never observed): %d (%s); "
               "their GEO cells: %d of %d nonzero."
               % (len(no_own), ", ".join(str(v) for v in no_own) or "none",
                  sum(census[v] for v in no_own), sum(census.values())))
    fo = [v["value"] for v in values if v["own_walks"] == 0 and v["failed_own_walks"]]
    out.append("Values whose only OWN text comes from a failed record (not in the table): %s."
               % (", ".join(str(v) for v in fo) or "none"))
    nd = sum(1 for r in rows if r["note_agrees"] is False)
    out.append("Note plane-2 disagreements with the GEO block: %d." % nd)
    for r in rows:
        if r["status"] == "failed" and r["class"] == "OWN" and r["texts"]:
            out.append("%s#%d (failed, %s): own plane-2 %d, after-byte %d; texts %s. "
                       "Listed, not counted (failed-record rule)." % (
                           r["run"], r["index"], r["reason"], r["geo_plane2"],
                           r["after_byte"], "; ".join(r["texts"])))
    # Strings that are the tail of another string in the same record (the gate
    # reports both as full matches; the table counts both, as the gate does).
    tails = [r for r in rows if any(a != b and a.endswith(b)
                                    for a in r["texts"] for b in r["texts"])]
    out.append("Records holding a text that is the tail of another text in the same record: "
               "%d (%s)." % (len(tails), ", ".join("%s#%d" % (r["run"], r["index"]) for r in tails)
                             or "none"))
    ok_s = {s for r in rows if r["ok_walk"] for s in r["texts"]}
    all_s = {s for r in rows if r["gate_joined"] for s in r["texts"]}
    out.append("Distinct exact strings: %d in ok walks, %d in all gated records "
               "(the rest only in failed records)." % (len(ok_s), len(all_s)))
    return out


def _text_match(plan_text: str | None, texts: list[str]) -> bool:
    if plan_text == "ENTRY-SET":
        return frozenset(texts) == ENTRY_TEXT
    if plan_text is None:
        return not texts
    return len(texts) == 1 and texts[0].startswith(plan_text)


def compare(rows: list[dict]) -> list[dict]:
    """Compare the computed result with the numbers the plan states (T3.5d, T3.16)."""
    t316 = [r for r in rows if r["run"] == "ev-t316"]
    g18 = [r for r in rows if r["run"] == "ev-geo1-18"]
    checks: list[tuple[str, object, object]] = []
    cell_checks: list[tuple[str, str, str, bool]] = []
    checks += [
        ("ev-t316 records (plan: 8 cells)", 8, len(t316)),
        ("ev-t316 processed, not-run excluded (plan: 6)", 6,
         sum(1 for r in t316 if r["status"] != "not-run")),
        ("ev-t316 ok (plan: cells 1-5 ok)", 5, sum(1 for r in t316 if r["status"] == "ok")),
        ("ev-t316 failed (plan: cell 6)", 1, sum(1 for r in t316 if r["status"] == "failed")),
        ("ev-t316 not-run reasons (plan: stopped at the RAM-dump cap)",
         ["max-ram-dumps", "max-ram-dumps"],
         [r["reason"] for r in t316 if r["status"] == "not-run"]),
        ("ev-geo1-18 records (plan T3.5d: 30 cells)", 30, len(g18)),
        ("ev-geo1-18 ok (plan T3.5d: 29)", 29, sum(1 for r in g18 if r["status"] == "ok")),
        ("ev-geo1-18 failed (plan T3.5d: 1)", 1, sum(1 for r in g18 if r["status"] == "failed")),
        ("ev-geo1-18 failed reason (plan T3.5d: undecodable-after)", ["undecodable-after"],
         [r["reason"] for r in g18 if r["status"] == "failed"]),
        ("ev-geo1-18 distinct plane-2 values (plan T3.16: 12 values)", PLAN_GEO1_18_VALUES,
         sorted({r["geo_plane2"] for r in g18})),
        ("ev-geo1-18 cells whose gate text is the entry set (plan: every cell)", 30,
         sum(1 for r in g18 if r["gate_joined"] and frozenset(r["texts"]) == ENTRY_TEXT)),
    ]
    union_g18 = {s for r in g18 if r["gate_joined"] for s in r["texts"]}
    checks.append(("ev-geo1-18 distinct exact strings (plan T3.5d: 4)", 4, len(union_g18)))
    for n, exp in PLAN_T316_CELLS.items():
        r = next((x for x in t316 if x["index"] == n), None)
        if r is None:
            checks.append(("ev-t316 cell %d present" % n, exp, None))
            continue
        computed = {"value": r["geo_plane2"], "class": r["class"],
                    "after_byte": r["after_byte"], "status": r["status"]}
        ok = (computed["value"] == exp["value"] and computed["class"] == exp["class"]
              and computed["after_byte"] == exp["after_byte"]
              and computed["status"] == exp["status"]
              and _text_match(exp["text"], r["texts"]))
        shown = "value %d, %s, byte 0x%02X, %s, %s; text: %s" % (
            computed["value"], computed["class"], computed["after_byte"] or 0,
            computed["status"], r["reason"] or "-",
            "entry set" if frozenset(r["texts"]) == ENTRY_TEXT
            else ("; ".join(r["texts"]) or "none"))
        want = "value %d, %s, byte 0x%02X, %s; text: %s" % (
            exp["value"], exp["class"], exp["after_byte"], exp["status"],
            "entry set" if exp["text"] == "ENTRY-SET"
            else (exp["text"] + "..." if exp["text"] else "none"))
        cell_checks.append(("ev-t316 cell %d (plan T3.16)" % n, want, shown, ok))
    union_all = {s for r in rows if r["gate_joined"] for s in r["texts"]}
    checks.append(("distinct specific strings, all runs (plan T3.16: '4 new ECL1/18 strings')",
                   4, len(union_all)))
    nd = sum(1 for r in g18 if r["note_agrees"] is False)
    checks.append(("ev-geo1-18 note plane-2 disagreements with GEO", 0, nd))
    t318 = [r for r in rows if r["run"] == "ev-t318"]
    checks.append(("ev-t318 records (live note: 11 cells)", 11, len(t318)))
    checks.append(("ev-t318 ok (live note: cells 1-2)", 2,
                   sum(1 for r in t318 if r["status"] == "ok")))
    checks.append(("ev-t318 failed (live note: cell 3 abnormal-stuck; cells 4-7 approach-readback)",
                   5, sum(1 for r in t318 if r["status"] == "failed")))
    for n, exp in LIVE_T318_CELLS.items():
        r = next((x for x in t318 if x["index"] == n), None)
        if r is None:
            cell_checks.append(("ev-t318 cell %d present" % n, "present", None, False))
            continue
        ok = (r["geo_plane2"] == exp["value"] and r["class"] == exp["class"]
              and r["after_byte"] == exp["after_byte"] and r["status"] == exp["status"]
              and (r["reason"] == exp.get("reason") if "reason" in exp else True)
              and frozenset(r["texts"]) == exp["texts"])
        want = "value %d, %s, byte 0x%02X, %s%s; texts: %s" % (
            exp["value"], exp["class"], exp["after_byte"], exp["status"],
            ", " + exp["reason"] if "reason" in exp else "",
            "entry set" if exp["texts"] == ENTRY_TEXT
            else ("; ".join(sorted(exp["texts"])) or "none"))
        shown = "value %d, %s, byte 0x%02X, %s, %s; texts: %s" % (
            r["geo_plane2"], r["class"], r["after_byte"] or 0, r["status"], r["reason"] or "-",
            "entry set" if frozenset(r["texts"]) == ENTRY_TEXT
            else ("; ".join(r["texts"]) or "none"))
        cell_checks.append(("ev-t318 cell %d (live note 2026-11-21)" % n, want, shown, ok))
    out = []
    for name, plan, computed in checks:
        out.append({"check": name, "plan": plan, "computed": computed,
                    "match": plan == computed})
    for name, plan, computed, ok in cell_checks:
        out.append({"check": name, "plan": plan, "computed": computed, "match": ok})
    return out


def build(install: Path, data: Path) -> dict:
    joined = collect(install, data)
    rows = joined["rows"]
    plane2 = joined["plane2"]
    census = census_of(plane2)
    values = value_rows(rows, census)
    checks = compare(rows)
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL,
        "playable": PLAYABLE, "label": LABEL,
        "install": INSTALL_LABEL,
        "geo": {"file": joined["geo"]["file"], "block": BLOCK_ID,
                "raw_sha256": joined["geo"]["raw_sha256"],
                "geo_cells": len(plane2), "nonzero_cells": sum(census.values()),
                "zero_cells": plane2.count(0), "distinct_values": len(census)},
        "ecl_block": ECL_LABEL,
        "runs": [{"run": r, "gate": g, "role": ro} for r, g, ro in RUNS],
        "inputs": joined["inputs"],
        "rules": {
            "entry_text": sorted(ENTRY_TEXT), "entry_value": ENTRY_VALUE,
            "byte_addr": "0x%X" % BYTE_ADDR, "generic_prompt": PRESS,
            "thin_below": THIN_BELOW,
            "table": "ok records, same block (gate ECL block ECL1.DAX/18), class OWN",
            "join": "(run, index) to gate cell; block/x/y/facing must agree",
        },
        "refusals": joined["refusals"],
        "records_total": len(rows),
        "ok_walks_total": sum(1 for r in rows if r["ok_walk"]),
        "run_summary": run_summary(rows),
        "values": values,
        "records": rows,
        "findings": findings(rows, values, census),
        "checks": checks,
    }


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def _cell(text) -> str:
    return str(text).replace("|", r"\|").replace("\n", " ")


def render_md(doc: dict) -> str:
    lines = [
        "# Observed text table, GEO1/18 (entry-event rule, T3.17)",
        "",
        "Status: DERIVED TABLE, labels: %s. `playable: %s`." % (
            LABEL, "true" if doc["playable"] else "false"),
        "Install: %s. Runs: %s. Entry-event rule: see the note." % (
            doc["install"], ", ".join(r["run"] for r in doc["runs"])),
        "Geo: %s block %d, %d cells (nonzero %d, zero %d, %d distinct plane-2 values)." % (
            doc["geo"]["file"], doc["geo"]["block"], doc["geo"]["geo_cells"],
            doc["geo"]["nonzero_cells"], doc["geo"]["zero_cells"], doc["geo"]["distinct_values"]),
        "",
        "## Runs",
        "",
        "| Run | Role | Records | ok | failed | not-run | ok walks (same block) | OWN ok | ENTRY-masked ok | ENTRY-masked failed | OWN failed (listed only) | unclassified |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in doc["run_summary"]:
        lines.append("| %s | %s | %d | %d | %d | %d | %d | %d | %d | %d | %d | %d |" % (
            s["run"], _cell(s["role"]), s["records"], s["ok"], s["failed"], s["not_run"],
            s["ok_walks"], s["own_ok"], s["entry_masked_ok"], s["entry_masked_failed"],
            s["own_failed"], s["unclassified"]))
    lines += [
        "",
        "ENTRY text (value 128, plan T3.16), exact strings:",
        "",
    ] + ["- %s" % _cell(s) for s in doc["rules"]["entry_text"]] + [
        "",
        "## OWN texts per plane-2 value (ok walks, same block)",
        "",
        "Status per value: own-specific (an OWN walk shows a non-PRESS string), own-no-text, "
        "own-generic-only, entry-masked-only (every ok walk is ENTRY), no-ok-walk. "
        "Thin: fewer than %d OWN walks with a specific string." % THIN_BELOW,
        "",
        "| Value | GEO cells | ok walks | OWN | ENTRY-masked | OWN specific | OWN texts (cells) | entry text in OWN | status | conflict | thin | runs |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- | --- | --- | --- |",
    ]
    for v in doc["values"]:
        texts = "; ".join("%s (%d)" % (_cell(s["text"]), s["cells"]) for s in v["strings"]) or "-"
        for f in v["failed_own_walks"]:
            if f["texts"]:
                texts += "; [failed %s#%d, %s, not counted: %s]" % (
                    f["run"], f["index"], _cell(f["reason"] or "-"),
                    _cell(" / ".join(f["texts"])))
        lines.append("| %d | %d | %d | %d | %d | %d | %s | %d | %s | %s | %s | %s |" % (
            v["value"], v["geo_cells"], v["ok_walks"], v["own_walks"], v["entry_masked_walks"],
            v["own_specific_walks"], texts, v["entry_text_in_own"], v["status"],
            "yes" if v["conflict"] else "no", "yes" if v["thin"] else "no",
            ", ".join(v["runs"]) or "-"))
    lines += ["", "## Every record", "",
              "| Run | # | (x,y) | facing | status | reason | GEO plane-2 | note | after byte | after-keys byte | class | texts (non-PRESS) |",
              "| --- | ---: | --- | ---: | --- | --- | ---: | ---: | --- | --- | --- | --- |"]
    for r in doc["records"]:
        ab = "-" if r["after_byte"] is None else "0x%02X" % r["after_byte"]
        ak = "-" if r["after_keys_byte"] is None else "0x%02X" % r["after_keys_byte"]
        texts = "; ".join(_cell(s) for s in r["texts"])
        if r["texts"] and frozenset(r["texts"]) == ENTRY_TEXT:
            texts = "entry set"
        lines.append("| %s | %d | (%d,%d) | %d | %s | %s | %d | %s | %s | %s | %s | %s |" % (
            r["run"], r["index"], r["x"], r["y"], r["facing"], r["status"],
            _cell(r["reason"] or "-"), r["geo_plane2"],
            "-" if r["note_plane2"] is None else r["note_plane2"], ab, ak, r["class"],
            texts or ("generic only" if r["generic_prompt"] else "none")))
    lines += ["", "## Checks against the plan (T3.5d, T3.16)", "",
              "| Check | Plan | Computed | Match |", "| --- | --- | --- | --- |"]
    for c in doc["checks"]:
        lines.append("| %s | %s | %s | %s |" % (
            _cell(c["check"]), _cell(json.dumps(c["plan"], sort_keys=True)),
            _cell(json.dumps(c["computed"], sort_keys=True)), "yes" if c["match"] else "NO"))
    mism = [c for c in doc["checks"] if not c["match"]]
    lines += ["", "Discrepancies with the plan: %d of %d checks." % (len(mism), len(doc["checks"])), ""]
    lines += ["## Findings", ""] + ["- " + f for f in doc["findings"]] + [""]
    if doc["refusals"]:
        lines += ["Refused joins:", ""] + ["- " + r for r in doc["refusals"]] + [""]
    lines += ["Inputs (sha256):", ""] + [
        "- %s (%s): %s" % (i["path"], i["role"], i["sha256"]) for i in doc["inputs"]] + [""]
    return "\n".join(lines)


def write_outputs(doc: dict, out: Path) -> tuple[Path, Path]:
    out.mkdir(parents=True, exist_ok=True)
    jp = out / "observed-text-table-a1.json"
    mp = out / "observed-text-table-a1.md"
    jp.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    mp.write_text(render_md(doc), encoding="utf-8")
    return jp, mp


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--install", required=True, help="retail POOLRAD folder (read only)")
    ap.add_argument("--data", default=str(ROOT / "data" / "work" / "por-text"),
                    help="folder holding the run and gate folders")
    ap.add_argument("--out", default=str(ROOT / "data" / "work" / "por-observed-text-table-a1"),
                    help="output folder (JSON and Markdown)")
    args = ap.parse_args(argv)
    install = Path(args.install)
    data = Path(args.data)
    if not install.is_dir():
        print("install folder not found", file=sys.stderr)
        return 2
    try:
        doc = build(install, data)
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
