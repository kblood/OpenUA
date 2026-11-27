#!/usr/bin/env python3
"""G-ART P2: event pictures for the converted module: the plan, the FRUA ids, the DOS per-id files,
the bindings table, and a dry run of the event converters' `--pic-bindings` on the real module.

Status: STATIC plan + converter run. playable: false. Nothing here runs DOS, a window or the 68k
engine. The DOS result of each picture is OBSERVED only in a DOS run (docs/gfx-p2-event-pictures.md).

What it does (one run, writes under --out, a folder inside `data`)
  1. PLAN. Joins the converted module's picture-bearing events (the area 2 text events from
     tools/por_observed_events.py output and the encounter events from tools/por_encounter_events.py
     output) to the PoR picture matcher's table (tools/por_event_picture_match.py output: plane-2
     value -> PoR PIC block). Picture choice per value (choose_picture): PIC archives only
     (HEAD portraits are not PIC pictures and are listed as not-pic); a value with more than one PIC
     picture is a conflict and takes the picture with more matched shots (the others are kept as
     alternatives, and their ids are for DOS tests only).
  2. IDS. Reads the stock PIC id tables (DISK2 PICA..PICF, read only, tools/gfx_pic_binding.py) and
     lists the free ids 1..239 per band letter. Bound pictures take ids in ID_ORDER (235 first: the
     id A4h observed a PoR orc in DOS with, byte-identical here), then the other F-band ids, then
     the lowest free ids (a fallback, flagged). A stock id is never allocated.
  3. CONVERT. Each allocated picture is the PoR PIC block's frame 0 in the DOS per-id form
     (tools/gfx_pic_dos.py: palette = EGA RGB, picture method 18), named PIC<band><1><id:03d>.TLB,
     read back from the written bytes and checked against the PoR frame 0 (gfx_pic_dos.verify), and
     rendered as a contact sheet: PoR raw (EGA) | the read-back file (its own palette item).
  4. BINDINGS. Writes bindings.json (schema openua.pic-bindings v1, tools/gfx_pic_binding.py): one row
     per picture-bearing event, the text key (message) or the encounter id (combat).
  5. DRY RUN (--dryrun, default on). Runs the converters with and without the table on the real
     module (tools/por_observed_events.run and tools/por_encounter_events.run) into data/work/gfx-p2/
     design/, and reports the byte diff of every file. The expected result: only bytes 6 and 7 of the
     bound event slots differ, and bytes 6 and 7 read back as pic and 128.

Labels: MEAS = read from a file here; ASSUME = a reading (the matcher's block id; the conflict choice);
HYPOTHESIS = not settled by a run.

Exit codes: 0 done, 1 a check failed (output still written), 2 refused (nothing written).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Sequence

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import art_convert as ac  # noqa: E402
import gfx_a4c_contact as a4c  # noqa: E402
import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_pic_binding as gpb  # noqa: E402
import gfx_pic_convert as gpc  # noqa: E402
import gfx_p3_contact as p3c  # noqa: E402
import gfx_pic_dos as gpd  # noqa: E402
import por_encounter_events as pe  # noqa: E402
import por_observed_events as pob  # noqa: E402
import por_pic_decode as ppd  # noqa: E402
from geo import Geo, art_byte_for_picture  # noqa: E402

TOOL = "tools/gfx_p2_event_pictures.py"
SCHEMA = "openua.gfx-p2-event-pictures"
SCHEMA_VERSION = 1
LABEL = "hypothesis"
REPO = HERE.parent
DEFAULT_OBSERVED = REPO / "data/work/por-observed-events/area2-b20/observed-events.json"
DEFAULT_ENCOUNTERS = REPO / "data/work/por-encounter-events/run2/encounter-events.json"
DEFAULT_MATCH = REPO / "data/work/por-event-picture-match/por_event_picture_match.json"
DEFAULT_OUT = REPO / "data/work/gfx-p2/run1"
DEFAULT_DESIGN = REPO / "data/work/gfx-p2/design"
DEFAULT_POR = "G:/Games/Pool of Radiance"
ARCHIVE_RANK = ("PIC1", "PIC2", "PIC3", "PIC4", "PIC5", "PIC6", "PIC7", "PIC8")
# Bound pictures take these ids in order. 235 is the id A4h observed (PoR orc, PICF1235.TLB, drawn
# in DOS); 236..239 and 232..234 are the rest of band F, observed only as a band (ASSUME).
ID_ORDER = (235, 236, 237, 238, 239, 232, 233, 234)
PIC_ID_MIN, PIC_ID_MAX = gpb.PIC_MIN, gpb.PIC_MAX
OBSERVED_ID = 235
SCHEMA_BINDINGS = gpb.SCHEMA


class Refusal(Exception):
	pass


def _sha(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def _load(path: Path) -> dict:
	try:
		return json.loads(Path(path).read_text(encoding="utf-8"))
	except (OSError, json.JSONDecodeError) as exc:
		raise Refusal("cannot read %s: %s" % (path, exc))


def pool_dir(install: Path) -> Path:
	"""The PoR folder holding the DAX files: the POOLRAD subfolder when there is one (read only)."""
	install = Path(install)
	sub = install / "POOLRAD"
	return sub if sub.is_dir() else install


# --------------------------------------------------------------------------
# 1. The picture of each plane-2 value
# --------------------------------------------------------------------------

def _family(identity_file: str) -> str:
	return identity_file.upper().replace(".DAX", "")


def _rank(family: str) -> int:
	return ARCHIVE_RANK.index(family) if family in ARCHIVE_RANK else len(ARCHIVE_RANK)


def _pic_record(p: dict) -> Optional[dict]:
	"""The archive and block of one matcher picture (the identity with the best archive rank)."""
	idents = [(_family(i[0]), int(i[1])) for i in p.get("identities", [])]
	pic = [x for x in idents if x[0].startswith("PIC")]
	if not pic:
		return None
	fam, block = sorted(pic, key=lambda x: (_rank(x[0]), x[0], x[1]))[0]
	return {"digest": p["digest"], "archive": fam, "block": block, "file": fam + ".DAX",
			"shots": int(p.get("shots", 0)), "identities": [list(i) for i in p.get("identities", [])],
			"size": p.get("size")}


def choose_picture(entry: dict) -> dict:
	"""The PoR PIC picture of one plane-2 value (ASSUME for the conflict choice).
	status: none (no picture), picture (one PIC picture), conflict (several PIC pictures: the one
	with most matched shots is chosen, the others are alternatives), not-pic (only HEAD portraits,
	not PIC pictures: not bound here)."""
	pics = entry.get("pictures") or []
	recs = []
	heads = []
	for p in pics:
		r = _pic_record(p)
		(recs if r else heads).append(r if r else p)
	out = {"value": int(entry["plane2"]), "matched_status": entry.get("status"), "chosen": None,
		   "alternatives": [], "not_pic": [], "status": "none"}
	if not recs:
		if heads:
			out["status"] = "not-pic"
			out["not_pic"] = [{"digest": h["digest"], "identities": h.get("identities")} for h in heads]
		return out
	recs.sort(key=lambda r: (-r["shots"], r["archive"], r["block"]))
	out["chosen"] = recs[0]
	out["alternatives"] = recs[1:]
	out["status"] = "conflict" if len(recs) > 1 else "picture"
	out["not_pic"] = [{"digest": h["digest"], "identities": h.get("identities")} for h in heads]
	return out


def value_pictures(match: dict) -> Dict[int, dict]:
	"""plane-2 value -> choose_picture(). Only the values the matcher lists."""
	vals = match.get("values")
	if not isinstance(vals, list):
		raise Refusal("the picture match JSON has no values list")
	return {int(v["plane2"]): choose_picture(v) for v in vals}


# --------------------------------------------------------------------------
# 2. The events and the ids
# --------------------------------------------------------------------------

def event_rows(observed: dict, encounters: dict, values: Dict[int, dict]) -> List[dict]:
	"""One row per converted event whose plane-2 value has a picture of any kind (text messages
	and encounters). Unbound rows (not-pic, none) are kept, so the report shows every case."""
	rows = []
	for e in observed.get("events", []):
		v = int(e["value"])
		pv = values.get(v)
		if pv is None or pv["status"] == "none":
			continue
		rows.append({"kind": "text", "key": e["string"], "slot": int(e["index"]), "value": v,
					 "por_cells": e.get("por_cells"), "frua_cells": e.get("frua_cells"),
					 "pic": pv})
	for c in encounters.get("encounters", []):
		v = int(c["plane2_value"])
		pv = values.get(v)
		if pv is None or pv["status"] == "none":
			continue
		rows.append({"kind": "encounter", "key": c["id"], "slot": int(c["index"]), "value": v,
					 "por_cells": [c.get("por_cell")], "frua_cells": [c.get("frua_cell")],
					 "pic": pv})
	rows.sort(key=lambda r: (r["value"], r["kind"], r["slot"]))
	return rows


def stock_ids(frua_install: Optional[Path]) -> Optional[Dict[int, str]]:
	return gpb.stock_pic_ids(frua_install)


def free_ids(stock: Optional[Dict[int, str]]) -> List[int]:
	if stock is None:
		raise Refusal("the FRUA install is needed for the stock id tables (OPENUA_FRUA_DOS or --frua-install)")
	return [i for i in range(PIC_ID_MIN, PIC_ID_MAX + 1) if i not in stock]


def band_counts(ids: Sequence[int]) -> Dict[str, int]:
	c = Counter(gpc.pic_letter(i) for i in ids)
	return {k: c.get(k, 0) for k in "ABCDEF"}


def allocate(rows: List[dict], free: Sequence[int]) -> dict:
	"""Distinct pictures -> FRUA ids. Keys: a bound picture (its digest) takes the next id of
	ID_ORDER, then the other free ids ascending (flagged as fallback); each alternative of a
	conflict takes its own id afterwards (DOS tests only). Raises Refusal when no id is left."""
	free_set = set(free)
	order = [i for i in ID_ORDER if i in free_set]
	order += [i for i in free if i not in order]
	keys: List[tuple] = []
	seen = set()
	for r in rows:
		pv = r["pic"]
		if pv["chosen"] is None:
			continue
		d = pv["chosen"]["digest"]
		if d not in seen:
			seen.add(d)
			keys.append(("bound", d))
	for r in rows:
		pv = r["pic"]
		for alt in pv["alternatives"]:
			keys.append(("alt", pv["value"], alt["digest"]))
	if len(keys) > len(order):
		raise Refusal("%d picture(s) need an id and only %d free id(s) remain" % (len(keys), len(order)))
	return {k: order[i] for i, k in enumerate(keys)}


def picture_key(pv: dict) -> tuple:
	return ("bound", pv["chosen"]["digest"])


def allocation_rows(rows: List[dict], alloc: dict) -> List[dict]:
	"""One row per allocated picture: id, PoR archive and block, the events that show it."""
	out = []
	done = set()
	for r in rows:
		pv = r["pic"]
		if pv["chosen"] is None:
			continue
		k = picture_key(pv)
		if k in done:
			continue
		done.add(k)
		pic = pv["chosen"]
		shows = [{"kind": x["kind"], "key": x["key"], "slot": x["slot"], "value": x["value"]}
				 for x in rows if x["pic"]["chosen"] and x["pic"]["chosen"]["digest"] == pic["digest"]]
		out.append({"id": alloc[k], "source": {"file": pic["file"], "block": pic["block"]},
					"digest": pic["digest"], "shots": pic["shots"], "shows": shows,
					"observed": alloc[k] == OBSERVED_ID, "band": gpc.pic_letter(alloc[k]),
					"alternatives": []})
	for r in rows:
		pv = r["pic"]
		for alt in pv["alternatives"]:
			k = ("alt", pv["value"], alt["digest"])
			out.append({"id": alloc[k], "source": {"file": alt["file"], "block": alt["block"]},
						"digest": alt["digest"], "shots": alt["shots"], "shows": [],
						"observed": False, "band": gpc.pic_letter(alloc[k]),
						"alternative_of_value": pv["value"]})
	return sorted(out, key=lambda a: a["id"])


# --------------------------------------------------------------------------
# 3. Convert the PIC blocks (DOS per-id form), read back, render
# --------------------------------------------------------------------------

def _rgb_panel(w: int, h: int, rgb: Sequence[tuple]) -> bytes:
	s = a4c.SCALE
	out = bytearray()
	for y in range(h):
		line = bytearray()
		for x in range(w):
			line += bytes(rgb[y * w + x]) * s
		for _ in range(s):
			out += line
	return bytes(out)


def readback(buf: bytes, frame) -> dict:
	"""Read the written DOS file back and check it against the PoR frame 0. -> render inputs."""
	gpd.verify(buf, frame)                       # raises gpd.Refusal on any mismatch
	items = a4e.read_glib(buf)
	pal = items[0]
	rgb_pal = [tuple(pal[8 + 3 * i:11 + 3 * i]) for i in range(gpc.EGA_COUNT)]
	mac_pic = ac._convert_entry(items[1], True)
	_w, _h, idx, _rgb = gpc.decode_picture(gpc.glib_leaf([gpc.palette_item(), mac_pic]))
	if list(idx) != list(frame.indices):
		raise Refusal("read-back indices differ from the PoR frame 0")
	return {"width": frame.width, "height": frame.height, "indices": list(idx),
			"file_palette_rgb": rgb_pal}


def contact_sheet(frame, rb: dict) -> tuple:
	"""PoR raw (EGA) | the read-back file (its own palette item). -> (W, H, rgb)."""
	w, h = frame.width, frame.height
	p1 = a4c.render_panel(w, h, list(frame.indices), None)
	pal = rb["file_palette_rgb"]
	p2 = _rgb_panel(w, h, [pal[i] for i in rb["indices"]])
	W, H, rgb = a4c.compose([(w, h, p1), (w, h, p2)])
	return W, H, rgb


def convert_all(por_dir: Path, alloc_rows: List[dict], out: Path) -> List[dict]:
	"""Write one DOS per-id file per allocated picture into `out`, read each back, render."""
	out.mkdir(parents=True, exist_ok=True)
	(out / "contact").mkdir(exist_ok=True)
	records = []
	panels: List[tuple] = []
	for a in alloc_rows:
		src = a["source"]
		data, entries, base = gpc.load_dax(gpc.resolve_source(por_dir, src["file"].split(".")[0]))
		ent = gpc.select_block(entries, src["block"], None)
		frame = gpc.frame0(gpc.raw_of(data, base, ent))
		name, buf, meta = gpd.build_for_block(por_dir, src["file"].split(".")[0], src["block"], a["id"])
		if name != gpd.design_name(a["id"]):
			raise Refusal("name %s != %s" % (name, gpd.design_name(a["id"])))
		(out / name).write_bytes(buf)
		back = (out / name).read_bytes()
		if back != buf:
			raise Refusal("%s does not read back" % name)
		rb = readback(back, frame)
		W, H, rgb = contact_sheet(frame, rb)
		sheet = "%s_from-%s-block-%d" % (name.replace(".TLB", ""), src["file"].split(".")[0], src["block"])
		(out / "contact" / (sheet + ".png")).write_bytes(ppd.encode_png(W, H, rgb))
		panels.append((W, H, rgb))
		records.append({"name": name, "id": a["id"], "band": a["band"],
						"source": {"file": src["file"], "block": src["block"]},
						"bytes": len(buf), "sha256": _sha(buf),
						"width": frame.width, "height": frame.height,
						"readback": "pass", "contact": "contact/" + sheet + ".png",
						"alternative_of_value": a.get("alternative_of_value")})
	if panels:
		W, H, rgb = p3c.stack(panels)
		(out / "contact" / "contact-all.png").write_bytes(ppd.encode_png(W, H, rgb))
	return records


# --------------------------------------------------------------------------
# 4. The bindings table (openua.pic-bindings v1)
# --------------------------------------------------------------------------

def bindings_doc(rows: List[dict], alloc: dict) -> dict:
	"""One binding per bound event. Alternatives are not bound (DOS test only)."""
	bindings = []
	for r in rows:
		pv = r["pic"]
		if pv["chosen"] is None:
			continue
		pic_id = alloc[picture_key(pv)]
		note = "PoR value %d %s block %d (%d shots)%s" % (
			r["value"], pv["chosen"]["archive"], pv["chosen"]["block"], pv["chosen"]["shots"],
			"; CONFLICT: alternatives %s" % ", ".join(
				"%s block %d" % (a["archive"], a["block"]) for a in pv["alternatives"])
			if pv["alternatives"] else "")
		row = {"pic": pic_id, "note": note}
		if r["kind"] == "text":
			row["text"] = r["key"]
		else:
			row["encounter"] = r["key"]
		bindings.append(row)
	doc = {"schema": SCHEMA_BINDINGS, "version": gpb.SCHEMA_VERSION,
		   "description": "G-ART P2: PoR event pictures for the converted module area 2 (POR2B20). "
						  "Ids per docs/gfx-p2-event-pictures.md; DOS result not yet observed."}
	doc["bindings"] = bindings
	gpb.parse_doc(doc, source="bindings.json")   # the same validator the converters use
	return doc


# --------------------------------------------------------------------------
# 5. Dry run: byte diff of the converters with and without the table
# --------------------------------------------------------------------------

REGIONS = ("hdr", "map", "encr", "strg")


def geo_byte_diff(a: bytes, b: bytes) -> dict:
	"""Which bytes of two GEO files differ, by region. Event slots report (event, byte in record)."""
	ga, gb = Geo.parse(a), Geo.parse(b)
	rep = {"size_a": len(a), "size_b": len(b), "same_size": len(a) == len(b), "regions": {},
		   "events": {}}
	for name in REGIONS:
		xa, xb = bytes(getattr(ga, name)), bytes(getattr(gb, name))
		diffs = [i for i in range(min(len(xa), len(xb))) if xa[i] != xb[i]]
		if len(xa) != len(xb):
			diffs.append(min(len(xa), len(xb)))
		rep["regions"][name] = len(diffs)
		if name == "encr":
			for off in diffs:
				ev, field = divmod(off, 20)
				rep["events"].setdefault(str(ev), []).append(field)
	rep["events"] = {k: sorted(v) for k, v in sorted(rep["events"].items(), key=lambda kv: int(kv[0]))}
	rep["total_bytes_differing"] = sum(rep["regions"].values())
	return rep


def _design_geo(folder: Path) -> Path:
	hits = sorted(folder.glob("GEO*.DAT"))
	if len(hits) != 1:
		raise Refusal("expected one GEO file in %s, found %d" % (folder, len(hits)))
	return hits[0]


def dry_run(bindings_path: Path, frua_install: Optional[Path], por: Path, design_out: Path) -> dict:
	"""Run the observed-events writer and the encounter writer with and without the table on the
	real module; diff every file. Writes only under design_out (a folder inside data)."""
	if design_out.exists() and any(design_out.iterdir()):
		raise Refusal("%s exists and is not empty" % design_out)
	design_out.mkdir(parents=True, exist_ok=True)
	steps = {}
	install_for_pob = por
	steps["obs-nopic"] = pob.run(install_for_pob, pob.DEFAULT_TABLE, design_out / "obs-nopic")
	steps["obs-pic"] = pob.run(install_for_pob, pob.DEFAULT_TABLE, design_out / "obs-pic",
							   pic_bindings_path=bindings_path)
	res = {"observed": {}, "encounter": {}}

	def folder_of(root: Path) -> Path:
		subs = [p for p in root.iterdir() if p.is_dir() and p.name.upper().endswith(".DSN")]
		if len(subs) != 1:
			raise Refusal("expected one design folder under %s, found %d" % (root, len(subs)))
		return subs[0]
	o_no = folder_of(design_out / "obs-nopic")
	o_pi = folder_of(design_out / "obs-pic")
	res["observed"]["bytes"] = geo_byte_diff(_design_geo(o_no).read_bytes(), _design_geo(o_pi).read_bytes())
	# Encounter writer on each observed design (the text events are the input).
	fr = frua_install
	pe.run(o_no, design_out / "enc-nopic", area=pob.AREA, install=fr)
	pe.run(o_pi, design_out / "enc-pic", area=pob.AREA, install=fr, pic_bindings=bindings_path)
	e_no = folder_of(design_out / "enc-nopic")
	e_pi = folder_of(design_out / "enc-pic")
	res["encounter"]["bytes"] = geo_byte_diff(_design_geo(e_no).read_bytes(), _design_geo(e_pi).read_bytes())
	res["files"] = {}
	for label, a, b in (("observed", o_no, o_pi), ("encounter", e_no, e_pi)):
		names = sorted(p.name for p in a.iterdir())
		res["files"][label] = {n: ("same" if (a / n).read_bytes() == (b / n).read_bytes() else "differs")
							   for n in names}
	res["steps"] = {"observed_pic_doc": steps["obs-pic"].get("pic_bindings")}
	res["folders"] = {"observed_nopic": o_no.as_posix(), "observed_pic": o_pi.as_posix(),
					  "encounter_nopic": e_no.as_posix(), "encounter_pic": e_pi.as_posix()}
	return res


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def _md(plan: dict) -> str:
	L = ["# G-ART P2: event pictures (static plan; DOS not run)", "",
		 "Status: %s. Generated by %s. Labels: MEAS (file read), ASSUME, HYPOTHESIS." %
		 (LABEL, TOOL), ""]
	L += ["## Events", "", "| kind | key | slot | PoR value | PoR block | FRUA id | status |",
		  "|---|---|---:|---:|---|---:|---|"]
	for r in plan["events"]:
		pv = r["pic"]
		if pv["chosen"]:
			blk = "%s b%d" % (pv["chosen"]["archive"], pv["chosen"]["block"])
			pid = str(r["bound_id"]) if r.get("bound_id") is not None else "-"
		else:
			blk, pid = "-", "-"
		L.append("| %s | %s | %d | %d | %s | %s | %s |" % (
			r["kind"], r["key"][:60].replace("|", "/"), r["slot"], r["value"], blk, pid, pv["status"]))
	L += ["", "## Pictures and ids", "",
		  "| FRUA id | file | PoR source | shots | shows | observed in DOS |", "|---:|---|---|---:|---|---|"]
	for a in plan["allocations"]:
		shows = ", ".join("%s %s" % (s["kind"], s["key"][:24]) for s in a["shows"]) or "(alternative)"
		L.append("| %d | %s | %s block %d | %d | %s | %s |" % (
			a["id"], gpd.design_name(a["id"]), a["source"]["file"].split(".")[0], a["source"]["block"],
			a["shots"], shows, "yes (A4h W2)" if a["observed"] else "no"))
	L += ["", "## Free ids (stock PIC masters read from the FRUA install)", "",
		  "free < 240: %d; by band %s" % (plan["free_count"], plan["free_by_band"]), ""]
	L += ["## Conflicts and exclusions", ""]
	for c in plan["conflicts"]:
		L.append("- " + c)
	L.append("")
	return "\n".join(L)


def build(observed_path: Path, encounters_path: Path, match_path: Path, por: Path,
		  frua_install: Optional[Path], out: Path, design_out: Optional[Path]) -> dict:
	if not por.exists():
		raise Refusal("PoR install not found: %s" % por)
	pdir = pool_dir(por)
	observed = _load(observed_path)
	encounters = _load(encounters_path)
	match = _load(match_path)
	values = value_pictures(match)
	rows = event_rows(observed, encounters, values)
	stock = stock_ids(frua_install)
	free = free_ids(stock)
	alloc = allocate(rows, free)
	for k, i in alloc.items():
		if stock and i in stock:
			raise Refusal("allocated id %d is a stock id (%s)" % (i, stock[i]))
	alloc_rows = allocation_rows(rows, alloc)
	if out.exists() and any(out.iterdir()):
		raise Refusal("%s exists and is not empty" % out)
	out.mkdir(parents=True, exist_ok=True)
	records = convert_all(pdir, alloc_rows, out)
	bdoc = bindings_doc(rows, alloc)
	(out / "bindings.json").write_text(json.dumps(bdoc, indent=2) + "\n", encoding="utf-8")
	for r in rows:
		if r["pic"]["chosen"] is not None:
			r["bound_id"] = alloc[picture_key(r["pic"])]
	conflicts = []
	for v, pv in sorted(values.items()):
		if pv["status"] == "conflict":
			conflicts.append("value %d: %s block %d (%d shots) chosen; %s (ASSUME, DOS test)"
							 % (v, pv["chosen"]["archive"], pv["chosen"]["block"], pv["chosen"]["shots"],
								", ".join("%s block %d (%d shots)" % (a["archive"], a["block"], a["shots"])
										  for a in pv["alternatives"])))
	for v, pv in sorted(values.items()):
		if pv["status"] == "not-pic" and any(r["value"] == v for r in rows):
			conflicts.append("value %d: HEAD portrait only (not a PIC picture): not bound" % v)
	plan = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "label": LABEL,
			"playable": False,
			"inputs": {"observed": observed_path.name, "observed_sha256": _sha(observed_path.read_bytes()),
					   "encounters": encounters_path.name,
					   "encounters_sha256": _sha(encounters_path.read_bytes()),
					   "match": match_path.name, "match_sha256": _sha(match_path.read_bytes()),
					   "por_pool": pdir.name},
			"free_count": len(free), "free_by_band": band_counts(free),
			"stock_ids": len(stock) if stock else None,
			"events": [{"kind": r["kind"], "key": r["key"], "slot": r["slot"], "value": r["value"],
						"por_cells": r["por_cells"], "frua_cells": r["frua_cells"],
						"pic": r["pic"], "bound_id": r.get("bound_id")} for r in rows],
			"allocations": alloc_rows, "files": records, "conflicts": conflicts,
			"bindings": len(bdoc["bindings"])}
	plan["dry_run"] = None
	if design_out is not None:
		plan["dry_run"] = dry_run(out / "bindings.json", frua_install, por, design_out)
	(out / "plan.json").write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n", encoding="utf-8")
	(out / "plan.md").write_text(_md(plan), encoding="utf-8")
	return plan


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	ap.add_argument("--observed", type=Path, default=DEFAULT_OBSERVED)
	ap.add_argument("--encounters", type=Path, default=DEFAULT_ENCOUNTERS)
	ap.add_argument("--match", type=Path, default=DEFAULT_MATCH)
	ap.add_argument("--install", type=Path, default=Path(DEFAULT_POR),
					help="the Pool of Radiance folder (POOLRAD inside is used; read only)")
	ap.add_argument("--frua-install", type=Path, default=None,
					help="the FRUA install (stock PIC masters, read only); default OPENUA_FRUA_DOS")
	ap.add_argument("--out", type=Path, default=DEFAULT_OUT,
					help="new or empty folder inside a folder named data")
	ap.add_argument("--design-out", type=Path, default=DEFAULT_DESIGN,
					help="dry run output folder (new or empty, inside data); --no-dryrun skips it")
	ap.add_argument("--no-dryrun", action="store_true")
	args = ap.parse_args(argv)
	frua = args.frua_install or (Path(os.environ["OPENUA_FRUA_DOS"]) if os.environ.get("OPENUA_FRUA_DOS") else None)
	try:
		plan = build(args.observed, args.encounters, args.match, args.install, frua, args.out,
					 None if args.no_dryrun else args.design_out)
	except (Refusal, gpd.Refusal, gpc.Refusal, gpb.Refusal, pob.Refusal, pe.Refusal) as exc:
		print("REFUSED: %s" % exc, file=sys.stderr)
		return 2
	print("wrote %s: %d event(s), %d picture file(s), %d binding(s)" %
		  (args.out, len(plan["events"]), len(plan["files"]), plan["bindings"]))
	return 0


if __name__ == "__main__":
	sys.exit(main())
