#!/usr/bin/env python3
"""Pool of Radiance text -> one FRUA text/message event on a Tier-A design area.

Status: TIER-A TEXT-EVENT ADDER (one text event; playable: false). This copies a
design folder written by tools/por_to_frua.py, then adds ONE message event
(ENCR slot) with its string (STRG slot) and a cell hook that points at it. It
runs the loader-equivalent host checks on the written bytes and a read-back of
the event through geo.py. Nothing here runs OpenUA or the 68k engine, loads the
design, or shows that the message appears in play. `tier-a: pass` means the
structural checks passed on the written bytes, and nothing more.

The link "this PoR cell triggers this string" is an OBSERVATION from a live probe
(cell x,y and facing, plus the strings matched in that cell's RAM; see
tools/por_text_gate.py). It is NOT a decoded ECL trigger. The cell hook is the
tool's choice, made so that the event exists and reads back, not read from the
source.

Inputs
  --design DIR     a folder holding exactly one `POR<A>B<B>.DSN/` (GAME001.DAT and
                   exactly one GEO file, the start area's). Read only.
  --gate-json F    the tools/por_text_gate.py JSON (schema openua.por-text-gate).
                   Used only to find which strings the probe matched in the cell.
  --install DIR    the Pool of Radiance folder (or its POOLRAD subfolder). Read only.
                   The string text is decoded here, from ECL<A>.DAX, never taken
                   from the gate JSON.
  --cell X,Y       the PoR cell (x = column in the source grid, y = row), 0..15.
  --out DIR        the output folder. New or empty, inside a folder named `data`,
                   not inside the install.
  --allow-truncate write a string longer than the FRUA limit, cut to the limit
                   (reported). Without it such a string is refused.
  --allow-existing add the event to an area that already has events, strings or
                   cell hooks. Without it such an area is refused.
  --pic-bindings F OPTIONAL picture binding table (schema openua.pic-bindings; see
                   tools/gfx_pic_binding.py and docs/gfx-p1-converter-fixes.md). Default: none,
                   the event has no picture (byte 6 = 0, byte 7 = 0), as before.
  --frua-install D FRUA install for the stock-id warning only (default: OPENUA_FRUA_DOS if set).

Placement (reused, not re-derived)
  por_map.build_openua_geo writes source cell (x, y) at OpenUA cell(col=y, row=x),
  the one-route transpose fit documented in docs/por-converter.md. It is NOT
  independently validated, and the cell mapping used here inherits that.

The event and string writers (existing, in tools/geo.py; dsn.py has none of its
own and its demo_design uses these same calls)
  Geo.set_message     event type 2, "Message / Text": up to five STRG text ids
                      (1-based, geo.py:Geo.message), confirm after each line
  Geo.strg_write      STRG table; text folds to upper case, packed 6-bit
  Geo.set_cell        cell byte 4 = event index + 1 (the cell hook; dsn.py _hook)

Outputs (deterministic: no timestamps, no absolute paths)
  OUT/POR<A>B<B>.DSN/GAME001.DAT   unchanged copy
  OUT/POR<A>B<B>.DSN/GEO<NNN>.DAT  the copy with one message event, one string and
                                   one cell hook; every other byte is unchanged
  OUT/text-event-report.md         the report (what was added and from where)
  OUT/text-event-report.json       the same, schema openua.por-text-event v1

Exit codes
  0  tier-a: pass (the loader-equivalent checks and the read-back all passed)
  1  tier-a: fail (the design and report are written; the failing checks are named)
  2  refusal: named error, nothing written
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_dsn_load_smoke as pls  # noqa: E402
import por_ecl_strings as ps  # noqa: E402
import por_ecl_text_diagnostic as diag  # noqa: E402
import por_map as pm  # noqa: E402
import por_ram_text_diff as rtd  # noqa: E402
import gfx_pic_binding as gpb  # noqa: E402
import por_to_frua as pf  # noqa: E402
from geo import ART_PIC_BIT, MAX_EVENTS, STRG_MAX_STR, Geo, GeoError  # noqa: E402
from por_convert import PorSourceError  # noqa: E402
from por_map import PorMapError  # noqa: E402
from por_walls import resolve_archive  # noqa: E402

SCHEMA = "openua.por-text-event"
SCHEMA_VERSION = 1
TOOL = "tools/por_text_event.py"
STATUS = "TIER-A TEXT-EVENT ADDER (one text event; playable: false)"
GATE_SCHEMA = "openua.por-text-gate"
GRID = pm.GRID_W                     # 16: the converter's area size
GAME_NAME = "GAME001.DAT"
GAME_START_OFF = 48                  # GAME001.DAT byte 48: start area (geo.py)
GAME_ENTRY_OFF = 49
ECL_STEM = "ECL"
EVENT_MESSAGE = 2                    # geo.EVENT_TYPES[2] = "Message / Text"
EVENT_MESSAGE_NAME = "Message / Text"
EVENT_SIZE = 20                      # geo.EVENT_SIZE; one ENCR record
CONFIRM_MASK = 0x1f                  # geo.Geo.set_message default: confirm every line
INDEX_MAX_BYTES = 254                # strg_write: packed length must fit the index byte
REPORT_JSON = "text-event-report.json"
REPORT_MD = "text-event-report.md"
PASS = "pass"
FAIL = "fail"

DSN_RE = re.compile(r"^POR(\d+)B(\d+)\.DSN$", re.IGNORECASE)
GEO_RE = re.compile(r"^GEO(\d{3})\.DAT$", re.IGNORECASE)
ECL_REF_RE = re.compile(r"^ECL(\d+)\.DAX/(\d+)$")

OBSERVATION = (
	"The link 'this PoR cell triggers this string' is an OBSERVATION from a live "
	"probe: the cell (x, y) and facing, and the strings matched in that cell's RAM "
	"(data/work/por-text/ev-reload1, read through tools/por_text_gate.py). It is NOT "
	"a decoded ECL trigger. The ECL event that displays this text was not read, and "
	"the cell hook written here is this tool's choice, made so the event exists and "
	"reads back. Nothing was loaded or run by OpenUA: no engine, emulator or "
	"GameLink was used by this tool."
)

LIMITATIONS = [
	"Nothing was loaded or run by OpenUA. The checks are loader-equivalent host "
	"readings of the written bytes (tools/por_dsn_load_smoke.py) and a read-back "
	"through tools/geo.py. A pass does not show the message appears in play.",
	"The cell link is an observation from a live probe, not a decoded ECL trigger "
	"(see OBSERVATION above).",
	"The cell placement (por_map.build_openua_geo, source (x,y) -> cell(col=y,row=x)) "
	"is the unvalidated transpose fit.",
	"The string is decoded with the 6-bit zero-skip codec. The M3 gate in the input "
	"is reported with its own verdict; the codec is a hypothesis until that gate "
	"is met.",
	"The message fires from the cell hook as tools/dsn.py's demo assumes (entry "
	"cell -> message). That the engine fires it on entering the cell is not verified.",
	"Only the STRG index limit is enforced (254 packed bytes per string, "
	"geo.strg_write). No per-line display width is documented in the repo, so none "
	"is enforced.",
	"dsn.py has no event or string writer and no reader. The writers used are "
	"geo.Geo.set_message, Geo.strg_write and Geo.set_cell; the read-back uses "
	"geo.Geo.parse.",
	"The event uses the default condition (always) and fires on every entry "
	"(once_only is false).",
]


class Refusal(Exception):
	"""A named refusal: the inputs cannot be used, and nothing is written."""


def _sha(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def packed_len(chars: int) -> int:
	"""Packed bytes of one string of `chars` characters, as geo.strg_write packs
	it: chars plus the NUL terminator, four 6-bit codes per three bytes."""
	codes = chars + 1
	return (codes // 4) * 3 + (0, 1, 2, 3)[codes % 4]


def max_text_chars(limit: int = INDEX_MAX_BYTES) -> int:
	"""The longest string whose packed length fits the STRG index byte."""
	n = 0
	while packed_len(n + 1) <= limit:
		n += 1
	return n


FRUA_MAX_CHARS = max_text_chars()    # 337 for the 254-byte index rule


# --------------------------------------------------------------------------
# Arguments and the design folder
# --------------------------------------------------------------------------

def parse_cell(text: str) -> tuple[int, int]:
	parts = [p.strip() for p in str(text).split(",")]
	if len(parts) != 2:
		raise Refusal("--cell expects X,Y, got %r" % (text,))
	try:
		x, y = (int(p, 10) for p in parts)
	except ValueError:
		raise Refusal("--cell expects two decimal integers, got %r" % (text,))
	if not (0 <= x < GRID and 0 <= y < GRID):
		raise Refusal("--cell (%d,%d) is outside the %dx%d grid (0..%d)"
					  % (x, y, GRID, GRID, GRID - 1))
	return x, y


def find_design(design: Path) -> dict:
	"""Exactly one *.DSN folder with GAME001.DAT and one GEO file, read in full."""
	if not design.is_dir():
		raise Refusal("--design is not a folder")
	dsns = sorted(p for p in design.iterdir()
				  if p.is_dir() and p.name.upper().endswith(".DSN"))
	if len(dsns) != 1:
		raise Refusal("--design must hold exactly one *.DSN folder, found %d"
					  % len(dsns))
	folder = dsns[0]
	m = DSN_RE.match(folder.name)
	if not m:
		raise Refusal("design folder %r is not named POR<area>B<block>.DSN"
					  % folder.name)
	if any(p.is_dir() for p in folder.iterdir()):
		raise Refusal("design folder holds a subfolder; expected flat files only")
	files = {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}
	by_upper = {n.upper(): n for n in files}
	if GAME_NAME not in by_upper:
		raise Refusal("design folder has no GAME001.DAT")
	game = files[by_upper[GAME_NAME]]
	if len(game) <= GAME_ENTRY_OFF:
		raise Refusal("GAME001.DAT is too short to hold the start area")
	start = game[GAME_START_OFF]
	geos = [n for n in files if GEO_RE.match(n)]
	if len(geos) != 1:
		raise Refusal("design must hold exactly one GEO file (one area), found %d"
					  % len(geos))
	geo_name = geos[0]
	if int(GEO_RE.match(geo_name).group(1)) != start:
		raise Refusal("the GEO file %s is not the start area %d (GAME001.DAT byte 48)"
					  % (geo_name, start))
	area, block = int(m.group(1)), int(m.group(2))
	if area != start:
		raise Refusal("design name says area %d but the start area is %d"
					  % (area, start))
	return {"folder": folder, "name": folder.name, "area": area, "block": block,
			"start": start, "files": files, "geo_name": geo_name,
			"game_name": by_upper[GAME_NAME]}


# --------------------------------------------------------------------------
# The gate JSON: which strings the probe matched in the cell
# --------------------------------------------------------------------------

def load_gate(path: Path) -> dict:
	try:
		raw = path.read_bytes()
		doc = json.loads(raw.decode("utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal("--gate-json cannot be read as JSON: %s" % exc)
	if not isinstance(doc, dict) or doc.get("schema") != GATE_SCHEMA:
		raise Refusal("--gate-json is not a %s document" % GATE_SCHEMA)
	if not isinstance(doc.get("cells"), list) or not isinstance(doc.get("strings"), list):
		raise Refusal("--gate-json has no cells or strings list")
	doc["_sha256"] = _sha(raw)
	return doc


def select_record(gate: dict, x: int, y: int) -> dict:
	"""The first record in file order for this PoR cell that holds a matched
	string and status ok. Other records for the cell are only counted."""
	at_cell = [(i, c) for i, c in enumerate(gate["cells"])
			   if c.get("x") == x and c.get("y") == y]
	if not at_cell:
		raise Refusal("the gate JSON has no record for PoR cell (%d,%d)" % (x, y))
	usable = [(i, c) for i, c in at_cell
			  if c.get("exact_strings") and c.get("status") == "ok"]
	if not usable:
		raise Refusal("the gate JSON records no matched string for PoR cell (%d,%d)"
					  % (x, y))
	index, rec = usable[0]
	return {"index": index, "record": rec, "records_for_cell": len(at_cell),
			"strings_in_record": len(rec["exact_strings"])}


def select_string(gate: dict, rec: dict) -> dict:
	"""The most specific matched string of the record (fewest cells), found in the gate's
	string list for this cell, with its ECL source for the record's block."""
	ref = ECL_REF_RE.match(str(rec.get("ecl_block", "")))
	if not ref:
		raise Refusal("the record's ECL block %r is not ECL<n>.DAX/<id>"
					  % rec.get("ecl_block"))
	area, block_id = int(ref.group(1)), int(ref.group(2))
	# Most specific string first: a string matched in many cells is a generic
	# prompt ("PRESS <RETURN> ..."), not this cell's message. Ties: file order.
	def _spread(t):
		return min([len(e.get("cells", [])) for e in gate["strings"]
					if e.get("text") == t and rec["cell"] in e.get("cells", [])] or [10 ** 9])
	text = min(enumerate(rec["exact_strings"]), key=lambda it: (_spread(it[1]), it[0]))[1]
	entries = [s for s in gate["strings"]
			   if s.get("text") == text and rec["cell"] in s.get("cells", [])]
	if not entries:
		raise Refusal("string %r is not in the gate JSON for cell %s"
					  % (text, rec["cell"]))
	entry = entries[0]
	want = "ECL%d.DAX" % area
	for src in entry.get("sources", []):
		if src.get("archive") == want and src.get("block_id") == block_id:
			if not isinstance(src.get("operand_offset"), int):
				raise Refusal("the gate source for %r has no operand offset" % text)
			return {"text": text, "entry": entry, "source": src,
					"area": area, "block_id": block_id}
	raise Refusal("the gate JSON gives no source for %r in %s block %d"
				  % (text, want, block_id))


# --------------------------------------------------------------------------
# The install: decode the string from the ECL block (read only)
# --------------------------------------------------------------------------

def read_payload(install: Path, area: int, block_id: int, offset: int) -> dict:
	"""Decode the inline string at `offset` of ECL<area>.DAX block `block_id`
	with the catalogue's decoder. The payload's bytes come from the census walk,
	and its sha is checked against the block walk before anything is decoded."""
	name = "ECL%d.DAX" % area
	path = resolve_archive(install, ECL_STEM, area)
	if path is None:
		raise Refusal("%s not found in the install or its POOLRAD folder" % name)
	try:
		prov, payloads = rtd.block_payloads(install, area, block_id)
	except (rtd.RamDiffError, PorSourceError, PorMapError) as exc:
		raise Refusal("%s block %d cannot be read: %s" % (name, block_id, exc))
	match = [p for p in payloads if p["operand_offset"] == offset]
	if not match:
		raise Refusal("%s block %d has no string at operand offset %d"
					  % (name, block_id, offset))
	pay = match[0]
	_rec, frames, _skipped, _diags = ps.census_archive(path, name)
	frs = [f for f in frames
		   if f["toc_index"] == prov["toc_index"] and f["operand_offset"] == offset]
	if not frs:
		raise Refusal("internal: census has no frame at offset %d" % offset)
	payload = bytes.fromhex(frs[0]["payload_hex"])
	if _sha(payload) != pay["payload_sha256"] or len(payload) != pay["declared_length"]:
		raise Refusal("%s offset %d: payload bytes disagree with the block walk"
					  % (name, offset))
	decoded = diag.decode_payload(payload)["text"]
	return {"text": decoded, "archive": name, "archive_sha256": prov["file_sha256"],
			"archive_bytes": prov["file_bytes"], "block_id": block_id,
			"toc_index": prov["toc_index"], "payload_index": pay["index"],
			"operand_offset": offset, "declared_length": pay["declared_length"],
			"payload_sha256": pay["payload_sha256"],
			"framings": sorted(pay["framings"]),
			"decoder": "por_ecl_text_diagnostic.decode_payload (6bit-zero-skip)"}


# --------------------------------------------------------------------------
# The text as the FRUA string table stores it
# --------------------------------------------------------------------------

def fit_text(decoded: str, allow_truncate: bool) -> tuple[str, list[dict]]:
	"""Fold to the STRG alphabet only where the format requires it, and cut to the
	FRUA limit only with --allow-truncate. Every change is returned."""
	transforms: list[dict] = []
	out = []
	folded = 0
	for ch in decoded:
		o = ord(ch)
		if 97 <= o <= 122:             # STRG has no lower case (geo.py)
			out.append(chr(o - 32))
			folded += 1
		elif 32 <= o <= 95:
			out.append(ch)
		else:
			raise Refusal("character %r cannot be stored in the STRG 6-bit alphabet"
						  % ch)
	text = "".join(out)
	if folded:
		transforms.append({"kind": "case-folded", "characters": folded,
						   "reason": "STRG stores upper case only (geo.py)"})
	if len(text) > FRUA_MAX_CHARS:
		if not allow_truncate:
			raise Refusal("string is %d characters; the FRUA string limit is %d "
						  "(254 packed bytes). Pass --allow-truncate to cut it."
						  % (len(text), FRUA_MAX_CHARS))
		transforms.append({"kind": "truncated", "from_chars": len(text),
						   "to_chars": FRUA_MAX_CHARS,
						   "reason": "FRUA string limit, 254 packed bytes "
									 "(geo.strg_write index byte)"})
		text = text[:FRUA_MAX_CHARS]
	return text, transforms


def existing_content(geo: Geo, strings: list[str]) -> dict:
	events = [i for i in range(MAX_EVENTS) if any(geo.event(i))]
	used = [i for i, s in enumerate(strings) if s]
	hooks = [(c, r) for c in range(geo.width) for r in range(geo.height)
			 if geo.cell_special(c, r)]
	return {"events": events, "strings": used, "hooks": hooks}


def _diff(a: bytes, b: bytes) -> list[int]:
	return [i for i, (p, q) in enumerate(zip(a, b)) if p != q]


def build_geo_bytes(geo: Geo, strings: list[str], text: str, col: int, row: int,
					ev: int, s_idx: int, picture: int = 0) -> bytes:
	"""Write the string, the event and the cell hook into `geo`; return its bytes.
	`strings` is what geo.strg_read() returned, so untouched slots keep SSI's bytes.
	picture 0 (default) writes no picture: byte 6 = 0 and byte 7 = 0, as before."""
	new = list(strings)
	new[s_idx] = text
	geo.strg_write(new)                              # preserves untouched slots
	geo.set_message(ev, text_ids=[s_idx + 1], picture=picture, confirm_mask=CONFIRM_MASK)
	c = geo.cell(col, row)
	geo.set_cell(col, row, walls=tuple(c[0:4]), special=ev + 1,
				 zone=geo.cell_zone(col, row), flags=c[5])
	return geo.build()


# --------------------------------------------------------------------------
# Read-back and the loader-equivalent checks
# --------------------------------------------------------------------------

def _check(checks: list, cid: str, ok: bool, detail: str, source: str) -> None:
	checks.append({"id": cid, "status": PASS if ok else FAIL,
				   "detail": detail, "source": source})


def readback_checks(src_geo: Geo, src_game: bytes, src_game_name: str,
					out_geo: bytes, out_game: bytes, ev: int, s_idx: int,
					col: int, row: int, text: str, decoded: str,
					src_hooks: list, copied_ok: bool) -> list[dict]:
	"""Checks on the GEO bytes as read back (`out_geo`, `out_game` are the files
	on disk) against the source area and the decoded install text."""
	checks: list[dict] = []
	_check(checks, "design-files-copied", copied_ok,
		   "every file other than the GEO is byte-identical to the source, on disk",
		   "copy of the generated design folder")
	_check(checks, "game001-unchanged", out_game == src_game,
		   "%s %s" % (src_game_name, "unchanged" if out_game == src_game else "CHANGED"),
		   "GAME001.DAT is not written by this tool")
	g2 = Geo.parse(out_geo)
	_check(checks, "geo-round-trip", g2.build() == out_geo,
		   "geo.Geo.parse then build() reproduces the GEO", "tools/geo.py Geo.parse/build")
	_check(checks, "hdr-unchanged", bytes(g2.hdr) == bytes(src_geo.hdr),
		   "HDR (dims, entry points, art binding) is unchanged",
		   "HDR is not written by this tool")
	# MAP: the only byte this tool may change is the target cell's hook byte, at
	# cell index height*col + row (geo.py _cell_off), byte 4 of 6.
	target = (src_geo.height * col + row) * 6 + 4
	map_diff = _diff(bytes(src_geo.map), bytes(g2.map))
	_check(checks, "map-changes-target-hook-only",
		   all(o == target for o in map_diff),
		   "MAP bytes changed: %s (target hook byte %d)"
		   % (map_diff or "none", target),
		   "a cell hook is the one MAP byte the event needs (dsn.py _hook)")
	ev_lo, ev_hi = ev * EVENT_SIZE, ev * EVENT_SIZE + EVENT_SIZE
	encr_diff = _diff(bytes(src_geo.encr), bytes(g2.encr))
	_check(checks, "encr-changes-event-slot-only",
		   all(ev_lo <= o < ev_hi for o in encr_diff),
		   "ENCR bytes changed: %d, all within event slot %d" % (len(encr_diff), ev),
		   "one 20-byte event record (geo.py EVENT_SIZE)")
	_check(checks, "event-type-message", g2.event_type(ev) == EVENT_MESSAGE,
		   "event %d type %d (%s)" % (ev, g2.event_type(ev), EVENT_MESSAGE_NAME),
		   "geo.py EVENT_TYPES 2; Geo.message")
	lines = g2.message(ev)["lines"]
	_check(checks, "event-lines-reference-string", lines == [s_idx + 1],
		   "event %d lines %r (1-based text id of string %d)" % (ev, lines, s_idx),
		   "jt232 reads string num-1 (docs/geo-format.md)")
	read = g2.strg_read()
	_check(checks, "string-text-readback", read[s_idx] == text,
		   "string %d reads back as %r" % (s_idx, read[s_idx][:60]),
		   "geo.Geo.strg_read")
	hook = g2.cell_special(col, row)
	_check(checks, "cell-reference",
		   hook == ev + 1 and g2.event_type(hook - 1) == EVENT_MESSAGE,
		   "cell (col %d, row %d) hook %d -> event %d" % (col, row, hook, hook - 1),
		   "cell byte 4 = event index + 1 (geo.py cell_special)")
	_check(checks, "text-matches-install-decode",
		   text == decoded or (len(text) < len(decoded) and decoded.startswith(text)),
		   "written %d chars, install decode %d chars (equal, or a reported "
		   "truncation)" % (len(text), len(decoded)),
		   "decoded from the install, not the gate JSON")
	hooks_now = sorted((c, r) for c in range(g2.width) for r in range(g2.height)
					   if g2.cell_special(c, r))
	want_hooks = sorted(set(src_hooks) | {(col, row)})
	_check(checks, "hooks-only-target-added", hooks_now == want_hooks,
		   "cell hooks now %d (was %d, plus the target)" % (len(hooks_now), len(src_hooks)),
		   "no other cell is hooked")
	return checks


def pic_binding_report(table: dict, res: dict, ev: int, pic: int, src: dict, frua_install) -> dict:
	"""The report block for --pic-bindings: the table, what was bound, unused rows, warnings."""
	fi = gpb.stock_install_from_env(frua_install)
	stock = gpb.stock_pic_ids(fi)
	if fi is None:
		note = "no FRUA install given (--frua-install or OPENUA_FRUA_DOS)"
	elif stock is None:
		note = "no DISK2 masters under the FRUA install"
	else:
		note = ""
	used = [{"event": ev, "pic": pic, "binding": res["binding"]}] if pic else []
	return gpb.check_bindings(table, used, stock=stock, stock_note=note,
							  design_names=list(src["files"].keys()))


def run(design: Path, gate_json: Path, install: Path, cell: str, out: Path, *,
		allow_truncate: bool = False, allow_existing: bool = False,
		pic_bindings=None, frua_install=None) -> dict:
	"""pic_bindings: None (default, no picture), a path to a tools/gfx_pic_binding.py JSON table,
	or a parsed table. frua_install: the FRUA install for the stock-id check (default: the
	OPENUA_FRUA_DOS folder when set; otherwise the check is skipped and the report says so)."""
	try:
		table = gpb.coerce(pic_bindings)
	except gpb.Refusal as exc:
		raise Refusal(str(exc))
	install = Path(install)
	if not install.is_dir():
		raise Refusal("--install is not a folder")
	x, y = parse_cell(cell)
	try:
		out_dir = pf.check_outdir(install, Path(out))
	except pf.Refusal as exc:
		raise Refusal(str(exc))
	src = find_design(Path(design))
	try:
		src_geo = Geo.parse(src["files"][src["geo_name"]])
	except GeoError as exc:
		raise Refusal("%s is not a valid GEO: %s" % (src["geo_name"], exc))
	gate = load_gate(Path(gate_json))
	sel = select_record(gate, x, y)
	chosen = select_string(gate, sel["record"])
	if chosen["area"] != src["area"] or chosen["block_id"] != src["block"]:
		raise Refusal("the gate names ECL%d.DAX block %d but the design is area %d "
					  "block %d" % (chosen["area"], chosen["block_id"],
									src["area"], src["block"]))
	pay = read_payload(install, chosen["area"], chosen["block_id"],
					   chosen["source"]["operand_offset"])
	decoded = pay["text"]
	gate_copy = chosen["text"]
	gate_is_prefix = decoded != gate_copy and decoded.startswith(gate_copy)
	if decoded != gate_copy and not gate_is_prefix:
		raise Refusal("the gate JSON copy of the string disagrees with the install "
					  "decode at offset %d; nothing written"
					  % pay["operand_offset"])
	text, transforms = fit_text(decoded, allow_truncate)

	# Everything below is in memory. The design is only written after the last
	# refusal, so a refused run leaves no folder behind.
	geo = Geo.parse(src["files"][src["geo_name"]])
	strings = geo.strg_read()
	existing = existing_content(geo, strings)
	if (existing["events"] or existing["strings"] or existing["hooks"]) \
			and not allow_existing:
		raise Refusal("the area already holds events %s, strings %s or hooks %s; "
					  "pass --allow-existing to add to it"
					  % (existing["events"][:5], existing["strings"][:5],
						 existing["hooks"][:5]))
	free_events = [i for i in range(MAX_EVENTS) if i not in existing["events"]]
	if not free_events:
		raise Refusal("no free event slot (%d events per area)" % MAX_EVENTS)
	free_strings = [i for i, s in enumerate(strings) if not s]
	if not free_strings:
		raise Refusal("no free string slot (%d strings per area)" % STRG_MAX_STR)
	ev, s_idx = free_events[0], free_strings[0]
	col, row = y, x                                   # por_map.build_openua_geo
	if not (0 <= col < geo.width and 0 <= row < geo.height):
		raise Refusal("cell (%d,%d) is outside the area's %dx%d grid"
					  % (x, y, geo.width, geo.height))
	if geo.cell_special(col, row):
		raise Refusal("FRUA cell (col %d, row %d) already has an event hook (%d)"
					  % (col, row, geo.cell_special(col, row)))
	wall_bytes = [geo.cell(col, row)[k] for k in range(4)]
	try:
		res = gpb.resolve(table, text=decoded, event=ev)
		pic = res["pic"]
	except gpb.Refusal as exc:
		raise Refusal(str(exc))
	try:
		out_geo = build_geo_bytes(geo, strings, text, col, row, ev, s_idx, picture=pic)
	except GeoError as exc:
		raise Refusal("cannot store the string: %s" % exc)

	out_files = dict(src["files"])
	out_files[src["geo_name"]] = out_geo

	# Write the folder, then read every file back from disk for the checks.
	folder = out_dir / src["name"]
	out_dir.mkdir(parents=True, exist_ok=True)
	folder.mkdir()
	for name, data in out_files.items():
		(folder / name).write_bytes(data)
	on_disk = {n: (folder / n).read_bytes() for n in out_files}
	copied_ok = all(on_disk[n] == src["files"][n]
					for n in src["files"] if n != src["geo_name"])

	checks = readback_checks(
		src_geo, src["files"][src["game_name"]], src["game_name"],
		on_disk[src["geo_name"]], on_disk[src["game_name"]], ev, s_idx, col, row,
		text, decoded, existing["hooks"], copied_ok)
	smoke = pls.validate_folder(folder)
	checks.append({"id": "loader-smoke",
				   "status": PASS if smoke["verdict"] == PASS else FAIL,
				   "detail": "tools/por_dsn_load_smoke verdict %s (%d checks)"
							 % (smoke["verdict"], len(smoke["checks"])),
				   "source": "boot.c jt198/jt361 host equivalents"})
	if pic:
		ev_bytes = Geo.parse(on_disk[src["geo_name"]]).event(ev)
		ok_pic = ev_bytes[6] == pic and ev_bytes[7] == ART_PIC_BIT
		checks.append({"id": "picture-bytes", "status": PASS if ok_pic else FAIL,
					   "detail": "event %d reads back byte 6 = %d (the picture) and byte 7 = %d "
								 "(bit 7 = PIC arm)" % (ev, ev_bytes[6], ev_bytes[7]),
					   "source": "tools/gfx_pic_binding.py; tools/geo.py art_byte_for_picture"})
	verdict = PASS if all(c["status"] == PASS for c in checks) else FAIL

	doc = build_doc(src=src, gate=gate, sel=sel, chosen=chosen, pay=pay,
					x=x, y=y, col=col, row=row, ev=ev, s_idx=s_idx, text=text,
					decoded=decoded, gate_copy=gate_copy,
					gate_is_prefix=gate_is_prefix, transforms=transforms,
					checks=checks, smoke=smoke, verdict=verdict,
					existing=existing, wall_bytes=wall_bytes,
					out_files=out_files, gate_name=Path(gate_json).name)
	if table is not None:
		doc["pic_binding"] = pic_binding_report(table, res, ev, pic, src, frua_install)
		if pic:
			doc["event"]["picture"] = pic
	(out_dir / REPORT_JSON).write_text(
		json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
	(out_dir / REPORT_MD).write_text(render_md(doc), encoding="utf-8")
	return doc


def build_doc(*, src, gate, sel, chosen, pay, x, y, col, row, ev, s_idx, text,
			  decoded, gate_copy, gate_is_prefix, transforms, checks, smoke,
			  verdict, existing, wall_bytes, out_files, gate_name) -> dict:
	rec = sel["record"]
	entry = chosen["entry"]
	gate_res = gate.get("gate") or {}
	return {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"tool": TOOL,
		"status": STATUS,
		"playable": False,
		"runtime_loaded": False,
		"engine_executed": False,
		"observation": OBSERVATION,
		"design": {
			"folder": src["name"],
			"area": src["area"],
			"block": src["block"],
			"start_area": src["start"],
			"geo_file": src["geo_name"],
			"existing_events": existing["events"],
			"existing_strings": existing["strings"],
			"existing_hooks": [list(h) for h in existing["hooks"]],
			"files_in": {n: {"bytes": len(b), "sha256": _sha(b)}
						 for n, b in sorted(src["files"].items())},
			"files_out": {n: {"bytes": len(b), "sha256": _sha(b)}
						  for n, b in sorted(out_files.items())},
		},
		"cell": {
			"por": {"x": x, "y": y},
			"frua": {"col": col, "row": row},
			"mapping": "por_map.build_openua_geo: source (x,y) -> cell(col=y,row=x); "
					   "the one-route transpose fit, NOT independently validated",
			"frua_wall_bytes_NESW": wall_bytes,
		},
		"gate": {
			"file": gate_name,
			"sha256": gate["_sha256"],
			"gate_result": gate_res.get("result"),
			"accepted": gate.get("accepted"),
			"distinct_exact_strings": gate_res.get("distinct_exact_strings"),
			"required_strings": gate_res.get("required_strings"),
			"record": {
				"cell_id": rec["cell"],
				"run": rec.get("run"),
				"facing": rec.get("facing"),
				"index_in_file": sel["index"],
				"records_for_cell": sel["records_for_cell"],
				"strings_in_record": sel["strings_in_record"],
				"chosen": "exact string matched in the fewest cells (ties: file order)",
				"ecl_block": rec.get("ecl_block"),
			},
			"string_matched_in_cells": len(entry.get("cells", [])),
			"string_framing_from_gate": entry.get("framing"),
		},
		"string": {
			"text": text,
			"chars": len(text),
			"decoded_chars": len(decoded),
			"gate_copy_chars": len(gate_copy),
			"gate_copy_equals_install_decode": decoded == gate_copy,
			"gate_copy_is_prefix_of_install_decode": gate_is_prefix,
			"other_strings_in_record_not_used": list(rec["exact_strings"][1:]),
			"source": {
				"archive": pay["archive"],
				"archive_sha256": pay["archive_sha256"],
				"archive_bytes": pay["archive_bytes"],
				"block_id": pay["block_id"],
				"toc_index": pay["toc_index"],
				"payload_index": pay["payload_index"],
				"operand_offset": pay["operand_offset"],
				"declared_length": pay["declared_length"],
				"payload_sha256": pay["payload_sha256"],
				"framings": pay["framings"],
				"decoder": pay["decoder"],
			},
			"string_index": s_idx,
			"text_id": s_idx + 1,
			"packed_bytes": packed_len(len(text)),
		},
		"event": {
			"index": ev,
			"type": EVENT_MESSAGE,
			"type_name": EVENT_MESSAGE_NAME,
			"writer": "tools/geo.py Geo.set_message (dsn.py demo uses the same call)",
			"condition": "always (cond 0)",
			"once_only": False,
			"confirm_mask": CONFIRM_MASK,
			"cell_hook_value": ev + 1,
		},
		"transformations": transforms,
		"checks": checks,
		"loader_smoke": {
			"verdict": smoke["verdict"],
			"checks": [{"id": c["id"], "status": c["status"]} for c in smoke["checks"]],
		},
		"tier_a": verdict,
		"limitations": LIMITATIONS,
	}


def render_md(doc: dict) -> str:
	s, c, e, g = doc["string"], doc["cell"], doc["event"], doc["gate"]
	src = s["source"]
	lines = [
		"# Tier A text event: %s" % doc["design"]["folder"],
		"",
		"Status: %s. Nothing here was loaded or run by OpenUA." % doc["status"],
		"",
		"## Observation, not a decoded trigger",
		"",
		doc["observation"],
		"",
		"## Cell mapping",
		"",
		"- PoR cell x=%d, y=%d -> FRUA cell col=%d, row=%d."
		% (c["por"]["x"], c["por"]["y"], c["frua"]["col"], c["frua"]["row"]),
		"- Placement: %s." % c["mapping"],
		"- Gate record %s, facing %s, run %s. %d record(s) for this cell; %d "
		"string(s) in the chosen record. The one matched in the fewest cells is used (ties: file order)."
		% (g["record"]["cell_id"], g["record"]["facing"], g["record"]["run"],
		   g["record"]["records_for_cell"], g["record"]["strings_in_record"]),
		"",
		"## The string",
		"",
		"- Text (%d chars): `%s`" % (s["chars"], s["text"]),
		"- Matched in %d gate cell(s); gate framing label: %s."
		% (g["string_matched_in_cells"], g["string_framing_from_gate"]),
		"- Source: %s, block %d (TOC index %d), payload index %d, operand offset %d, "
		"declared %d bytes, framings %s."
		% (src["archive"], src["block_id"], src["toc_index"], src["payload_index"],
		   src["operand_offset"], src["declared_length"], ", ".join(src["framings"])),
		"- Archive sha256 %s; payload sha256 %s."
		% (src["archive_sha256"], src["payload_sha256"]),
		"- Decoder: %s." % src["decoder"],
		"- Gate copy equals the install decode: %s; is a prefix of it: %s."
		% ("yes" if s["gate_copy_equals_install_decode"] else "no",
		   "yes" if s["gate_copy_is_prefix_of_install_decode"] else "no"),
		"- Other strings matched in the chosen record, NOT written: %s."
		% (", ".join("`%s`" % t for t in s["other_strings_in_record_not_used"])
		   or "none"),
		"",
		"## Event",
		"",
		"- Event %d, type %d (%s), cell hook %d, string %d (text id %d), packed %d bytes."
		% (e["index"], e["type"], e["type_name"], e["cell_hook_value"],
		   s["string_index"], s["text_id"], s["packed_bytes"]),
		"- Writer: %s." % e["writer"],
		"",
		"## Transformations",
		"",
	]
	if doc["transformations"]:
		for t in doc["transformations"]:
			lines.append("- %s: %s" % (t["kind"],
									   {k: v for k, v in t.items() if k != "kind"}))
	else:
		lines.append("- none: the text is written exactly as the install decodes it.")
	lines += ["", "## Checks", "", "| Check | Status | Detail |", "|---|---|---|"]
	for ch in doc["checks"]:
		lines.append("| `%s` | %s | %s |"
					 % (ch["id"], ch["status"], ch["detail"].replace("|", "/")))
	lines += ["", "tier-a: %s" % doc["tier_a"], "", "## Limitations", ""]
	lines += ["- " + t for t in doc["limitations"]]
	if "pic_binding" in doc:
		pb = doc["pic_binding"]
		lines += ["", "## Picture binding (--pic-bindings)", "",
				  "- table: `%s`, sha256 %s; stock-id check: %s."
				  % (pb["file"], pb["sha256"], pb["stock_check"]),
				  "- bound: %s." % (", ".join("event %d -> picture %d" % (b["event"], b["pic"])
											 for b in pb["bound"]) or "none (no binding matched this event)"),
				  "- unused rows: %d." % len(pb["unused"])]
		lines += ["- WARNING: " + w for w in pb["warnings"]]
	return "\n".join(lines) + "\n"


def main(argv: Optional[list] = None) -> int:
	ap = argparse.ArgumentParser(
		description="Add one text/message event from a Pool of Radiance text "
					"observation to a Tier-A design folder. playable: false.")
	ap.add_argument("--design", required=True, metavar="DIR",
					help="folder holding one POR<A>B<B>.DSN (from tools/por_to_frua.py)")
	ap.add_argument("--gate-json", required=True, metavar="FILE",
					help="tools/por_text_gate.py JSON (openua.por-text-gate)")
	ap.add_argument("--install", required=True, metavar="DIR",
					help="the Pool of Radiance folder (read only)")
	ap.add_argument("--cell", required=True, metavar="X,Y",
					help="the PoR cell, 0..15 each")
	ap.add_argument("--out", required=True, metavar="DIR",
					help="new or empty output folder inside a data folder")
	ap.add_argument("--allow-truncate", action="store_true",
					help="cut a string longer than the FRUA limit (reported)")
	ap.add_argument("--allow-existing", action="store_true",
					help="add to an area that already has events, strings or hooks")
	ap.add_argument("--pic-bindings", metavar="FILE", default=None,
					help="OPTIONAL picture binding table (schema openua.pic-bindings, see "
						 "tools/gfx_pic_binding.py). Default: none, no picture.")
	ap.add_argument("--frua-install", metavar="DIR", default=None,
					help="FRUA install for the stock-id warning check (read only); default: "
						 "the OPENUA_FRUA_DOS folder when set, else the check is skipped")
	args = ap.parse_args(argv)
	try:
		doc = run(Path(args.design), Path(args.gate_json), Path(args.install),
				  args.cell, Path(args.out), allow_truncate=args.allow_truncate,
				  allow_existing=args.allow_existing, pic_bindings=args.pic_bindings,
				  frua_install=args.frua_install)
	except Refusal as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return 2
	print("STATUS: %s" % STATUS)
	for ch in doc["checks"]:
		print("  %-4s  %-30s  %s" % (ch["status"].upper(), ch["id"], ch["detail"]))
	print("tier-a: %s (loader-equivalent host checks; engine NOT run, no runtime "
		  "load claimed)" % doc["tier_a"])
	print("wrote %s, %s, %s" % (doc["design"]["folder"], REPORT_JSON, REPORT_MD))
	return 0 if doc["tier_a"] == PASS else 1


if __name__ == "__main__":
	sys.exit(main())
