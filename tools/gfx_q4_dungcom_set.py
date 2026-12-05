#!/usr/bin/env python3
"""G-ART round Q2, task T-Q4: combat sets 2-5 and the orc palette source (static, then Q-D2).

Status: OFFLINE TOOL, playable: false. It writes NEW files only, under a folder named data
(data/work/gfx-q2/t-q4 by default). It reads the D5e backup, the stock install DISK2 and the
data/work pack folders read-only. It never touches data/work/frua-dos and starts nothing.

What it settles (static)
  * The header byte that selects the combat room set. boot.c l3f24 (lines ~55827-55862): when the
    game record's byte 34 is set (dungeon walk) the library id is ds[12]; ds is the GEO HDR chunk
    data. In the file the HDR data starts at offset 24 (HDR tag at 16, BE size 290 at 20), so the id is
    file byte 36 (MEAS on GEO010 of the D5e backup: value 1 = DungCom1). Byte 264 (file 288) is 0 there.
  * The orc file CPIC1003.TLB (the A4e baseline, sha 80e70be8) carries NO palette item: two picture items
    only (MEAS). Its pixels are FRUA palette entries, so its colours come from the ROOT DUNGCOM palette
    (A4f OBSERVED: DOS ignores a design-local palette). The tool predicts the orc's colours under three
    roots (stock, A4e window root, P3 pack5 root); the predictions are ASSUME until Q-D2.

Output (under --out): variants/set2, variants/set5 and variants/orc, each a PORSLICE.DSN design folder
copied from the D5e backup, plus TEST-ONLY-DO-NOT-SHIP.txt inside it, plus report.json.
  set2 / set5: GEO010.DAT with header byte 36 = 2 / 5, and all five DUNG100n.TLB marker sets.
  orc:         GEO010.DAT unchanged (id 1), and CPIC1003.TLB (orc). No DUNG files: the stock room.

Usage:
    python tools/gfx_q4_dungcom_set.py --out data/work/gfx-q2/t-q4
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

TOOLS_DIR = Path(__file__).resolve().parent
REPO = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
	sys.path.insert(0, str(TOOLS_DIR))
import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_a4d_cpic_splice as a4d  # noqa: E402
import gfx_dungcom_pack as dcp  # noqa: E402
import art_convert as ac  # noqa: E402

TOOL = "tools/gfx_q4_dungcom_set.py"
LABEL_NAME = "TEST-ONLY-DO-NOT-SHIP.txt"
GEO_NAME = "GEO010.DAT"
HDR_TAG_AT = 16          # 'HDR ' tag offset in the GEO file (FORM, AMOD, then HDR chunk)
HDR_DATA = 24            # HDR data (ds[0]) starts here: 16 + 4 (tag) + 4 (BE size 290)
HDR_SIZE = 290
LIB_ID_IDX = 12          # ds[12]: the dungeon-walk library id (boot.c l3f24, outdoor branch)
LIB_ID_OFF = HDR_DATA + LIB_ID_IDX     # file byte 36
LIB_ID_OFF_264 = HDR_DATA + 264         # file byte 288 (the indoor-walk byte, for the record)
SET_IDS = (2, 5)
ORC_FILE = "CPIC1003.TLB"
ORC_SHA8 = "80e70be8"
MARKER_ENTRY = {1: 65, 2: 66, 3: 68, 4: 69, 5: 71}   # MEAS: the marker entry per set (D5-2, docs/gfx-d5b)

# Default inputs (all read-only) and their expected sha prefixes.
BACKUP = "data/work/frua-dos-backup-D5e"
STOCK_DUNGCOM = "G:/Games/Unlimited Adventures/DISK2/DUNGCOM.TLB"
STOCK_DUNGCOM_SHA8 = "d3b1eaa7"
ROOTS = [
	("stock", "data/work/frua-dos-backup-D5e/DISK2/DUNGCOM.TLB", "d3b1eaa7",
	 "stock Unlimited Adventures root (no P3 entries, no entry 255)"),
	("a4e_window", "data/work/gfx-a4e/window-dungcom/DUNGCOM.TLB", "a06d9f86",
	 "A4e window root (the root the orc variant was built for)"),
	("p3_pack5", "data/work/gfx-d5/pack5/palette/DUNGCOM.TLB", "7b8866bd",
	 "P3 pack5 root (stock with the P3 window written, MEAS)"),
]
MARKERS_DIR = "data/work/gfx-d5/pack5/perid-markers"
ORC_SRC = "data/work/gfx-a4e/design-copies/CPIC1003.TLB"


class Refusal(Exception):
	pass


def sha256(b: bytes) -> str:
	return hashlib.sha256(b).hexdigest()


def sha8(b: bytes) -> str:
	return sha256(b)[:8]


# --------------------------------------------------------------------------
# GEO header byte (boot.c l3f24)
# --------------------------------------------------------------------------


def hdr_check(geo: bytes) -> None:
	"""Refuse unless the file has the FORM/AMOD/HDR layout this tool edits (MEAS on GEO010)."""
	if len(geo) < HDR_DATA + HDR_SIZE:
		raise Refusal("GEO file too short (%d bytes)" % len(geo))
	if geo[HDR_TAG_AT:HDR_TAG_AT + 4] != b"HDR ":
		raise Refusal("no 'HDR ' tag at offset %d" % HDR_TAG_AT)
	if struct.unpack_from(">I", geo, HDR_TAG_AT + 4)[0] != HDR_SIZE:
		raise Refusal("HDR size is not %d" % HDR_SIZE)


def lib_id_of(geo: bytes) -> int:
	hdr_check(geo)
	return geo[LIB_ID_OFF]


def with_lib_id(geo: bytes, value: int, expect_old: int) -> bytes:
	"""The same GEO with ds[12] set to value; one byte changes and the old value must match."""
	if not 0 <= value <= 255:
		raise Refusal("library id out of range")
	old = lib_id_of(geo)
	if old != expect_old:
		raise Refusal("ds[12] is %d, expected %d" % (old, expect_old))
	out = bytearray(geo)
	out[LIB_ID_OFF] = value
	return bytes(out)


# --------------------------------------------------------------------------
# Orc file and palettes (read only)
# --------------------------------------------------------------------------


def orc_structure(buf: bytes) -> dict:
	"""MEAS: the item list of a per-id CPIC file; a palette item would have no picture header."""
	items = a4e.read_glib(buf)
	rows = []
	for k, it in enumerate(items):
		h, yb, xb, w4, method = struct.unpack_from("<HHHBB", it, 0)
		rows.append({"item": k, "bytes": len(it), "height": h, "width": 4 * w4, "method": method,
		             "payload_ok": len(it) - 8 == h * 4 * w4})
	return {"item_count": len(items), "items": rows,
	        "has_palette_item": not all(r["payload_ok"] and r["height"] == 24 for r in rows)}


def orc_pixels(buf: bytes) -> List[List[int]]:
	"""Entries (0..255) of every orc picture item, row-major, deplanarised as gfx_orc_dark_grey does."""
	out = []
	for it in a4e.read_glib(buf):
		h, w, payload = a4d.picture_pixels(it)
		out.append(list(ac.deplanarize(payload, w, h)))
	return out


def orc_prediction(orc: bytes, roots: Dict[str, bytes]) -> dict:
	"""ASSUME: the combat draws the orc with the palette item of DungCom1 (sub 0) in the root in force."""
	pix = orc_pixels(orc)
	if pix[0] != pix[-1]:
		raise Refusal("orc banks differ; the prediction assumes one picture")
	hist: Dict[int, int] = {}
	for v in pix[0]:
		hist[v] = hist.get(v, 0) + 1
	res = {"orc_entries_used": {str(k): v for k, v in sorted(hist.items())}, "roots": {}}
	for name, master in roots.items():
		pal = a4e.sub_palette(master, 0)
		rows = []
		for e, n in sorted(hist.items()):
			rgb = pal.get(e)
			rows.append({"entry": e, "pixels": n, "rgb": list(rgb) if rgb else None})
		res["roots"][name] = {
			"entries_missing_from_item0": [r["entry"] for r in rows if r["rgb"] is None],
			"rows": rows,
		}
	return res


def marker_prediction(markers: Dict[int, bytes], stock: bytes) -> dict:
	"""MEAS: the room tile pixels of each marker set; ASSUME the colour from the stock sub of that set."""
	out = {}
	subs = a4e.subs_of(stock)
	for k in range(1, 6):
		items = a4e.read_glib(markers[k])
		seen: Dict[int, int] = {}
		for it in items[1:]:
			px = dcp.frua_pixels(it[8:])
			for v in px:
				seen[v] = seen.get(v, 0) + 1
		if len(items) != dcp.FRUA_TILES + 1:
			raise Refusal("marker set %d has %d items" % (k, len(items)))
		pal = a4e.sub_palette(stock, k - 1)
		entry = sorted(seen)
		out[str(k)] = {
			"entries_on_tiles": {str(e): n for e, n in sorted(seen.items())},
			"single_entry": entry == [MARKER_ENTRY[k]] if entry else False,
			"predicted_rgb_stock_sub": list(pal[MARKER_ENTRY[k]]) if MARKER_ENTRY[k] in pal else None,
			"sub_index": k - 1,
		}
	return out


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------


def validate_out(out: Path, forbidden: Sequence[Path]) -> Path:
	out = out.resolve()
	if "data" not in [p.lower() for p in out.parts]:
		raise Refusal("--out must sit under a folder named data")
	for f in forbidden:
		f = f.resolve()
		if out == f or f in out.parents or out in f.parents:
			raise Refusal("--out overlaps a read-only input: %s" % f)
	if out.exists() and any(out.iterdir()):
		raise Refusal("--out exists and is not empty: %s" % out)
	out.mkdir(parents=True, exist_ok=True)
	return out


def write_label(dest: Path, variant: str) -> None:
	text = (
		"TEST-ONLY-DO-NOT-SHIP (G-ART Q2 T-Q4, variant %s)\n"
		"Static test folder built by %s. Not a shipped design. Not run in DOS by this tool.\n"
		"Restore the area-2 walls build from data/work/frua-dos-backup-D5e after any use.\n" % (variant, TOOL))
	(dest / LABEL_NAME).write_text(text, encoding="ascii")


def build_variant(backup_psl: Path, out: Path, name: str, set_id: Optional[int],
                  markers: Dict[int, bytes], orc: Optional[bytes]) -> dict:
	dest = out / "variants" / name / "PORSLICE.DSN"
	shutil.copytree(backup_psl, dest)
	geo_path = dest / GEO_NAME
	old_geo = geo_path.read_bytes()
	if set_id is not None:
		geo_path.write_bytes(with_lib_id(old_geo, set_id, expect_old=1))
	extra: List[str] = []
	if markers and set_id is not None:
		for k in range(1, 6):
			(dest / ("DUNG100%d.TLB" % k)).write_bytes(markers[k])
			extra.append("DUNG100%d.TLB" % k)
	if orc is not None:
		(dest / ORC_FILE).write_bytes(orc)
		extra.append(ORC_FILE)
	write_label(dest, name)
	extra.append(LABEL_NAME)
	# Read back: every file of the backup equal except the one edited GEO; extras present.
	changed, same = [], []
	for f in sorted(backup_psl.iterdir()):
		if not f.is_file():
			continue
		if sha256((dest / f.name).read_bytes()) != sha256(f.read_bytes()):
			changed.append(f.name)
		else:
			same.append(f.name)
	new_geo = geo_path.read_bytes()
	return {
		"variant": name,
		"design_folder": str(dest),
		"lib_id_read_back": lib_id_of(new_geo),
		"geo010_sha8": sha8(new_geo),
		"geo010_sha8_backup": sha8(old_geo),
		"changed_vs_backup": changed,
		"same_as_backup_count": len(same),
		"extra_files": extra,
		"extra_sha8": {f: sha8((dest / f).read_bytes()) for f in extra if f != LABEL_NAME},
	}


def build(backup: Path, stock: Path, orc_src: Path, markers_dir: Path, out: Path,
          root_paths: Dict[str, Path], repo: Path) -> dict:
	backup_psl = backup / "PORSLICE.DSN"
	if not backup_psl.is_dir():
		raise Refusal("no PORSLICE.DSN under %s" % backup)
	stock_bytes = stock.read_bytes()
	if sha8(stock_bytes) != STOCK_DUNGCOM_SHA8:
		raise Refusal("stock DUNGCOM sha %s, want %s" % (sha8(stock_bytes), STOCK_DUNGCOM_SHA8))
	orc = orc_src.read_bytes()
	if sha8(orc) != ORC_SHA8:
		raise Refusal("orc %s sha %s, want %s" % (ORC_FILE, sha8(orc), ORC_SHA8))
	markers = {k: (markers_dir / ("DUNG100%d.TLB" % k)).read_bytes() for k in range(1, 6)}
	roots: Dict[str, bytes] = {}
	root_info = {}
	for name, path in root_paths.items():
		b = path.read_bytes()
		roots[name] = b
		root_info[name] = {"path": str(path), "sha8": sha8(b)}
	geo = (backup_psl / GEO_NAME).read_bytes()
	report = {
		"tool": TOOL,
		"status": "static, playable: false, stops used: 0",
		"header": {
			"geo": str(backup_psl / GEO_NAME), "geo_sha8": sha8(geo),
			"hdr_data_offset": HDR_DATA, "lib_id_index": LIB_ID_IDX, "lib_id_file_offset": LIB_ID_OFF,
			"lib_id_now": lib_id_of(geo), "byte264_file_offset": LIB_ID_OFF_264,
			"byte264_now": geo[LIB_ID_OFF_264],
			"source": "src/engine/boot.c l3f24 lines 55827-55862 (OBSERVED, read)",
		},
		"orc": {"path": str(orc_src), "sha8": sha8(orc), "structure": orc_structure(orc)},
		"stock_dungcom": {"path": str(stock), "sha8": sha8(stock_bytes)},
		"roots": root_info,
		"variants": [],
		"orc_prediction": orc_prediction(orc, {"stock": stock_bytes, **{k: v for k, v in roots.items() if k != "stock"}}),
		"marker_prediction": marker_prediction(markers, stock_bytes),
	}
	report["variants"].append(build_variant(backup_psl, out, "set2", 2, markers, None))
	report["variants"].append(build_variant(backup_psl, out, "set5", 5, markers, None))
	report["variants"].append(build_variant(backup_psl, out, "orc", None, {}, orc))
	(out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
	return report


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="G-ART Q2 T-Q4: combat sets 2-5 and the orc palette source.")
	ap.add_argument("--backup", type=Path, default=REPO / BACKUP)
	ap.add_argument("--stock-dungcom", type=Path, default=Path(STOCK_DUNGCOM))
	ap.add_argument("--orc", type=Path, default=REPO / ORC_SRC)
	ap.add_argument("--markers", type=Path, default=REPO / MARKERS_DIR)
	ap.add_argument("--out", type=Path, required=True, help="new or empty folder under data/")
	args = ap.parse_args(argv)
	root_paths = {name: REPO / rel for name, rel, _sha, _d in ROOTS}
	out = validate_out(args.out, [args.backup, args.stock_dungcom.parent, args.orc.parent, args.markers])
	rep = build(args.backup, args.stock_dungcom, args.orc, args.markers, out, root_paths, REPO)
	print(json.dumps({"out": str(out), "lib_id_now": rep["header"]["lib_id_now"],
	                  "variants": [(v["variant"], v["lib_id_read_back"], v["changed_vs_backup"]) for v in rep["variants"]]},
	                 indent=1))
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
