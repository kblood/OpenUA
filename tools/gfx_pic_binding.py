#!/usr/bin/env python3
"""G-ART P1: the picture binding table. Binds a converted event to a FRUA PIC id.

Used by the event converters (tools/por_text_event.py, tools/por_encounter_events.py) through
their `--pic-bindings FILE` option. Default: NO table, so no event gets a picture and every
converted event keeps byte 6 = 0 and byte 7 = 0, as before.

What a binding does
  A binding names one event and gives its FRUA picture id. The converter writes byte 6 = pic
  and byte 7 bit 7 (tools/geo.py art_byte_for_picture): bit 7 set is the PIC arm (the id is
  looked up in PIC%c1%03d.TLB, the letter by id band). A picture needs no other change to
  the event. Whether the picture is drawn in DOS is a separate question (docs/gfx-p1-*.md).

Schema `openua.pic-bindings`, version 1 (JSON):

    {
      "schema": "openua.pic-bindings",
      "version": 1,
      "bindings": [
        {"text": "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.", "pic": 235, "note": "optional"},
        {"encounter": "t-1", "pic": 236},
        {"event": 7, "pic": 237}
      ]
    }

  Each binding has EXACTLY ONE key that says which event it applies to:
    "text"       the PoR text of a text (message) event: the decoded text as the converter
                 reads it from the install (matched case-insensitively, whitespace collapsed).
    "encounter"  the encounter id of an encounter manifest entry (tools/por_encounter_events).
    "event"      a GEO event slot index (0..99) that the converter writes in that GEO.
  "pic" is the FRUA PIC id: an integer 1..239. 0 means no picture and is refused (leave the
  binding out instead). 240..255 are bigpics, a different path, and are refused here.
  "note" is free text, kept in the report. No other keys are accepted.

  A binding that matches no event in a run is listed as unused in the report; it is not an
  error, because one table can serve several areas. Two matching bindings that give different
  pictures for the same event are refused.

Stock-id and per-id-file checks (warnings, never refusals)
  A picture id that exists in a stock PIC master (DISK2\\PICA.TLB .. PICF.TLB, id table read
  only) draws the STOCK picture in the PIC arm (A4h W1), so a PoR picture bound to such an id
  would show the wrong picture. Read only, and only when the FRUA install is known: the
  `--frua-install` argument or the OPENUA_FRUA_DOS folder. Without it the check is skipped
  and the report says so.
  A non-stock id needs a per-id file PIC<letter>1<id:03d>.TLB in the design folder (A4h W2).
  When the design folder is known and no such file is in it, a warning says so.

Refusals (named, before anything is written): not a JSON object, wrong schema or version,
unknown key, not exactly one event key, a bad type or range, a duplicate binding for one event
key, a file that does not exist.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gfx_dos_tlb as dt  # noqa: E402
from gfx_pic_convert import pic_letter  # noqa: E402

SCHEMA = "openua.pic-bindings"
SCHEMA_VERSION = 1
ENV_FRUA = "OPENUA_FRUA_DOS"
PIC_MIN = 1
PIC_MAX = 239                 # 240..255 are bigpics (geo.PIC_ID_MAX): not bound here
EVENT_MAX = 99                # geo.MAX_EVENTS - 1
KEYS = ("text", "encounter", "event")
ALLOWED = set(KEYS) | {"pic", "note"}
STOCK_MASTERS = ("PICA", "PICB", "PICC", "PICD", "PICE", "PICF")


class Refusal(Exception):
	pass


def _sha256(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def norm_text(text: str) -> str:
	"""The text key: upper case, whitespace collapsed (the text as the STRG table holds it)."""
	return " ".join(str(text).split()).upper()


def _is_int(x) -> bool:
	return isinstance(x, int) and not isinstance(x, bool)


def validate_pic(pic, where: str = "pic") -> int:
	if not _is_int(pic):
		raise Refusal("%s: a picture id must be an integer, got %r" % (where, pic))
	if pic == 0:
		raise Refusal("%s: picture 0 means no picture; leave the binding out instead" % where)
	if PIC_MAX < pic <= 255:
		raise Refusal("%s: picture %d is a bigpic (240..255), a different path; not bound here"
					  % (where, pic))
	if not PIC_MIN <= pic <= PIC_MAX:
		raise Refusal("%s: picture %d outside %d..%d" % (where, pic, PIC_MIN, PIC_MAX))
	return pic


def parse_doc(doc, source: str = "bindings") -> dict:
	"""Validate a decoded binding table. -> {"bindings": [...], "source": str}. Raises Refusal."""
	if not isinstance(doc, dict):
		raise Refusal("%s: the table must be a JSON object" % source)
	if doc.get("schema") != SCHEMA:
		raise Refusal("%s: schema must be %r, got %r" % (source, SCHEMA, doc.get("schema")))
	if doc.get("version") != SCHEMA_VERSION:
		raise Refusal("%s: version must be %d, got %r" % (source, SCHEMA_VERSION, doc.get("version")))
	extra = set(doc) - {"schema", "version", "bindings", "description"}
	if extra:
		raise Refusal("%s: unknown top-level key(s) %s" % (source, sorted(extra)))
	rows = doc.get("bindings")
	if not isinstance(rows, list):
		raise Refusal("%s: \"bindings\" must be a list" % source)
	out: List[dict] = []
	seen = {}
	for i, row in enumerate(rows):
		w = "%s binding %d" % (source, i)
		if not isinstance(row, dict):
			raise Refusal("%s: must be an object" % w)
		bad = set(row) - ALLOWED
		if bad:
			raise Refusal("%s: unknown key(s) %s" % (w, sorted(bad)))
		keys = [k for k in KEYS if k in row]
		if len(keys) != 1:
			raise Refusal("%s: needs exactly one of %s, got %s" % (w, "/".join(KEYS), keys or "none"))
		kind = keys[0]
		val = row[kind]
		if kind in ("text", "encounter"):
			if not isinstance(val, str) or not val.strip():
				raise Refusal("%s: %s must be a non-empty string" % (w, kind))
			key = norm_text(val) if kind == "text" else val.strip()
		else:
			if not _is_int(val) or not 0 <= val <= EVENT_MAX:
				raise Refusal("%s: event must be an integer 0..%d" % (w, EVENT_MAX))
			key = val
		pic = validate_pic(row.get("pic"), w)
		note = row.get("note", "")
		if not isinstance(note, str):
			raise Refusal("%s: note must be a string" % w)
		ident = (kind, key)
		if ident in seen:
			raise Refusal("%s: duplicate %s %r (also binding %d)" % (w, kind, val, seen[ident]))
		seen[ident] = i
		out.append({"index": i, "kind": kind, "key": key, "pic": pic, "note": note})
	return {"source": source, "bindings": out}


def load_bindings(path) -> dict:
	"""Read and validate a binding JSON file (read only). -> parse_doc result + file, sha256."""
	p = Path(path)
	if not p.is_file():
		raise Refusal("--pic-bindings file not found: %s" % p)
	raw = p.read_bytes()
	try:
		doc = json.loads(raw.decode("utf-8"))
	except (UnicodeDecodeError, json.JSONDecodeError) as exc:
		raise Refusal("--pic-bindings %s is not valid UTF-8 JSON: %s" % (p.name, exc))
	res = parse_doc(doc, source=p.name)
	res["file"] = p.name
	res["sha256"] = _sha256(raw)
	return res


def coerce(bindings) -> Optional[dict]:
	"""None -> None; a path -> load_bindings; an already-parsed table -> itself."""
	if bindings is None:
		return None
	if isinstance(bindings, (str, Path)):
		return load_bindings(bindings)
	if isinstance(bindings, dict) and "bindings" in bindings and "source" in bindings:
		return bindings
	raise Refusal("pic_bindings must be None, a path or a parsed table")


def resolve(table: Optional[dict], *, text: Optional[str] = None,
			encounter: Optional[str] = None, event: Optional[int] = None) -> dict:
	"""The picture for one event. -> {"pic": int (0 = none), "binding": index or None}.
	Matches every binding whose key equals one of the given keys. Conflicting pictures refuse."""
	if table is None:
		return {"pic": 0, "binding": None}
	hits = []
	for b in table["bindings"]:
		if b["kind"] == "text" and text is not None and norm_text(text) == b["key"]:
			hits.append(b)
		elif b["kind"] == "encounter" and encounter is not None and str(encounter) == b["key"]:
			hits.append(b)
		elif b["kind"] == "event" and event is not None and event == b["key"]:
			hits.append(b)
	if not hits:
		return {"pic": 0, "binding": None}
	pics = {b["pic"] for b in hits}
	if len(pics) > 1:
		raise Refusal("bindings %s give different pictures %s for one event"
					  % ([b["index"] for b in hits], sorted(pics)))
	return {"pic": hits[0]["pic"], "binding": hits[0]["index"]}


def stock_pic_ids(install: Optional[Path]) -> Optional[dict]:
	"""-> {pic id: master name} from the stock PIC masters under <install>/DISK2 (read only), or
	None when no install is known. Each master's id table is read with gfx_dos_tlb.read_master."""
	if install is None:
		return None
	root = Path(install) / "DISK2"
	if not root.is_dir():
		return None
	ids = {}
	for name in STOCK_MASTERS:
		f = root / ("%s.TLB" % name)
		if not f.is_file():
			continue
		try:
			table, _sets, _ptrs = dt.read_master(f.read_bytes())
		except dt.Refusal:
			continue
		for set_id, _ptr in table:
			ids.setdefault(int(set_id), name)
	return ids


def stock_install_from_env(explicit: Optional[str] = None) -> Optional[Path]:
	v = explicit or os.environ.get(ENV_FRUA)
	return Path(v) if v else None


def per_id_file_name(pic: int) -> str:
	return "PIC%s1%03d.TLB" % (pic_letter(pic), pic)


def design_has_pic_file(names: Iterable[str], pic: int) -> bool:
	want = per_id_file_name(pic).upper()
	return any(str(n).upper() == want for n in names)


def check_bindings(table: dict, used: Sequence[dict], *, stock: Optional[dict],
				   stock_note: str, design_names: Optional[Iterable[str]] = None) -> dict:
	"""The report block for one run. `used` = the events actually bound: dicts with keys
	event, pic, binding (index). Returns warnings and the unused bindings."""
	warnings: List[str] = []
	if stock is None:
		stock_status = "skipped: %s" % stock_note
	else:
		stock_status = "checked against the stock PIC masters (%d ids)" % len(stock)
	names = list(design_names) if design_names is not None else None
	for u in used:
		pic = u["pic"]
		if stock is not None and pic in stock:
			warnings.append("picture %d is also a stock id in %s: the PIC arm draws the stock picture "
							"(A4h W1), not the PoR one" % (pic, stock[pic]))
		elif names is not None and not design_has_pic_file(names, pic):
			warnings.append("picture %d is not a stock id and the design has no %s: the PIC arm "
							"needs a per-id file (A4h W2)" % (pic, per_id_file_name(pic)))
	used_bind = {u["binding"] for u in used}
	unused = [{"index": b["index"], "kind": b["kind"], "key": b["key"], "pic": b["pic"]}
			  for b in table["bindings"] if b["index"] not in used_bind]
	return {"file": table.get("file", table.get("source")), "sha256": table.get("sha256"),
			"stock_check": stock_status, "bound": list(used), "unused": unused,
			"warnings": warnings}
