"""G-ART A4f: pack the design-local combat picture for each slice monster (tools/gfx_combat_pack.py).

What is tested: the monster list from the encounter JSON (one name per id; the root MONST name must
agree), the PoR picture block per name (walked fights only; a disagreement is refused), the unmapped
reason, the palette item (stock header kept, only the window bytes change, a colour outside the
window refused), the three-item container (WORD = 3, byte 11 = palette index), the read-back verifier
(it must catch a changed bank byte and a changed palette byte), and the CLI's out-folder rule.
Synthetic data throughout except the class marked real.

The real-data tests read the converted encounter JSON and the PoR monster map (both under data/work,
git-ignored), the Pool of Radiance CPIC2 block 0 and 4, and the stock DISK2 CPIC.TLB, all read only.
They skip unless OPENUA_FRUA_DOS and OPENUA_POR_INSTALL are set and the data files exist. They write
only under pytest's tmp_path (inside a folder named data, as the CLI requires).
"""
from __future__ import annotations

import json
import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_a4d_cpic_splice as a4d  # noqa: E402
import gfx_combat_pack as cp  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

FRUA = os.environ.get("OPENUA_FRUA_DOS")
POR = os.environ.get("OPENUA_POR_INSTALL")
POR_DIR = Path(POR) / "POOLRAD" if POR else None   # the folder the tool reads (the env var is the parent)
REPO = Path(__file__).resolve().parent.parent
ENC = REPO / cp.DEFAULT_ENC
MAP = REPO / cp.DEFAULT_MAP
WINDOW = [174, 179, 193, 194, 202, 228, 247, 252, 254]


class Frame:
	def __init__(self, width, height, indices):
		self.width, self.height, self.indices = width, height, list(indices)


def stock_like_cpic(rgbs=None):
	"""A synthetic master: ptr 0 an id table, ptr 1 the 144..255 palette (byte 7 = 0x18), like DISK2 CPIC."""
	rgbs = rgbs or [(i % 256, (i * 3) % 256, (i * 7) % 256) for i in range(112)]
	pal = struct.pack("<HHHBB", 0, 144, 112, 0, 0x18) + bytes(c for rgb in rgbs for c in rgb)
	idt = struct.pack("<H", 0)
	return a4e.build_glib([idt, pal], tag=b"TILE", magic=1), pal


def enc_json(monsters_by_encounter, resolved=None):
	return {
		"encounters": [{"id": eid, "monsters": ms} for eid, ms in monsters_by_encounter],
		"monsters": [{"id": k, "resolved_name": v} for k, v in (resolved or {}).items()],
	}


# --------------------------------------------------------------------------
# Monster list and PoR picture blocks (synthetic)
# --------------------------------------------------------------------------


def test_monster_list_merges_encounters_and_sorts_by_id():
	enc = enc_json([("orc-129", [{"id": 3, "name": "ORC", "count": 4}]),
					("kobold-134", [{"id": 1, "name": "KOBOLD", "count": 12}]),
					("orc-again", [{"id": 3, "name": "ORC", "count": 2}])], {3: "ORC", 1: "KOBOLD"})
	got = cp.load_encounter_monsters(enc)
	assert [(m["id"], m["name"]) for m in got] == [(1, "KOBOLD"), (3, "ORC")]
	assert got[1]["encounters"] == ["orc-129", "orc-again"]


def test_monster_list_refuses_one_id_with_two_names():
	enc = enc_json([("a", [{"id": 3, "name": "ORC", "count": 1}]), ("b", [{"id": 3, "name": "GOBLIN", "count": 1}])])
	with pytest.raises(cp.Refusal):
		cp.load_encounter_monsters(enc)


def test_monster_list_refuses_a_root_name_that_disagrees():
	enc = enc_json([("a", [{"id": 3, "name": "ORC", "count": 1}])], {3: "GOBLIN"})
	with pytest.raises(cp.Refusal):
		cp.load_encounter_monsters(enc)


def mon_map(fights):
	return {"framings": {"conservative": {"observed_fights": fights}}}


def fight(name, block, status="walked", fid="f"):
	return {"id": fid, "observed_name": name, "picture_block": block, "status": status}


def test_block_by_name_uses_walked_fights_only():
	m = mon_map([fight("ORC", 4, fid="a"), fight("KOBOLD", 0, status="candidate", fid="b"),
				 fight("GOBLIN", None, fid="c")])
	got = cp.por_block_by_name(m)
	assert got == {"ORC": {"block": 4, "fights": ["a"]}}


def test_block_by_name_refuses_two_walked_blocks_for_one_name():
	m = mon_map([fight("ORC", 4, fid="a"), fight("ORC", 5, fid="b")])
	with pytest.raises(cp.Refusal):
		cp.por_block_by_name(m)


def test_plan_packs_lists_unmapped_with_a_reason():
	monsters = [{"id": 1, "name": "KOBOLD", "encounters": ["k"]}, {"id": 3, "name": "ORC", "encounters": ["o"]},
				{"id": 2, "name": "GOBLIN GUARD", "encounters": []}]
	blocks = {"KOBOLD": {"block": 0, "fights": []}, "ORC": {"block": 4, "fights": []}}
	packed, unmapped = cp.plan_packs(monsters, blocks)
	assert [m["id"] for m in packed] == [1, 3]
	assert packed[1]["block"] == 4
	assert unmapped == [{"id": 2, "name": "GOBLIN GUARD",
						 "reason": "no walked PoR area fight names this monster, so no picture block was observed"}]


# --------------------------------------------------------------------------
# Palette and container (synthetic)
# --------------------------------------------------------------------------


def test_palette_with_window_changes_only_window_bytes():
	_, pal = stock_like_cpic()
	rgb_of = {174: (170, 0, 0), 254: (255, 255, 255)}
	out = cp.palette_with_window(pal, rgb_of)
	assert len(out) == len(pal)
	assert out[:8] == pal[:8]
	changed = [i for i in range(len(pal)) if pal[i] != out[i]]
	allowed = set()
	for a in rgb_of:
		o = 8 + 3 * (a - 144)
		allowed.update(range(o, o + 3))
	assert changed and set(changed) <= allowed


def test_palette_with_window_refuses_an_entry_outside_the_palette():
	_, pal = stock_like_cpic()
	with pytest.raises(cp.Refusal):
		cp.palette_with_window(pal, {100: (0, 0, 0)})


def test_pack_bytes_is_three_items_with_palette_index_two():
	bank = a4d.hlib_item(Frame(4, 4, [0, 3, 4, 8] * 4), {0: 255, 8: 0, 3: 174, 4: 179})
	pal = struct.pack("<HHHBB", 0, 144, 112, 0, 0x18) + bytes(336)
	buf = cp.pack_bytes(bank, pal)
	items = a4e.read_glib(buf)
	assert len(items) == 3
	assert buf[11] == cp.PAL_INDEX == 2
	assert struct.unpack_from("<H", buf, 8)[0] == 3          # WORD = the item count (the T14n lesson)
	assert items[0] == items[1] == bank
	assert items[2] == pal


def synthetic_build():
	stock, stock_pal = stock_like_cpic()
	frame = Frame(4, 4, [0, 3, 4, 5, 8, 0, 3, 4, 5, 8, 0, 3, 4, 5, 8, 3])
	cmap = a4e.window_map([3, 4, 5], WINDOW)
	rgb_of = a4e.rgb_map(cmap)
	pal = cp.palette_with_window(stock_pal, rgb_of)
	buf = cp.pack_bytes(a4d.hlib_item(frame, cmap), pal)
	return frame, cmap, rgb_of, stock_pal, buf


def test_verify_passes_on_a_good_synthetic_pack():
	frame, cmap, rgb_of, stock_pal, buf = synthetic_build()
	assert cp.verify_pack(buf, frame, cmap, rgb_of, stock_pal) == []


def test_verify_catches_a_changed_bank_byte():
	frame, cmap, rgb_of, stock_pal, buf = synthetic_build()
	items = a4e.read_glib(buf)
	bad_bank = bytearray(items[0])
	bad_bank[-1] ^= 0x01
	bad = a4e.build_glib([bytes(bad_bank), items[1], items[2]], tag=b"TILE", magic=cp.PAL_INDEX)
	assert any("bank 0" in p for p in cp.verify_pack(bad, frame, cmap, rgb_of, stock_pal))


def test_verify_catches_a_wrong_palette_byte_in_the_window():
	frame, cmap, rgb_of, stock_pal, buf = synthetic_build()
	items = a4e.read_glib(buf)
	pal = bytearray(items[2])
	o = 8 + 3 * (174 - 144)
	pal[o] ^= 0x10
	bad = a4e.build_glib([items[0], items[1], bytes(pal)], tag=b"TILE", magic=cp.PAL_INDEX)
	assert any("palette entry 174" in p for p in cp.verify_pack(bad, frame, cmap, rgb_of, stock_pal))


def test_verify_refuses_a_container_with_the_wrong_item_count():
	frame, cmap, rgb_of, stock_pal, buf = synthetic_build()
	items = a4e.read_glib(buf)
	two = a4e.build_glib([items[0], items[1]], tag=b"TILE", magic=cp.PAL_INDEX)
	assert cp.verify_pack(two, frame, cmap, rgb_of, stock_pal) == ["expected 3 items, found 2"]


def test_stock_palette_item_must_be_the_144_to_255_palette():
	stock, _ = stock_like_cpic()
	assert len(cp.stock_palette_item(stock)) == 8 + 3 * 112
	bad = a4e.build_glib([struct.pack("<H", 0), struct.pack("<HHHBB", 0, 32, 224, 0, 0x18) + bytes(672)],
						 tag=b"TILE", magic=1)
	with pytest.raises(cp.Refusal):
		cp.stock_palette_item(bad)


def test_cli_refuses_an_out_folder_outside_data(tmp_path):
	out = tmp_path / "packs"
	rc = cp.main(["--install", str(tmp_path), "--stock-cpic", str(tmp_path / "CPIC.TLB"), "--out", str(out)])
	assert rc == 2
	assert not out.exists()


# --------------------------------------------------------------------------
# Real data (skip unless the env vars are set and the converted encounter JSON exists)
# --------------------------------------------------------------------------

needs_real = pytest.mark.skipif(not (FRUA and POR and ENC.exists() and MAP.exists()),
								reason="needs OPENUA_FRUA_DOS, OPENUA_POR_INSTALL and the data/work encounter and map JSON")


@needs_real
def test_real_slice_monsters_are_kobold_1_and_orc_3():
	enc = json.loads(ENC.read_text(encoding="utf-8"))
	got = cp.load_encounter_monsters(enc)
	assert [(m["id"], m["name"]) for m in got] == [(1, "KOBOLD"), (3, "ORC")]
	assert got[0]["encounters"] and got[1]["encounters"]


@needs_real
def test_real_blocks_and_unmapped_are_as_observed():
	enc = json.loads(ENC.read_text(encoding="utf-8"))
	mon_map = json.loads(MAP.read_text(encoding="utf-8"))
	packed, unmapped = cp.plan_packs(cp.load_encounter_monsters(enc), cp.por_block_by_name(mon_map))
	assert {m["name"]: m["block"] for m in packed} == {"KOBOLD": 0, "ORC": 4}
	assert unmapped == []


@needs_real
def test_real_kobold_colours_are_inside_the_orc_window():
	kob = cp.frame_of(POR_DIR, cp.PIC_FILE, 0)
	orc = cp.frame_of(POR_DIR, cp.PIC_FILE, 4)
	k = set(kob.indices) - {0, 8}
	o = set(orc.indices) - {0, 8}
	assert k <= o
	assert o == {3, 4, 5, 6, 7, 9, 11, 12, 15}


@needs_real
def test_real_pack_verifies_and_bank_is_the_a4d_picture(tmp_path):
	enc = json.loads(ENC.read_text(encoding="utf-8"))
	mon_map = json.loads(MAP.read_text(encoding="utf-8"))
	packed, _ = cp.plan_packs(cp.load_encounter_monsters(enc), cp.por_block_by_name(mon_map))
	stock = (Path(FRUA) / "DISK2" / "CPIC.TLB").read_bytes()
	built = cp.build_packs(POR_DIR, stock, packed)
	assert built["cmap"][3] == 174 and built["cmap"][15] == 254 and built["cmap"][0] == 255 and built["cmap"][8] == 0
	for mid, f in built["files"].items():
		assert f["problems"] == []
		frame = cp.frame_of(POR_DIR, cp.PIC_FILE, next(m["block"] for m in packed if m["id"] == mid))
		assert a4e.read_glib(f["buf"])[0] == a4d.hlib_item(frame, built["cmap"])


@needs_real
def test_real_palette_window_is_ega_and_the_rest_is_stock():
	stock = (Path(FRUA) / "DISK2" / "CPIC.TLB").read_bytes()
	s = cp.stock_palette_item(stock)
	assert s[2:4] == struct.pack("<H", 144) and struct.unpack_from("<H", s, 4)[0] == 112
	rgb = {174: 3, 179: 4, 193: 5, 194: 6, 202: 7, 228: 9, 247: 11, 252: 12, 254: 15}
	out = cp.palette_with_window(s, {a: ppd.EGA_STANDARD_PALETTE[v] for a, v in rgb.items()})
	for a, v in rgb.items():
		o = 8 + 3 * (a - 144)
		assert tuple(out[o:o + 3]) == tuple(ppd.EGA_STANDARD_PALETTE[v])
	o = 8 + 3 * (255 - 144)
	assert tuple(out[o:o + 3]) == tuple(s[o:o + 3])            # entry 255 (the key) stays stock


@needs_real
def test_real_cli_writes_two_files_that_read_back(tmp_path):
	out = tmp_path / "data" / "packs"
	rc = cp.main(["--install", str(POR_DIR), "--stock-cpic", str(Path(FRUA) / "DISK2" / "CPIC.TLB"),
				  "--encounters", str(ENC), "--monster-map", str(MAP), "--out", str(out)])
	assert rc == 0
	assert sorted(p.name for p in out.iterdir()) == ["CPIC1001.TLB", "CPIC1003.TLB", "report.json"]
	rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
	assert rep["unmapped"] == [] and len(rep["monsters"]) == 2
	for name in ("CPIC1001.TLB", "CPIC1003.TLB"):
		assert len(a4e.read_glib((out / name).read_bytes())) == 3
