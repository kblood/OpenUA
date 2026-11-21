#!/usr/bin/env python3
"""Pool of Radiance: the bit layout of the plane-3 direction field, read from the bytes (static, read-only).

Scope. The writer GAME.OVR:0x167D4, the clearer 0x166CB and the reader 0x2EC47 (plus the reader's
gate helper 0x2ED72) each touch the plane-3 byte at ``[di+0x300]`` through ``es``. This probe
extracts, from the decoded listings (tools/por_loadpieces_handler.walk), which bit pair each
direction arm reads or writes, what value the writer stores, and how the reader's gate is shaped.
It then checks that the writer, the clearer and the reader agree on the layout.

What it does NOT do. It does not say what a field value means in play, does not say whether a
direction is passable, and does not identify the event that calls the writer or clearer. The
reader's return value 1 is also its default; this probe reports that default and the gate that
leads to it. It does not treat ``R == 1`` as "may pass".

Method (every row comes from the walk; nothing is hand-coded per address except the entry points):

  1. Frame. Callee arguments are read as ``[bp+6]`` (direction), ``[bp+8]`` (row) and ``[bp+10]``
     (column). The index of the plane byte is ``row*16 + col`` (the ``shl`` by 4, then ``add di``).
     Both are taken from the routine's own instructions, not assumed.
  2. Direction arms. Each ``cmp al,imm8`` starts an arm; the rows up to the next ``cmp al`` belong to
     that arm. Per arm the probe records the ``es`` plane load and store (disp, register), the ``and``
     and ``or`` immediates, the shift count, and the first frame store (the reader result, or the
     helper result).
  3. Layout per arm (E1). Writer/clearer: the cleared pair is ``~and & 0xFF`` and must be one 2-bit
     pair at an even position. Reader: ``and`` mask must equal ``0x03 << shift``. Gate helper: the
     mask is a nibble (``0xF0`` with shift 4, or ``0x0F`` with shift 0).
  4. Agreement. For each direction, the writer, clearer and reader must use the same pair and shift.
  5. Gates (E1). The compares on the frame bytes, with the jump that follows each.
  6. Callers (E1 producers, E2 slot). For each call site, the producers of the pushed words in the
     same basic block (a block ends at any non-sequential row). Slots are assigned from the last push
     backwards; a slot with no producer in the block is reported as unresolved, not guessed.
  7. Plane census. Decoded ``es`` plane accesses (``26 88/8A`` with ``[di]`` or ``[di+disp16]``) over
     every group walk (closure plus prologue sweep). Coverage is stated; it is not exhaustive.

Evidence classes: E1 = read from decoded bytes of the listed instruction; E2 = depends on a decoded
producer or a walk that is complete only in its own block; E4 = the reader identity carried from
tools/por_door_caller_probe.py (03D5:002F -> 0x2EC47), not re-proven here.

Read-only. Refuses unpinned GAME.OVR or START.EXE (no override) and refuses output outside data/work
or inside the install. GoldBox, CoK and COAB material is not used.

Usage:
    python tools/por_plane3_field_layout_probe.py --install data/work/por-geo-run/POOLRAD \
        -o data/work/por-plane3-field-layout-probe

Exit: 0 probe ran; 2 named refusal.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import por_farcall_resolve as fr  # noqa: E402
import por_loadpieces_handler as lh  # noqa: E402
import por_door_caller_probe as dcp  # noqa: E402  (pinned load and group cache only)

SCHEMA = "openua.por-plane3-field-layout-probe"
SCHEMA_VERSION = 1
STATUS = "static-probe-only"
TOOL = "tools/por_plane3_field_layout_probe.py"
REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_WORK = REPO_ROOT / "data" / "work"
DEFAULT_INSTALL = DATA_WORK / "por-geo-run" / "POOLRAD"
DEFAULT_OUT = DATA_WORK / "por-plane3-field-layout-probe"

WRITER = 0x167D4
CLEARER = 0x166CB
READER = 0x2EC47
GATE_HELPER = 0x2ED72
RANGE_HELPER = 0x2EC16
WRITER_SITES = (0x16B5C, 0x16B9A, 0x16C28, 0x16C66)
CLEARER_SITES = (0x17558, 0x17697)
READER_LITERAL = "03D5:002F"
DIRS = (0, 2, 4, 6)
PLANE_DISP = 0x300
PLANE_DISPS = (0x000, 0x100, 0x200, 0x300)
PAIR_SHIFT = {0x03: 0, 0x0C: 2, 0x30: 4, 0xC0: 6}     # field pair mask -> shift
NIBBLE_SHIFT = {0xF0: 4, 0x0F: 0}                     # gate nibble mask -> shift
MAX_BLOCK = 64


class Refusal(Exception):
    pass


def _inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _s8(v: int) -> int:
    return v - 256 if v >= 128 else v


def _bytes(row: dict) -> bytes:
    return bytes.fromhex(row["bytes"])


# ----------------------------------------------------------------------------- row classification

def _es_access(b: bytes) -> Optional[dict]:
    """``26 88 modrm`` (store) or ``26 8A modrm`` (load) with ``[di]`` or ``[di+disp16]``."""
    if len(b) < 3 or b[0] != 0x26 or b[1] not in (0x88, 0x8A):
        return None
    modrm = b[2]
    mod, reg, rm = modrm >> 6, (modrm >> 3) & 7, modrm & 7
    if rm != 5:
        return None
    if mod == 0 and len(b) == 3:
        disp = 0
    elif mod == 2 and len(b) == 5:
        disp = b[3] | (b[4] << 8)
    else:
        return None
    return {"ev": "es", "kind": "load" if b[1] == 0x8A else "store", "reg": reg, "disp": disp}


def classify(row: dict) -> Optional[dict]:
    """Map one decoded row to a small event, or None for rows the layout does not use."""
    b = _bytes(row)
    at = row["at"]
    if not b:
        return None
    if b[0] == 0x26:
        e = _es_access(b)
        if e:
            e.update(at=at)
        return e
    if len(b) == 2 and b[0] == 0x3C:
        return {"ev": "cmp_al", "imm": b[1], "at": at}
    if len(b) == 2 and b[0] == 0x24:
        return {"ev": "and", "imm": b[1], "at": at}
    if len(b) == 2 and b[0] == 0x0C:
        return {"ev": "or", "imm": b[1], "at": at}
    if len(b) == 2 and b[0] == 0xB1:
        return {"ev": "mov_cl", "imm": b[1], "at": at}
    if len(b) == 3 and b[0] == 0xB9:
        return {"ev": "mov_cx", "imm": b[1] | (b[2] << 8), "at": at}
    if b == bytes([0xD3, 0xE8]):
        return {"ev": "shr", "at": at}
    if len(b) == 3 and b[0] == 0x88 and b[1] == 0x46:
        return {"ev": "store_bp", "disp": _s8(b[2]), "at": at}
    if len(b) == 3 and b[0] == 0x8A and b[1] == 0x46:
        return {"ev": "load_bp", "disp": _s8(b[2]), "at": at}
    if len(b) == 4 and b[0] == 0xC6 and b[1] == 0x46:
        return {"ev": "const_bp", "disp": _s8(b[2]), "imm": b[3], "at": at}
    if len(b) == 4 and b[0] == 0x80 and b[1] == 0x7E:
        return {"ev": "cmp_bp", "disp": _s8(b[2]), "imm": b[3], "at": at}
    return None


def _arg_name(disp: int) -> str:
    return {6: "dir", 8: "row", 10: "col"}.get(disp, "bp%+d" % disp)


# ----------------------------------------------------------------------------- arms

def arms_of(rows: list[dict]) -> list[dict]:
    """Each ``cmp al,imm8`` starts an arm; its events run to the next ``cmp al``."""
    arms: list[dict] = []
    cur: Optional[dict] = None
    for r in rows:
        ev = classify(r)
        if ev is None:
            continue
        if ev["ev"] == "cmp_al":
            cur = {"dir": ev["imm"], "cmp_at": ev["at"], "events": []}
            arms.append(cur)
            continue
        if cur is not None:
            cur["events"].append(ev)
    return arms


def _shift_before(events: list[dict], idx: int) -> Optional[int]:
    counts = [e["imm"] for e in events[:idx] if e["ev"] in ("mov_cl", "mov_cx")]
    return counts[-1] if counts else None


def arm_facts(arm: dict, kind: str) -> dict:
    """Layout facts for one arm. kind: 'set' (writer), 'clear' (clearer), 'field' (reader), 'nibble' (gate)."""
    ev = arm["events"]
    loads = [e for e in ev if e.get("ev") == "es" and e["kind"] == "load"]
    stores = [e for e in ev if e.get("ev") == "es" and e["kind"] == "store"]
    ands = [e for e in ev if e["ev"] == "and"]
    ors = [e for e in ev if e["ev"] == "or"]
    frame = [e for e in ev if e["ev"] == "store_bp"]
    shr_idx = next((i for i, e in enumerate(ev) if e["ev"] == "shr"), None)
    shift = _shift_before(ev, shr_idx) if shr_idx is not None else 0
    out = {"dir": arm["dir"], "cmp_at": "0x%05X" % arm["cmp_at"],
           "es_loads": [e["disp"] for e in loads], "es_stores": [{"disp": e["disp"], "reg": e["reg"]} for e in stores],
           "and": [e["imm"] for e in ands], "or": [e["imm"] for e in ors],
           "shift": shift, "frame_store": frame[0]["disp"] if frame else None,
           "problems": []}
    p = out["problems"]
    if shr_idx is not None and shift is None:
        p.append("shr without a preceding count")
    if len(loads) != 1:
        p.append("expected one es plane load, found %d" % len(loads))
    if len(ands) != 1:
        p.append("expected one and, found %d" % len(ands))
    if p:
        out["ok"] = False
        return out
    mask = ands[0]["imm"]
    disp = loads[0]["disp"]
    out["plane_disp"] = disp
    if kind in ("set", "clear"):
        if len(stores) != 1 or stores[0]["disp"] != disp or stores[0]["reg"] != 3:
            p.append("expected one es store of BL back to the loaded plane byte")
        if len(ors) > 1:
            p.append("more than one or")
        if disp != PLANE_DISP:
            p.append("plane byte is not plane 3 (+0x300)")
        pair = (~mask) & 0xFF
        if pair not in PAIR_SHIFT:
            p.append("cleared bits 0x%02X are not an aligned 2-bit pair" % pair)
        else:
            s = PAIR_SHIFT[pair]
            out["pair_mask"], out["pair_shift"] = pair, s
            val = ors[0]["imm"] if ors else 0
            if val & ~pair & 0xFF:
                p.append("or 0x%02X sets bits outside the pair" % val)
            out["value"] = (val & pair) >> s
        if kind == "clear" and ors:
            p.append("clearer has an or")
    elif kind == "field":
        if stores:
            p.append("reader arm has an es store")
        if out["frame_store"] != -2:
            p.append("reader result is not stored to [bp-2]")
        if mask != (0x03 << shift) or shift not in PAIR_SHIFT.values():
            p.append("reader mask 0x%02X is not 0x03 << %d" % (mask, shift))
        else:
            out["pair_mask"], out["pair_shift"] = mask, shift
    elif kind == "nibble":
        if disp not in (0x000, 0x100):
            p.append("gate reads plane %s, not plane 0 or 1" % hex(disp))
        if out["frame_store"] != -1:
            p.append("gate result is not stored to [bp-1]")
        if mask not in NIBBLE_SHIFT or NIBBLE_SHIFT[mask] != shift:
            p.append("gate mask 0x%02X does not match shift %d" % (mask, shift))
        else:
            out["nibble_mask"], out["nibble_shift"] = mask, shift
    out["ok"] = not p
    return out


# ----------------------------------------------------------------------------- routine facts

def routine(ovr: bytes, entry: int, kind: str) -> dict:
    w = lh.walk(ovr, entry)
    rows = w["listing"]
    arms = arms_of(rows)
    facts = [arm_facts(a, kind) for a in arms]
    dirs = [f["dir"] for f in facts]
    gates = []
    for i, r in enumerate(rows):
        ev = classify(r)
        if ev and ev["ev"] == "cmp_bp":
            nxt = rows[i + 1]["text"] if i + 1 < len(rows) else ""
            gates.append({"at": "0x%05X" % r["at"], "arg": _arg_name(ev["disp"]), "imm": ev["imm"], "next": nxt})
    calls = []
    for i, r in enumerate(rows):
        if r["text"].startswith("call 0x"):
            nxt = [x["bytes"] for x in rows[i + 1:i + 3]]          # raw bytes: the text form varies
            calls.append({"at": "0x%05X" % r["at"], "text": r["text"], "next_bytes": nxt})
    defaults = [{"at": "0x%05X" % ev["at"], "disp": ev["disp"], "imm": ev["imm"]}
                for ev in (classify(r) for r in rows) if ev and ev["ev"] == "const_bp"]
    return {"entry": "0x%05X" % entry, "complete": w["complete"], "instruction_count": w["instruction_count"],
            "returns": [r["kind"] for r in w["returns"]], "arms": facts,
            "dirs": dirs, "index": index_expr(rows), "gates": gates, "calls": calls,
            "const_bp": defaults, "rows": rows}


def index_expr(rows: list[dict]) -> dict:
    """Which frame byte is the row and which is the column of the plane index, from the instructions
    before the first plane access: ``mov dx,ax`` follows the column load, ``shl ax,cl`` the row load."""
    first = next((i for i, r in enumerate(rows) if _es_access(_bytes(r))), None)
    if first is None:
        return {"ok": False, "why": "no plane access"}
    before = rows[max(0, first - 16):first]
    col = row = None
    last_load = None
    for r in before:
        b = _bytes(r)
        if len(b) == 3 and b[0] == 0x8A and b[1] == 0x46:
            last_load = _s8(b[2])
        elif b == bytes([0x8B, 0xD0]) and last_load is not None:
            col = last_load
        elif b == bytes([0xD3, 0xE0]) and last_load is not None:
            row = last_load
    if col is None or row is None:
        return {"ok": False, "why": "index pattern not found"}
    return {"ok": row != col, "row": "bp%+d" % row, "col": "bp%+d" % col, "scale": 16}


def _table(writer: dict, clearer: dict, reader: dict, gate: dict) -> dict:
    """Direction -> layout, with agreement across the four routines."""
    rows = {}
    for d in DIRS:
        w = next((a for a in writer["arms"] if a["dir"] == d), None)
        c = next((a for a in clearer["arms"] if a["dir"] == d), None)
        r = next((a for a in reader["arms"] if a["dir"] == d), None)
        g = next((a for a in gate["arms"] if a["dir"] == d), None)
        ent = {"writer": w, "clearer": c, "reader": r, "gate": g}
        ok = all(x is not None and x["ok"] for x in (w, c, r, g))
        if ok:
            ent["agree"] = (w["pair_mask"] == c["pair_mask"] == r["pair_mask"]
                            and w["pair_shift"] == c["pair_shift"] == r["pair_shift"])
            ent["pair_mask"] = w["pair_mask"]
            ent["pair_shift"] = w["pair_shift"]
            ent["plane_disp"] = w["plane_disp"]
            ent["gate_plane_disp"] = g["plane_disp"]
            ent["gate_nibble_mask"] = g["nibble_mask"]
            ent["gate_nibble_shift"] = g["nibble_shift"]
        else:
            ent["agree"] = False
        rows[d] = ent
    return rows


def callers(index: dict, sites: tuple, target: int) -> list[dict]:
    """For each call site: the pushed words in its block, producers, and the slot assignment.

    ``index`` maps a decoded instruction start to (walk, position in its listing); it is built once
    from every group walk, so a site is found in whichever walk decoded it."""
    out = []
    for site in sites:
        if site not in index:
            out.append({"site": "0x%05X" % site, "found": False})
            continue
        w, i = index[site][:2]
        fn_entry = w["entry"]
        rows = w["listing"]
        call = rows[i]
        if call["text"] != "call 0x%x" % target and not call["text"].startswith("call 0x%05x" % target):
            out.append({"site": "0x%05X" % site, "found": True, "target_ok": False, "text": call["text"]})
            continue
        # block: rows before the call, back to the first non-sequential row (exclusive)
        j = i - 1
        while j >= 0 and i - j <= MAX_BLOCK and rows[j]["flow"] == "seq":
            j -= 1
        block = rows[j + 1:i]
        pushes = []
        for k, r in enumerate(block):
            if _bytes(r) == b"\x50":
                producer = None
                for q in range(k - 1, -1, -1):
                    if _bytes(block[q]) in (b"\x98",) or block[q]["text"] == "push cs":
                        continue
                    producer = block[q]
                    break
                pushes.append({"at": "0x%05X" % r["at"], "producer": _producer(producer)})
        slots = {"bp+6": None, "bp+8": None, "bp+10": None}
        names = ["bp+10", "bp+8", "bp+6"]          # first push = highest frame slot
        take = pushes[-3:]
        for name, p in zip(reversed(names), reversed(take)):
            slots[name] = p
        out.append({"site": "0x%05X" % site, "fn": "0x%05X" % fn_entry, "found": True, "target_ok": True,
                    "pushes_in_block": len(pushes), "slots": {k: (v if v else {"kind": "unresolved"})
                                                                for k, v in slots.items()},
                    "block": [{"at": "0x%05X" % r["at"], "bytes": r["bytes"], "text": r["text"]} for r in block]})
    return out


def _producer(r: Optional[dict]) -> dict:
    if r is None:
        return {"kind": "unresolved"}
    b = _bytes(r)
    if len(b) == 3 and b[0] == 0xA0:
        return {"kind": "ds", "addr": "0x%04X" % (b[1] | (b[2] << 8)), "text": r["text"]}
    if len(b) == 3 and b[0] == 0x8A and b[1] == 0x46:
        return {"kind": "bp", "disp": _s8(b[2]), "text": r["text"]}
    if len(b) == 2 and b[0] == 0xB0:
        return {"kind": "imm", "imm": b[1], "text": r["text"]}
    return {"kind": "expr", "text": r["text"]}


def group_index(ovr: bytes, start: bytes) -> tuple[dict, dict]:
    """One pass over every group walk (closure plus prologue sweep).

    Returns (index, groups_walked): ``index`` maps each decoded instruction start to (walk, position);
    the first walk that decodes an address owns it. Walks are read from the same cache the other
    group probes use (tools/por_door_caller_probe.GroupCache), so no walk is decoded twice."""
    scan = fr.scan_all(start, ovr)
    allg = scan["groups"] + scan["partial_groups"]
    cache = dcp.GroupCache(ovr)
    index: dict[int, tuple] = {}
    walked = {}
    for g in allg:
        gw = cache.get(g)
        walks = list(gw.reached.values()) + list(gw.swept.values())
        walked["0x%05X" % g["fileofs"]] = len(walks)
        for w in walks:
            for i, r in enumerate(w["listing"]):
                index.setdefault(r["at"], (w, i, g))
    return index, walked


def plane_census(index: dict, walked: dict) -> dict:
    """Decoded ``es`` plane accesses over the group walks (closure plus prologue sweep)."""
    counts: dict[str, int] = {}
    plane3: list[dict] = []
    for at in sorted(index):
        w, i, g = index[at]
        r = w["listing"][i]
        e = _es_access(_bytes(r))
        if not e:
            continue
        if e["disp"] in PLANE_DISPS:
            key = "%s:0x%03X" % (e["kind"], e["disp"])
        else:
            key = "%s:other" % e["kind"]          # es [di+disp] with a non-plane offset: not a plane byte
        counts[key] = counts.get(key, 0) + 1
        if e["disp"] == PLANE_DISP:
            plane3.append({"site": "0x%05X" % at, "fn": "0x%05X" % w["entry"],
                           "group": "0x%05X" % g["fileofs"], "kind": e["kind"],
                           "reg": ["AL", "CL", "DL", "BL"][e["reg"]], "text": r["text"]})
    return {"scope": "decoded walks (closure plus prologue sweep) of every group; not exhaustive",
            "walks_per_group": walked, "instructions_checked": len(index),
            "counts_by_kind_and_disp": dict(sorted(counts.items())), "plane3_sites": plane3}


# ----------------------------------------------------------------------------- probe

def probe(install: Path) -> dict:
    ovr, start, pins = dcp.load_pinned(install)
    writer = routine(ovr, WRITER, "set")
    clearer = routine(ovr, CLEARER, "clear")
    reader = routine(ovr, READER, "field")
    gate = routine(ovr, GATE_HELPER, "nibble")
    rng = lh.walk(ovr, RANGE_HELPER)
    table = _table(writer, clearer, reader, gate)
    index, walked = group_index(ovr, start)
    plane_doc = plane_census(index, walked)
    w_callers = callers(index, WRITER_SITES, WRITER)
    c_callers = callers(index, CLEARER_SITES, CLEARER)

    def strip(x: dict) -> dict:
        return {k: v for k, v in x.items() if k != "rows"}

    want = sorted(DIRS)
    cw_ok = all(a["ok"] for a in writer["arms"]) and sorted(writer["dirs"]) == want
    cc_ok = all(a["ok"] for a in clearer["arms"]) and sorted(clearer["dirs"]) == want
    rd_ok = all(a["ok"] for a in reader["arms"]) and sorted(reader["dirs"]) == want
    gt_ok = all(a["ok"] for a in gate["arms"]) and sorted(gate["dirs"]) == want
    agree = all(table[d]["agree"] for d in DIRS)
    # the reader's default is [bp-2] = imm (E1); the reader calls the range helper, then the gate
    rd_default = [c for c in reader["const_bp"] if c["disp"] == -2]
    rd_chain_ok = (len(reader["calls"]) == 2
                   and reader["calls"][0]["text"] == "call 0x%x" % RANGE_HELPER
                   and reader["calls"][0]["next_bytes"][0] == "08c0"
                   and reader["calls"][1]["text"] == "call 0x%x" % GATE_HELPER
                   and reader["calls"][1]["next_bytes"][0] == "08c0")
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS, "tool": TOOL,
        "pins": pins,
        "identity": {"reader_entry": "0x%05X" % READER, "literal": READER_LITERAL,
                     "evidence": "E4", "note": "carried from por_door_caller_probe M1; not re-proven here"},
        "routines": {"writer": strip(writer), "clearer": strip(clearer), "reader": strip(reader),
                     "gate_helper": strip(gate),
                     "range_helper": {"entry": "0x%05X" % RANGE_HELPER, "complete": rng["complete"],
                                      "returns": [r["kind"] for r in rng["returns"]]}},
        "layout_by_dir": {str(d): {k: v for k, v in table[d].items()} for d in DIRS},
        "checks": {"writer_dirs_ok": cw_ok, "clearer_dirs_ok": cc_ok, "reader_dirs_ok": rd_ok,
                   "gate_dirs_ok": gt_ok, "writer_clearer_reader_gate_agree": agree,
                   "reader_call_chain_ok": rd_chain_ok,
                   "reader_default_one": len(rd_default) == 1 and rd_default[0]["imm"] == 1,
                   "reader_default_at": rd_default[0]["at"] if rd_default else None,
                   "plane3_stores_only_in_group_0x166CB": _plane3_store_groups(plane_doc) == ["0x166CB"]},
        "callers": {"writer": w_callers, "clearer": c_callers},
        "plane_census": plane_doc,
    }


def _plane3_store_groups(plane_doc: dict) -> list[str]:
    return sorted({s["group"] for s in plane_doc["plane3_sites"] if s["kind"] == "store"})


def render_report(doc: dict) -> str:
    L = ["# PoR plane-3 field layout (static, observe-only)", "",
         "Status: `%s`. Identity of the reader: %s (%s)." % (doc["status"], doc["identity"]["literal"],
                                                           doc["identity"]["evidence"]), ""]
    L += ["## Layout by direction (E1)", "",
          "| dir | pair mask | shift | writer value | writer arm | clearer arm | reader arm | gate plane/nibble | agree |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for d in DIRS:
        e = doc["layout_by_dir"][str(d)]
        w, c, r, g = e["writer"], e["clearer"], e["reader"], e["gate"]
        if w and c and r and g and w["ok"] and c["ok"] and r["ok"] and g["ok"]:
            L.append("| %d | 0x%02X | %d | %d | ok | ok | ok | plane %s / 0x%02X | %s |" % (
                d, e["pair_mask"], e["pair_shift"], w["value"], hex(e["gate_plane_disp"]),
                e["gate_nibble_mask"], e["agree"]))
        else:
            L.append("| %d | - | - | - | %s | %s | %s | %s | False |" % (
                d, bool(w and w["ok"]), bool(c and c["ok"]), bool(r and r["ok"]), bool(g and g["ok"])))
    ch = doc["checks"]
    L += ["", "## Checks", ""] + ["- `%s`: %s" % (k, v) for k, v in ch.items()]
    L += ["", "## Reader gate and default (E1)", "",
          "- The reader's first gate is `%s` (range helper `0x2EC16`, both frame bytes in 0..15)." % (
              "0x%05X" % RANGE_HELPER),
          "- Gate helper `0x2ED72` (planes 0/1 nibble) returns the nibble for dirs 0/2/4/6. Zero returns the default 1.",
          "- Default: `[bp-2] = 1` stored at %s (`c6 46 fe 01`). A direction outside 0/2/4/6 leaves it at 1." % (
              doc["checks"]["reader_default_at"]),
          "- So `R == 1` can come from a zero gate, a field value of 1, or an unlisted direction. It is not passability.",
          "", "## Callers (E1 producers, E2 slot assignment)", ""]
    for name in ("writer", "clearer"):
        for c in doc["callers"][name]:
            if not c.get("found"):
                L.append("- %s `%s`: not found in any walk" % (name, c["site"]))
                continue
            L.append("- %s `%s` in `%s`: %s, %s, %s" % (name, c["site"], c.get("fn", "?"),
                                                       _fmt_slot(c, "bp+6"), _fmt_slot(c, "bp+8"), _fmt_slot(c, "bp+10")))
    pc = doc["plane_census"]
    L += ["", "## Plane census (decoded, group walks)", "", "- %s" % pc["scope"],
          "- counts: %s" % json.dumps(pc["counts_by_kind_and_disp"]),
          "- plane-3 sites: %d" % len(pc["plane3_sites"]), ""]
    L += ["## Limits", "",
          "- Static decode only. Nothing shows a call ran or what a value meant in play.",
          "- The meaning of value 1 (written) and of values 2/3 (never written here) is not established.",
          "- Callers of the writer/clearer outside the decoded groups are not enumerated.",
          "- The range helper and the far routines it calls are not analysed beyond their return shape.",
          ""]
    return "\n".join(L)


def _fmt_slot(call: dict, name: str) -> str:
    slot = (call.get("slots") or {}).get(name) or {}
    pr = (slot.get("producer") or {}) if "producer" in slot else {}
    if not pr:
        return "%s=unresolved" % name
    if pr["kind"] == "ds":
        return "%s=DS:%s" % (name, pr["addr"])
    if pr["kind"] == "bp":
        return "%s=frame[bp%+d]" % (name, pr["disp"])
    if pr["kind"] == "imm":
        return "%s=imm 0x%02X" % (name, pr["imm"])
    return "%s=computed (%s)" % (name, pr["text"])


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    slim = json.loads(json.dumps(doc, default=str))
    (out / "por_plane3_field_layout_probe.json").write_text(json.dumps(slim, indent=2, sort_keys=True), encoding="utf-8")
    (out / "por_plane3_field_layout_probe_report.md").write_text(render_report(doc), encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Observe-only: the bit layout of the PoR plane-3 direction field.")
    ap.add_argument("--install", type=Path, default=DEFAULT_INSTALL, help="folder with the pinned GAME.OVR and START.EXE")
    ap.add_argument("-o", "--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    if not _inside(args.out, DATA_WORK):
        print("refused: output must be under data/work", file=sys.stderr)
        return 2
    if _inside(args.out, args.install):
        print("refused: output inside the install", file=sys.stderr)
        return 2
    try:
        doc = probe(args.install)
    except (Refusal, dcp.Refusal, FileNotFoundError) as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    write_outputs(doc, args.out)
    print("wrote %s" % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
