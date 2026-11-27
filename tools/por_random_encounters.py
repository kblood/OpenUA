#!/usr/bin/env python3
"""Pool of Radiance random encounters (T12.23; playable: false).

Static locator for the code that prints the random-encounter openings ("YOU HAVE SURPRISED A PARTY
OF ..." and the others) in the ECL blocks. Read only: the install is hashed before and after the run,
and nothing is emulated, patched or written under it.

What it does
  * Decodes every ECL block (ECL1..ECL8, 29 blocks) with tools/por_ecl.py (spec-menus framing) and
    walks it with tools/por_ecl_cell_dispatch.py Program (targets, flow, decoded strings).
  * Finds, per block: the four opener strings, the three kind names ("KOBOLDS.", "GOBLINS.", "ORCS.")
    as SAVE strings, the ENCOUNTER_MENU sites, a name dispatch (an ON_GOTO/ON_GOSUB whose entries are
    SAVEs of the kind names), a RANDOM whose variable is that dispatch's selector, and the GETTABLE
    sites indexed by the kind. A block has the "same shape" when all of these are present.
  * For ECL2 block 20 (GEO2 block 20, FRUA area 10): finds the cell-entry search loop (header slot 1
    reads the plane-2 word 0xC04F with literal 0x7F), the k = 0 handler it reaches, the path from that
    handler to the kind roll, the gates on that path, the GETTABLE tables, and the roll arithmetic.
  * Joins the table values, read as monster ids, to the MON archive names of the same area, then to the
    FRUA stock names (exact normalised match only, as tools/por_monster_area_map.py; unmatched stays
    unmatched; suggestions are never applied).
  * Reads the plane-2 census of GEO2 block 20 for the cells whose low 7 bits are 0 (FRUA area 10).
  * Writes por_random_encounters.json, por_random_encounters.md and manifest.json (a proposal for FRUA
    area 10, every field labelled observed, static or hypothesis). No design is modified.

Pre-stated readings (the code is static; each is a hypothesis unless the note says otherwise)
  H-IF   IF_* runs the NEXT instruction when its condition holds and skips it when it fails. Supported
         by the cell-entry search loop of ECL2/20 (the IF_EQ/GOTO pair that exits the loop on a match).
  H-CMP  COMPARE a, b followed by IF_op tests "a op b". Supported by the loop's bound check
         (COMPARE [9800], 20; IF_GT -> EXIT), which only lets the loop reach entries 1..20 under this
         reading. The same convention is assumed for IF_LE.
  H-RND  RANDOM n yields 0..n. The inclusive reading and the exclusive reading (0..n-1) are both
         reported where the odds depend on it. The inclusive one matches the ON_GOTO entry counts: n+1
         entries follow RANDOM n at three sites of ECL2/20.
  H-TAB  A GETTABLE table is one byte per kind, three kinds, tables packed three bytes apart. The byte
         values are then read as monster ids (a candidate role, checked by the dest-use scan).

Usage:
    python tools/por_random_encounters.py --install "PATH/TO/POOLRAD" --frua "PATH/TO/UA" -o data/work/por-random-encounters
    (or set OPENUA_POR_INSTALL and OPENUA_FRUA_DOS). The output folder is refused inside the install;
    inside the repository it must be under data/. Output files hold retail text and stay git-ignored.

Exit codes: 0 success, 2 named refusal (bad input, unsafe output location, shape not found).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import deque
from fractions import Fraction
from pathlib import Path
from typing import Optional

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import por_ecl as pe  # noqa: E402
import por_ecl_cell_dispatch as cd  # noqa: E402
import por_monster_area_map as mam  # noqa: E402
import por_plane2_census as p2c  # noqa: E402


TOOL = "tools/por_random_encounters.py"
SCHEMA = "openua.por-random-encounters"
VERSION = 1
STATUS = "static-locator"
REPO_ROOT = pe.REPO_ROOT
DATA_DIR = pe.DATA_DIR
DEFAULT_OUT = DATA_DIR / "work" / "por-random-encounters"
ENV_INSTALL = "OPENUA_POR_INSTALL"
ENV_FRUA = "OPENUA_FRUA_DOS"
AREAS = tuple(range(1, 9))
VBASE = pe.POR_VBASE
OUT_NAMES = ("por_random_encounters.json", "por_random_encounters.md", "manifest.json")

# Opcodes (names from tools/por_ecl.py OPCODES; the names are the decoder's, unverified).
OP_EXIT, OP_GOTO, OP_GOSUB, OP_COMPARE, OP_ADD, OP_RANDOM, OP_SAVE = 0x00, 0x01, 0x02, 0x03, 0x04, 0x08, 0x09
OP_LOAD_MONSTER, OP_SETUP_MONSTER = 0x0B, 0x0C
OP_PRINT, OP_PRINTCLEAR, OP_RETURN = 0x11, 0x12, 0x13
OP_ENCOUNTER_MENU, OP_GETTABLE, OP_AND = 0x29, 0x2A, 0x2F
OP_ON_GOTO, OP_ON_GOSUB = 0x25, 0x26
OP_IF_EQ, OP_IF_LE = 0x16, 0x1A
IF_OPS = frozenset(range(0x16, 0x1C))
IF_NAMES = {0x16: "IF_EQ", 0x17: "IF_NE", 0x18: "IF_LT", 0x19: "IF_GT", 0x1A: "IF_LE", 0x1B: "IF_GE"}
ON_OPS = frozenset({OP_ON_GOTO, OP_ON_GOSUB})
# Instructions that read their operands and do not write a variable (for the dest-use scan).
READ_ONLY = frozenset({OP_EXIT, OP_GOTO, OP_GOSUB, OP_RETURN, OP_PRINT, OP_PRINTCLEAR, OP_COMPARE,
                       OP_ON_GOTO, OP_ON_GOSUB} | set(IF_OPS))

# Search keys. Text is matched after whitespace normalisation, exactly.
OPENERS = (
	"YOU ARE BEING APPROACHED BY SOME ANGRY",
	"YOU BUMP INTO SOME",
	"YOU SPY A GROUP OF SEEDY-LOOKING",
	"YOU HAVE SURPRISED A PARTY OF",
)
PLANE2_KEY = 0xC04F          # word read by the cell-entry AND (ECL1/18 and ECL2/20 alike)
PLANE2_MASK = 0x7F           # literal of that AND
THRESHOLD_EXCEEDS = 12       # the roll continues when the sum is above this (H-CMP, IF_LE -> EXIT)

# ECL2 block 20 roll site, by offset. Every operand is checked before a number is used.
ROLL_SITE = {
	"random": 0x023C, "random_max": 0x0D, "random_dest": 0x980F,
	"bonus": (
		{"compare": 0x0242, "if": 0x0248, "add": 0x0249, "var": 0x6DCA, "value": 0x01, "add_value": 0x04},
		{"compare": 0x0252, "if": 0x0258, "add": 0x0259, "var": 0x4A0B, "value": 0xFF, "add_value": 0x05},
	),
	"threshold": {"compare": 0x0262, "var": 0x980F, "value": 0x0C, "if": 0x0268, "exit": 0x0269},
}
ROLL_BLOCK = ("ECL2.DAX", 20)
# FRUA area for each PoR GEO block (docs/por-game-module.md: GEO2/20 is FRUA area 10).
FRUA_AREA_OF = {("GEO2.DAX", 20): 10}

FRUA_MECHANISMS = (
	{"id": "combat-type-33", "file": "tools/geo.py", "line": 287, "expect": "def combat(self, idx):",
	 "what": "combat event (type 1 fixed, 33 random pick); decoder reads up to six (count, monster id) slots"},
	{"id": "combat-set", "file": "tools/geo.py", "line": 316, "expect": "if len(groups) > 6:",
	 "what": "set_combat: at most six groups; count 1..31, monster id 1..255"},
	{"id": "cond-percent", "file": "src/engine/boot.c", "line": 4366,
	 "expect": "case 5:  if (jt485(100) <= ev[2]) result = 1; break;",
	 "what": "condition type 5 is a percent roll, true when a 0..99 roll is at most the parameter"},
	{"id": "once-only", "file": "src/engine/boot.c", "line": 4352, "expect": "if ((ev[1] & 0x01) && l42c2(idx))",
	 "what": "gate C: once-only events that already fired are invalid"},
	{"id": "event-gate", "file": "src/engine/boot.c", "line": 4329, "expect": "static short l694e(short idx, short flag2)",
	 "what": "l694e, the event-valid gate and condition evaluator, run on each dispatch"},
	{"id": "combat-case", "file": "src/engine/boot.c", "line": 4844, "expect": "case 33: l159a(ev, 1); break;",
	 "what": "event type 33 enters the combat handler with the interactive picker"},
	{"id": "combat-pick", "file": "src/engine/boot.c", "line": 53606, "expect": "unsigned char  chosen = sel[jt485(nsel)];",
	 "what": "type 33 picks one of the valid slots (count and id non-zero) uniformly with jt485"},
	{"id": "step-special", "file": "src/engine/boot.c", "line": 18266, "expect": "special = jt201((short)(signed char)g_a5_byte(-12288),",
	 "what": "on landing on a cell, the cell's special byte (event index + 1) is read"},
	{"id": "step-dispatch", "file": "src/engine/boot.c", "line": 18434, "expect": "l709e(special);",
	 "what": "the production (non-FRUA_EVFRAME) branch dispatches the cell's event on each landing"},
	{"id": "rest-roll", "file": "src/engine/boot.c", "line": 78842, "expect": "if (z[49] >= 128) {",
	 "what": "rest-zone random encounter roll (l0e3e): per zone, per rest period; not a walking encounter"},
	{"id": "rest-caller", "file": "src/engine/boot.c", "line": 79163, "expect": "if (l0e3e((short)zone) != 0) {",
	 "what": "the roll is called from the rest loop only (5-minute ticks while resting)"},
	{"id": "geo-cell-layout", "file": "docs/geo-format.md", "line": 114,
	 "expect": "| 4 | **special** = event index + 1 into ENCR",
	 "what": "MAP cell byte 4 selects an ENCR event (0 = none); ENCR holds 100 events of 20 bytes"},
	{"id": "geo-condition-types", "file": "docs/geo-format.md", "line": 150,
	 "expect": "| 5 | a percent roll",
	 "what": "docs: condition type 5 is a percent roll (the same as the engine's case 5)"},
)


class Refuse(Exception):
	"""A named refusal: bad input, unsafe output location, or a shape that is not there."""


# ---------------------------------------------------------------------------
# Small operand helpers (operands are the dicts from por_ecl.operand_dict)
# ---------------------------------------------------------------------------
def addr_word(o: dict) -> Optional[int]:
	if o.get("code") in cd.ADDR_CODES and "word" in o:
		return o["word"]
	return None


def lit_value(o: dict) -> Optional[int]:
	if o.get("code") == 0x00:
		return o["high"]
	return None


def fmt_op(o: dict) -> str:
	w = addr_word(o)
	if w is not None:
		return "[%04X]" % w
	v = lit_value(o)
	if v is not None:
		return "#%02X" % v
	if o.get("code") == 0x80:
		return "S"
	return "c%02X" % o.get("code", 0)


def fmt_ins(ins) -> str:
	return "%04X %s %s" % (ins.offset, ins.mnemonic, " ".join(fmt_op(o) for o in ins.operands))


def text_of(prog: cd.Program, o: dict) -> Optional[str]:
	return prog.operand_text(o)


def norm_text(t: str) -> str:
	return cd.norm(t)


def stem_of(text: str) -> str:
	s = text.rstrip(".")
	if s.endswith("S"):
		s = s[:-1]
	return s


def text_agrees(text: Optional[str], por_name: Optional[str]) -> Optional[bool]:
	"""True when the kind word (KOBOLDS. -> KOBOLD) is the first word of the PoR record name."""
	if not text or not por_name:
		return None
	words = mam.norm_name(por_name).split()
	return bool(words) and words[0] == stem_of(text)


# ---------------------------------------------------------------------------
# Scan of one block (pure, works on any decoded block)
# ---------------------------------------------------------------------------
KIND_NAME_RE = re.compile(r"^[A-Z][A-Z'\-]{2,13}\.?$")   # one word: KOBOLDS., GNOLLS, LIZARDMEN.


def is_kind_text(text: Optional[str]) -> bool:
	return bool(text) and KIND_NAME_RE.match(text) is not None


def name_dispatch_of(prog: cd.Program, on_idx: int) -> Optional[dict]:
	ins = prog.insts[on_idx]
	named = []
	for e, o in enumerate(ins.count_operands):
		t = prog.target(o)
		if t["idx"] is None:
			continue
		tgt = prog.insts[t["idx"]]
		if tgt.opcode == OP_SAVE and tgt.operands:
			txt = text_of(prog, tgt.operands[0])
			if is_kind_text(txt):
				named.append({"entry": e, "offset": tgt.offset, "text": txt})
	if len(named) < 2:
		return None
	return {"on_offset": ins.offset, "selector": addr_word(ins.operands[0]),
	        "entries": len(ins.count_operands), "named_entries": named}


def random_pairs(prog: cd.Program) -> list:
	"""RANDOM n -> V, then the first ON whose selector is V, with no intervening write to V."""
	insts = prog.insts
	out = []
	for r, ins in enumerate(insts):
		if ins.opcode != OP_RANDOM or len(ins.operands) < 2:
			continue
		lit = lit_value(ins.operands[0])
		dest = addr_word(ins.operands[1])
		if lit is None or dest is None:
			continue
		for j in range(r + 1, min(len(insts), r + 13)):
			nxt = insts[j]
			if nxt.opcode in ON_OPS and nxt.operands and addr_word(nxt.operands[0]) == dest:
				cnt = lit_value(nxt.operands[1]) if len(nxt.operands) > 1 else None
				out.append({"random_offset": ins.offset, "literal": lit, "dest": dest,
				            "on_offset": nxt.offset, "on_count": cnt,
				            "entries": len(nxt.count_operands),
				            "entries_is_literal_plus_one": len(nxt.count_operands) == lit + 1})
				break
			touches = any(addr_word(o) == dest for o in nxt.operands)
			if touches and nxt.opcode not in READ_ONLY:
				break
	return out


def scan_block(prog: cd.Program) -> dict:
	insts = prog.insts
	known, menus, gettables = [], [], []
	ons, rands = [], []
	menu_idx = []
	for i, ins in enumerate(insts):
		for o in ins.operands:
			t = text_of(prog, o)
			if t is None:
				continue
			t = norm_text(t)
			if t in OPENERS:
				known.append({"offset": ins.offset, "mnemonic": ins.mnemonic, "text": t})
		if ins.opcode == OP_ENCOUNTER_MENU:
			menus.append(ins.offset)
			menu_idx.append(i)
		if ins.opcode == OP_GETTABLE and len(ins.operands) >= 3:
			gettables.append({"offset": ins.offset, "table": addr_word(ins.operands[0]),
			                  "index": addr_word(ins.operands[1]), "dest": addr_word(ins.operands[2])})
		if ins.opcode in ON_OPS:
			ons.append(i)
		if ins.opcode == OP_RANDOM:
			rands.append(i)
	# openers: the string written into a variable that the ENCOUNTER_MENU reads (its prefix), searched
	# back up to 14 instructions. The text is read from the block, not from a fixed list.
	openers = []
	seen_text = set()
	for m in menu_idx:
		menu = insts[m]
		words = {addr_word(o) for o in menu.operands} - {None}
		found = None
		for j in range(m - 1, max(-1, m - 15), -1):
			cand = insts[j]
			if cand.opcode == OP_SAVE and len(cand.operands) >= 2 and addr_word(cand.operands[1]) in words:
				txt = text_of(prog, cand.operands[0])
				if txt is not None and norm_text(txt):
					found = (cand.offset, "SAVE-prefix", norm_text(txt))
				break
		if found is None:
			# the printed form: a PRINTCLEAR text before a PRINT of a menu variable (ECL7/26 style)
			for j in range(m - 1, max(-1, m - 7), -1):
				cand = insts[j]
				if cand.opcode == OP_PRINTCLEAR and cand.operands:
					txt = text_of(prog, cand.operands[0])
					if txt is not None and norm_text(txt):
						found = (cand.offset, "PRINTCLEAR-text", norm_text(txt))
					break
		if found is not None and found[2] not in seen_text:
			seen_text.add(found[2])
			openers.append({"offset": found[0], "menu": menu.offset, "via": found[1], "text": found[2]})
	dispatches = []
	for j in ons:
		d = name_dispatch_of(prog, j)
		if d is not None:
			dispatches.append(d)
	pairs = random_pairs(prog)
	name_pairs = [p for p in pairs
	              if any(d["on_offset"] == p["on_offset"] for d in dispatches)]
	kind_selector = dispatches[0]["selector"] if dispatches else None
	kind_gettables = [g for g in gettables if kind_selector is not None and g["index"] == kind_selector]
	kind_names = sorted({e["text"] for d in dispatches for e in d["named_entries"]})
	features = {
		"opener_text": bool(openers),
		"name_dispatch": bool(dispatches),
		"random_into_name_dispatch": bool(name_pairs),
		"encounter_menu": bool(menus),
		"gettable_by_kind": bool(kind_gettables),
	}
	if all(features[k] for k in ("opener_text", "name_dispatch", "random_into_name_dispatch",
	                             "encounter_menu")):
		verdict = "same-shape"
	elif sum(1 for v in features.values() if v) >= 2:
		verdict = "partial"
	else:
		verdict = "absent"
	return {
		"instructions": len(insts),
		"decoded_end": prog.decoded_end,
		"block_len": len(prog.block),
		"stop": prog.stop.kind,
		"openers": openers,
		"known_opener_hits": known,
		"kind_names": kind_names,
		"encounter_menus": menus,
		"name_dispatches": dispatches,
		"random_pairs": pairs,
		"random_into_name_dispatch": name_pairs,
		"gettables": gettables,
		"gettables_by_kind": kind_gettables,
		"features": features,
		"verdict": verdict,
	}


# ---------------------------------------------------------------------------
# Control flow helpers
# ---------------------------------------------------------------------------
def successors(prog: cd.Program, i: int) -> list:
	fl = prog.flow(i)
	k = fl["kind"]
	out = []
	if k in ("terminal", "return"):
		return out
	for t in fl["targets"]:
		if t["idx"] is not None:
			out.append(t["idx"])
	if fl.get("fall") is not None:
		out.append(fl["fall"])
	for a in fl.get("arms") or []:
		if a is not None:
			out.append(a)
	return out


def bfs_path(prog: cd.Program, start: int, goal: int, limit: int = 4000) -> Optional[list]:
	parent = {start: None}
	q = deque([start])
	seen = 0
	while q:
		cur = q.popleft()
		seen += 1
		if seen > limit:
			return None
		if cur == goal:
			path = []
			while cur is not None:
				path.append(cur)
				cur = parent[cur]
			return list(reversed(path))
		for nxt in successors(prog, cur):
			if nxt not in parent:
				parent[nxt] = cur
				q.append(nxt)
	return None


def reach_before(prog: cd.Program, start: int, stop: int, limit: int = 4000) -> list:
	"""Instruction indices reachable from start without passing through stop (stop excluded)."""
	seen = {start}
	order = [start]
	q = deque([start])
	while q and len(order) < limit:
		cur = q.popleft()
		if cur == stop:
			continue
		for nxt in successors(prog, cur):
			if nxt == stop or nxt in seen:
				continue
			seen.add(nxt)
			order.append(nxt)
			q.append(nxt)
	return sorted(i for i in order if i != stop)


def at_offset(prog: cd.Program, off: int):
	idx = prog.idx_of.get(off)
	return None if idx is None else prog.insts[idx]


def gate_text(prog: cd.Program, i: int) -> Optional[dict]:
	ins = prog.insts[i]
	if ins.opcode not in IF_OPS or i == 0:
		return None
	cmp_ins = prog.insts[i - 1]
	if cmp_ins.opcode != OP_COMPARE:
		return {"if": ins.offset, "if_name": IF_NAMES[ins.opcode], "compare": None}
	a = fmt_op(cmp_ins.operands[0]) if cmp_ins.operands else "?"
	b = fmt_op(cmp_ins.operands[1]) if len(cmp_ins.operands) > 1 else "?"
	holds = prog.insts[i + 1] if i + 1 < prog.n else None
	fails = prog.insts[i + 2] if i + 2 < prog.n else None
	return {
		"if": ins.offset, "if_name": IF_NAMES[ins.opcode], "compare": cmp_ins.offset,
		"test": "%s vs %s" % (a, b),
		"when_holds": fmt_ins(holds) if holds else None,
		"when_fails": fmt_ins(fails) if fails else None,
	}


def dest_uses(insts: list, var: int) -> list:
	uses = []
	for ins in insts:
		for pos, o in enumerate(ins.operands):
			if addr_word(o) == var:
				uses.append({"offset": ins.offset, "mnemonic": ins.mnemonic, "position": pos})
	return uses[:12]


ROLE_SITES = ("SETUP_MONSTER", "ENCOUNTER_MENU")


def table_role(uses: list) -> str:
	"""Role from the encounter sites only (SETUP_MONSTER and ENCOUNTER_MENU). A LOAD_MONSTER elsewhere
	that reads the same variable is not used: the variable is reused in other branches."""
	sites = [u for u in uses if u["mnemonic"] in ROLE_SITES]
	if any(u["position"] == 0 for u in sites):
		return "monster-id-candidate"
	if any(u["position"] == 2 for u in sites):
		return "picture-candidate"
	return "unknown"


def pack6(text: str) -> Optional[bytes]:
	"""The fully determined bytes of the PoR 6-bit packing of text (inverse of por_char, zero-free)."""
	vals = []
	for ch in text:
		c = ord(ch)
		if 0x40 <= c <= 0x5F:
			v = c - 0x40
		elif 0x20 <= c <= 0x3F:
			v = c
		else:
			return None
		if v == 0:
			return None
		vals.append(v)
	total = 6 * len(vals)
	big = 0
	for v in vals:
		big = (big << 6) | v
	pad = (-total) % 8
	full = (total + pad) // 8
	raw = (big << pad).to_bytes(full, "big")
	return raw[:total // 8]


def raw_hits(block: bytes, text: str) -> Optional[list]:
	"""Offsets where the packed text occurs in the block bytes, whatever the decoder reached.
	The stored payloads can carry one leading space (value 0x20; the decoder's whitespace collapse hides
	it), so both the text and " " + text are searched. None when the text cannot be packed or the
	pattern is under 4 bytes."""
	hits = set()
	usable = False
	for cand in (text, " " + text):
		pat = pack6(cand)
		if pat is None or len(pat) < 4:
			continue
		usable = True
		i = block.find(pat)
		while i >= 0:
			hits.add(i)
			i = block.find(pat, i + 1)
	return sorted(hits) if usable else None


def read_table(block: bytes, table_vaddr: int, count: int) -> dict:
	off = (table_vaddr - VBASE) & 0xFFFF
	if off < pe.ECL_HEADER_LEN:
		return {"status": "refused: table in header", "offset": off}
	if off + count > len(block):
		return {"status": "refused: table out of block", "offset": off, "bytes_needed": count,
		        "block_len": len(block)}
	return {"status": "read", "offset": off, "values": list(block[off:off + count])}


def verify_roll(prog: cd.Program) -> dict:
	"""Check the roll arithmetic at ROLL_SITE by offset. Returns status and the parsed numbers."""
	rs = ROLL_SITE
	r = at_offset(prog, rs["random"])
	if r is None or r.opcode != OP_RANDOM:
		return {"status": "shape-mismatch: RANDOM not at 0x%04X" % rs["random"]}
	if lit_value(r.operands[0]) != rs["random_max"] or addr_word(r.operands[1]) != rs["random_dest"]:
		return {"status": "shape-mismatch: RANDOM operands"}
	bonuses = []
	for b in rs["bonus"]:
		c = at_offset(prog, b["compare"])
		f = at_offset(prog, b["if"])
		a = at_offset(prog, b["add"])
		if c is None or c.opcode != OP_COMPARE or addr_word(c.operands[0]) != b["var"] \
				or lit_value(c.operands[1]) != b["value"]:
			return {"status": "shape-mismatch: bonus COMPARE at 0x%04X" % b["compare"]}
		if f is None or f.opcode != OP_IF_EQ:
			return {"status": "shape-mismatch: bonus IF at 0x%04X" % b["if"]}
		if a is None or a.opcode != OP_ADD or lit_value(a.operands[0]) != b["add_value"] \
				or addr_word(a.operands[2]) != rs["random_dest"]:
			return {"status": "shape-mismatch: bonus ADD at 0x%04X" % b["add"]}
		bonuses.append({"var": b["var"], "value": b["value"], "adds": b["add_value"]})
	t = rs["threshold"]
	c = at_offset(prog, t["compare"])
	f = at_offset(prog, t["if"])
	x = at_offset(prog, t["exit"])
	if c is None or c.opcode != OP_COMPARE or addr_word(c.operands[0]) != t["var"] \
			or lit_value(c.operands[1]) != t["value"]:
		return {"status": "shape-mismatch: threshold COMPARE"}
	if f is None or f.opcode != OP_IF_LE or x is None or x.opcode != OP_EXIT:
		return {"status": "shape-mismatch: threshold IF_LE -> EXIT"}
	return {"status": "verified-by-offset", "random_max": rs["random_max"], "random_dest": rs["random_dest"],
	        "bonuses": bonuses, "threshold_exceeds": THRESHOLD_EXCEEDS}


def roll_odds(random_max: int, exceeds: int, bonuses: list) -> dict:
	"""Chance that the roll continues: value + bonus > exceeds, value uniform on the RANDOM range.
	Each reading of RANDOM is reported. The bonus states are NOT measured, so each combination is listed."""
	combos = {"no bonus": 0}
	if len(bonuses) >= 2:
		for b in bonuses:
			combos["+%d when [%04X] = %02X" % (b["adds"], b["var"], b["value"])] = b["adds"]
		combos["both bonuses"] = bonuses[0]["adds"] + bonuses[1]["adds"]
	out = {}
	for reading, vals in (("inclusive", range(0, random_max + 1)), ("exclusive", range(0, random_max))):
		n = len(vals)
		rows = {}
		for name, b in combos.items():
			hit = sum(1 for v in vals if v + b > exceeds)
			rows[name] = {"bonus": b, "continues": hit, "of": n, "p": str(Fraction(hit, n)),
			              "p_float": round(hit / n, 4)}
		out[reading] = {"range": [0, random_max if reading == "inclusive" else random_max - 1], "values": n,
		                "rows": rows}
	return out


def kind_odds(random_max: int) -> dict:
	out = {}
	for reading, vals in (("inclusive", range(0, random_max + 1)), ("exclusive", range(0, random_max))):
		out[reading] = {"values": len(vals), "each": str(Fraction(1, len(vals))) if vals else "0"}
	return out


# ---------------------------------------------------------------------------
# Trace for the cell-entry path (ECL2 block 20)
# ---------------------------------------------------------------------------
def find_search_loop(prog: cd.Program) -> Optional[dict]:
	ands = []
	for i, ins in enumerate(prog.insts):
		if ins.opcode != OP_AND or len(ins.operands) < 3:
			continue
		words = [addr_word(o) for o in ins.operands]
		lits = [lit_value(o) for o in ins.operands]
		if PLANE2_KEY in words and PLANE2_MASK in lits:
			ands.append((i, words[2] if words[0] == PLANE2_KEY or words[1] == PLANE2_KEY else None))
	for i, dest in ands:
		if dest is None:
			continue
		for c, ins in enumerate(prog.insts):
			if ins.opcode != OP_COMPARE or len(ins.operands) < 2:
				continue
			pair = {addr_word(ins.operands[0]), addr_word(ins.operands[1])}
			if dest not in pair or None in pair:
				continue
			sel = (pair - {dest}).pop() if len(pair) == 2 else None
			if sel is None or c + 2 >= prog.n:
				continue
			if prog.insts[c + 1].opcode != OP_IF_EQ or prog.insts[c + 2].opcode != OP_GOTO:
				continue
			t = prog.target(prog.insts[c + 2].operands[0])
			if t["idx"] is None or prog.insts[t["idx"]].opcode not in ON_OPS:
				continue
			on = prog.insts[t["idx"]]
			if addr_word(on.operands[0]) != sel:
				continue
			return {"and_offset": prog.insts[i].offset, "plane2_dest": dest, "compare_offset": ins.offset,
			        "if_offset": prog.insts[c + 1].offset, "goto_offset": prog.insts[c + 2].offset,
			        "on_offset": on.offset, "selector": sel, "table_entries": len(on.count_operands)}
	return None


def join_values(values: list, kind_texts: list, id_role: bool, catalogue_names: Optional[dict],
                frua_by_name: Optional[dict], frua_by_id: Optional[dict]) -> list:
	"""One row per kind: the table value, its PoR record name (only for a monster-id role), and the exact
	FRUA stock id of that name. Unmatched stays unmatched; suggestions are listed and never applied."""
	rows = []
	for k, v in enumerate(values):
		kt = kind_texts[k] if k < len(kind_texts) else None
		entry = {"kind": k, "text": kt, "value": v, "por_name": None, "por_name_agrees_with_text": None,
		         "frua_id": None, "frua_status": None, "frua_suggestions": []}
		if not id_role:
			entry["frua_status"] = "not-a-monster-id-role"
		else:
			name = catalogue_names.get(v) if catalogue_names else None
			if name is None:
				entry["frua_status"] = "no-catalogue-record"
			else:
				entry["por_name"] = name
				entry["por_name_agrees_with_text"] = text_agrees(kt, name)
				if frua_by_name is None:
					entry["frua_status"] = "no-frua-input"
				else:
					fid, fstat, sugg = mam.frua_match(name, frua_by_name, frua_by_id)
					entry.update(frua_id=fid, frua_status=fstat, frua_suggestions=sugg[:3])
		rows.append(entry)
	return rows


def trace_entry(prog: cd.Program, scan: dict, catalogue_names: dict, frua_by_name: Optional[dict],
                frua_by_id: Optional[dict], is_roll_block: bool) -> dict:
	out = {"status": "ok", "notes": []}
	slots = []
	for p in prog.header["pointers"]:
		t = prog.target({"code": 0x01, "word": p["vaddr"]})
		slots.append({"slot": p["slot"], "vaddr": p["vaddr"], "offset": t["offset"], "reason": t["reason"]})
	out["header_slots"] = slots
	loop = find_search_loop(prog)
	out["search_loop"] = loop
	if loop is None:
		out["status"] = "refused: no cell-entry search loop"
		return out
	on_idx = prog.idx_of[loop["on_offset"]]
	on = prog.insts[on_idx]
	k0 = prog.target(on.count_operands[0])
	out["k0_entry"] = {"offset": k0["offset"], "reason": k0["reason"]}
	out["table_entries"] = loop["table_entries"]
	if k0["idx"] is None:
		out["status"] = "refused: k=0 entry unresolved (%s)" % k0["reason"]
		return out
	if not scan["random_into_name_dispatch"] or not scan["name_dispatches"]:
		out["status"] = "refused: no kind roll reached"
		return out
	kr = scan["random_into_name_dispatch"][0]
	goal = prog.idx_of[kr["random_offset"]]
	path = bfs_path(prog, k0["idx"], goal)
	out["path_to_kind_roll"] = None if path is None else [prog.insts[i].offset for i in path]
	if path is None:
		out["status"] = "refused: kind roll not reachable from the k=0 entry"
		return out
	# gates: IF_* between the k=0 entry and the kind roll, in offset order, when reachable from the entry
	# (the walk does not follow GOSUB bodies outside that span, so the list stays on this handler)
	reach = set(reach_before(prog, k0["idx"], goal))
	gates = []
	for i in range(k0["idx"], goal):
		if i not in reach:
			continue
		g = gate_text(prog, i)
		if g is not None:
			gates.append(g)
	out["gates"] = gates
	out["kind_roll"] = kr
	# roll arithmetic: checked by offset, only for the ECL2/20 layout
	out["roll"] = verify_roll(prog) if is_roll_block else {"status": "not-checked (offsets are ECL2/20 only)"}
	# the group tables: GETTABLE sites indexed by the kind selector
	nk = len(scan["name_dispatches"][0]["named_entries"])
	tables = []
	for g in scan["gettables_by_kind"]:
		rd = read_table(prog.block, g["table"], nk)
		row = {"gettable_offset": g["offset"], "table_vaddr": g["table"], "dest": g["dest"],
		       "dest_uses": dest_uses(prog.insts, g["dest"]), "read": rd}
		row["role"] = table_role(row["dest_uses"])
		if rd["status"] == "read":
			row["values_by_kind"] = join_values(
			    rd["values"], [e["text"] for e in scan["name_dispatches"][0]["named_entries"]],
			    row["role"] == "monster-id-candidate", catalogue_names, frua_by_name, frua_by_id)
		tables.append(row)
	out["group_tables"] = tables
	return out


# ---------------------------------------------------------------------------
# Inputs and run
# ---------------------------------------------------------------------------
def _find_dir(root: Path, name: str) -> Path:
	for cand in (root, root / "POOLRAD"):
		if (cand / name).is_file():
			return cand
	raise Refuse("%s not found in the install folder or its POOLRAD subfolder" % name)


def sha256_file(path: Path) -> str:
	return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_out(install: Path, out: Path) -> Path:
	dst = Path(out).resolve()
	inst = Path(install).resolve()
	if dst == inst or dst.is_relative_to(inst):
		raise Refuse("output folder must not be inside the install folder")
	repo = REPO_ROOT.resolve()
	if dst.is_relative_to(repo) and not dst.is_relative_to(DATA_DIR.resolve()):
		raise Refuse("output folder inside the repository must be under data/ (git-ignored)")
	if dst.exists():
		extra = [p.name for p in dst.iterdir() if p.name not in OUT_NAMES]
		if extra:
			raise Refuse("output folder holds files this tool does not own: %s" % ", ".join(sorted(extra)))
	return dst


def load_blocks(ecl_dir: Path) -> tuple:
	blocks, files = mam.load_ecl(ecl_dir)
	return blocks, files


def run(install: str, frua: Optional[str], out: str) -> tuple:
	inst = Path(install)
	if not inst.is_dir():
		raise Refuse("install folder not found")
	out_dir = validate_out(inst, Path(out))
	ecl_dir = _find_dir(inst, "ECL1.DAX")
	mon_dir = _find_dir(inst, "MON1CHA.DAX")
	geo_path = _find_dir(inst, "GEO2.DAX") / "GEO2.DAX"
	watched = [ecl_dir / ("ECL%d.DAX" % n) for n in AREAS]
	before = {p.name: sha256_file(p) for p in watched}
	blocks, ecl_files = load_blocks(ecl_dir)
	catalogue, mon_files = mam.load_catalogue(mon_dir)
	frua_names, frua_meta = None, None
	frua_by_name = frua_by_id = None
	if frua:
		frua_names, frua_meta = mam.load_frua_names(Path(frua))
		frua_by_name, frua_by_id = mam.frua_index(frua_names)
	else:
		frua_meta = {"status": "no FRUA folder given; monster join not run"}
	census = p2c.census_file(geo_path)
	after = {p.name: sha256_file(p) for p in watched}
	if before != after:
		raise Refuse("an ECL file changed during the run")
	rows = []
	trace = None
	for b in blocks:
		prog = cd.Program(b["raw"], "spec-menus")
		scan = scan_block(prog)
		row = {"area": b["area"], "archive": b["archive"], "block_id": b["block_id"],
		       "toc_index": b["toc_index"], "decoded_sha256": b["decoded_sha256"]}
		row.update({k: v for k, v in scan.items() if k not in ("gettables",)})
		row["raw_openers"] = {t: raw_hits(b["raw"], t) for t in sorted(set(OPENERS) | {o["text"] for o in row["openers"]})}
		row["raw_kind_names"] = {t: raw_hits(b["raw"], t) for t in row["kind_names"]}
		row["raw_openers_present"] = sum(1 for v in row["raw_openers"].values() if v)
		row["raw_kind_names_present"] = sum(1 for v in row["raw_kind_names"].values() if v)
		rows.append(row)
		if (b["archive"], b["block_id"]) == ROLL_BLOCK:
			names = {bid: rec["name"] for bid, rec in catalogue[b["area"]].items()}
			trace = trace_entry(prog, scan, names, frua_by_name, frua_by_id, is_roll_block=True)
			trace["archive"] = b["archive"]
			trace["block_id"] = b["block_id"]
			trace["area"] = b["area"]
	if trace is None:
		raise Refuse("ECL2 block 20 not found")
	odds = None
	if trace.get("roll", {}).get("status") == "verified-by-offset":
		r = trace["roll"]
		odds = {"continue_rule": "value + bonus > %d (H-CMP)" % THRESHOLD_EXCEEDS,
		        "roll": roll_odds(r["random_max"], r["threshold_exceeds"], r["bonuses"]),
		        "kind": kind_odds(trace["kind_roll"]["literal"]),
		        "bonus_states": "not measured (the variables [6DCA] and [4A0B] are not set in this block)"}
	cells = {}
	for g in census["blocks"]:
		if g["block_id"] == 20:
			vals = {v["value"]: v["count"] for v in g["values"]}
			cells = {"value_0": vals.get(0, 0), "value_128": vals.get(128, 0),
			         "k0_total": vals.get(0, 0) + vals.get(128, 0)}
	result = {
		"schema": SCHEMA, "version": VERSION, "tool": TOOL, "status": STATUS, "playable": False,
		"inputs": {"ecl": ecl_files, "mon": mon_files,
		           "geo2": {"file": geo_path.name, "sha256": sha256_file(geo_path)},
		           "frua": frua_meta},
		"blocks": rows,
		"per_area": area_table(rows),
		"trace_ecl2_20": trace,
		"odds": odds,
		"plane2_block20": cells,
		"frua_mechanisms": frua_mechanisms(),
		"install_unchanged": before == after,
	}
	result["manifest"] = build_manifest(result)
	return result, out_dir


def area_table(rows: list) -> list:
	out = []
	for r in rows:
		f = r["features"]
		out.append({"area": r["area"], "block_id": r["block_id"], "file": r["archive"],
		            "verdict": r["verdict"], "openers": len(r["openers"]),
		            "kind_names": sorted(r["kind_names"]),
		            "encounter_menus": len(r["encounter_menus"]),
		            "name_dispatches": len(r["name_dispatches"]),
		            "random_into_name_dispatch": len(r["random_into_name_dispatch"]),
		            "gettables_by_kind": len(r["gettables_by_kind"]),
		            "decoded_end": r["decoded_end"], "block_len": r["block_len"], "stop": r["stop"],
		            "raw_openers_present": r["raw_openers_present"],
		            "raw_kind_names_present": r["raw_kind_names_present"],
		            "features": f})
	return out


def frua_mechanisms() -> list:
	out = []
	for m in FRUA_MECHANISMS:
		path = REPO_ROOT / m["file"]
		line_text = None
		ok = False
		if path.is_file():
			lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
			if 1 <= m["line"] <= len(lines):
				line_text = lines[m["line"] - 1].strip()
				ok = m["expect"] in lines[m["line"] - 1]
		out.append({"id": m["id"], "file": m["file"], "line": m["line"], "found": ok,
		            "what": m["what"], "evidence": "observed (source line read)" if ok else "not found"})
	return out


def build_manifest(res: dict) -> dict:
	trace = res["trace_ecl2_20"]
	cells = res["plane2_block20"]
	tables = trace.get("group_tables", [])
	id_tables = [t for t in tables if t.get("role") == "monster-id-candidate"]
	pic_tables = [t for t in tables if t.get("role") == "picture-candidate"]
	by_dest = {t["dest"]: t for t in tables}
	kind_rows = id_tables[0]["values_by_kind"] if id_tables else []
	count_tab = by_dest.get(0x9805)
	count_vals = count_tab["read"].get("values", []) if count_tab else []
	pic_vals = pic_tables[0]["read"].get("values", []) if pic_tables else []
	groups = []
	for k, row in enumerate(kind_rows):
		exact = row["frua_status"] == "mapped"
		groups.append({
			"kind_text": row["text"],
			"por_monster_id": row["value"],
			"por_name": row["por_name"],
			"frua_id": {"value": row["frua_id"], "label": "observed" if exact else "hypothesis",
			            "basis": "exact normalised name match" if exact else
			            "no exact FRUA name for %s (%s); id left unset" % (row["por_name"], row["frua_status"]),
			            "suggestions_not_applied": row.get("frua_suggestions", [])},
			"count": {"value": count_vals[k] if k < len(count_vals) else None, "label": "hypothesis",
			          "basis": "GETTABLE dest [9805] (equal to [9806]); role not established"},
			"picture": {"value": pic_vals[k] if k < len(pic_vals) else None, "label": "hypothesis",
			            "basis": "GETTABLE picture candidate [6E80]; the PoR picture index is not mapped to a FRUA picture"},
		})
	odds = res.get("odds")
	alt = "n/a (no odds: roll not verified)"
	if odds:
		rows = odds["roll"]["inclusive"]["rows"]
		alt = ", ".join("%s %d %%" % (k, round(100 * v["p_float"])) for k, v in rows.items()
		                if k != "no bonus")
	return {
		"schema": "openua.por-random-encounters.manifest", "version": 1, "playable": False,
		"design_changed": False,
		"target": {"frua_area": 10, "por_block": "GEO2/20 (ECL2/20)", "label": "observed",
		           "basis": "docs/por-game-module.md: GEO2/20 is FRUA area 10"},
		"cells": {
			"selector": "cell plane-2 word & 0x7F == 0 (values 0 and 128)",
			"label": "static", "basis": "ECL2/20 handler k = 0 (trace_ecl2_20.k0_entry)",
			"count_value_0": {"value": cells.get("value_0"), "label": "observed",
			                  "basis": "plane-2 census of GEO2 block 20"},
			"count_value_128": {"value": cells.get("value_128"), "label": "observed",
			                    "basis": "plane-2 census of GEO2 block 20"},
		},
		"event": {
			"type": 33, "type_name": "combat (random pick)", "label": "static",
			"basis": "tools/geo.py combat(); boot.c:4844 case 33 -> l159a; boot.c:53606 uniform pick over slots",
			"shared_index_for_all_k0_cells": {"value": True, "label": "hypothesis",
			                                  "basis": "design choice: each k=0 cell's special byte names the same "
			                                           "event (special is an index, so this is allowed)"},
			"slots": {"value": len(groups), "label": "hypothesis",
			          "basis": "one slot per PoR kind (three kinds in this block)"},
		},
		"trigger": {
			"condition_type": {"value": 5, "label": "static", "basis": "boot.c:4366: jt485(100) <= param"},
			"param": {"value": 7, "label": "hypothesis",
			          "basis": "FRUA chance is (param+1)/100. 7 gives 8 %, the nearest to the PoR no-bonus "
			                   "reading (1/14 = 7.1 %, inclusive RANDOM). Bonus states are not measured; "
			                   "the other readings in odds_reference give " + alt},
			"once_only": {"value": False, "label": "hypothesis",
			              "basis": "PoR re-rolls on each eligible arrival; the PoR state gates are not expressible"},
			"chain": {"value": 0, "label": "static", "basis": "no follow-on event"},
		},
		"groups": {
			"label": "hypothesis",
			"basis": "kind = RANDOM 0..2 (H-RND, inclusive); table reads (H-TAB)",
			"rows": groups,
			"other_tables_by_dest": {"values_by_kind": {"[%04X]" % d: t["read"].get("values", [])
			                                           for d, t in by_dest.items()
			                                           if t.get("role") == "unknown"},
			                         "label": "hypothesis",
			                         "basis": "GETTABLE rows with no monster or picture use; role not established"},
		},
		"surprise_bits": {"value": 0, "label": "hypothesis",
		                  "basis": "PoR PARTY_SURPRISE/SURPRISE outcomes have no FRUA mapping"},
		"text_id": {"value": 0, "label": "static",
		            "basis": "no FRUA string holds the PoR openers; text must be authored in the area STRG"},
		"odds_reference": odds,
		"not_expressible": [
			"ENCOUNTER_MENU choice (COMBAT/WAIT/FLEE/PARLAY/ADVANCE): a type 33 event has no pre-combat menu",
			"state gates [4ABB], [4A80], [4A00], [6DCA], [4A0B]: FRUA conditions only set/clear design flags",
			"the surprise roll [6DCB] and the opener choice: no FRUA equivalent",
		],
	}


def write_outputs(res: dict, out_dir: Path) -> None:
	out_dir.mkdir(parents=True, exist_ok=True)
	manifest = res["manifest"]
	body = {k: v for k, v in res.items() if k != "manifest"}
	(out_dir / "por_random_encounters.json").write_text(
		json.dumps(body, indent=2, sort_keys=True) + "\n", encoding="utf-8")
	(out_dir / "por_random_encounters.md").write_text(render_md(body), encoding="utf-8")
	(out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
	                                       encoding="utf-8")


def _md(v) -> str:
	return str(v).replace("|", "\\|")


def render_md(res: dict) -> str:
	lines = ["# Pool of Radiance random encounters (static locator, T12.23)", "",
	         "Status: static-locator, `playable: false`. Output is git-ignored (retail text).", ""]
	lines += ["## Per area (all 29 ECL blocks)", "",
	          "Verdict uses the decoded walk. The raw columns search the block bytes for the packed text, whatever the walk reached.", "",
	          "| area | block | verdict | openers (walk) | kind names (walk) | raw openers | raw kind names | menus | name dispatch | roll into dispatch | GETTABLE by kind | decoded / len | stop |",
	          "|---|---:|---|---:|---|---:|---:|---:|---:|---:|---:|---|---|"]
	for r in res["per_area"]:
		lines.append("| %d | %d | %s | %d | %s | %d | %d | %d | %d | %d | %d | %d / %d | %s |" % (
		    r["area"], r["block_id"], r["verdict"], r["openers"], _md(", ".join(r["kind_names"]) or "-"),
		    r["raw_openers_present"], r["raw_kind_names_present"],
		    r["encounter_menus"], r["name_dispatches"], r["random_into_name_dispatch"],
		    r["gettables_by_kind"], r["decoded_end"], r["block_len"], _md(r["stop"])))
	t = res["trace_ecl2_20"]
	lines += ["", "## ECL2 block 20 trace", "",
	          "Status: %s" % _md(t["status"]), ""]
	if t.get("search_loop"):
		lk = t["search_loop"]
		lines.append("- Cell-entry search loop: AND at 0x%04X writes the plane-2 test; COMPARE at 0x%04X, IF_EQ 0x%04X, GOTO 0x%04X -> ON_GOTO 0x%04X (%d entries). k = 0 entry: 0x%04X." % (
		    lk["and_offset"], lk["compare_offset"], lk["if_offset"], lk["goto_offset"], lk["on_offset"],
		    lk["table_entries"], t["k0_entry"]["offset"]))
	if t.get("kind_roll"):
		kr = t["kind_roll"]
		lines.append("- Kind roll: RANDOM %d at 0x%04X -> [%04X]; ON_GOTO at 0x%04X with %d entries (name dispatch)." % (
		    kr["literal"], kr["random_offset"], kr["dest"], kr["on_offset"], kr["entries"]))
	lines.append("- Roll arithmetic: %s" % _md(t.get("roll", {}).get("status")))
	if t.get("group_tables"):
		lines += ["", "| dest | role | table | values by kind |", "|---|---|---|---|"]
		for g in t["group_tables"]:
			vals = "; ".join("%s=%s (%s)" % (k["text"], k["value"], _md(k["por_name"])) for k in g.get("values_by_kind", []))
			lines.append("| [%04X] | %s | %s | %s |" % (g["dest"], g["role"], g["read"]["status"], vals))
	if res.get("odds"):
		lines += ["", "## Odds (bonus states not measured)", ""]
		for reading, block in res["odds"]["roll"].items():
			lines.append("- %s RANDOM, values 0..%d: %s" % (reading, block["range"][1],
			             "; ".join("%s: %s" % (k, v["p"]) for k, v in block["rows"].items())))
	lines += ["", "## FRUA mechanisms (cited)", ""]
	for m in res["frua_mechanisms"]:
		lines.append("- %s:%d (%s): %s" % (m["file"], m["line"], m["found"], m["what"]))
	lines += ["", "## Not established", "",
	          "- Which blocks the walk actually enters during play (static reach only).",
	          "- Bonus states [6DCA], [4A0B], [4A80], [4ABB]: where they are written and their values at a step.",
	          "- Operand roles of RANDOM, COMPARE and the surprise instructions (the readings are hypotheses).",
	          "- The GETTABLE rows with counts 6, 6, 9 and constant 2: their role.",
	          "- The menu choice lists, the surprise outcome probabilities, and the FRUA picture and text mapping.", ""]
	return "\n".join(lines)


def main(argv: Optional[list] = None) -> int:
	ap = argparse.ArgumentParser(description="Pool of Radiance random-encounter locator (T12.23; static, playable: false)")
	ap.add_argument("--install", default=os.environ.get(ENV_INSTALL), help="PoR install (env %s)" % ENV_INSTALL)
	ap.add_argument("--frua", default=os.environ.get(ENV_FRUA), help="FRUA folder with DISK2/MONST.GLB (env %s)" % ENV_FRUA)
	ap.add_argument("-o", "--out", default=str(DEFAULT_OUT), help="output folder (default data/work/por-random-encounters)")
	args = ap.parse_args(argv)
	if not args.install:
		print("error: give --install or set %s" % ENV_INSTALL, file=sys.stderr)
		return 2
	try:
		res, out_dir = run(args.install, args.frua, args.out)
	except (Refuse, mam.Refuse, pe.EclError) as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return 2
	write_outputs(res, out_dir)
	print("wrote %s" % out_dir)
	return 0


if __name__ == "__main__":
	sys.exit(main())
