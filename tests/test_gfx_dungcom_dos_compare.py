"""G-ART D5-3: the tile-by-tile screen compare (tools/gfx_dungcom_dos_compare.py).

Synthetic only: the screen is drawn here with the tool's own sampling model, so these tests check the
matching logic (the class map, the planar read order, the origin search and the two file writes), not the
DOSBox scaler. The real-shot check is the run C validation in docs/gfx-d5-dungcom.md section 6, run by hand.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_dungcom_dos_compare as c  # noqa: E402
import gfx_dungcom_pack as dp  # noqa: E402

COLOUR = {"0": (0, 0, 0), "8": (85, 85, 85), "7": (170, 170, 170), "15": (255, 255, 255)}


def fake_tiles():
	# 25 seeded random tiles over the four EGA indices (distinct; a periodic pattern would match by accident)
	rng = np.random.RandomState(7)
	return [bytes(rng.choice([0, 7, 8, 15], size=576).astype(np.uint8).tolist()) for _ in range(25)]


def draw_screen(placed, origin, written, mapping, size=(560, 420)):
	"""An RGB image with 2x2.4 cells: cell (i, j) shows the tile placed[(i, j)] as DOS would show it."""
	img = np.zeros((size[1], size[0], 3), dtype=np.uint8)
	idx = c.planar_index()
	ox, oy = origin
	for (i, j), k in placed.items():
		tile = fake_tiles()[k]
		letters = np.array([mapping[v] for v in tile]).reshape(24, 24)
		if written == "rowmajor":
			letters = letters.reshape(-1)[idx]
		for v in range(24):
			y0 = int(np.floor(oy + j * c.CELL_H + v * c.SY))
			y1 = int(np.floor(oy + j * c.CELL_H + (v + 1) * c.SY))
			for u in range(24):
				x0 = int(np.floor(ox + i * c.CELL_W + u * c.SX))
				x1 = int(np.floor(ox + i * c.CELL_W + (u + 1) * c.SX))
				img[y0:y1, x0:x1] = COLOUR[letters[v, u]]
	return img


def test_class_of_the_screen_colours():
	img = np.zeros((2, 4, 3), dtype=np.uint8)
	img[0, 0] = (0, 0, 0)
	img[0, 1] = (85, 85, 85)
	img[0, 2] = (170, 170, 170)
	img[0, 3] = (1, 2, 3)
	cls = c.classes(img)
	assert list(cls[0]) == ["0", "8", "7", "?"]


def test_planar_index_matches_the_measured_position():
	idx = c.planar_index()
	assert idx[2, 5] == 157          # y=2, x=5
	assert sorted(idx.reshape(-1).tolist()) == list(range(576))


def test_compare_recovers_placed_tiles_planar():
	tiles = fake_tiles()
	placed = {(0, 0): 3, (1, 0): 7, (2, 1): 12, (0, 2): 20}
	img = draw_screen(placed, (23, 10), "planar", c.MAPS["ega"])
	rep = c.compare(img, tiles, c.MAPS["ega"], box=(0, 0, 560, 420), written="planar")
	cells = {(x["i"], x["j"]): x for x in rep["cells"] if not x["other"]}
	for key, k in placed.items():
		assert cells[key]["best_por_tile"] == k or cells[key]["share_equal"] == 1.0
		assert cells[key]["share_equal"] == 1.0


def test_compare_reads_a_rowmajor_write_through_the_planar_order():
	tiles = fake_tiles()
	placed = {(0, 0): 5, (1, 1): 9}
	img = draw_screen(placed, (23, 10), "rowmajor", c.MAPS["p3"])
	rep = c.compare(img, tiles, c.MAPS["p3"], box=(0, 0, 560, 420), written="rowmajor")
	cells = {(x["i"], x["j"]): x for x in rep["cells"] if not x["other"]}
	assert cells[(0, 0)]["share_equal"] == 1.0 and cells[(0, 0)]["best_por_tile"] == 5
	assert cells[(1, 1)]["share_equal"] == 1.0 and cells[(1, 1)]["best_por_tile"] == 9


def test_a_rowmajor_screen_is_not_an_exact_planar_match():
	tiles = fake_tiles()
	img = draw_screen({(0, 0): 4}, (23, 10), "rowmajor", c.MAPS["p3"])
	rep = c.compare(img, tiles, c.MAPS["p3"], box=(0, 0, 560, 420), written="planar")
	cell = [x for x in rep["cells"] if (x["i"], x["j"]) == (0, 0)][0]
	assert cell["share_equal"] < 1.0


def test_map_refuses_an_index_it_does_not_cover():
	with pytest.raises(c.Refusal):
		c.por_class_tiles([bytes([3] * 576)], c.MAPS["ega"])


def test_out_must_be_under_a_data_folder(tmp_path):
	assert c.main(["--shot", str(tmp_path / "x.png"), "--install", str(tmp_path), "--out", str(tmp_path / "r.json")]) == 2
