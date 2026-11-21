#!/usr/bin/env python3
"""Status: HYPOTHESIS (picture block vs. monster operand, hypothesis Q). playable: false.

Question Q: is the first operand of SETUP_MONSTER (or the operand of a PICTURE instruction next to
an event string in the ECL2/20 walk) the id of the picture block shown in the left pane of the
event screen? Offline, read only, stdlib only.

What it does
  * Event screens come from the event-probe run folders (tools/por_event_probe.py output), read
    through tools/por_ceiling_walked.analyse. For every cell with status ok the AFTER shot and the
    AFTER-KEYS shot (when present) are taken; each shot's SHA-256 is checked against events.json.
    The plane-2 value is the one the GEO block holds at the cell (the probe's note is only counted
    as a mismatch when it differs).
  * Each shot is decoded to the 320x200 EGA index frame with tools/por_view_tiles (read_png and
    to_ega_frame at the client origin). Every frame of every renderable art archive in the install
    (PIC, CPIC, HEAD, CHEAD, SPRIT, BODY, CBODY; layout chosen per file by tools/por_pic_decode) is
    decoded with that layout's own decoder.
  * The picture pane is searched at the view origin (24, 24), and at radius SEARCH_RADIUS around it
    only when the origin finds no MATCH. A block frame is placed at each anchor and compared with
    the screen crop of its size. A sorted-histogram test (permutation invariant) rejects most
    anchors before the pixel comparison.
  * A candidate is a MATCH when, under a per-index palette mapping learned from the pixels (the most
    common screen index for each block index), at least AGREE_MIN of the pixels agree, the mapping is
    bijective over at least MIN_COLOURS colours, and the frame has at least MIN_AREA pixels. The
    identity agreement (screen index == block index) is reported separately.
  * The ECL2/20 walk (tools/por_ecl_menu_walk, spec-menus framing) supplies the instructions through
    tools/por_event_prelude_compare (EVENTS and locate/window). For each event with a unique string,
    the nearest SETUP_MONSTER or PICTURE is taken from the 15 instructions before the string, then
    from the 5 after, and its literal first operand is compared with the block ids and TOC indices
    of the matched frames.
  * The verdict on Q follows VERDICT_RULE. A chance baseline is reported next to it: the share of the
    walk's literal SETUP_MONSTER/PICTURE operands that are a block id of the same archive family.

What it does NOT claim
  * A MATCH is an exact picture identity inside one run folder's after shot. It is not a claim about
    how the game loads a picture: the operand is compared with a block id, not with a loaded record.
  * PIC1/PIC2 and HEAD2/HEAD3 hold identical block contents. A match then names several archives,
    and the operand test passes when the operand equals the block id in any of them.
  * A block id is a small number, so many operands equal some block id by chance. The chance
    baseline is part of the verdict rule.

Outputs (OUT must sit under a folder named data, outside the install and outside every run folder)
  por_event_picture_match.json   schema openua.por-event-picture-match v1, deterministic
  por_event_picture_match.md     the same results as tables

Usage
  python tools/por_event_picture_match.py --install POOLRAD [--runs-root data/work/por-text]
      [--run NAME ...] --out data/work/por-event-picture-match
  (the install may come from OPENUA_POR_INSTALL instead of --install)

Exit: 0 written; 2 named refusal (bad install, bad run folder, unsafe output, bad arguments).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
sys.path.insert(0, str(TOOLS))

import por_ecl as E  # noqa: E402
import por_pic_decode as pp  # noqa: E402
import por_view_tiles as vt  # noqa: E402
import por_ceiling_walked as cw  # noqa: E402
import por_ecl_menu_walk as W  # noqa: E402
import por_event_prelude_compare as P  # noqa: E402

SCHEMA = "openua.por-event-picture-match"
SCHEMA_VERSION = 1
STATUS = "hypothesis"
HYPOTHESIS_ID = "Q"
JSON_NAME = "por_event_picture_match.json"
MD_NAME = "por_event_picture_match.md"
ECL_NUMBER = 2
BLOCK_ID = 20
ENV_INSTALL = "OPENUA_POR_INSTALL"
DEFAULT_RUNS_ROOT = REPO / "data" / "work" / "por-text"
FAMILY_RE = re.compile(r"^(PIC|CPIC|HEAD|CHEAD|SPRIT|BODY|CBODY)\d*\.DAX$", re.IGNORECASE)
PICTURE_OPS = ("SETUP_MONSTER", "PICTURE")
FRAME_SHOTS = ("after", "after_keys")
FRAME_W = vt.FRAME_W
FRAME_H = vt.FRAME_H
PANE_ORIGIN = vt.DEFAULT_VIEW           # (24, 24): the picture pane origin in the 320x200 frame
SEARCH_RADIUS = 2                       # fallback search around the origin, used only when nothing matches
HIST_TOL = 0.05                         # share of pixels the sorted-histogram test may disagree
REPORT_MIN = 0.90                       # candidates below this agreement are not kept
AGREE_MIN = 0.98                        # pixel agreement for a MATCH
MIN_AREA = 400                          # pixels; smaller frames (bullets, icons) are too easy to hit
MIN_COLOURS = 3                         # distinct colours a MATCH must use
PARAMETERS = {
    "pane_origin": list(PANE_ORIGIN), "search_radius": SEARCH_RADIUS, "hist_tol": HIST_TOL,
    "report_min": REPORT_MIN, "agree_min": AGREE_MIN, "min_area": MIN_AREA,
    "min_colours": MIN_COLOURS,
}
VERDICT_RULE = ("inconclusive when fewer than 3 events have both a measured picture and a literal "
                "operand; supported when at least 3 such events have the operand equal to a block id "
                "of their matched archive, none differs, and the equal count is at least twice the "
                "chance expectation; contradicted when more events differ than are equal; "
                "inconclusive otherwise")
NOT_CLAIMED = [
    "No causal claim: a match is a picture identity, not a load path of the game.",
    "playable: false. Nothing here establishes a rule of the game.",
    "A block id is a small number; the chance baseline is part of the verdict rule.",
]
NOT_ESTABLISHED = [
    "Which archive the game loads for an event (PIC, CPIC, HEAD, ...) is not established.",
    "The pane crop is assumed at the view origin, with a radius-2 fallback; the picture size is "
    "taken from the decoded block, not from the game.",
    "Animated frames: each frame of a block is tested on its own; which frame is on screen is not known.",
    "The game palette is not known; the palette is learned per block from the pixels.",
]


class Refusal(Exception):
    """A named refusal: bad input, bad argument, or unsafe output location."""


def _family_of(name: str) -> str:
    m = re.match(r"^([A-Za-z]+)", name)
    return m.group(1).upper() if m else name.upper()


def _digest(w: int, h: int, indices: bytes) -> str:
    head = bytes([w & 0xFF, (w >> 8) & 0xFF, h & 0xFF, (h >> 8) & 0xFF])
    return hashlib.sha256(head + indices).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Art frames from the install
# ---------------------------------------------------------------------------

class Pic:
    """One decoded frame of one art block (PIC/CPIC/HEAD/... archive)."""

    __slots__ = ("file", "family", "layout", "toc_index", "block_id", "frame", "w", "h",
                 "indices", "area", "hist", "digest")

    def __init__(self, file: str, layout: str, toc_index: int, block_id: int, frame: int,
                 w: int, h: int, indices: bytes) -> None:
        self.file = file
        self.family = _family_of(file)
        self.layout = layout
        self.toc_index = toc_index
        self.block_id = block_id
        self.frame = frame
        self.w = w
        self.h = h
        self.indices = indices
        self.area = w * h
        self.hist = sorted(indices.count(v) for v in range(16))
        self.digest = _digest(w, h, indices)


def load_blocks(install: Path) -> Tuple[List[Pic], List[Dict[str, Any]]]:
    """Decode every frame of every renderable art archive. Read only."""
    pics: List[Pic] = []
    archives: List[Dict[str, Any]] = []
    for path in sorted(p for p in install.iterdir() if p.is_file() and FAMILY_RE.match(p.name)):
        data = path.read_bytes()
        try:
            rec = pp.analyse_file(path.name, data, None, [])["record"]
        except pp.Refusal as exc:
            archives.append({"file": path.name, "status": "refused", "reason": str(exc)})
            continue
        layout = rec["rendering"]["layout"]
        if layout is None:
            archives.append({"file": path.name, "status": "no-renderable-layout"})
            continue
        cand = pp.candidate_by_name(layout)
        entries, base = E.parse_dax(data)
        blocks = frames = 0
        for e in entries:
            comp = data[base + e.data_offset:base + e.data_offset + e.comp_size]
            try:
                raw = E.rle_decode(comp, e.raw_size)
            except E.EclError:
                continue
            if not cand.check(raw).ok:
                continue
            blocks += 1
            for k, f in enumerate(cand.decode(raw)):
                pics.append(Pic(path.name, layout, e.index, e.block_id, k, f.width, f.height, f.indices))
                frames += 1
        archives.append({"file": path.name, "status": "decoded", "layout": layout,
                         "toc_entries": len(entries), "blocks": blocks, "frames": frames,
                         "sha256": hashlib.sha256(data).hexdigest()})
    if not pics:
        raise Refusal("no renderable art archive (PIC, CPIC, HEAD, CHEAD, SPRIT, BODY, CBODY) in the install")
    return pics, archives


# ---------------------------------------------------------------------------
# Screen rows and the pane search
# ---------------------------------------------------------------------------

def screen_rows(frame: List[List[int]]) -> List[bytes]:
    return [bytes(r) for r in frame]


def crop(rows: List[bytes], x: int, y: int, w: int, h: int) -> bytes:
    return b"".join(rows[yy][x:x + w] for yy in range(y, y + h))


def score(fb: bytes, cb: bytes) -> Dict[str, Any]:
    """Pixel agreement under the best per-index mapping, the identity agreement, and the shape of
    the mapping: distinct screen indices used as targets, distinct block indices as sources."""
    n = len(fb)
    pairs = Counter(zip(fb, cb))
    best: Dict[int, Tuple[int, int]] = {}
    for (b, s), c in pairs.items():
        if c > best.get(b, (0, -1))[0]:
            best[b] = (c, s)
    agree = sum(c for c, _ in best.values()) / float(n)
    identity = sum(c for (b, s), c in pairs.items() if b == s) / float(n)
    targets = len({s for _, s in best.values()})
    return {"agree": round(agree, 4), "identity": round(identity, 4), "targets": targets,
            "sources": len(best), "bijective": targets == len(best)}


def is_match(sc: Dict[str, Any], area: int) -> bool:
    return (sc["agree"] >= AGREE_MIN and sc["bijective"] and sc["sources"] >= MIN_COLOURS
            and area >= MIN_AREA)


def search(rows: List[bytes], pics: Sequence[Pic], radius: int) -> List[Dict[str, Any]]:
    """Every frame at every anchor within radius of PANE_ORIGIN whose agreement is at least
    REPORT_MIN. Best first."""
    ox, oy = PANE_ORIGIN
    anchors = [(ax, ay) for ay in range(oy - radius, oy + radius + 1)
               for ax in range(ox - radius, ox + radius + 1)]
    out: List[Dict[str, Any]] = []
    for p in pics:
        for ax, ay in anchors:
            if ax < 0 or ay < 0 or ax + p.w > FRAME_W or ay + p.h > FRAME_H:
                continue
            cb = crop(rows, ax, ay, p.w, p.h)
            hc = sorted(cb.count(v) for v in range(16))
            dist = sum(abs(a - b) for a, b in zip(p.hist, hc)) / (2.0 * p.area)
            if dist > HIST_TOL:
                continue
            sc = score(p.indices, cb)
            if sc["agree"] < REPORT_MIN:
                continue
            out.append({"file": p.file, "family": p.family, "block_id": p.block_id,
                        "toc_index": p.toc_index, "frame": p.frame, "w": p.w, "h": p.h,
                        "anchor": [ax, ay], "digest": p.digest, "hist_distance": round(dist, 4),
                        "match": is_match(sc, p.area), **sc})
    out.sort(key=lambda c: (-c["agree"], -c["identity"], c["file"], c["block_id"], c["frame"],
                            c["anchor"][0], c["anchor"][1]))
    return out


def _brief(c: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if c is None:
        return None
    keys = ("file", "family", "block_id", "toc_index", "frame", "w", "h", "anchor", "digest",
            "agree", "identity", "targets", "sources", "bijective", "match")
    return {k: c[k] for k in keys}


def judge_shot(rows: List[bytes], pics: Sequence[Pic]) -> Dict[str, Any]:
    """The origin first; the radius search only when the origin finds no MATCH."""
    cands = search(rows, pics, 0)
    used = "origin"
    if not any(c["match"] for c in cands):
        cands = search(rows, pics, SEARCH_RADIUS)
        used = "radius-%d" % SEARCH_RADIUS
    matches = [c for c in cands if c["match"]]
    best = matches[0] if matches else None
    second = next((c for c in matches if best and c["digest"] != best["digest"]), None)
    identical = sorted({(c["file"], c["block_id"], c["toc_index"]) for c in matches
                        if best and c["digest"] == best["digest"]})
    weak = next((c for c in cands if not c["match"]), None)
    return {
        "anchor_search": used,
        "matches": len(matches),
        "best": _brief(best),
        "second_distinct": _brief(second),
        "margin": round(best["agree"] - second["agree"], 4) if (best and second) else None,
        "identical": identical,
        "best_nonmatch": _brief(weak),
    }


# ---------------------------------------------------------------------------
# Event screens
# ---------------------------------------------------------------------------

def load_shot_rows(run: Path, png: Dict[str, Any]) -> Tuple[Optional[List[bytes]], Optional[str]]:
    try:
        path = cw.read_shot(run, png)["path"]
        _, _, px = vt.read_png(path)
        frame = vt.to_ega_frame(px, vt.DEFAULT_ORIGIN)
    except (cw.Refusal, vt.PorViewError, ValueError, IndexError, OSError) as exc:
        return None, str(exc)
    return screen_rows(frame), None


def collect_shots(runs: Sequence[Path], install: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """The AFTER and AFTER-KEYS shots of every ok cell, with plane-2 and the ceiling tool's label."""
    rep = cw.analyse(list(runs), body_for=lambda inst, block: cw.geo_body(str(install), block))
    by_name = {r.name: r for r in runs}
    recs: Dict[Tuple[str, Any], Dict[str, Any]] = {}
    for r in runs:
        for rec in cw.load_run(r)["records"]:
            recs[(r.name, rec.get("index"))] = rec
    shots: List[Dict[str, Any]] = []
    skipped: Counter = Counter()
    for c in rep["cells"]:
        if c.get("status") != "ok":
            skipped["cell-status-%s" % c.get("status")] += 1
            continue
        rec = recs[(c["run"], c["index"])]
        for key in FRAME_SHOTS:
            info = c.get(key)
            if not isinstance(info, dict) or not info.get("file"):
                continue
            png = cw._png_of(rec, key)
            if png is None:
                continue
            rows, err = load_shot_rows(by_name[c["run"]], png)
            shots.append({"run": c["run"], "index": c["index"], "plane2": c["plane2"], "shot": key,
                          "file": png["file"], "label": info.get("label"),
                          "menu_ok": info.get("menu_ok"), "rows": rows, "error": err})
    meta = {"cells": len(rep["cells"]), "shots": len(shots), "skipped": dict(sorted(skipped.items())),
            "note_mismatches": rep.get("plane2_note_mismatches")}
    return shots, meta


def judge_values(shots: List[Dict[str, Any]], pics: Sequence[Pic]) -> Tuple[List[Dict[str, Any]], Dict[int, Dict[str, Any]]]:
    shot_rows: List[Dict[str, Any]] = []
    by_value: Dict[int, Dict[str, Any]] = {}
    for s in shots:
        if s["rows"] is None:
            res = {"anchor_search": None, "matches": 0, "best": None, "second_distinct": None,
                   "margin": None, "identical": [], "best_nonmatch": None}
        else:
            res = judge_shot(s["rows"], pics)
        shot_rows.append({"run": s["run"], "index": s["index"], "plane2": s["plane2"],
                          "shot": s["shot"], "file": s["file"], "label": s["label"],
                          "menu_ok": s["menu_ok"], "decode_error": s["error"], **res})
        v = by_value.setdefault(s["plane2"], {"shots": 0, "decoded": 0, "matched": 0, "groups": {}})
        v["shots"] += 1
        if s["rows"] is not None:
            v["decoded"] += 1
        if res["best"] is not None:
            v["matched"] += 1
            b = res["best"]
            g = v["groups"].setdefault(b["digest"], {"shots": 0, "size": [b["w"], b["h"]], "identities": set()})
            g["shots"] += 1
            g["identities"] |= set(tuple(x) for x in res["identical"])
    return shot_rows, by_value


def value_status(v: Optional[Dict[str, Any]]) -> str:
    if v is None:
        return "not-measured"
    if v["decoded"] == 0:
        return "undecodable"
    if v["matched"] == 0:
        return "no-picture"
    return "picture" if len(v["groups"]) == 1 else "conflict"


# ---------------------------------------------------------------------------
# ECL2/20 walk: the literal operands next to each event string
# ---------------------------------------------------------------------------

def literal_of(inst: Dict[str, Any]) -> Optional[int]:
    ops = inst.get("operands") or []
    if not ops:
        return None
    o = ops[0]
    return o["high"] if o.get("code") == "0x00" else None


def picture_ops(insts: List[Dict[str, Any]], k: int) -> Dict[str, Any]:
    """Every SETUP_MONSTER/PICTURE in the event's window, and the nearest one (before first)."""
    win = P.window(insts, k)
    found: List[Dict[str, Any]] = []
    for side, seq in (("before", win["before"]), ("after", win["after"])):
        n = len(seq)
        for j, inst in enumerate(seq):
            if inst["mnemonic"] not in PICTURE_OPS:
                continue
            dist = (n - j) if side == "before" else (j + 1)
            found.append({"mnemonic": inst["mnemonic"], "side": side, "distance": dist,
                          "offset": inst["offset"], "literal": literal_of(inst)})
    nearest = None
    for side in ("before", "after"):
        near = [f for f in found if f["side"] == side]
        if near:
            nearest = min(near, key=lambda f: f["distance"])
            break
    return {"windows": found, "nearest": nearest}


def walk_events(source: bytes, source_name: str) -> Tuple[List[Dict[str, Any]], List[int], Dict[str, Any]]:
    res = W.run(source, source_name, BLOCK_ID, None, expect=[])
    spec = res["spec_menus"]
    insts = spec["instructions"]
    census = [v for v in (literal_of(i) for i in insts if i["mnemonic"] in PICTURE_OPS) if v is not None]
    rows = []
    for n, ev in enumerate(P.EVENTS):
        _, hits = P.locate(insts, ev["text"])
        row = {"index": n, "plane2": ev["plane2"][0], "role": ev["role"], "colour": ev["colour"],
               "text": ev["text"], "hits": len(hits)}
        if len(hits) == 1:
            row["status"] = "ok"
            row.update(picture_ops(insts, hits[0]["insn_index"]))
        else:
            row["status"] = "missing" if not hits else "ambiguous"
            row["windows"] = []
            row["nearest"] = None
        rows.append(row)
    meta = {"instruction_count": len(insts), "stop": spec["stop"]}
    return rows, census, meta



# ---------------------------------------------------------------------------
# Compare and verdict
# ---------------------------------------------------------------------------

def compare(walk_rows: List[Dict[str, Any]], by_value: Dict[int, Dict[str, Any]],
            census: List[int], family_ids: Dict[str, Set[int]]) -> Dict[str, Any]:
    out: List[Dict[str, Any]] = []
    chance_total = 0.0
    for row in walk_rows:
        v = by_value.get(row["plane2"])
        status = value_status(v)
        ids: Set[Tuple[str, int, int]] = set()
        if status == "picture":
            ids = next(iter(v["groups"].values()))["identities"]
        ident = sorted(ids)
        lit = row["nearest"]["literal"] if row.get("nearest") else None
        rec = {"index": row["index"], "plane2": row["plane2"], "role": row["role"],
               "text": row["text"], "status": row["status"], "picture_status": status,
               "matched": [{"file": f, "block_id": b, "toc_index": t} for f, b, t in ident],
               "nearest": row.get("nearest"), "literal": lit, "equal_block_id": None,
               "equal_toc_index": None, "chance_equal": None}
        if row["status"] != "ok":
            rec["result"] = "event-not-unique"
        elif status != "picture":
            rec["result"] = {"no-picture": "no-picture", "conflict": "picture-conflict",
                             "undecodable": "undecodable", "not-measured": "not-measured"}[status]
        elif row.get("nearest") is None:
            rec["result"] = "no-operand-in-window"
        elif lit is None:
            rec["result"] = "non-literal-operand"
        else:
            blocks = {b for _, b, _ in ident}
            tocs = {t for _, _, t in ident}
            fams = {_family_of(f) for f, _, _ in ident}
            pool = set().union(*(family_ids.get(f, set()) for f in fams))
            chance = round(sum(1 for x in census if x in pool) / float(len(census)), 4) if census else None
            rec["equal_block_id"] = lit in blocks
            rec["equal_toc_index"] = lit in tocs
            rec["chance_equal"] = chance
            chance_total += chance or 0.0
            rec["result"] = "operand-equals-block-id" if lit in blocks else "operand-differs"
        out.append(rec)
    return {"rows": out, "chance_expected": round(chance_total, 4)}


def verdict_of(cmp_out: Dict[str, Any]) -> Dict[str, Any]:
    rows = [r for r in cmp_out["rows"] if r["result"] in ("operand-equals-block-id", "operand-differs")]
    n_eq = sum(1 for r in rows if r["result"] == "operand-equals-block-id")
    n_df = len(rows) - n_eq
    exp = cmp_out["chance_expected"]
    if len(rows) < 3:
        verdict = "inconclusive"
        reason = "%d event(s) have both a measured picture and a literal operand; at least 3 are needed" % len(rows)
    elif n_df > n_eq:
        verdict = "contradicted"
        reason = "%d event(s) differ and %d are equal" % (n_df, n_eq)
    elif n_df == 0 and n_eq >= 3 and n_eq >= 2 * exp:
        verdict = "supported"
        reason = ("%d of %d events have the operand equal to a matched block id; none differs; "
                  "chance expectation %.2f" % (n_eq, len(rows), exp))
    else:
        verdict = "inconclusive"
        reason = ("%d equal, %d differ, chance expectation %.2f: not enough to separate the operand "
                  "from a small number that happens to be a block id" % (n_eq, n_df, exp))
    return {"verdict": verdict, "reason": reason, "events_scored": len(rows), "equal": n_eq,
            "differ": n_df, "chance_expected": round(exp, 4), "rule": VERDICT_RULE}


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

def run(install: Path, runs: Sequence[Path], source: bytes, source_name: str) -> Dict[str, Any]:
    pics, archives = load_blocks(install)
    family_ids: Dict[str, Set[int]] = {}
    for p in pics:
        family_ids.setdefault(p.family, set()).add(p.block_id)
    shots, shot_meta = collect_shots(runs, install)
    shot_rows, by_value = judge_values(shots, pics)
    walk_rows, census, walk_meta = walk_events(source, source_name)
    cmp_out = compare(walk_rows, by_value, census, family_ids)
    verdict = verdict_of(cmp_out)
    values = []
    for pv in sorted(by_value):
        v = by_value[pv]
        values.append({"plane2": pv, "status": value_status(v), "shots": v["shots"],
                       "decoded": v["decoded"], "matched": v["matched"],
                       "distinct_pictures": len(v["groups"]),
                       "pictures": [{"digest": d, "size": g["size"], "shots": g["shots"],
                                     "identities": [list(x) for x in sorted(g["identities"])]}
                                    for d, g in sorted(v["groups"].items())]})
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS,
        "playable": False, "accepted": False, "runtime_verified": False,
        "hypothesis": {"id": HYPOTHESIS_ID, "label": "hypothesis",
                       "statement": "the first operand of SETUP_MONSTER (or the operand of a PICTURE "
                                    "next to an event string) is the id of the picture block shown in "
                                    "the left pane of the event screen",
                       "verdict": verdict["verdict"], "verdict_rule": VERDICT_RULE,
                       "reason": verdict["reason"]},
        "parameters": PARAMETERS,
        "archives": archives,
        "runs": sorted(r.name for r in runs),
        "shots": shot_meta,
        "walk": {"framing": P.PRIMARY, "ecl": ECL_NUMBER, "block": BLOCK_ID,
                 "instruction_count": walk_meta["instruction_count"], "stop": walk_meta["stop"],
                 "census_literals": sorted(Counter(census).items())},
        "values": values,
        "shot_rows": shot_rows,
        "events": cmp_out["rows"],
        "verdict": verdict,
        "not_claimed": NOT_CLAIMED,
        "not_established": NOT_ESTABLISHED,
    }


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------

def _cell(v: Any) -> str:
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "yes" if v else "no"
    return str(v).replace("|", "/").replace("\n", " ")


def _row(cells: Sequence[Any]) -> str:
    return "| " + " | ".join(_cell(c) for c in cells) + " |"


def render_md(doc: Dict[str, Any]) -> str:
    hyp = doc["hypothesis"]
    v = doc["verdict"]
    lines = [
        "# Event picture match (T9.4): does the SETUP_MONSTER operand name the picture?",
        "",
        "Status: HYPOTHESIS. `playable: false`, `accepted: false`, `runtime_verified: false`.",
        "Tool: `tools/por_event_picture_match.py`. Output (git-ignored): `data/work/por-event-picture-match/`.",
        "",
        "## Verdict on Q: %s" % hyp["verdict"].upper(),
        "",
        hyp["reason"] + ".",
        "",
        "Verdict rule: %s." % v["rule"],
        "",
        "## Pictures per plane-2 value (after shots)",
        "",
        _row(["plane 2", "status", "shots", "decoded", "matched", "distinct pictures", "archives (file, block id)"]),
        _row(["---:", "---", "---:", "---:", "---:", "---:", "---"]),
    ]
    for val in doc["values"]:
        arch = sorted({(a, b) for p in val["pictures"] for a, b, _ in p["identities"]})
        lines.append(_row([val["plane2"], val["status"], val["shots"], val["decoded"], val["matched"],
                           val["distinct_pictures"], ", ".join("%s/%d" % x for x in arch) or "-"]))
    lines += ["", "## Events: operand against the matched picture", "",
              _row(["index", "plane 2", "role", "text (40 chars)", "string", "picture", "nearest",
                    "literal", "equal block id", "equal toc index", "chance", "result"]),
              _row(["---:", "---:", "---", "---", "---", "---", "---", "---:", "---", "---", "---:", "---"])]
    for e in doc["events"]:
        near = e.get("nearest")
        near_s = "-" if near is None else "%s (%s %d)" % (near["mnemonic"], near["side"], near["distance"])
        lines.append(_row([e["index"], e["plane2"], e["role"], e["text"][:40], e["status"],
                           e["picture_status"], near_s, e["literal"], e["equal_block_id"],
                           e["equal_toc_index"], e["chance_equal"], e["result"]]))
    lines += ["", "## Matched event screens (after shots)", "",
              _row(["run", "index", "plane 2", "shot", "label", "anchor", "matches", "best",
                    "agree", "identity", "margin", "identical archives"]),
              _row(["---", "---:", "---:", "---", "---", "---", "---:", "---", "---:", "---:", "---:", "---"])]
    for s in doc["shot_rows"]:
        b = s["best"]
        if b is None:
            lines.append(_row([s["run"], s["index"], s["plane2"], s["shot"], s["label"],
                               s["anchor_search"], 0, "-", "-", "-", "-", "-"]))
            continue
        ident = ", ".join("%s/%d" % (f, bid) for f, bid, _ in s["identical"])
        lines.append(_row([s["run"], s["index"], s["plane2"], s["shot"], s["label"],
                           "%d,%d (%s)" % (b["anchor"][0], b["anchor"][1], s["anchor_search"]),
                           s["matches"], "%s/%d f%d" % (b["file"], b["block_id"], b["frame"]),
                           b["agree"], b["identity"], s["margin"], ident]))
    wk = doc["walk"]
    lines += ["", "## Walk and chance baseline", "",
              "ECL2/20 walk, spec-menus framing, %d instructions, stop: %s." % (
                  wk["instruction_count"], _cell(wk["stop"].get("kind") if isinstance(wk["stop"], dict) else wk["stop"])),
              "Chance expectation (sum of the per-event share of census literals that are block ids of "
              "the matched family): %.2f." % v["chance_expected"],
              "Census of SETUP_MONSTER/PICTURE literal first operands: %s." % ", ".join(
                  "%d x%d" % (val, n) for val, n in wk["census_literals"]),
              "", "## Archives decoded", "",
              _row(["file", "status", "layout", "toc entries", "blocks", "frames"]),
              _row(["---", "---", "---", "---:", "---:", "---:"])]
    for a in doc["archives"]:
        lines.append(_row([a["file"], a["status"], a.get("layout"), a.get("toc_entries"),
                           a.get("blocks"), a.get("frames")]))
    lines += ["", "## Not claimed", ""] + ["- " + t for t in doc["not_claimed"]]
    lines += ["", "## Not established", ""] + ["- " + t for t in doc["not_established"]]
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Output and CLI
# ---------------------------------------------------------------------------

def validate_out(out: Path, install: Path, runs: Sequence[Path]) -> Path:
    dst = out.resolve()
    if "data" not in [p.name for p in dst.parents] and dst.name != "data":
        raise Refusal("output folder must sit under a folder named data (git-ignored): %s" % out)
    for other in [install.resolve()] + [r.resolve() for r in runs]:
        if dst == other or other in dst.parents:
            raise Refusal("output folder must not be inside the install or a run folder")
    return dst


def resolve_install(arg: Optional[str]) -> Path:
    raw = arg or os.environ.get(ENV_INSTALL)
    if not raw:
        raise Refusal("no install folder: pass --install or set %s" % ENV_INSTALL)
    p = Path(raw)
    if not p.is_dir():
        raise Refusal("the install folder is not a folder")
    return p


def resolve_runs(root: Path, names: Optional[Sequence[str]]) -> List[Path]:
    if names:
        runs = [root / n for n in names]
    else:
        runs = sorted(p for p in root.iterdir() if (p / "events.json").is_file()) if root.is_dir() else []
    if not runs:
        raise Refusal("no event-probe run folder (events.json) under the runs root")
    for r in runs:
        if not (r / "events.json").is_file():
            raise Refusal("run folder %s has no events.json" % r.name)
    return runs


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance event picture vs operand match (T9.4).")
    ap.add_argument("--install", help="PoR POOLRAD folder (read only); or set %s" % ENV_INSTALL)
    ap.add_argument("--runs-root", default=str(DEFAULT_RUNS_ROOT), help="folder of event-probe run folders")
    ap.add_argument("--run", action="append", help="run folder name under --runs-root (repeatable)")
    ap.add_argument("--ecl", type=int, default=ECL_NUMBER, help="ECL archive number (default 2)")
    ap.add_argument("--block", type=int, default=BLOCK_ID, help="ECL block id (default 20)")
    ap.add_argument("--out", required=True, help="output folder (under data/)")
    args = ap.parse_args(argv)
    if args.ecl != ECL_NUMBER or args.block != BLOCK_ID:
        raise SystemExit("por_event_picture_match: error: only ECL2/20 is supported by the event table")
    try:
        install = resolve_install(args.install)
        runs = resolve_runs(Path(args.runs_root), args.run)
        out = validate_out(Path(args.out), install, runs)
        src = P.resolve_source(None, str(install), args.ecl)
        doc = run(install, runs, src.read_bytes(), src.name)
    except (Refusal, E.EclError, cw.Refusal, pp.Refusal) as exc:
        print("por_event_picture_match: error: %s" % exc, file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")
    print("wrote %s and %s (verdict %s, playable=false)" % (out / JSON_NAME, out / MD_NAME, doc["verdict"]["verdict"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
