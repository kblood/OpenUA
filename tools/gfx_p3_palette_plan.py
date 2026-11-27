#!/usr/bin/env python3
"""G-ART P3: the root combat palette plan for every packed PoR monster, with the stock damage it does.

Status: OFFLINE, playable: false. READ ONLY on the stock files (DISK2 CPIC.TLB, DUNGCOM.TLB,
WILDCOM.TLB); it writes only a palette-patch JSON and a damage report under a folder named data.

Problem (T14.27/28, MEAS): the combat palette of a monster comes from the root DUNGCOM.TLB palette
items (not from the design file). Every palette entry we write recolours every stock pixel that uses
that entry, in every stock picture that reads that palette. This tool:

  1. counts, per candidate entry (144..254; 255 is the key and never written), the stock pixels that
     use it in the three stock sources exactly as A4d/A4e counted them: CPIC.TLB pictures (HLIB ptr 2..),
     and every picture item (item 1..) of every nested sub-library of DUNGCOM.TLB and WILDCOM.TLB;
  2. takes the N least-used candidates, N = the number of distinct PoR EGA colours the packed pictures
     use (0 is the key and 8 the swap rule, as in gfx_a4e_combat_palette.window_map);
  3. assigns the PoR colours to those entries by a minimum-cost matching on CHANGED pixels: a stock
     pixel is only changed when the stock RGB of its entry differs from the RGB we would write there
     (an entry whose stock RGB already equals the EGA colour costs nothing for that colour);
  4. reports the damage exactly: changed pixels and affected pictures per source and per entry, and
     the same numbers for the A4e 9-entry window for comparison;
  5. writes the palette-patch JSON (entry -> RGB, the PoR colour map, the sources it applies to).

Labels: MEAS = counted from the stock files here; ASSUME = EGA_STANDARD_PALETTE is the PoR palette
(the same ASSUME as A4c/A4e; the PoR pane is not the EGA default for several indices, A4h note).
"""
from __future__ import annotations

import json
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
	sys.path.insert(0, str(TOOLS_DIR))
import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_a4d_cpic_splice as a4d  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

TOOL = "tools/gfx_p3_palette_plan.py"
SCHEMA_PATCH = "openua.gfx-p3-palette-patch"
SCHEMA_DAMAGE = "openua.gfx-p3-palette-damage"
KEY = a4e.KEY                     # 255, never written
CANDIDATES = tuple(a4e.BAND)      # 144..254
A4E_WINDOW = tuple(a4e.DEFAULT_WINDOW)
PAL_HDR = a4e.PAL_HDR


class Refusal(Exception):
	pass


def ega_rgb(v: int) -> Tuple[int, int, int]:
	return tuple(ppd.EGA_STANDARD_PALETTE[v])  # type: ignore[return-value]


# --------------------------------------------------------------------------
# Stock sources: (label, payload bytes, palette map entry -> RGB)
# --------------------------------------------------------------------------


def cpic_source(stock: bytes) -> Tuple[str, List[Tuple[str, bytes]], Dict[int, Tuple[int, int, int]]]:
	"""The stock CPIC.TLB: its pictures (ptr 2..) and its palette item (item 1, 144..255)."""
	m = a4d.parse_master(stock)
	pics = []
	for k in range(2, m["n_ptr"] - 1):
		_h, _w, payload = a4d.picture_pixels(a4d.entry(stock, m["ptrs"], k))
		pics.append(("CPIC.TLB ptr%d" % k, payload))
	io, il = a4e.items_of(stock)[1]
	item = stock[io:io + il]
	first, count = struct.unpack_from("<HH", item, 2)
	pal = {first + i: tuple(item[PAL_HDR + 3 * i:PAL_HDR + 3 * i + 3]) for i in range(count)}
	return "CPIC.TLB", pics, pal


def sub_sources(label: str, master: bytes) -> List[Tuple[str, List[Tuple[str, bytes]], Dict[int, Tuple[int, int, int]]]]:
	"""One source per nested sub-library of a master (DUNGCOM.TLB, WILDCOM.TLB): its pictures and palette."""
	out = []
	for k in range(len(a4e.subs_of(master))):
		off, ln = a4e.subs_of(master)[k]
		sub = master[off:off + ln]
		pics = [("%s sub%d pic%d" % (label, k + 1, j + 1), p) for j, p in enumerate(a4e.picture_payloads(sub))]
		io, first, count = a4e.palette_item(sub)
		pal = {first + i: tuple(sub[io + PAL_HDR + 3 * i:io + PAL_HDR + 3 * i + 3]) for i in range(count)}
		out.append(("%s sub%d" % (label, k + 1), pics, pal))
	return out


def stock_sources(cpic: bytes, dungcom: bytes, wildcom: bytes) -> List[Tuple[str, List[Tuple[str, bytes]],
                                                                             Dict[int, Tuple[int, int, int]]]]:
	return [cpic_source(cpic)] + sub_sources("DUNGCOM.TLB", dungcom) + sub_sources("WILDCOM.TLB", wildcom)


# --------------------------------------------------------------------------
# Counting
# --------------------------------------------------------------------------


def usage(sources) -> Tuple[Counter, Dict[int, int]]:
	"""Pixels per absolute entry over all sources, and the number of pictures using each entry."""
	px: Counter = Counter()
	pics_using: Dict[int, int] = defaultdict(int)
	for _label, pics, _pal in sources:
		for _pl, payload in pics:
			c = Counter(payload)
			for v, n in c.items():
				px[v] += n
			for v in c:
				pics_using[v] += 1
	return px, dict(pics_using)


def per_source_usage(sources, entry: int) -> Dict[str, int]:
	out = {}
	for label, pics, _pal in sources:
		n = sum(Counter(p)[entry] for _pl, p in pics)
		if n:
			out[label] = n
	return out


# --------------------------------------------------------------------------
# Choice and assignment
# --------------------------------------------------------------------------


def choose_set(px: Counter, n: int, candidates: Sequence[int] = CANDIDATES) -> List[int]:
	"""The n candidates with the fewest stock pixels (ties: lower index first). Refuses if n is too big."""
	if n > len(candidates):
		raise Refusal("%d colours but only %d candidate entries" % (n, len(candidates)))
	order = sorted(candidates, key=lambda e: (px.get(e, 0), e))
	return sorted(order[:n])


def changed_cost(sources, entry: int, rgb: Tuple[int, int, int]) -> int:
	"""Stock pixels at `entry` whose stock RGB differs from rgb, over all sources."""
	cost = 0
	for _label, pics, pal in sources:
		stock_rgb = pal.get(entry)
		n = sum(Counter(p)[entry] for _pl, p in pics)
		if n and stock_rgb != rgb:
			cost += n
	return cost


def assign_min_cost(cost: List[List[int]]) -> List[int]:
	"""Hungarian algorithm (square matrix): cost[i][j] -> column chosen for each row i (min total)."""
	n = len(cost)
	INF = float("inf")
	u = [0] * (n + 1)
	v = [0] * (n + 1)
	p = [0] * (n + 1)
	way = [0] * (n + 1)
	for i in range(1, n + 1):
		p[0] = i
		j0 = 0
		minv = [INF] * (n + 1)
		used = [False] * (n + 1)
		while True:
			used[j0] = True
			i0 = p[j0]
			delta = INF
			j1 = 0
			for j in range(1, n + 1):
				if not used[j]:
					cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
					if cur < minv[j]:
						minv[j] = cur
						way[j] = j0
					if minv[j] < delta:
						delta = minv[j]
						j1 = j
			for j in range(n + 1):
				if used[j]:
					u[p[j]] += delta
					v[j] -= delta
				else:
					minv[j] -= delta
			j0 = j1
			if p[j0] == 0:
				break
		while True:
			j1 = way[j0]
			p[j0] = p[j1]
			j0 = j1
			if j0 == 0:
				break
	ans = [0] * n
	for j in range(1, n + 1):
		if p[j]:
			ans[p[j] - 1] = j - 1
	return ans


def plan(colours: Sequence[int], sources, candidates: Sequence[int] = CANDIDATES) -> dict:
	"""The palette plan for the PoR colours `colours` (0 and 8 excluded by the caller or here).

	Returns the entry for each colour (ordered like sorted(colours)), the RGB written, and the cost."""
	cols = sorted(set(colours) - {0, 8})
	px, _ = usage(sources)
	entries = choose_set(px, len(cols), candidates)
	cost = [[changed_cost(sources, e, ega_rgb(c)) for e in entries] for c in cols]
	if not cols:
		return {"colours": [], "entries": [], "assign": {}, "rgb": {}, "changed_total": 0,
		        "usage_total": 0, "cost_matrix_changed": []}
	pick = assign_min_cost(cost) if cols else []
	assign = {c: entries[pick[i]] for i, c in enumerate(cols)}
	rgb = {assign[c]: ega_rgb(c) for c in cols}
	changed = sum(cost[i][pick[i]] for i in range(len(cols)))
	return {"colours": cols, "entries": entries, "assign": assign, "rgb": rgb,
	        "changed_total": changed, "usage_total": sum(px.get(e, 0) for e in entries),
	        "cost_matrix_changed": cost}


def damage(sources, rgb: Dict[int, Tuple[int, int, int]]) -> dict:
	"""Exact damage of writing rgb (entry -> RGB) to every source that reads the entry."""
	per_source = []
	per_entry: Dict[int, dict] = {e: {"pixels": 0, "changed_pixels": 0, "pictures": 0, "sources": {}}
	                               for e in rgb}
	for label, pics, pal in sources:
		src_pixels = src_changed = src_pics = 0
		src_pics_changed = 0
		for _pl, payload in pics:
			c = Counter(payload)
			touched = False
			changed_here = False
			for e, new in rgb.items():
				n = c.get(e, 0)
				if not n:
					continue
				touched = True
				per_entry[e]["pixels"] += n
				per_entry[e]["pictures"] += 1
				src_pixels += n
				stock = pal.get(e)
				if stock != new:
					per_entry[e]["changed_pixels"] += n
					per_entry[e]["sources"][label] = per_entry[e]["sources"].get(label, 0) + n
					src_changed += n
					changed_here = True
			if touched:
				src_pics += 1
			if changed_here:
				src_pics_changed += 1
		per_source.append({"source": label, "pictures": len(pics), "pictures_reading_entries": src_pics,
		                   "pictures_changed": src_pics_changed, "pixels": src_pixels,
		                   "changed_pixels": src_changed})
	total_changed = sum(s["changed_pixels"] for s in per_source)
	total_px = sum(s["pixels"] for s in per_source)
	pics_changed = sum(s["pictures_changed"] for s in per_source)
	return {"per_source": per_source, "per_entry": {str(k): v for k, v in sorted(per_entry.items())},
	        "changed_pixels_total": total_changed, "pixels_in_entries_total": total_px,
	        "pictures_changed_total": pics_changed}


def patch_spec(p: dict, por_names: Optional[Dict[int, str]] = None) -> dict:
	return {
		"schema": SCHEMA_PATCH, "schema_version": 1, "tool": TOOL, "playable": False,
		"status": "PLAN ONLY, NOT APPLIED (no game folder written)",
		"entries": {str(a): list(rgb) for a, rgb in sorted(p["rgb"].items())},
		"por_colour_to_entry": {str(c): a for c, a in sorted(p["assign"].items())},
		"por_colour_names": {str(c): (por_names or {}).get(c, "") for c in sorted(p["assign"])},
		"key_entry": KEY, "swap_rule": {"por_0": KEY, "por_8": 0},
		"applies_to": ["DISK2/CPIC.TLB palette item 1 (144..255)",
		               "DISK2/DUNGCOM.TLB palette item 0 of every sub-library",
		               "DISK2/WILDCOM.TLB palette item 0 of every sub-library"],
		"rgb_basis": "ppd.EGA_STANDARD_PALETTE (ASSUME, the PoR palette is not measured)",
	}


def render_md(res: dict) -> str:
	L = ["# P3 palette plan and stock damage", "",
	     "Status: PLAN ONLY (nothing written to a game folder). `playable: false`. Tool `%s`." % TOOL, "",
	     "PoR colours needed (not 0 or 8): %d -> %s" % (len(res["plan"]["colours"]), res["plan"]["colours"]),
	     "Entries needed: %d; 9-entry A4e window holds them: %s" % (
		     len(res["plan"]["colours"]), "yes" if len(res["plan"]["colours"]) <= 9 else "NO"), "",
	     "| PoR colour | entry | RGB written |", "|---:|---:|---|"]
	for c in res["plan"]["colours"]:
		a = res["plan"]["assign"][c]
		L.append("| %d | %d | %s |" % (c, a, tuple(res["plan"]["rgb"][a])))
	d = res["damage"]
	L += ["", "## Damage (exact, this plan)", "",
	      "Stock pixels in the chosen entries: %d; pixels whose colour changes: %d; stock pictures whose colour changes: %d."
	      % (d["pixels_in_entries_total"], d["changed_pixels_total"], d["pictures_changed_total"]), "",
	      "| source | pictures | reading the entries | changed pictures | pixels | changed pixels |",
	      "|---|---:|---:|---:|---:|---:|"]
	for s in d["per_source"]:
		L.append("| %s | %d | %d | %d | %d | %d |" % (s["source"], s["pictures"], s["pictures_reading_entries"],
		                                               s["pictures_changed"], s["pixels"], s["changed_pixels"]))
	L += ["", "## Per entry", "", "| entry | pixels | changed pixels | pictures |", "|---:|---:|---:|---:|"]
	for e, v in d["per_entry"].items():
		L.append("| %s | %d | %d | %d |" % (e, v["pixels"], v["changed_pixels"], v["pictures"]))
	cmp_ = res.get("a4e_window")
	if cmp_:
		L += ["", "## Comparison: the A4e 9-entry window (174,179,193,194,202,228,247,252,254)", "",
		      "Stock pixels in those entries: %d in %d pictures. (docs/gfx-a4d-combat-art-dos.md reports 295 px in 50 pictures for a window with 206 in place of 179; the code's DEFAULT_WINDOW has 179.)"
		      % (cmp_["pixels"], cmp_["pictures"]), ""]
	return "\n".join(L) + "\n"


def run(cpic: bytes, dungcom: bytes, wildcom: bytes, colours: Sequence[int],
        por_names: Optional[Dict[int, str]] = None) -> dict:
	sources = stock_sources(cpic, dungcom, wildcom)
	p = plan(colours, sources)
	dmg = damage(sources, p["rgb"])
	px, _pics_using = usage(sources)
	a4e_px = sum(px.get(e, 0) for e in A4E_WINDOW)
	a4e_pictures = 0
	for _l, pics, _pal in sources:
		for _pl, payload in pics:
			if any(Counter(payload)[e] for e in A4E_WINDOW):
				a4e_pictures += 1
	return {"plan": p, "damage": dmg, "patch": patch_spec(p, por_names),
	        "a4e_window": {"entries": list(A4E_WINDOW), "pixels": a4e_px, "pictures": a4e_pictures}}


def load_stock(install_dir: Path) -> Tuple[bytes, bytes, bytes]:
	"""The three stock root files, read only. install_dir = the DISK2 folder."""
	return ((install_dir / "CPIC.TLB").read_bytes(), (install_dir / "DUNGCOM.TLB").read_bytes(),
	        (install_dir / "WILDCOM.TLB").read_bytes())


def write_outputs(res: dict, out: Path) -> None:
	out.mkdir(parents=True, exist_ok=True)
	(out / "palette-patch.json").write_text(json.dumps(res["patch"], indent=1, sort_keys=True) + "\n",
	                                       encoding="utf-8")
	slim = {"schema": SCHEMA_DAMAGE, "schema_version": 1, "tool": TOOL, "playable": False,
	        "colours": res["plan"]["colours"], "assign": {str(k): v for k, v in res["plan"]["assign"].items()},
	        "rgb": {str(k): list(v) for k, v in res["plan"]["rgb"].items()},
	        "changed_total_by_matching": res["plan"]["changed_total"],
	        "damage": res["damage"], "a4e_window": res["a4e_window"]}
	(out / "damage.json").write_text(json.dumps(slim, indent=1, sort_keys=True) + "\n", encoding="utf-8")
	(out / "damage.md").write_text(render_md(res), encoding="utf-8")
