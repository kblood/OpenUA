#!/usr/bin/env python3
"""Pool of Radiance ECL -> FRUA events: SUBSET TRANSLATION REPORT (read-only, playable: false).

Status: SUBSET TRANSLATION REPORT. ``playable: false``, ``runtime_verified: false``.
This is a REPORT, not a design. It walks every ECL block of ECL1.DAX through
ECL8.DAX (or one area with ``--area``) under both decoder framings and sorts what
it finds into two groups:

  translatable   a PRINT (0x11) or PRINTCLEAR (0x12) instruction whose operand is
                 an inline 0x80 string. The string is decoded with the
                 PoR-codec diagnostic (tools/por_ecl_text_diagnostic.decode_payload)
                 and offered as a candidate FRUA message. Each one is flagged
                 ``observed`` when the live text gate (tools/por_text_gate.py,
                 data/work/por-text/gate-reload12/text-gate.json) matched that
                 (archive, block id, operand offset) at run time, and
                 ``unobserved`` otherwise. Only the observed ones are the subset
                 this milestone may translate.
  unsupported    every other instruction the walk sees, counted per opcode with
                 the decoder's mnemonic and the status ``unsupported (unverified
                 semantics)``. Walk stop reasons and the body bytes the walk does
                 not cover are counted per block and per area.

A translatable instruction says that a string is printed. It does NOT say WHEN
the message plays: the trigger logic (GOTO, GOSUB, COMPARE, the IF_* family,
ON_GOTO, and so on) is in the unsupported part. FRUA message events attach to
map cells, and nothing in this report is placed on a cell.

Inputs (read only): the install folder (or its POOLRAD subfolder) holding the
ECL<n>.DAX archives, and the optional text gate JSON (schema openua.por-text-gate).
A missing gate is not an error: every translatable instruction is then reported
``unobserved`` and the report says so. A present gate with the wrong schema is
refused. The install is never written.

Walk: tools/por_ecl.py ``walk_block`` from byte 22 (the decoder's own linear walk).
Framings: ``conservative`` and ``spec-menus``. An instruction is reported under each
framing whose walk reaches it, and the framing list is recorded per translatable
instruction.

Outputs (deterministic: sorted keys, no timestamps, no absolute paths; the install
and the gate are recorded by file name and SHA-256 only):
  OUT/ecl-translation.json   schema openua.por-ecl-translation, version 1
  OUT/ecl-translation.md     the same report; string text cut to 40 characters
                             (the JSON holds the full text)

Usage
  python tools/por_ecl_to_frua_events.py --install "G:/Games/Pool of Radiance" \\
      --out data/work/por-ecl-translation [--area N]

OUT must sit under a folder named ``data`` (git-ignored) and never inside the install.

Exit codes: 0 outputs written; 2 named refusal (bad install, archive or gate, or an
unsafe output location). Nothing is written to the install.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_ecl as pe  # noqa: E402
import por_ecl_text_diagnostic as diag  # noqa: E402
import por_text_event as pte  # noqa: E402
from por_map import PorMapError  # noqa: E402
from por_walls import resolve_archive  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "openua.por-ecl-translation"
SCHEMA_VERSION = 1
STATUS = "SUBSET TRANSLATION REPORT (observed PRINT/PRINTCLEAR strings only; playable: false)"
TOOL = "tools/por_ecl_to_frua_events.py"
ARCHIVE_STEM = "ECL"
AREAS = tuple(range(1, 9))
FRAMINGS = pe.FRAMINGS
TEXT_OPCODES = (0x11, 0x12)           # PRINT, PRINTCLEAR (census-observed string carriers)
STRING_CODE = 0x80
UNVERIFIED = "unsupported (unverified semantics)"
GATE_SCHEMA = "openua.por-text-gate"
GATE_VERSION = 1
DEFAULT_GATE = REPO_ROOT / "data" / "work" / "por-text" / "gate-reload12" / "text-gate.json"
FRUA_MAX_CHARS = pte.FRUA_MAX_CHARS   # 337: 254 packed STRG index bytes (tools/por_text_event.py)
STRG_MIN, STRG_MAX = 32, 95           # STRG 6-bit alphabet range (tools/por_text_event.py fit_text)
MD_TEXT_CAP = 40
OUT_JSON = "ecl-translation.json"
OUT_MD = "ecl-translation.md"

CAVEATS = [
    "A translatable instruction says that an inline string is printed. It does NOT say "
    "when the message plays: the trigger logic is in the unsupported part (GOTO, GOSUB, "
    "COMPARE, IF_*, ON_GOTO, and the rest).",
    "FRUA message events attach to map cells. Nothing in this report is placed on a cell, "
    "and no cell, event or route is chosen here.",
    "The 'observed' flag is a match on (archive, block id, operand offset) against the live "
    "text gate. The gate's block mapping (GEO<n>.DAX/<id> -> ECL<n>.DAX/<id>) is an "
    "assumption, and block ids can repeat (flagged block-id-repeated).",
    "The decoded text uses the PoR 6-bit codec as documented in docs/por-ecl-codec-static-probe.md. "
    "It is a static reading, not a verified string table.",
    "Both framings are hypotheses. conservative stops at the menu opcodes 0x15 and 0x2B; "
    "spec-menus decodes them with a count-driven framing that is less certain.",
    "Mnemonics are the decoder's GoldBox-derived names. They are unverified and assign no semantics.",
]
NOT_CLAIMED = [
    "no FRUA event, message or STRG entry is written by this tool",
    "no translatable instruction is shown to play, to trigger, or to appear in a given cell",
    "no opcode other than PRINT/PRINTCLEAR inline strings is given any meaning",
    "no runtime verification; playable: false",
]


class Refusal(Exception):
	"""A named refusal: the inputs cannot be used, and nothing is written."""


def _sha(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def _opcode_hex(op: int) -> str:
	return "0x%02X" % op


# --------------------------------------------------------------------------
# Text: decode one inline string and describe it for the FRUA limit
# --------------------------------------------------------------------------

def text_record(payload: bytes) -> dict:
	"""Decode one payload with the PoR codec diagnostic and check it against the FRUA limit.
	Nothing is truncated: an over-limit text is kept whole and flagged."""
	d = diag.decode_payload(payload)
	text = d["text"]
	return {
		"payload_length": len(payload),
		"payload_sha256": _sha(payload),
		"text": text,
		"text_length": len(text),
		"frua_limit": FRUA_MAX_CHARS,
		"over_limit": len(text) > FRUA_MAX_CHARS,
		"frua_alphabet_ok": all(STRG_MIN <= ord(c) <= STRG_MAX for c in text),
		"zero_values_skipped": d["zero_values_skipped"],
		"dropped_tail_bits": d["dropped_tail_bits"],
		"zero_then_nonzero": d["zero_then_nonzero"],
	}


# --------------------------------------------------------------------------
# Gate: which (archive, block id, operand offset) strings the live probe matched
# --------------------------------------------------------------------------

def load_gate(path: Optional[Path]) -> tuple[Optional[dict], dict]:
	"""Return (gate record or None, index). Index maps (archive, block_id, operand_offset)
	to the list of gate texts. A missing gate file is not an error."""
	if path is None or not path.is_file():
		return None, {}
	raw = path.read_bytes()
	try:
		doc = json.loads(raw.decode("utf-8"))
	except (UnicodeDecodeError, json.JSONDecodeError):
		raise Refusal("gate JSON is not valid UTF-8 JSON")
	if not isinstance(doc, dict) or doc.get("schema") != GATE_SCHEMA \
			or doc.get("version") != GATE_VERSION:
		raise Refusal("gate JSON is not %s version %d" % (GATE_SCHEMA, GATE_VERSION))
	strings = doc.get("strings")
	if not isinstance(strings, list):
		raise Refusal("gate JSON has no strings list")
	index: dict = {}
	for s in strings:
		if not isinstance(s, dict) or not isinstance(s.get("sources"), list):
			raise Refusal("gate strings entry is malformed")
		for src in s["sources"]:
			if not isinstance(src, dict):
				raise Refusal("gate source entry is malformed")
			key = (src.get("archive"), src.get("block_id"), src.get("operand_offset"))
			index.setdefault(key, []).append(s.get("text"))
	info = {"file": path.name, "sha256": _sha(raw), "schema": GATE_SCHEMA,
			"version": GATE_VERSION, "strings": len(strings),
			"matched_keys": len(index)}
	return info, index


# --------------------------------------------------------------------------
# Walk: one block, both framings
# --------------------------------------------------------------------------

def _decode_block(comp: bytes, raw_size: int) -> tuple[str, Optional[bytes]]:
	try:
		block = pe.rle_decode(comp, raw_size)
	except pe.EclError:
		return "rle-error", None
	if len(block) < 2 or int.from_bytes(block[0:2], "little") != pe.ECL_MAGIC:
		return "non-ecl", None
	try:
		pe.parse_header(block)
	except pe.EclError:
		return "header-error", None
	return "ok", block


def _translatable(block: bytes, area: int, name: str, entry, repeated: bool, ins,
				  opd: dict, gate_index: dict) -> dict:
	start = opd["offset"] + 2             # code byte and high byte, then the packed payload
	n = opd["string_len"]
	payload = block[start:start + n]
	texts = gate_index.get((name, entry.block_id, opd["offset"]), [])
	rec = {
		"id": "%s#%d/%d@0x%04X" % (name, entry.index, entry.block_id, ins.offset),
		"archive": name,
		"area": area,
		"toc_index": entry.index,
		"block_id": entry.block_id,
		"block_id_repeated": repeated,
		"instruction_offset": ins.offset,
		"operand_offset": opd["offset"],
		"opcode": _opcode_hex(ins.opcode),
		"mnemonic": ins.mnemonic,
		"framings": [],
	}
	rec.update(text_record(payload))
	rec["observed"] = bool(texts)
	rec["gate_texts"] = list(texts)
	rec["gate_text_equal"] = (rec["text"] in texts) if texts else None
	flags = ["observed" if rec["observed"] else "unobserved"]
	if rec["over_limit"]:
		flags.append("over-frua-limit")
	if repeated:
		flags.append("block-id-repeated")
	if texts and not rec["gate_text_equal"]:
		flags.append("gate-text-differs")
	if not rec["frua_alphabet_ok"]:
		flags.append("outside-strg-alphabet")
	if rec["payload_length"] == 0:
		flags.append("empty")
	rec["flags"] = flags
	return rec


def walk_framings(block: bytes, area: int, name: str, entry, repeated: bool,
				  gate_index: dict, tmap: dict) -> dict:
	"""Walk one decoded block under each framing. Translatable records are shared in
	``tmap`` (keyed by area, toc index, instruction offset) and gain the framing name."""
	body = len(block) - pe.ECL_HEADER_LEN
	out: dict = {}
	for framing in FRAMINGS:
		insts, _edges, stop = pe.walk_block(block, framing)
		decoded = sum(i.length for i in insts)
		tr_obs = tr_unobs = no_string = 0
		unsup: Counter = Counter()
		names: dict = {}
		for ins in insts:
			opd = ins.operands[0] if ins.operands else None
			if ins.opcode in TEXT_OPCODES and opd is not None and opd["code"] == STRING_CODE:
				key = (area, entry.index, ins.offset)
				rec = tmap.get(key)
				if rec is None:
					rec = _translatable(block, area, name, entry, repeated, ins, opd, gate_index)
					tmap[key] = rec
				if framing not in rec["framings"]:
					rec["framings"].append(framing)
				if rec["observed"]:
					tr_obs += 1
				else:
					tr_unobs += 1
				continue
			if ins.opcode in TEXT_OPCODES:
				no_string += 1
			unsup[ins.opcode] += 1
			names[ins.opcode] = ins.mnemonic
		tr = tr_obs + tr_unobs
		out[framing] = {
			"instructions": len(insts),
			"translatable_observed": tr_obs,
			"translatable_unobserved": tr_unobs,
			"text_opcodes_without_string": no_string,
			"unsupported_instructions": len(insts) - tr,
			"unsupported_opcodes": [
				{"opcode": _opcode_hex(op), "mnemonic": names[op], "count": unsup[op],
				 "status": UNVERIFIED} for op in sorted(unsup)],
			"walk_stop": {"kind": stop.kind, "offset": stop.offset,
						  "opcode": None if stop.opcode is None else _opcode_hex(stop.opcode),
						  "detail": stop.detail},
			"body_bytes": body,
			"decoded_bytes": decoded,
			"uncovered_bytes": body - decoded,
			"translatable_fraction": round(tr / len(insts), 6) if insts else None,
		}
	return out


def walk_archive(path: Path, name: str, area: int, gate_index: dict, tmap: dict) -> tuple[dict, list[dict]]:
	data = path.read_bytes()
	arch = {"archive": name, "area": area, "present": True, "file_bytes": len(data),
			"sha256": _sha(data)}
	try:
		entries, base = pe.parse_dax(data)
	except pe.EclError as exc:
		raise Refusal("%s container error: %s" % (name, exc))
	ids: Counter = Counter(e.block_id for e in entries)
	blocks: list[dict] = []
	for e in entries:
		start = base + e.data_offset
		status, block = _decode_block(data[start:start + e.comp_size], e.raw_size)
		brec = {"archive": name, "area": area, "toc_index": e.index, "block_id": e.block_id,
				"block_id_repeated": ids[e.block_id] > 1, "raw_size": e.raw_size,
				"status": status, "framings": {}}
		if block is not None:
			brec["framings"] = walk_framings(block, area, name, e, brec["block_id_repeated"],
											 gate_index, tmap)
		blocks.append(brec)
	arch["container"] = "ok"
	arch["blocks_total"] = len(entries)
	return arch, blocks


# --------------------------------------------------------------------------
# Coverage and document
# --------------------------------------------------------------------------

def _coverage(area: Optional[int], framing: str, blocks: list[dict]) -> dict:
	sel = [b for b in blocks if b["status"] == "ok" and (area is None or b["area"] == area)]
	frs = [b["framings"][framing] for b in sel]
	instr = sum(x["instructions"] for x in frs)
	obs = sum(x["translatable_observed"] for x in frs)
	unobs = sum(x["translatable_unobserved"] for x in frs)
	unsup = instr - obs - unobs
	body = sum(x["body_bytes"] for x in frs)
	unc = sum(x["uncovered_bytes"] for x in frs)
	opc: Counter = Counter()
	names: dict = {}
	stops: Counter = Counter()
	for x in frs:
		for u in x["unsupported_opcodes"]:
			opc[u["opcode"]] += u["count"]
			names[u["opcode"]] = u["mnemonic"]
		stops[x["walk_stop"]["kind"]] += 1
	fracs = [x["translatable_fraction"] for x in frs if x["translatable_fraction"] is not None]
	return {
		"area": "all" if area is None else area,
		"framing": framing,
		"blocks_walked": len(sel),
		"blocks_not_walked": sum(1 for b in blocks if b["status"] != "ok"
									and (area is None or b["area"] == area)),
		"instructions": instr,
		"translatable_observed": obs,
		"translatable_unobserved": unobs,
		"unsupported": unsup,
		"translatable_fraction": round((obs + unobs) / instr, 6) if instr else None,
		"unsupported_fraction": round(unsup / instr, 6) if instr else None,
		"mean_block_translatable_fraction": round(sum(fracs) / len(fracs), 6) if fracs else None,
		"blocks_with_translatable": sum(1 for x in frs if x["translatable_observed"]
										+ x["translatable_unobserved"] > 0),
		"body_bytes": body,
		"bytes_uncovered": unc,
		"bytes_uncovered_fraction": round(unc / body, 6) if body else None,
		"unsupported_opcodes": [{"opcode": op, "mnemonic": names[op], "count": opc[op],
								 "status": UNVERIFIED} for op in sorted(opc)],
		"walk_stop_kinds": dict(sorted(stops.items())),
	}


def build_doc(archives: list[dict], blocks: list[dict], tmap: dict, areas: tuple,
			  gate_info: Optional[dict]) -> dict:
	translatable = sorted(tmap.values(),
						  key=lambda r: (r["area"], r["toc_index"], r["instruction_offset"]))
	for r in translatable:
		r["framings"] = [f for f in FRAMINGS if f in r["framings"]]
	coverage = [_coverage(a, f, blocks) for a in areas for f in FRAMINGS]
	coverage += [_coverage(None, f, blocks) for f in FRAMINGS]
	blocks_sorted = sorted(blocks, key=lambda b: (b["area"], b["toc_index"]))
	return {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"status": STATUS,
		"playable": False,
		"runtime_verified": False,
		"tool": TOOL,
		"areas": list(areas),
		"framings": list(FRAMINGS),
		"translatable_opcodes": [{"opcode": _opcode_hex(o), "mnemonic": pe.OPCODES[o][0]}
								 for o in TEXT_OPCODES],
		"frua": {"max_chars": FRUA_MAX_CHARS,
				 "limit_basis": "254 packed STRG index bytes (tools/por_text_event.py)",
				 "alphabet": "STRG 6-bit range %d..%d (upper case)" % (STRG_MIN, STRG_MAX)},
		"gate": gate_info if gate_info is not None else {"file": None, "status": "absent"},
		"archives": archives,
		"coverage": coverage,
		"translatable": translatable,
		"blocks": blocks_sorted,
		"caveats": CAVEATS,
		"not_claimed": NOT_CLAIMED,
	}


def gate_unmatched(gate_index: dict, translatable: list[dict], archive_names: list[str]) -> list[dict]:
	"""Gate strings, for the archives in this run, that no translatable instruction accounts
	for. Each is a string the live probe matched but that is NOT a PRINT/PRINTCLEAR operand
	under either walk. Listed, never dropped."""
	matched = {(r["archive"], r["block_id"], r["operand_offset"]) for r in translatable}
	rows = [{"archive": k[0], "block_id": k[1], "operand_offset": k[2], "gate_texts": list(v)}
			for k, v in gate_index.items() if k not in matched and k[0] in archive_names]
	return sorted(rows, key=lambda r: (str(r["archive"]), str(r["block_id"]),
									   str(r["operand_offset"])))


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def check_outdir(install: Path, out: Path) -> Path:
	resolved = Path(out).resolve()
	if not any(p.name.lower() == "data" for p in resolved.parents):
		raise Refusal("output %s is not inside a folder named 'data'; nothing written "
					  "(retail text must stay under data/, which is git-ignored)" % out)
	inst = Path(install).resolve()
	if resolved == inst or inst in resolved.parents:
		raise Refusal("output is inside the install folder; refusing to write there")
	if resolved.exists() and not resolved.is_dir():
		raise Refusal("output path exists and is not a folder")
	return resolved


def _md_cell(text: str) -> str:
	return text.replace("|", "\\|") if text else "(empty)"


def _cut(text: str) -> str:
	short = text[:MD_TEXT_CAP]
	return _md_cell(short + ("..." if len(text) > MD_TEXT_CAP else ""))


def _pct(v: Optional[float]) -> str:
	return "n/a" if v is None else "%.1f%%" % (100.0 * v)


def render_md(doc: dict) -> str:
	lines = [
		"# Pool of Radiance ECL -> FRUA events: subset translation report",
		"",
		"Status: **SUBSET TRANSLATION REPORT**. `playable: false`, `runtime_verified: false`. "
		"This is a report, not a design. It places nothing on a map cell.",
		"",
		"Translatable means a PRINT (0x11) or PRINTCLEAR (0x12) inline string. A translatable "
		"instruction does NOT say when its message plays: the trigger logic is in the "
		"unsupported part (GOTO, GOSUB, COMPARE, IF_*, ON_GOTO, ...). FRUA events attach to "
		"map cells, so none of these is placed on one.",
		"",
		"Gate: %s" % ("%s (%d strings, %d matched keys)" % (doc["gate"]["file"],
			doc["gate"]["strings"], doc["gate"]["matched_keys"])
			if doc["gate"].get("file") else "absent; every translatable instruction is unobserved"),
		"",
		"## Coverage",
		"",
		"| area | framing | blocks | instructions | translatable observed | translatable unobserved | "
		"unsupported | unsupported share | translatable share | mean block share | body bytes | "
		"bytes uncovered |",
		"|---|---|---|---|---|---|---|---|---|---|---|---|",
	]
	for c in doc["coverage"]:
		lines.append("| %s | %s | %d | %d | %d | %d | %d | %s | %s | %s | %d | %d |" % (
			c["area"], c["framing"], c["blocks_walked"], c["instructions"],
			c["translatable_observed"], c["translatable_unobserved"], c["unsupported"],
			_pct(c["unsupported_fraction"]), _pct(c["translatable_fraction"]),
			_pct(c["mean_block_translatable_fraction"]), c["body_bytes"], c["bytes_uncovered"]))
	lines += ["", "## Translatable, observed", ""]
	lines += _tr_table([r for r in doc["translatable"] if r["observed"]])
	lines += ["", "## Translatable, unobserved", ""]
	lines += _tr_table([r for r in doc["translatable"] if not r["observed"]])
	over = [r for r in doc["translatable"] if r["over_limit"]]
	lines += ["", "## Over the FRUA limit (%d characters)" % FRUA_MAX_CHARS, ""]
	lines += _tr_table(over) if over else ["None."]
	lines += ["", "## Gate strings not on a PRINT/PRINTCLEAR operand", ""]
	if doc.get("gate_unmatched"):
		lines += ["| archive | block id | operand offset | gate text (first %d) |" % MD_TEXT_CAP,
				  "|---|---|---|---|"]
		for g in doc["gate_unmatched"]:
			text = g["gate_texts"][0] if g["gate_texts"] else ""
			lines.append("| %s | %s | %s | %s |" % (g["archive"], g["block_id"],
													 g["operand_offset"], _cut(str(text))))
	else:
		lines.append("None.")
	lines += ["", "## Unsupported opcodes per area (unverified semantics)", "",
			  "| area | framing | opcode | mnemonic | count |", "|---|---|---|---|---|"]
	for c in doc["coverage"]:
		for u in c["unsupported_opcodes"]:
			lines.append("| %s | %s | %s | %s | %d |" % (c["area"], c["framing"], u["opcode"],
														 u["mnemonic"], u["count"]))
	lines += ["", "## Blocks", "",
			  "| archive | toc | block id | framing | instructions | translatable | "
			  "walk stop | stop offset | body | uncovered |",
			  "|---|---|---|---|---|---|---|---|---|---|"]
	for b in doc["blocks"]:
		if b["status"] != "ok":
			lines.append("| %s | %d | %d | (not walked: %s) | | | | | | |" % (
				b["archive"], b["toc_index"], b["block_id"], b["status"]))
			continue
		for f in FRAMINGS:
			x = b["framings"][f]
			lines.append("| %s | %d | %d | %s | %d | %d | %s | %d | %d | %d |" % (
				b["archive"], b["toc_index"], b["block_id"], f, x["instructions"],
				x["translatable_observed"] + x["translatable_unobserved"],
				x["walk_stop"]["kind"], x["walk_stop"]["offset"], x["body_bytes"],
				x["uncovered_bytes"]))
	lines += ["", "## Caveats", ""] + ["- " + c for c in doc["caveats"]]
	lines += ["", "## Not claimed", ""] + ["- " + c for c in doc["not_claimed"]]
	return "\n".join(lines) + "\n"


def _tr_table(rows: list[dict]) -> list[str]:
	if not rows:
		return ["None."]
	out = ["| id | area | opcode | framings | chars | text (first %d) | flags |" % MD_TEXT_CAP,
		   "|---|---|---|---|---|---|---|"]
	for r in rows:
		out.append("| %s | %d | %s | %s | %d | %s | %s |" % (
			r["id"], r["area"], r["opcode"], ",".join(r["framings"]), r["text_length"],
			_cut(r["text"]), ",".join(r["flags"])))
	return out


def write_outputs(doc: dict, out: Path) -> None:
	out.mkdir(parents=True, exist_ok=True)
	(out / OUT_JSON).write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
	(out / OUT_MD).write_text(render_md(doc), encoding="utf-8")


# --------------------------------------------------------------------------
# Driver
# --------------------------------------------------------------------------

def run(install: Path, out: Path, areas: tuple = AREAS,
		gate_path: Optional[Path] = DEFAULT_GATE) -> dict:
	install = Path(install)
	if not install.is_dir():
		raise Refusal("install folder not found")
	if not all(a in AREAS for a in areas) or not areas:
		raise Refusal("areas must be drawn from 1..8")
	out_dir = check_outdir(install, out)
	gate_info, gate_index = load_gate(gate_path)
	archives: list[dict] = []
	blocks: list[dict] = []
	tmap: dict = {}
	for area in areas:
		name = "%s%d.DAX" % (ARCHIVE_STEM, area)
		try:
			path = resolve_archive(install, ARCHIVE_STEM, area)
		except PorMapError as exc:
			raise Refusal(str(exc))
		if path is None:
			raise Refusal("%s not found in the install or its POOLRAD folder" % name)
		arch, bl = walk_archive(path, name, area, gate_index, tmap)
		archives.append(arch)
		blocks.extend(bl)
	doc = build_doc(archives, blocks, tmap, tuple(areas), gate_info)
	doc["gate_unmatched"] = gate_unmatched(gate_index, doc["translatable"],
										   [a["archive"] for a in archives])
	write_outputs(doc, out_dir)
	return doc


def main(argv: Optional[list[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="ECL PRINT/PRINTCLEAR -> FRUA subset translation report "
										   "(read-only; playable: false)")
	ap.add_argument("--install", required=True, help="Pool of Radiance folder (or POOLRAD); read only")
	ap.add_argument("--out", required=True, help="output folder under a folder named data")
	ap.add_argument("--area", type=int, default=None, help="one area 1..8 (default: all)")
	args = ap.parse_args(argv)
	areas = AREAS if args.area is None else (args.area,)
	try:
		doc = run(Path(args.install), Path(args.out), areas)
	except Refusal as exc:
		print("refusal: %s" % exc, file=sys.stderr)
		return 2
	parts = ["%s observed %d, unobserved %d" % (c["framing"], c["translatable_observed"],
												c["translatable_unobserved"])
			 for c in doc["coverage"] if c["area"] == "all"]
	print("ecl-translation: %s and %s written; translatable (all areas): %s"
		  % (OUT_JSON, OUT_MD, "; ".join(parts)))
	return 0


if __name__ == "__main__":
	sys.exit(main())
