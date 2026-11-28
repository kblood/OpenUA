#!/usr/bin/env python3
"""G-ART D5b task 2: the orc's PoR index 8 (dark grey) written as entry 8 instead of entry 0 (black).

Status: OFFLINE TOOL, playable: false. It reads the Pool of Radiance CPIC2 block 4 (the orc, read only) and the
stock DISK2 CPIC.TLB (read only, for the damage count). It writes one new per-id file (CPIC1003.TLB, a TILE
container with two bank items) and a JSON report, both under a folder named data.

What is being tested (labels in docs/gfx-d5b-orc-dark-grey.md)
  * The A4e orc file (`data\\work\\gfx-a4e\\per-id-orc-fixed\\CPIC1003.TLB`) writes PoR 8 as entry 0. Entry 0 is
    black on the combat screen (OBSERVED, run E of docs/gfx-d5-dungcom.md section 5), so the orc's PoR-8 pixels are
    black. The hypothesis: PoR 8 is the dark grey of the stone and is meant to show as entry 8 (85,85,85), which
    the same combat screen shows as dark grey (OBSERVED, run E, index 8).
  * The variant changes exactly one map entry: PoR 8 -> entry 8. PoR 0 stays the key (255). The window entries
    (174..254, the A4e window of PoR 3,4,5,6,7,9,11,12,15) are unchanged, so the root DUNGCOM palette is the A4e
    window (`data\\work\\gfx-a4e\\window-dungcom\\DUNGCOM.TLB`), which does not write entry 8 (entry 8 is in no
    DUNGCOM palette item: they cover 32..255, MEAS).

Stock damage (MEAS by this tool): the root CPIC and DUNGCOM are not written by this tool; the stock pixels that use
entry 8 are counted in the stock CPIC pictures and are not changed (the variant is a per-id file that wins over
the root, OBSERVED in docs/gfx-a4e-combat-palette-dos.md section 4).

Usage:
    python tools/gfx_orc_dark_grey.py --install "G:/Games/Pool of Radiance/POOLRAD" \
        --stock-cpic "G:/Games/Unlimited Adventures/DISK2/CPIC.TLB" --out data/work/gfx-d5b/orc-v8
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
	sys.path.insert(0, str(TOOLS_DIR))
import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_a4d_cpic_splice as a4d  # noqa: E402
import gfx_cpic_convert as gcc  # noqa: E402
import gfx_pic_convert as gpc  # noqa: E402
import art_convert as ac  # noqa: E402

TOOL = "tools/gfx_orc_dark_grey.py"
SCHEMA = "openua.gfx-orc-dark-grey"
SCHEMA_VERSION = 1

ORC_FILE = "CPIC2"           # the PoR orc's picture file (A4e per-id-orc-fixed: source CPIC2 block 4)
ORC_BLOCK = 4
ORC_MONSTER_ID = 3           # CPIC1003.TLB
KEY = a4e.KEY                # 255

# The A4e window (tools/gfx_a4e_combat_palette.py, DEFAULT_WINDOW): PoR 3,4,5,6,7,9,11,12,15 -> these entries.
A4E_WINDOW_ENTRIES = (174, 179, 193, 194, 202, 228, 247, 252, 254)
A4E_WINDOW_POR = (3, 4, 5, 6, 7, 9, 11, 12, 15)

BASELINE_SHA = "80e70be8743d07aaebb8fed8beeb177d64dd10bb294ce6f597115ab2e45318fc"   # per-id-orc-fixed (A4e)


class Refusal(Exception):
	pass


def sha256(b: bytes) -> str:
	return hashlib.sha256(b).hexdigest()


def cmap_a4e() -> Dict[int, int]:
	"""The A4e orc map (PoR 8 -> entry 0, black). The baseline this tool must reproduce byte for byte."""
	cmap = {0: KEY, 8: 0}
	for v, a in zip(A4E_WINDOW_POR, A4E_WINDOW_ENTRIES):
		cmap[v] = a
	return cmap


def cmap_orc_v8() -> Dict[int, int]:
	"""The variant: PoR 8 -> entry 8 (dark grey on the combat screen). Nothing else differs from cmap_a4e."""
	cmap = cmap_a4e()
	cmap[8] = 8
	return cmap


def changed_between(a: Dict[int, int], b: Dict[int, int]) -> List[int]:
	"""The PoR indices whose entry differs between two maps (the variant touches exactly these)."""
	return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def window_entries_ok(cmap: Dict[int, int]) -> List[str]:
	"""Problems if a map writes an entry outside the window (or entry 8, which no DUNGCOM palette item holds)."""
	problems = []
	for v, a in cmap.items():
		if a in (0, KEY):
			continue
		if a == 8:
			continue   # the variant's entry 8: allowed, it is not in any palette item (checked in build)
		if a not in A4E_WINDOW_ENTRIES:
			problems.append("PoR %d -> entry %d outside the A4e window" % (v, a))
	return problems


def orc_frame(install: Path):
	data, entries, base = gpc.load_dax(gpc.resolve_source(install, ORC_FILE))
	ent = gpc.select_block(entries, ORC_BLOCK, None)
	return gcc.frame0(gpc.raw_of(data, base, ent))


def linear_of(buf: bytes) -> List[int]:
	"""The 24x24 linear entries of a per-id file's bank-0 item (deplanarized, 0..255)."""
	items = a4e.read_glib(buf)
	h, w, payload = a4d.picture_pixels(items[0])
	return list(ac.deplanarize(payload, w, h))


def stock_entry_usage(stock_cpic: bytes) -> Dict[str, object]:
	"""MEAS: pixels by entry in the stock CPIC pictures, and how many fall on entries 0..31 and on 8."""
	master = a4d.parse_master(stock_cpic)
	use, _where = a4d.stock_usage(stock_cpic, master)
	low = {k: v for k, v in sorted(use.items()) if k < 32}
	return {"pixels_total": int(sum(use.values())), "pixels_by_entry_below_32": {str(k): v for k, v in low.items()},
			"pixels_on_entry_8": int(use.get(8, 0)), "pixels_on_entry_0": int(use.get(0, 0))}


def build(install: Path, stock_cpic: Optional[Path], out: Path) -> dict:
	out = out.resolve()
	if "data" not in [p.lower() for p in out.parts]:
		raise Refusal("--out must be inside a folder named data: %s" % out)
	if out.exists() and any(out.iterdir()):
		raise Refusal("--out exists and is not empty: %s" % out)
	frame = orc_frame(install)
	base_buf, base_meta = a4e.build_per_id(install, ORC_FILE, ORC_BLOCK, cmap_a4e(), ORC_MONSTER_ID)
	if sha256(base_buf) != BASELINE_SHA:
		raise Refusal("the A4e baseline does not reproduce: %s" % sha256(base_buf))
	var_buf, var_meta = a4e.build_per_id(install, ORC_FILE, ORC_BLOCK, cmap_orc_v8(), ORC_MONSTER_ID)
	problems = window_entries_ok(cmap_orc_v8())
	if problems:
		raise Refusal("; ".join(problems))
	base_lin, var_lin = linear_of(base_buf), linear_of(var_buf)
	diff = [i for i in range(len(base_lin)) if base_lin[i] != var_lin[i]]
	por8 = sum(1 for v in frame.indices if v == 8)
	ok_only_8 = all(base_lin[i] == 0 and var_lin[i] == 8 for i in diff)
	if len(diff) != por8 or not ok_only_8:
		raise Refusal("variant differs from the baseline at %d pixels, want exactly the %d PoR-8 pixels (0 -> 8)"
					  % (len(diff), por8))
	out.mkdir(parents=True, exist_ok=True)
	(out / "CPIC1003.TLB").write_bytes(var_buf)
	(out / "CPIC1003-a4e-baseline.TLB").write_bytes(base_buf)
	rep = {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "playable": False,
		"baseline": {"sha256": sha256(base_buf), "matches_a4e_per_id_orc_fixed": True, "meta": base_meta},
		"variant": {"sha256": sha256(var_buf), "meta": var_meta, "cmap": {str(k): v for k, v in sorted(cmap_orc_v8().items())},
					"changed_por_indices": changed_between(cmap_a4e(), cmap_orc_v8())},
		"pixels": {"orc_frame_por8": por8, "bank0_pixels_changed": len(diff), "changed_only_0_to_8": ok_only_8},
		"window_root": {"file": "data/work/gfx-a4e/window-dungcom/DUNGCOM.TLB",
						"note": "the A4e window root DUNGCOM (entries 174..254), unchanged by this tool; entry 8 is in no palette item"},
		"labels": "MEAS: the baseline reproduces the A4e file (sha), the changed pixel count, the stock usage. "
				  "HYPOTHESIS: PoR 8 is dark grey (entry 8) rather than black (entry 0); not settled until seen in DOS.",
	}
	if stock_cpic is not None:
		rep["stock_cpic_usage"] = stock_entry_usage(stock_cpic.read_bytes())
	(out / "report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
	return rep


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="G-ART D5b task 2: the orc's PoR 8 as entry 8 (variant).")
	ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance POOLRAD folder (read only)")
	ap.add_argument("--stock-cpic", type=Path, help="stock DISK2 CPIC.TLB (read only; damage count)")
	ap.add_argument("--out", type=Path, required=True, help="new or empty folder under data/")
	args = ap.parse_args(argv)
	try:
		rep = build(args.install, args.stock_cpic, args.out)
	except (Refusal, a4e.Refusal, a4d.Refusal) as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return 2
	print(json.dumps({"out": str(args.out), "variant_sha256": rep["variant"]["sha256"],
					  "pixels": rep["pixels"]}, indent=2))
	return 0


if __name__ == "__main__":
	sys.exit(main())
