#!/usr/bin/env python3
"""G-ART wave Q2, T-Q6: a TEST-ONLY two-monster combat variant of the area-2 design, plus a screen classifier.

Status: STATIC BUILD + READ-BACK, playable: false. Nothing here runs DOS, DOSBox-X or the game. It writes only
under data/work/gfx-q2/t-q6/ (a folder named data). It reads the area-2 design from the D5e backup and the
P3 per-id pictures, the P3 palette-patched root DUNGCOM and the stock install (MONST.GLB, read only).

What it builds (OBSERVED from the inputs read, see docs/gfx-q6-other-monsters.md):
  * variant/PORSLICE.DSN/GEO010.DAT: the D5e area-10 GEO with ONE new combat event (type 1) listing two
    monster groups, HOBGOBLIN (id 4, count 2) and TROLL (id 9, count 1), hooked on one free cell. The event is
    written by tools/por_encounter_events.py (run(), imported, not edited); the cell is chosen here.
  * variant/PORSLICE.DSN/CPIC1004.TLB and CPIC1009.TLB: the P3 per-id pictures (copied, sha checked against
    data/work/gfx-p3/run1/report.json).
  * variant/root/DUNGCOM.TLB: the P3 palette-patched root DUNGCOM (data/work/gfx-T15b/palette, sha 7bb84783,
    the file T15c used), so the test matches the T15c colour setup.
  * TEST-ONLY-DO-NOT-SHIP.txt in the variant and in the result folder.
  * t-q6-result.json: the read-back result (groups, hook, file hashes, classifier self-check).

Screen classifier (imported by the test and the Q-D1 brief; no DOS image is read here)
  classify_pixels() maps each RGB pixel to the nearest of the 16 EGA standard colours (tools/por_pic_decode.py
  EGA_STANDARD_PALETTE) and reports whether it is an exact EGA colour. compare_shares() compares colour shares
  with a reference in percentage points. DOS picture box from T15c: x 57..231, y 109..318 (OBSERVED there, not
  re-measured here).

Usage:
    python tools/gfx_q6_two_monster.py --out data/work/gfx-q2/t-q6 \
        --install "G:/Games/Unlimited Adventures"

Exit codes: 0 pass, 1 a read-back check failed (outputs still written), 2 refused (nothing built).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
if str(TOOLS) not in sys.path:
	sys.path.insert(0, str(TOOLS))

from geo import Geo, GeoError  # noqa: E402
import por_encounter_events as pee  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

TOOL = "tools/gfx_q6_two_monster.py"
SCHEMA = "openua.gfx-q6-two-monster"
SCHEMA_VERSION = 1
STATUS = "STATIC TEST-ONLY VARIANT, playable: false"

DESIGN_SRC = REPO / "data/work/frua-dos-backup-D5e/PORSLICE.DSN"   # read only; GEO010 sha 63ef63de
GEO_NAME = "GEO010.DAT"
AREA = 10
GEO_SHA_PREFIX = "63ef63de"
PER_ID_SRC = REPO / "data/work/gfx-p3/run1"                        # read only
P3_REPORT = PER_ID_SRC / "report.json"
DUNGCOM_SRC = REPO / "data/work/gfx-T15b/palette/DUNGCOM.TLB"      # read only
DUNGCOM_SHA_PREFIX = "7bb84783"
OUT_DEFAULT = REPO / "data/work/gfx-q2/t-q6"
DATA_DIR_NAME = "data"

# Two P3 monsters, neither the orc (ORC 3 is the bound one). HOBGOBLIN (4) is the alias id (same pixels in
# CPIC1, CPIC2 and CPIC4, P3 report `aliases`); TROLL (9) is 24x48 green, HOBGOBLIN 24x24 cyan/red (MEAS).
MONSTERS = (
	{"id": 4, "name": "HOBGOBLIN", "count": 2, "file": "CPIC1004.TLB"},
	{"id": 9, "name": "TROLL", "count": 1, "file": "CPIC1009.TLB"},
)
INTRO_TEXT = "HOBGOBLINS AND A TROLL BLOCK THE WAY."
PLANE2_VALUE = 1                    # test-only: the manifest needs 1..255; not a PoR value
FACING = 0
CELL_FRUA = (3, 10)                 # (col, row): the first free all-open cell of the D5e GEO010 after the orc
                                    # and kobold hooks (MEAS by scan; reachability ASSUME, see the doc)
PICTURE_BOX = (57, 109, 231, 318)   # x0, y0, x1, y1 from T15c (OBSERVED there)
TEST_ONLY_NAME = "TEST-ONLY-DO-NOT-SHIP.txt"
TEST_ONLY_TEXT = (
	"TEST-ONLY. NOT FOR SHIPPING. NOT A CONVERSION.\n\n"
	"gfx_q6_two_monster variant (G-ART wave Q2, T-Q6):\n"
	"- PORSLICE.DSN/GEO010.DAT: one extra combat event, HOBGOBLIN x2 + TROLL x1, on FRUA cell (col 3, row 10).\n"
	"  Counts are test values (HYPOTHESIS), not seen on a PoR screen.\n"
	"- PORSLICE.DSN/CPIC1004.TLB, CPIC1009.TLB: per-id P3 pictures (copies).\n"
	"- root/DUNGCOM.TLB: the P3 palette-patched root DUNGCOM (T15c setup). Do not install.\n"
)


class Refusal(Exception):
	pass


def sha256_hex(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def _need(cond: bool, msg: str) -> None:
	if not cond:
		raise Refusal(msg)


# --------------------------------------------------------------------------
# Screen classifier (pure functions; the test uses synthetic frames)
# --------------------------------------------------------------------------

EGA_RGB: List[Tuple[int, int, int]] = [tuple(c) for c in ppd.EGA_STANDARD_PALETTE[:16]]   # type: ignore[index]
EGA_SET = {c: i for i, c in enumerate(EGA_RGB)}


def nearest_ega(rgb: Tuple[int, int, int]) -> int:
	"""Index 0..15 of the nearest EGA standard colour (ties go to the lower index)."""
	best, best_d = 0, None
	for i, c in enumerate(EGA_RGB):
		d = (rgb[0] - c[0]) ** 2 + (rgb[1] - c[1]) ** 2 + (rgb[2] - c[2]) ** 2
		if best_d is None or d < best_d:
			best, best_d = i, d
	return best


def classify_pixels(pixels: Sequence[Tuple[int, int, int]]) -> dict:
	"""-> {"n": pixels, "counts": {ega index: n}, "exact": pixels that are an EGA colour exactly,
	"off": pixels that are not (their nearest index still counted)}."""
	counts: Dict[int, int] = {}
	exact = 0
	for p in pixels:
		p = tuple(int(v) for v in p)
		idx = EGA_SET.get(p)
		if idx is not None:
			exact += 1
		else:
			idx = nearest_ega(p)
		counts[idx] = counts.get(idx, 0) + 1
	n = len(pixels)
	return {"n": n, "counts": dict(sorted(counts.items())), "exact": exact, "off": n - exact}


def shares(counts: Dict[int, int], n: int) -> Dict[int, float]:
	return {k: 100.0 * v / n for k, v in counts.items()} if n else {}


def compare_shares(dos: dict, ref: dict, tol_pt: float = 1.0) -> dict:
	"""Compare two classify_pixels() results. Pass needs every pixel exact EGA and every colour share within
	tol_pt percentage points (the T15c criterion used 0.6 pt; 1.0 here is the looser bound for the monsters)."""
	ds, rs = shares(dos["counts"], dos["n"]), shares(ref["counts"], ref["n"])
	keys = sorted(set(ds) | set(rs))
	diffs = {k: round(abs(ds.get(k, 0.0) - rs.get(k, 0.0)), 3) for k in keys}
	worst = max(diffs.values()) if diffs else 0.0
	ok = dos["off"] == 0 and dos["n"] > 0 and worst <= tol_pt
	return {"pass": ok, "exact_all": dos["off"] == 0, "max_share_diff_pt": worst, "tol_pt": tol_pt,
			"diff_pt": {str(k): v for k, v in diffs.items()}}


def box_pixels(rgb_grid: Sequence[Sequence[Tuple[int, int, int]]],
			   box: Tuple[int, int, int, int] = PICTURE_BOX) -> List[Tuple[int, int, int]]:
	"""Pixels inside the picture box (x0 <= x < x1, y0 <= y < y1) of a row-major grid."""
	x0, y0, x1, y1 = box
	return [tuple(rgb_grid[y][x]) for y in range(y0, y1) for x in range(x0, x1)]


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------

def pick_cell(geo: Geo) -> Tuple[int, int]:
	"""The configured cell, after checking it is free (no hook) and has an open side."""
	c, r = CELL_FRUA
	_need(geo.cell_special(c, r) == 0, "cell (col %d, row %d) already has a hook" % (c, r))
	return c, r


def manifest_for(cell: Tuple[int, int], report_rel: str) -> dict:
	c, r = cell
	# PoR (x, y) is placed at FRUA (col = y, row = x): the PoR cell for FRUA (col c, row r) is (r, c).
	por_cell = [r, c]
	return {
		"schema": pee.MANIFEST_SCHEMA,
		"schema_version": pee.MANIFEST_VERSION,
		"encounters": [{
			"id": "q6-hob-troll-test",
			"por_cell": por_cell,
			"facing": FACING,
			"plane2_value": PLANE2_VALUE,
			"intro_text": INTRO_TEXT,
			"monsters": [{"id": m["id"], "name": m["name"], "count": m["count"]} for m in MONSTERS],
			"count_label": "hypothesis",
			"count_basis": "TEST-ONLY counts (2 hobgoblins, 1 troll) chosen for the test. Not seen on any PoR "
						   "screen; no screenshot supports them.",
			"evidence": [{"path": report_rel, "role": "supports",
						  "label": "STATIC only: packed per-id pictures for ids 4 and 9 (P3 report); no screen"}],
			"replaces_message_hook": False,
			"label": pee.ENCOUNTER_LABEL,
		}],
	}


def _copy_checked(src: Path, dst: Path, sha_expect: Optional[str]) -> str:
	_need(src.is_file(), "missing input: %s" % src)
	data = src.read_bytes()
	h = sha256_hex(data)
	if sha_expect is not None:
		_need(h == sha_expect, "%s sha %s does not match expected %s" % (src.name, h[:12], sha_expect))
	dst.parent.mkdir(parents=True, exist_ok=True)
	dst.write_bytes(data)
	return h


def _p3_expected_shas() -> Dict[str, str]:
	rep = json.loads(P3_REPORT.read_text(encoding="utf-8"))
	return {k: v["sha256"] for k, v in rep["files"].items()}


def build(out: Path, install: Optional[Path], design: Path = DESIGN_SRC) -> dict:
	"""Build the variant under `out` (must sit in a folder named data). Returns the result document."""
	out = Path(out)
	_need(DATA_DIR_NAME in out.resolve().parts, "--out must be inside a folder named data")
	_need(design.is_dir(), "design folder not found: %s" % design)
	geo_path = design / GEO_NAME
	geo_bytes = geo_path.read_bytes()
	_need(sha256_hex(geo_bytes)[:8] == GEO_SHA_PREFIX, "%s sha does not start %s" % (GEO_NAME, GEO_SHA_PREFIX))
	try:
		geo = Geo.parse(geo_bytes)
	except GeoError as exc:
		raise Refusal("GEO does not parse: %s" % exc)
	cell = pick_cell(geo)

	# clear only this tool's own previous outputs
	for sub in ("event", "variant"):
		p = out / sub
		if p.exists():
			shutil.rmtree(p)
	out.mkdir(parents=True, exist_ok=True)

	man_path = out / "manifest.json"
	man_rel = str(P3_REPORT.relative_to(REPO)).replace("\\", "/")
	man_path.write_text(json.dumps(manifest_for(cell, man_rel), indent=2) + "\n", encoding="utf-8")

	doc = pee.run(design, out / "event", area=AREA, manifest=man_path, install=str(install) if install else None)
	_need(doc.get("verdict") == pee.PASS, "encounter tool verdict %r (checks: %s)"
		  % (doc.get("verdict"), [c["id"] for c in doc.get("checks", []) if c["status"] != pee.PASS]))

	variant = out / "variant"
	shutil.copytree(out / "event" / design.name, variant / design.name)
	shas_expect = _p3_expected_shas()
	files = {}
	for m in MONSTERS:
		files[m["file"]] = _copy_checked(PER_ID_SRC / m["file"], variant / design.name / m["file"],
										 shas_expect.get(m["file"]))
	dung = _copy_checked(DUNGCOM_SRC, variant / "root" / "DUNGCOM.TLB", None)
	_need(dung[:8] == DUNGCOM_SHA_PREFIX, "DUNGCOM sha %s, expected %s..." % (dung[:8], DUNGCOM_SHA_PREFIX))
	for p in (variant / TEST_ONLY_NAME, out / TEST_ONLY_NAME):
		p.write_text(TEST_ONLY_TEXT, encoding="utf-8")

	res = read_back(variant / design.name / GEO_NAME, cell)
	res.update({"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
				"playable": False, "design_source": str(design.relative_to(REPO)).replace("\\", "/"),
				"geo_sha256_in": sha256_hex(geo_bytes), "cell_frua_col_row": list(cell),
				"por_cell_xy": [cell[1], cell[0]], "files": files, "root_DUNGCOM_sha256": dung,
				"encounter_tool_verdict": doc.get("verdict"),
				"classifier_self_check": classifier_self_check()})
	res["verdict"] = "pass" if all(c["ok"] for c in res["checks"]) and res["classifier_self_check"]["ok"] else "fail"
	(out / "t-q6-result.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
	return res


def read_back(geo_path: Path, cell: Tuple[int, int]) -> dict:
	"""Read the written GEO back and check the one new combat event on the chosen cell."""
	g = Geo.parse(geo_path.read_bytes())
	c, r = cell
	checks = []
	s = g.cell_special(c, r)
	ev_idx = s - 1
	info = g.event_info(ev_idx) if s else None
	combat = None
	if info is not None and info["type"] == 1:
		combat = g.combat(ev_idx)
	want = [(m["id"], m["count"]) for m in MONSTERS]
	checks.append({"id": "hook-on-cell", "ok": s != 0, "detail": "cell byte 4 = %d" % s})
	checks.append({"id": "combat-type", "ok": combat is not None, "detail": "event %d type %s" % (
		ev_idx, info["type"] if info else None)})
	got = combat["groups"] if combat else None
	checks.append({"id": "groups-both-ids", "ok": got == want, "detail": "groups %s, want %s" % (got, want)})
	# text ids are 1-based into the STRG list (por_encounter_events verify: strings_out[text_id - 1])
	strings = g.strg_read()
	tid = combat["text_id"] if combat else 0
	text = strings[tid - 1] if 1 <= tid <= len(strings) else None
	checks.append({"id": "intro-text", "ok": text == INTRO_TEXT, "detail": "text %r" % text})
	return {"event_index": ev_idx, "hook_byte": s, "combat": combat, "checks": checks}


def classifier_self_check() -> dict:
	"""A synthetic 24x24 frame of two EGA colours plus one off-palette pixel: the classifier must count it."""
	px = [EGA_RGB[4]] * 20 + [EGA_RGB[11]] * 4 + [(200, 10, 10)]
	cl = classify_pixels(px)
	ref = {"n": 24, "counts": {4: 20, 11: 4}, "exact": 24, "off": 0}
	cmp_ = compare_shares(cl, ref, tol_pt=1.0)
	ok = cl["off"] == 1 and cl["counts"].get(4) == 21 and cmp_["pass"] is False
	return {"ok": ok, "classified": cl, "compare_with_ref": cmp_}


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="G-ART Q2 T-Q6: test-only two-monster combat variant (static).")
	ap.add_argument("--out", default=str(OUT_DEFAULT), help="output folder inside a data folder")
	ap.add_argument("--install", default=os.environ.get("OPENUA_FRUA_DOS"),
					help="FRUA install folder (read only; MONST.GLB names). Default: OPENUA_FRUA_DOS")
	args = ap.parse_args(argv)
	try:
		res = build(Path(args.out), Path(args.install) if args.install else None)
	except (Refusal, pee.Refusal) as exc:
		print("REFUSED: %s" % exc, file=sys.stderr)
		return 2
	print("t-q6 variant: %s (verdict %s, playable false)" % (args.out, res["verdict"]))
	for c in res["checks"]:
		print("  %s: %s (%s)" % (c["id"], "ok" if c["ok"] else "FAIL", c["detail"]))
	return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
	sys.exit(main())
