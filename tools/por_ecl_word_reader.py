#!/usr/bin/env python3
"""Pool of Radiance ECL word reader (T3.15): read ECL words out of live RAM dumps.

Status: HYPOTHESIS. ``playable: false``, ``accepted: false``, ``runtime_verified: false``.

Question. The head of ECL1.DAX/18 compares ECL words that the notes could not place in guest memory:
0x4A34, 0x4A35, 0x4AE7 (class 0) and 0x6DD2 (class 1). docs/por-ecl-getter-decode.md (T3.14) decoded the
getter's non-DGROUP branch: each class reads a far pointer from DS, and the table entry at
``seg:(ptr + 2*w + C) mod 2^16`` is the word's value. Under the live DS 0x14A0 the pointer cells are at
linear 0x193D2 (class 0: offset word, then segment word at 0x193D4) and 0x193D6 / 0x193D8 (class 1).

What it does, per run folder with RAM dumps (events.json cell records, ``baseline`` = before, ``after``):
  1. Derives each requested word's access from the getter decoder itself (``tools/por_ecl_getter_decode.py``,
     imported): ``run_getter`` gives the class (0 or 1 for table reads; 4 with the DGROUP read for the
     control word 0xC04F). A word whose class is not 0 or 1, or whose table read is not one of the two
     documented pointer cells, is REFUSED and listed as such. The getter's self-check must pass first.
  2. Reads the far pointer (P, S) at the documented cells of each dump, computes the target
     ``(S << 4) + ((P + k) & 0xFFFF)`` (k is the decoder's displacement, already including 2*w and C), checks
     that the target lies inside the dump, and reads the little-endian word and the byte there.
  3. Control: the DGROUP path for word 0xC04F (linear DS*16 + 0x6AB1; the decoder's DS read at 0x840E) must
     reproduce the cell's plane-2 byte in the AFTER dump. The plane-2 byte is decoded from the install's GEO
     block with ``tools/por_event_var_finder.py`` (Plane2Source, the same decoder as tools/por_map.py). The
     control passes when >= 90 % of cells hit overall and >= 90 % of the cells of each plane-2 value (the
     finder's rule). A failed control means the DGROUP reading is not supported in that run, and the table
     readings from that run must be distrusted.
  4. Per word and phase, reports the distinct values across cells (constant or varying), the pointer
     constancy, and the value per plane-2 value. The BEFORE-dump and AFTER-dump words per plane-2 value are
     written as ``head_inputs`` for tools/por_ecl_head_predict.py (``--word``), when they are shared.

Addressing. Live DS is an input (``--ds``, default 0x14A0, from one documented capture). The dumps' own
party bytes at linear 0x1B4AD..0x1B4AF (x, y, facing) are checked against the events file's positions, which
is the evidence for the DS base (docs/por-ecl-var-refs.md).

Output (under ``--out``, which must be under data/; deterministic; no absolute paths; no timestamps):
  por_ecl_word_reader.json   schema openua.por-ecl-word-reader
  por_ecl_word_reader.md     the readings, the control, the constancy table and the refusals

Usage
  python tools/por_ecl_word_reader.py --install "PATH/TO/POOLRAD" --out data/work/por-ecl-word-reader

Exit codes
  0  written (refused words and a failed control are reported in the output, not as an exit error)
  2  named refusal: missing install or run folder, failed getter self-check, unsafe output folder, bad args
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
sys.path.insert(0, str(TOOLS))

import por_ecl_getter_decode as G  # noqa: E402  (the getter decoder: class, access, self-check)
import por_event_var_finder as F   # noqa: E402  (read_dump, Plane2Source: the plane-2 decode)
import por_map as pm               # noqa: E402  (PorMapError: the GEO decode's refusal)
from por_convert import PorSourceError, validate_output_dir  # noqa: E402

SCHEMA = "openua.por-ecl-word-reader"
SCHEMA_VERSION = 0
STATUS = "hypothesis"
TOOL = "tools/por_ecl_word_reader.py"
JSON_NAME = "por_ecl_word_reader.json"
MD_NAME = "por_ecl_word_reader.md"
DUMP_SIZE = 1048576
LIVE_DS = 0x14A0
DEFAULT_WORDS = (0x4A34, 0x4A35, 0x4AE7, 0x6DD2)
CONTROL_WORD = 0xC04F
CONTROL_LINEAR_DS = 0x6AB1          # DGROUP offset of ECL 0xC04F (docs/por-ecl-getter-decode.md, D6)
PARTY_DS_OFFSET = 0x6AAD            # party x, y, facing (docs/por-ecl-var-refs.md, step 1)
DEFAULT_RUNS = ("data/work/por-text/ev-geo1-18", "data/work/por-text/ev-oos-ceiling")
WINDOW = 256                        # bytes after a target counted for window_nonzero (a population check)
PASS_NUM, PASS_DEN = 9, 10          # the finder's pass rule: 90 %
MIN_DISTINCT = 3
# Documented pointer cells (DS offsets) for the two table classes (getter table, T3.14).
CLASS_CELLS = {0: (0x49D2, 0x49D4), 1: (0x49D6, 0x49D8)}
TABLE_CLASSES = (0, 1)
PHASES = ("before", "after")
LABEL = "HYPOTHESIS: values read from RAM dumps; the table and DGROUP readings are not runtime-verified."
NOT_CLAIMED = [
    "no identification of what the words mean: a value is a read, not a meaning",
    "no claim that the plane-2 byte is the event id, or that word 0xC04F is the plane-2 byte (the control decides "
    "only whether the DGROUP byte at 0x1B4B1 equals it in a given run)",
    "no class for a word the getter decoder does not place in class 0 or 1 (refused, listed)",
    "no head evaluation in this tool; the evaluator is tools/por_ecl_head_predict.py, fed by --word",
    "no runtime reachability, no accepted or playable text, no FRUA event mapping",
]

_DS_RE = re.compile(r"DS:0x([0-9a-fA-F]+)")


class ReaderRefusal(Exception):
    """A named refusal (exit 2)."""


# --------------------------------------------------------------------------
# Word access, derived from the getter decoder
# --------------------------------------------------------------------------

def _ds_cell(text: Optional[str]) -> Optional[int]:
    """The DS offset named by a decoder string such as ``DS:0x49d2`` or ``DS:0x49d2+0x268``."""
    if not isinstance(text, str):
        return None
    m = _DS_RE.search(text)
    return int(m.group(1), 16) if m else None


def derive_access(data: bytes, cache: dict, type_store: int, w: int) -> Dict[str, Any]:
    """How the getter reads ECL word ``w``, as the decoder runs it. Refuses what it cannot place."""
    res = G.run_getter(data, cache, w, type_store)
    word = "0x%04X" % w
    if res["status"] != "returned":
        return {"word": word, "status": "refused", "reason": "getter path %s: %s" % (res["status"], res["reason"])}
    cls = res["type_class"]
    if cls in TABLE_CLASSES:
        reads = [a for a in res["accesses"] if a["kind"] == "load" and a["insn"] != "les"
                 and a["offset_base"] is not None]
        if len(reads) != 1:
            return {"word": word, "status": "refused", "reason": "class %d: %d table reads (need 1)" % (cls, len(reads))}
        a = reads[0]
        base, seg = _ds_cell(a["offset_base"]), _ds_cell(a["segment"])
        if (base, seg) != CLASS_CELLS[cls]:
            return {"word": word, "status": "refused",
                    "reason": "class %d: far pointer cells %s/%s are not the documented %s"
                    % (cls, _hx(base), _hx(seg), tuple(_hx(c) for c in CLASS_CELLS[cls]))}
        return {"word": word, "status": "ok", "kind": "table", "class": cls, "pointer_offset_cell": base,
                "pointer_segment_cell": seg, "displacement": int(a["offset_const"]),
                "decoder_at": a["at"], "decoder_read": a["insn"], "reason": None}
    if cls == 4 and w >= 0xC04B:
        reads = [a for a in res["accesses"] if a["kind"] == "load" and a["segment"] == "DS"]
        hit = [a for a in reads if a["offset"] and int(a["offset"], 16) == CONTROL_LINEAR_DS + (w - CONTROL_WORD)]
        if len(hit) != 1:
            return {"word": word, "status": "refused", "reason": "class 4: no single DGROUP read for this word"}
        return {"word": word, "status": "ok", "kind": "dgroup", "class": 4,
                "ds_offset": int(hit[0]["offset"], 16), "decoder_at": hit[0]["at"], "reason": None}
    return {"word": word, "status": "refused",
            "reason": "class %s is not 0 or 1 (and not the DGROUP ladder): the getter reads no table for it" % cls}


# --------------------------------------------------------------------------
# Reading one dump
# --------------------------------------------------------------------------

def _u16(buf: bytes, lin: int) -> int:
    return buf[lin] | (buf[lin + 1] << 8)


def read_word(dump: bytes, ds: int, acc: Dict[str, Any]) -> Dict[str, Any]:
    """Read one derived word from one dump. The result is a plain dict (hex strings for addresses)."""
    if acc["kind"] == "dgroup":
        lin = (ds << 4) + acc["ds_offset"]
        inside = lin < len(dump)
        return {"linear": "0x%05X" % lin, "inside": inside, "value_byte": dump[lin] if inside else None,
                "value_word": None}
    cells = [(ds << 4) + acc["pointer_offset_cell"], (ds << 4) + acc["pointer_segment_cell"]]
    if max(cells) + 1 >= len(dump):
        return {"inside": False, "reason": "pointer cell outside the dump"}
    P, S = _u16(dump, cells[0]), _u16(dump, cells[1])
    off = (P + acc["displacement"]) & 0xFFFF          # the decoder's add/disp wrap in 16 bits
    raw = (S << 4) + off                              # the target linear address (before any wrap)
    off2 = (off + 1) & 0xFFFF                         # the second byte stays in the segment
    raw2 = (S << 4) + off2
    inside = raw2 < len(dump)
    row = {"pointer": {"offset": P, "segment": S, "offset_cell": "0x%05X" % cells[0],
                       "segment_cell": "0x%05X" % cells[1]},
           "target_offset": off, "target_linear": "0x%05X" % raw, "inside": inside,
           "value_word": None, "value_byte": None}
    if inside:
        row["value_byte"] = dump[raw]
        row["value_word"] = dump[raw] | (dump[raw2] << 8)
        # Is the table populated around the target, or is the zero reading an empty region?
        row["window_nonzero"] = sum(1 for x in dump[raw:raw + WINDOW] if x)
    else:
        row["reason"] = "target outside the dump (linear 0x%X, dump %d bytes)" % (raw, len(dump))
    return row


def party_check(dump: bytes, rec: dict, phase: str, ds: int) -> Optional[bool]:
    """Whether the dump's party bytes (x, y, facing) at DS:0x6AAD match the events record for this phase."""
    src = (rec.get("baseline") or {}) if phase == "before" else (rec.get("after") or {})
    pos = src.get("pos")
    if not isinstance(pos, dict):
        return None
    lin = (ds << 4) + PARTY_DS_OFFSET
    got = (dump[lin], dump[lin + 1], dump[lin + 2])
    return got == (pos.get("x"), pos.get("y"), pos.get("facing"))


# --------------------------------------------------------------------------
# Runs
# --------------------------------------------------------------------------

def _note_plane2(note: Any) -> Optional[int]:
    if isinstance(note, str):
        m = re.search(r"plane2=(\d+)", note)
        if m:
            return int(m.group(1))
    return None


def load_cells(run_dir: Path, plane2: F.Plane2Source) -> Tuple[List[dict], Dict[str, int], int]:
    """Eligible cells of one run: each with before and after dump bytes and the plane-2 byte."""
    if not run_dir.is_dir():
        raise ReaderRefusal("run folder not found: %s" % run_dir.name)
    ev = run_dir / "events.json"
    if not ev.is_file():
        raise ReaderRefusal("events.json not found in run folder %s" % run_dir.name)
    try:
        doc = json.loads(ev.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ReaderRefusal("events.json is not valid JSON in run folder %s" % run_dir.name)
    if not isinstance(doc, dict) or doc.get("schema") != F.EVENT_SCHEMA:
        raise ReaderRefusal("run folder %s is not an event-probe run" % run_dir.name)
    cells: List[dict] = []
    skips: Dict[str, int] = {}

    def skip(reason: str) -> None:
        skips[reason] = skips.get(reason, 0) + 1

    records = doc.get("records") or []
    for rec in records:
        if not isinstance(rec, dict):
            skip("record-not-object")
            continue
        if rec.get("status") != "ok":
            skip("status-%s" % (rec.get("status"),))
            continue
        try:
            before = F.read_dump(run_dir, (rec.get("baseline") or {}).get("ram"), DUMP_SIZE)
            after = F.read_dump(run_dir, (rec.get("after") or {}).get("ram"), DUMP_SIZE)
        except F.SkipCell as exc:
            skip(str(exc))
            continue
        try:
            v = plane2(rec)
        except (ValueError, OSError, pm.PorMapError):
            skip("plane2-unavailable")
            continue
        cells.append({"index": rec.get("index"), "block": rec.get("block"), "x": rec.get("x"), "y": rec.get("y"),
                      "plane2": v, "note_plane2": _note_plane2(rec.get("note")), "rec": rec,
                      "before": before, "after": after})
    return cells, skips, len(records)


def _hx(v: Optional[int]) -> Optional[str]:
    return None if v is None else "0x%04X" % v


def read_run(name: str, cells: List[dict], accs: List[Dict[str, Any]], ds: int) -> Dict[str, Any]:
    """Per-cell readings (``accs`` includes the control word when it is derivable) for one run."""
    out_cells = []
    for c in cells:
        row = {"index": c["index"], "block": c["block"], "x": c["x"], "y": c["y"], "plane2": c["plane2"],
               "note_plane2": c["note_plane2"],
               "note_agrees": None if c["note_plane2"] is None else c["note_plane2"] == c["plane2"],
               "party_matches_events": {ph: party_check(c[ph], c["rec"], ph, ds) for ph in PHASES},
               "readings": {}}
        for ph in PHASES:
            row["readings"][ph] = {a["word"]: read_word(c[ph], ds, a) for a in accs if a["status"] == "ok"}
        out_cells.append(row)
    return {"name": name, "cells": out_cells}


def control(run: dict, ctrl: Dict[str, Any], ds: int) -> Dict[str, Any]:
    """The DGROUP control: after[linear] must equal the plane-2 byte of the cell (finder's 90 % rule)."""
    rows = run["cells"]
    if not rows:
        return {"status": "not-run", "reason": "no eligible cells"}
    if ctrl.get("status") != "ok":
        return {"status": "not-run", "reason": "control word not derivable: " + ctrl.get("reason", "")}
    hits = {ph: 0 for ph in PHASES}
    per: Dict[int, Dict[str, int]] = {}
    for r in rows:
        v = r["plane2"]
        per.setdefault(v, {"cells": 0, "after_hits": 0, "before_hits": 0})
        per[v]["cells"] += 1
        for ph in PHASES:
            rd = r["readings"][ph][ctrl["word"]]
            if rd.get("value_byte") == v:
                hits[ph] += 1
                per[v][ph + "_hits"] += 1
    n = len(rows)
    distinct = len(per)
    after_vals = sorted({r["readings"]["after"][ctrl["word"]]["value_byte"] for r in rows})
    overall_ok = hits["after"] * PASS_DEN >= PASS_NUM * n
    per_ok = all(p["after_hits"] * PASS_DEN >= PASS_NUM * p["cells"] for p in per.values())
    if distinct < MIN_DISTINCT:
        status, reason = "insufficient-coverage", "%d distinct plane-2 values (need %d)" % (distinct, MIN_DISTINCT)
    elif overall_ok and per_ok:
        status, reason = "pass", "after[linear] equals the plane-2 byte in %d of %d cells, and in >= 90%% of each value" % (
            hits["after"], n)
    else:
        status, reason = "fail", ("after[linear] equals the plane-2 byte in %d of %d cells; the byte takes the value(s) %s "
                                  "across the cells" % (hits["after"], n, ", ".join("0x%02X" % x for x in after_vals)))
    return {"status": status, "reason": reason, "word": "0x%04X" % CONTROL_WORD,
            "linear": "0x%05X" % ((ds << 4) + CONTROL_LINEAR_DS), "cells": n,
            "hits_after": hits["after"], "hits_before": hits["before"],
            "hit_rate_after": round(hits["after"] / n, 4), "distinct_plane2": distinct,
            "after_byte_values": ["0x%02X" % x for x in after_vals],
            "per_value": {str(v): {"cells": p["cells"], "after_hits": p["after_hits"],
                                   "before_hits": p["before_hits"]} for v, p in sorted(per.items())}}


def constancy(run: dict, words: List[str], phases=PHASES) -> Dict[str, Any]:
    """Per word and phase: the distinct values across the cells, and whether they are constant."""
    out: Dict[str, Any] = {}
    for w in words:
        out[w] = {}
        for ph in phases:
            vals = {}
            ptr = set()
            tgt = set()
            win: List[Any] = []
            for r in run["cells"]:
                rd = r["readings"][ph].get(w)
                if rd is None:
                    continue
                vals.setdefault(rd.get("value_word") if rd.get("value_word") is not None else rd.get("value_byte"),
                                []).append(r["plane2"])
                if "pointer" in rd:
                    ptr.add((rd["pointer"]["offset"], rd["pointer"]["segment"]))
                    tgt.add(rd["target_linear"])
                    win.append(rd.get("window_nonzero"))
            out[w][ph] = {"cells": sum(len(v) for v in vals.values()),
                          "distinct_values": ["0x%04X" % k if k is not None else None for k in sorted(vals, key=lambda x: (x is None, x or 0))],
                          "constant": len(vals) == 1,
                          "pointer_pairs": ["0x%04X:0x%04X" % p for p in sorted(ptr)],
                          "targets": sorted(tgt),
                          "window_nonzero": sorted(set(x for x in win if x is not None))}
    return out


def head_inputs(run: dict, words: List[str]) -> Dict[str, Any]:
    """Per phase, the word values per plane-2 value (cells of one value must agree), and whether shared."""
    out: Dict[str, Any] = {}
    for ph in PHASES:
        per_v: Dict[int, Dict[str, set]] = {}
        for r in run["cells"]:
            for w in words:
                rd = r["readings"][ph].get(w)
                if rd is None or rd.get("value_word") is None:
                    continue
                per_v.setdefault(r["plane2"], {}).setdefault(w, set()).add(rd["value_word"])
        agree = all(len(s) == 1 for v in per_v.values() for s in v.values())
        vals = {}
        for v in sorted(per_v):
            vals[str(v)] = {w: sorted(s)[0] for w, s in sorted(per_v[v].items()) if len(s) == 1}
        shared = None
        if agree and vals:
            firsts = {json.dumps(x, sort_keys=True) for x in vals.values()}
            shared = {w: x for w, x in sorted(next(iter(vals.values())).items())} if len(firsts) == 1 else None
        out[ph] = {"per_value": vals, "agree_within_value": agree, "shared": shared,
                   "words": words}
    return out


# --------------------------------------------------------------------------
# Driver
# --------------------------------------------------------------------------

def run_reader(install: Path, run_dirs: List[Path], words: List[int], ds: int, out: Path) -> Dict[str, Any]:
    if not install.is_dir():
        raise ReaderRefusal("--install is not a folder")
    ovr = G.find_ovr(install)
    data = ovr.read_bytes()
    insns = G.decode_all(data)
    selfc = G.self_check(data, insns[G.GETTER_ENTRY])
    if not selfc["ok"]:
        raise ReaderRefusal("the getter decoder self-check failed; the access derivation is not trusted")
    type_store = G._getter_type_store(insns[G.GETTER_ENTRY])
    cache: dict = {}
    accs = [derive_access(data, cache, type_store, w) for w in words]
    ctrl = derive_access(data, cache, type_store, CONTROL_WORD)
    read_accs = accs + ([ctrl] if ctrl["status"] == "ok" else [])
    plane2 = F.Plane2Source(install)
    runs = []
    skips_all = {}
    for d in run_dirs:
        cells, skips, nrec = load_cells(d, plane2)
        rd = read_run(d.name, cells, read_accs, ds)
        rd["records"] = nrec
        rd["eligible"] = len(cells)
        rd["skips"] = skips
        rd["control"] = control(rd, ctrl, ds)
        word_names = ["0x%04X" % w for w in words]
        rd["constancy"] = constancy(rd, word_names)
        rd["control_constancy"] = constancy(rd, [ctrl["word"]]) if ctrl["status"] == "ok" else {}
        rd["head_inputs"] = head_inputs(rd, word_names)
        rd["party_check"] = {ph: {"matching": sum(1 for c in rd["cells"] if c["party_matches_events"][ph]),
                                  "cells": len(rd["cells"])} for ph in PHASES}
        runs.append(rd)
        for k, n in skips.items():
            skips_all[k] = skips_all.get(k, 0) + n
    refused = [a for a in accs if a["status"] != "ok"]
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS, "tool": TOOL,
        "playable": False, "accepted": False, "runtime_verified": False, "label": LABEL,
        "source": {"file": ovr.name, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data),
                   "self_check_ok": True},
        "ds": "0x%04X" % ds,
        "ds_evidence": "party bytes at linear 0x1B4AD..0x1B4AF match the events positions when the dump is read at "
                       "DS 0x14A0 (checked per run in party_check); the base is one documented live capture",
        "words": [a for a in accs],
        "refused_words": [a["word"] for a in refused],
        "control_access": ctrl,
        "runs": runs,
        "skips": skips_all,
        "not_claimed": NOT_CLAIMED,
    }


def _fmt_word(rd: Optional[dict]) -> str:
    if rd is None:
        return "-"
    if rd.get("value_word") is None and rd.get("value_byte") is None:
        return "no value (%s)" % rd.get("reason", "")
    return "0x%04X" % rd["value_word"] if rd.get("value_word") is not None else "byte 0x%02X" % rd["value_byte"]


def render_md(doc: Dict[str, Any]) -> str:
    L: List[str] = []
    a = L.append
    a("# Pool of Radiance ECL word reader (T3.15)")
    a("")
    a("Status: HYPOTHESIS. `playable: false`, `accepted: false`, `runtime_verified: false`. Read-only: RAM dumps and "
      "the install's GAME.OVR and GEO blocks.")
    a("")
    a("- source: `%s` (sha256 `%s`, %d bytes), getter self-check ok" % (doc["source"]["file"], doc["source"]["sha256"],
                                                                      doc["source"]["size"]))
    a("- live DS used: `%s` (%s)" % (doc["ds"], doc["ds_evidence"]))
    a("")
    a("## Word access (from the getter decoder)")
    a("")
    a("| word | status | class | pointer cells (offset, segment) | displacement | reason |")
    a("| --- | --- | ---: | --- | ---: | --- |")
    for w in doc["words"]:
        if w["status"] == "ok" and w["kind"] == "table":
            a("| %s | ok | %d | DS %s, DS %s | %s | decoder read at %s |" % (
                w["word"], w["class"], _hx(w["pointer_offset_cell"]), _hx(w["pointer_segment_cell"]),
                _hx(w["displacement"]), w["decoder_at"]))
        elif w["status"] == "ok":
            a("| %s | ok | %d | DS %s (DGROUP read) | - | decoder read at %s |" % (
                w["word"], w["class"], _hx(w["ds_offset"]), w["decoder_at"]))
        else:
            a("| %s | **refused** | - | - | - | %s |" % (w["word"], w["reason"]))
    a("")
    c0 = doc["control_access"]
    a("Control word %s: %s." % (c0["word"], ("DGROUP read at DS %s, decoder at %s" % (_hx(c0["ds_offset"]), c0["decoder_at"]))
                                 if c0["status"] == "ok" else "refused: " + c0.get("reason", "")))
    a("")
    for run in doc["runs"]:
        ctl = run["control"]
        a("## Run `%s`" % run["name"])
        a("")
        a("- records %d, eligible cells %d, skipped: %s" % (run["records"], run["eligible"],
          ", ".join("%s %d" % (k, v) for k, v in sorted(run["skips"].items())) or "none"))
        a("- party bytes match events (before / after): %d/%d, %d/%d" % (
            run["party_check"]["before"]["matching"], run["party_check"]["before"]["cells"],
            run["party_check"]["after"]["matching"], run["party_check"]["after"]["cells"]))
        a("- **control (DGROUP 0xC04F, after byte = plane-2 byte): %s.** %s. Hits after %d/%d (before %d/%d). "
          "Distinct plane-2 values: %d." % (ctl["status"].upper(), ctl.get("reason", ""), ctl.get("hits_after", 0),
                                          ctl.get("cells", 0), ctl.get("hits_before", 0), ctl.get("cells", 0),
                                          ctl.get("distinct_plane2", 0)))
        if ctl["status"] != "pass":
            a("- **The control did not pass in this run: the table readings below must be distrusted.**")
        a("")
        a("### Constancy across cells")
        a("")
        a("| word | phase | cells | distinct values | constant | pointer pairs (offset:segment) | targets (linear) | nonzero bytes in the %d-byte window at the target |" % WINDOW)
        a("| --- | --- | ---: | --- | --- | --- | --- | --- |")
        for w, phs in run["constancy"].items():
            for ph in PHASES:
                s = phs[ph]
                a("| %s | %s | %d | %s | %s | %s | %s | %s |" % (w, ph, s["cells"], ", ".join(x or "none" for x in s["distinct_values"]),
                  "yes" if s["constant"] else "no", ", ".join(s["pointer_pairs"]) or "-", ", ".join(s["targets"]) or "-",
                  ", ".join(str(x) for x in s["window_nonzero"]) or "-"))
        a("")
        a("### Per cell (value at the target, before / after)")
        a("")
        hdr = ["index", "plane-2"] + ["%s before" % w for w in run["constancy"]] + ["%s after" % w for w in run["constancy"]]
        a("| " + " | ".join(hdr) + " |")
        a("| " + " | ".join("---" for _ in hdr) + " |")
        for r in run["cells"]:
            row = [str(r["index"]), "%d" % r["plane2"]]
            row += [_fmt_word(r["readings"]["before"].get(w)) for w in run["constancy"]]
            row += [_fmt_word(r["readings"]["after"].get(w)) for w in run["constancy"]]
            a("| " + " | ".join(row) + " |")
        a("")
        hi = run["head_inputs"]
        for ph in PHASES:
            h = hi[ph]
            a("- head input, %s dump: values agree within each plane-2 value: %s; shared across values: %s" % (
                ph, "yes" if h["agree_within_value"] else "no",
                ("`" + ", ".join("%s=0x%04X" % (k, v) for k, v in h["shared"].items()) + "`") if h["shared"] else "no"))
        a("")
    a("## Not claimed")
    a("")
    for x in doc["not_claimed"]:
        a("- " + x)
    a("")
    return "\n".join(L) + "\n"


def write_outputs(doc: Dict[str, Any], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")


def _parse_word(text: str, what: str = "--word") -> int:
    try:
        v = int(text.strip(), 0)
    except ValueError:
        raise ReaderRefusal("%s expects hex (0x..) or decimal: %r" % (what, text))
    if not 0 <= v <= 0xFFFF:
        raise ReaderRefusal("%s is a 16-bit value: %r" % (what, text))
    return v


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance ECL word reader (T3.15; playable: false).")
    ap.add_argument("--install", required=True, help="PoR install folder (read only; GAME.OVR and GEO blocks)")
    ap.add_argument("--run", action="append", help="event-probe run folder (repeatable; default: ev-geo1-18 and "
                                                  "ev-oos-ceiling under data/work/por-text)")
    ap.add_argument("--word", action="append", help="ECL word to read (hex or decimal; repeatable; default "
                                                   "0x4A34 0x4A35 0x4AE7 0x6DD2)")
    ap.add_argument("--ds", default="0x%04X" % LIVE_DS, help="live DS segment (default 0x14A0)")
    ap.add_argument("--out", default="data/work/por-ecl-word-reader", help="output folder (under data/)")
    args = ap.parse_args(argv)
    try:
        install = Path(args.install)
        runs = [Path(p) if Path(p).is_absolute() else REPO / p for p in (args.run or DEFAULT_RUNS)]
        words = [_parse_word(w) for w in args.word] if args.word else list(DEFAULT_WORDS)
        ds = _parse_word(args.ds, "--ds")
        out = Path(args.out) if Path(args.out).is_absolute() else REPO / args.out
        guards = [install] + runs
        for folder in guards:
            out = validate_output_dir(folder, out)
        doc = run_reader(install, runs, words, ds, out)
    except (ReaderRefusal, PorSourceError, G.DecodeError, OSError, ValueError) as exc:
        print("por_ecl_word_reader: error: %s" % exc, file=sys.stderr)
        return 2
    write_outputs(doc, out)
    ctl = ", ".join("%s control %s" % (r["name"], r["control"]["status"]) for r in doc["runs"])
    print("wrote %s and %s (%s, playable=false); %s; refused words: %s" % (
        JSON_NAME, MD_NAME, STATUS, ctl, ", ".join(doc["refused_words"]) or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
