"""Tests for tools/por_dax_catalog.py (DAX catalogue, read only, catalogue only).

Synthetic DAX files are built in tmp_path with a minimal RLE packer written here
(the inverse of the signed-byte RLE in docs/dax-format.md section 2). Nothing is
written under the install folder. The one real-install test runs only when
``G:/Games/Pool of Radiance`` exists.
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path

import pytest

TOOLS = str(Path(__file__).resolve().parents[1] / "tools")
sys.path.insert(0, TOOLS)
import por_dax_catalog as cat  # noqa: E402
import por_ecl as pe  # noqa: E402

REAL_INSTALL = Path("G:/Games/Pool of Radiance")


# --------------------------------------------------------------------------
# Synthetic DAX builder (test-local RLE packer)
# --------------------------------------------------------------------------


def rle_pack(raw: bytes) -> bytes:
	"""Signed-byte RLE: literals in runs of up to 128 (control = n-1); repeats of
	3..128 bytes as control 256-n followed by the byte."""
	out = bytearray()
	lits = bytearray()

	def flush():
		while lits:
			chunk = bytes(lits[:128])
			out.append(len(chunk) - 1)
			out.extend(chunk)
			del lits[:128]

	i = 0
	while i < len(raw):
		run = 1
		while i + run < len(raw) and raw[i + run] == raw[i] and run < 128:
			run += 1
		if run >= 3:
			flush()
			out += bytes([256 - run, raw[i]])
			i += run
		else:
			lits.append(raw[i])
			i += 1
	flush()
	return bytes(out)


def block(block_id, raw, comp=None, raw_size=None):
	"""One synthetic block. ``comp`` overrides the packed body; ``raw_size``
	overrides the declared size written into the TOC."""
	packed = rle_pack(raw) if comp is None else comp
	return {
		"id": block_id,
		"raw": raw,
		"comp": packed,
		"declared": len(raw) if raw_size is None else raw_size,
	}


def build_dax(blocks, toc_bytes=None):
	"""Build a DAX file: u16 toc size, 9-byte TOC entries, then the data section."""
	data = b"".join(b["comp"] for b in blocks)
	header = struct.pack("<H", 9 * len(blocks) if toc_bytes is None else toc_bytes)
	toc = bytearray()
	offset = 0
	for b in blocks:
		toc += struct.pack("<BIHH", b["id"], offset, b["declared"], len(b["comp"]))
		offset += len(b["comp"])
	return header + bytes(toc) + data


def sample_blocks():
	return [
		block(20, bytes(range(64)) * 2),          # 128 bytes, all literal
		block(7, b"\xAB" * 300),                  # long repeat, 300 bytes
		block(9, b"hello world, dungeon " * 5),   # mixed
	]


def write_game(folder: Path, files: dict) -> Path:
	folder.mkdir(parents=True, exist_ok=True)
	for name, content in files.items():
		(folder / name).write_bytes(content)
	return folder


def snapshot(folder: Path) -> dict:
	out = {}
	for p in sorted(folder.rglob("*")):
		if p.is_file():
			st = p.stat()
			out[str(p.relative_to(folder))] = (
				hashlib.sha256(p.read_bytes()).hexdigest(), st.st_mtime_ns, st.st_size)
	return out


# --------------------------------------------------------------------------
# Packer sanity and container parsing (reuses por_ecl)
# --------------------------------------------------------------------------


def test_packer_round_trips_through_reused_rle_decoder():
	raw = bytes(range(200)) + b"\x00" * 50 + b"\x11" * 3
	assert pe.rle_decode(rle_pack(raw), len(raw)) == raw


def test_toc_counts_ids_and_sizes_match_fixture(tmp_path):
	blocks = sample_blocks()
	entries, base = pe.parse_dax(build_dax(blocks))
	assert [e.block_id for e in entries] == [20, 7, 9]
	assert [e.raw_size for e in entries] == [128, 300, len(blocks[2]["raw"])]
	assert [e.comp_size for e in entries] == [len(b["comp"]) for b in blocks]
	assert base == 2 + 9 * 3


def test_catalogue_records_toc_fields_and_absolute_offsets(tmp_path):
	data = build_dax(sample_blocks())
	rec = cat.catalogue_dax("TEST1.DAX", data)
	assert rec["block_count"] == 3
	assert [b["block_id"] for b in rec["blocks"]] == [20, 7, 9]
	base = 2 + 9 * 3
	assert rec["toc"][0]["file_offset"] == base
	assert rec["toc"][1]["file_offset"] == base + rec["toc"][0]["packed_size"]
	assert rec["toc"][0]["raw_size"] == 128
	assert rec["toc"][1]["raw_size"] == 300


def test_every_block_decodes_with_length_and_hash_recorded():
	blocks = sample_blocks()
	rec = cat.catalogue_dax("TEST1.DAX", build_dax(blocks))
	assert rec["ok_blocks"] == 3
	for b, src in zip(rec["blocks"], blocks):
		assert b["decode_ok"] is True
		assert b["decode_error"] is None
		assert b["decoded_length"] == len(src["raw"])
		assert b["length_matches_raw"] is True
		assert b["decoded_sha256"] == hashlib.sha256(src["raw"]).hexdigest()
	assert rec["decoded_bytes_ok"] == sum(len(b["raw"]) for b in blocks)


def test_first16_is_the_first_sixteen_decoded_bytes_as_hex():
	blocks = [block(3, bytes(range(40)))]
	rec = cat.catalogue_dax("TEST1.DAX", build_dax(blocks))
	assert rec["blocks"][0]["first16_hex"] == bytes(range(16)).hex()


def test_corrupted_block_is_recorded_with_error_and_run_continues():
	blocks = sample_blocks()
	# A literal run of 128 bytes with only one byte left in the block: overruns.
	blocks[1] = block(7, b"\xAB" * 300, comp=b"\x7f\x01")
	rec = cat.catalogue_dax("TEST1.DAX", build_dax(blocks))
	assert rec["block_count"] == 3
	bad = rec["blocks"][1]
	assert bad["block_id"] == 7
	assert bad["decode_ok"] is False
	assert "overruns" in bad["decode_error"]
	assert bad["decoded_length"] is None
	assert bad["decoded_sha256"] is None
	assert bad["first16_hex"] is None
	assert rec["blocks"][0]["decode_ok"] is True
	assert rec["blocks"][2]["decode_ok"] is True
	assert rec["ok_blocks"] == 2


def test_declared_raw_size_mismatch_is_recorded_as_failure():
	blocks = [block(5, b"abcdefgh" * 4, raw_size=40)]  # really 32 bytes
	rec = cat.catalogue_dax("TEST1.DAX", build_dax(blocks))
	b = rec["blocks"][0]
	assert b["decode_ok"] is False
	assert "raw_size" in b["decode_error"]


def test_bad_toc_size_word_is_recorded_as_toc_error_not_raised():
	data = build_dax(sample_blocks(), toc_bytes=10)  # not a multiple of 9
	rec = cat.catalogue_dax("BROKEN.DAX", data)
	assert rec["toc_error"] is not None
	assert "multiple of 9" in rec["toc_error"]
	assert rec["blocks"] == []
	assert rec["block_count"] == 0
	assert rec["size"] == len(data)


def test_trailing_bytes_are_a_toc_error():
	data = build_dax(sample_blocks()) + b"\x00\x00"
	rec = cat.catalogue_dax("TRAIL.DAX", data)
	assert rec["toc_error"] is not None
	assert rec["blocks"] == []


def test_too_short_file_is_a_toc_error():
	rec = cat.catalogue_dax("TINY.DAX", b"\x09")
	assert rec["toc_error"] is not None


# --------------------------------------------------------------------------
# Kind guesses
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name,family,kind", [
	("GEO2.DAX", "GEO", "map"),
	("WALLDEF3.DAX", "WALLDEF", "wall definitions"),
	("8X8D1.DAX", "8X8D", "tile bank"),
	("ECL2.DAX", "ECL", "event script"),
	("MON1CHA.DAX", "MON*CHA", "monster characters"),
	("MON8ITM.DAX", "MON*ITM", "monster items"),
	("MON4SPC.DAX", "MON*SPC", "monster specials"),
	("ITEM7.DAX", "ITEM", "items"),
	("CPIC1.DAX", "CPIC", "graphics"),
	("CBODY.DAX", "CBODY", "graphics"),
	("CHEAD.DAX", "CHEAD", "graphics"),
	("FINAL5.DAX", "FINAL", "graphics"),
	("DUNGCOM.DAX", "DUNGCOM", "combat map?"),
	("NOTAKNOWN.DAX", "unmatched", "unknown"),
])
def test_kind_is_a_name_based_guess(name, family, kind):
	assert cat.classify(name) == (family, kind)


def test_every_dax_record_labels_its_kind_as_guess():
	rec = cat.catalogue_dax("GEO2.DAX", build_dax(sample_blocks()))
	assert rec["kind"] == "map"
	assert rec["kind_status"] == "guess"


def test_non_dax_names_are_not_classified_as_dax():
	assert not cat.is_dax("ITEMS")
	assert not cat.is_dax("POOL.CFG")
	assert cat.is_dax("geo2.dax")


# --------------------------------------------------------------------------
# Non-DAX files, folder resolution and selection
# --------------------------------------------------------------------------


def test_non_dax_files_listed_with_size_and_sha_only(tmp_path):
	game = write_game(tmp_path / "game", {
		"GEO2.DAX": build_dax(sample_blocks()),
		"POOL.CFG": b"x" * 35,
	})
	doc = cat.build_catalog(game)
	other = [f for f in doc["files"] if not f["is_dax"]]
	assert len(other) == 1
	f = other[0]
	assert f["name"] == "POOL.CFG"
	assert f["size"] == 35
	assert f["sha256"] == hashlib.sha256(b"x" * 35).hexdigest()
	assert set(f) == {"name", "is_dax", "size", "sha256", "family", "kind", "kind_status"}
	assert f["kind"] is None


def test_poolrad_subfolder_is_preferred_when_it_holds_dax(tmp_path):
	install = tmp_path / "install"
	write_game(install / "POOLRAD", {"GEO2.DAX": build_dax(sample_blocks())})
	assert cat.resolve_data_folder(install) == install / "POOLRAD"


def test_install_folder_itself_is_accepted(tmp_path):
	game = write_game(tmp_path / "game", {"GEO2.DAX": build_dax(sample_blocks())})
	assert cat.resolve_data_folder(game) == game


def test_folder_without_dax_is_refused(tmp_path):
	game = write_game(tmp_path / "game", {"POOL.CFG": b"abc"})
	with pytest.raises(cat.Refusal, match="no DAX files"):
		cat.resolve_data_folder(game)


def test_missing_install_is_refused(tmp_path):
	with pytest.raises(cat.Refusal, match="not found"):
		cat.resolve_data_folder(tmp_path / "nowhere")


def test_file_filter_catalogues_only_that_file(tmp_path):
	game = write_game(tmp_path / "game", {
		"GEO2.DAX": build_dax(sample_blocks()),
		"ECL2.DAX": build_dax(sample_blocks()),
	})
	doc = cat.build_catalog(game, only="ecl2.dax")
	assert [f["name"] for f in doc["files"]] == ["ECL2.DAX"]
	assert doc["filter"] == "ecl2.dax"


def test_file_filter_unknown_name_is_refused(tmp_path):
	game = write_game(tmp_path / "game", {"GEO2.DAX": build_dax(sample_blocks())})
	with pytest.raises(cat.Refusal, match="not a file"):
		cat.build_catalog(game, only="GEO9.DAX")


# --------------------------------------------------------------------------
# Output guard, determinism, read-only install, CLI
# --------------------------------------------------------------------------


def test_outdir_outside_data_is_refused(tmp_path):
	game = write_game(tmp_path / "game", {"GEO2.DAX": build_dax(sample_blocks())})
	with pytest.raises(cat.Refusal, match="named data"):
		cat.validate_out_dir(game, tmp_path / "out")


def test_outdir_under_data_is_accepted(tmp_path):
	game = write_game(tmp_path / "game", {"GEO2.DAX": build_dax(sample_blocks())})
	out = cat.validate_out_dir(game, tmp_path / "data" / "por-catalog")
	assert out == (tmp_path / "data" / "por-catalog").resolve()


def test_outdir_inside_install_is_refused_even_under_data(tmp_path):
	game = write_game(tmp_path / "data" / "game", {"GEO2.DAX": build_dax(sample_blocks())})
	with pytest.raises(cat.Refusal, match="inside the install"):
		cat.validate_out_dir(game, game / "out")


def test_main_refuses_outdir_outside_data_and_writes_nothing(tmp_path, capsys):
	game = write_game(tmp_path / "game", {"GEO2.DAX": build_dax(sample_blocks())})
	out = tmp_path / "catalog-out"
	assert cat.main(["--install", str(game), "--out", str(out)]) == 2
	assert not out.exists()
	assert "refused" in capsys.readouterr().err


def test_main_requires_out_unless_list(tmp_path):
	game = write_game(tmp_path / "game", {"GEO2.DAX": build_dax(sample_blocks())})
	assert cat.main(["--install", str(game)]) == 2


def test_main_writes_json_and_md_under_data(tmp_path):
	game = write_game(tmp_path / "game", {
		"GEO2.DAX": build_dax(sample_blocks()),
		"POOL.CFG": b"cfg",
	})
	out = tmp_path / "data" / "por-catalog"
	assert cat.main(["--install", str(game), "--out", str(out)]) == 0
	doc = json.loads((out / "catalog.json").read_text(encoding="utf-8"))
	assert doc["schema"] == "openua.por-dax-catalog"
	assert doc["version"] == 1
	assert doc["playable"] is False
	assert doc["status"] == "CATALOGUE-ONLY"
	assert (out / "catalog.md").is_file()


def test_outputs_are_deterministic_across_two_runs(tmp_path):
	game = write_game(tmp_path / "game", {
		"GEO2.DAX": build_dax(sample_blocks()),
		"ECL1.DAX": build_dax(sample_blocks()),
		"POOL.CFG": b"cfg",
	})
	a = tmp_path / "data" / "run-a"
	b = tmp_path / "data" / "run-b"
	assert cat.main(["--install", str(game), "--out", str(a)]) == 0
	assert cat.main(["--install", str(game), "--out", str(b)]) == 0
	assert (a / "catalog.json").read_bytes() == (b / "catalog.json").read_bytes()
	assert (a / "catalog.md").read_bytes() == (b / "catalog.md").read_bytes()


def test_json_has_no_timestamps_or_absolute_paths(tmp_path):
	game = write_game(tmp_path / "game", {"GEO2.DAX": build_dax(sample_blocks())})
	out = tmp_path / "data" / "x"
	cat.main(["--install", str(game), "--out", str(out)])
	text = (out / "catalog.json").read_text(encoding="utf-8")
	assert str(tmp_path) not in text
	assert "timestamp" not in text.lower()
	assert "\\" not in text


def test_summary_totals_match_per_file_records(tmp_path):
	game = write_game(tmp_path / "game", {
		"GEO1.DAX": build_dax(sample_blocks()),
		"GEO2.DAX": build_dax(sample_blocks()[:1]),
		"GEO3.DAX": b"\x09\x00",  # TOC error
	})
	doc = cat.build_catalog(game)
	row = {r["family"]: r for r in doc["summary"]}["GEO"]
	assert row["files"] == 3
	assert row["toc_error_files"] == 1
	assert row["blocks"] == 4
	assert row["ok_blocks"] == 4
	assert row["kind_status"] == "guess"


def test_markdown_shows_only_first_16_bytes_of_each_block(tmp_path):
	big = bytes(range(256)) * 2
	game = write_game(tmp_path / "game", {"TITLE.DAX": build_dax([block(1, big)])})
	out = tmp_path / "data" / "md"
	cat.main(["--install", str(game), "--out", str(out)])
	md = (out / "catalog.md").read_text(encoding="utf-8")
	assert bytes(range(16)).hex() in md
	assert big.hex() not in md
	assert "guess" in md


def test_list_prints_one_line_per_file_and_writes_nothing(tmp_path, capsys):
	game = write_game(tmp_path / "game", {
		"GEO2.DAX": build_dax(sample_blocks()),
		"POOL.CFG": b"cfg",
	})
	out = tmp_path / "data" / "never"
	assert cat.main(["--install", str(game), "--list", "--out", str(out)]) == 0
	lines = capsys.readouterr().out.strip().splitlines()
	assert lines == ["GEO2.DAX  blocks=3  ok=3", "POOL.CFG  size=3  (non-DAX)"]
	assert not out.exists()


def test_install_folder_is_never_written(tmp_path):
	game = write_game(tmp_path / "game", {
		"GEO2.DAX": build_dax(sample_blocks()),
		"ECL2.DAX": b"\x09\x00",
		"POOL.CFG": b"cfg",
	})
	before = snapshot(game)
	assert cat.main(["--install", str(game), "--out", str(tmp_path / "data" / "o")]) == 0
	assert cat.main(["--install", str(game), "--list"]) == 0
	assert snapshot(game) == before


def test_corrupted_file_does_not_abort_the_whole_run(tmp_path):
	bad = build_dax([block(4, b"z" * 40, comp=b"\x7f\x01")])
	game = write_game(tmp_path / "game", {
		"ECL1.DAX": bad,
		"ECL2.DAX": build_dax(sample_blocks()),
	})
	doc = cat.build_catalog(game)
	by_name = {f["name"]: f for f in doc["files"]}
	assert by_name["ECL1.DAX"]["ok_blocks"] == 0
	assert by_name["ECL1.DAX"]["blocks"][0]["decode_error"]
	assert by_name["ECL2.DAX"]["ok_blocks"] == 3


def test_real_install_geo2_has_block_20_and_ecl2_block_20_decodes():
	if not REAL_INSTALL.is_dir():
		pytest.skip("retail install not present at G:/Games/Pool of Radiance")
	folder = cat.resolve_data_folder(REAL_INSTALL)
	geo = cat.build_catalog(folder, only="GEO2.DAX")["files"][0]
	assert 20 in [b["block_id"] for b in geo["blocks"]]
	ecl = cat.catalogue_dax("ECL2.DAX", (folder / "ECL2.DAX").read_bytes())
	block20 = [b for b in ecl["blocks"] if b["block_id"] == 20]
	assert block20 and block20[0]["decode_ok"] is True
