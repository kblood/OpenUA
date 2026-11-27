"""Tests for tools/gfx_cpic_convert.py: PoR combat pictures (CPIC1-8, frame 0) -> FRUA CPIC1<nnn>.ctl.

Synthetic tests build their own frame17-single blocks and DAX containers (no
retail data). The real-install tests convert every CPIC block of CPIC1-8 from
the retail Pool of Radiance install, in memory, and read each output back;
they SKIP when the install is absent, and they never write to the install.
The swap test needs the combat screenshots under data/work/por-text; it SKIPS
when they are absent.
"""
import json
import random
import struct
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import artview  # noqa: E402
import gfx_cpic_convert as gcc  # noqa: E402
import gfx_pic_convert as gpc  # noqa: E402
import por_pic_decode as ppd  # noqa: E402
import prequant  # noqa: E402

REAL_INSTALL = Path("G:/Games/Pool of Radiance/POOLRAD")
COMBAT_JSON = gcc.COMBAT_JSON


# --------------------------------------------------------------------------
# Synthetic builders
# --------------------------------------------------------------------------


def ega_grid(width, height, seed):
    rng = random.Random(seed)
    return [[rng.randrange(16) for _ in range(width)] for _ in range(height)]


def nibble_rows(grid):
    out = bytearray()
    for row in grid:
        for i in range(0, len(row), 2):
            out.append((row[i] << 4) | row[i + 1])
    return bytes(out)


def frame17_block(grid, item_count=1):
    """One frame17-single block: 17-byte header, then 4bpp rows (item_count must be 1)."""
    h, w = len(grid), len(grid[0])
    return struct.pack("<HHHH", h, w // 8, 0, 0) + bytes([item_count]) + bytes(8) + nibble_rows(grid)


def literal_rle(raw):
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def dax(blocks):
    """blocks: list of (block_id, raw bytes) -> DAX container (literal RLE)."""
    toc = bytearray()
    data = bytearray()
    for bid, raw in blocks:
        comp = literal_rle(raw)
        toc += struct.pack("<BIHH", bid, len(data), len(raw), len(comp))
        data += comp
    return struct.pack("<H", len(toc)) + bytes(toc) + bytes(data)


def install_with(tmp_path, files):
    inst = tmp_path / "install"
    inst.mkdir(parents=True, exist_ok=True)
    for name, blob in files.items():
        (inst / name).write_bytes(blob)
    return inst


def out_dir(tmp_path, name="out"):
    """A new folder with a `data` ancestor, as validate_out_dir requires."""
    return tmp_path / "data" / name


def frame_of(grid):
    h, w = len(grid), len(grid[0])
    return ppd.Frame(w, h, bytes(v for row in grid for v in row))


# --------------------------------------------------------------------------
# Names, swap, frame reading
# --------------------------------------------------------------------------


def test_cpic_name_is_per_id_lowercase_ctl():
    assert gcc.cpic_name(4) == "cpic1004.ctl"
    assert gcc.cpic_name(0) == "cpic1000.ctl"
    assert gcc.cpic_name(249) == "cpic1249.ctl"


@pytest.mark.parametrize("bad", [-1, 256])
def test_cpic_name_refuses_out_of_range(bad):
    with pytest.raises(gcc.Refusal):
        gcc.cpic_name(bad)


def test_swap_exchanges_zero_and_eight_only():
    grid = [[0, 8, 1, 15], [8, 0, 7, 9]]
    f = frame_of(grid)
    sw = gcc.apply_swap(f, True)
    assert list(sw.indices) == [8, 0, 1, 15, 0, 8, 7, 9]
    assert gcc.apply_swap(sw, True).indices == f.indices
    assert gcc.apply_swap(f, False) is f


def test_frame0_reads_a_single_frame17_block():
    grid = ega_grid(24, 24, seed=1)
    f = gcc.frame0(frame17_block(grid))
    assert (f.width, f.height) == (24, 24)
    assert list(f.indices) == [v for row in grid for v in row]


def test_frame0_refuses_a_two_item_block():
    grid = ega_grid(16, 8, seed=2)
    with pytest.raises(gcc.Refusal):
        gcc.frame0(frame17_block(grid, item_count=2) + nibble_rows(grid))


def test_frame0_refuses_wrong_length():
    raw = frame17_block(ega_grid(16, 8, seed=3))
    with pytest.raises(gcc.Refusal):
        gcc.frame0(raw + b"\x00\x00")


# --------------------------------------------------------------------------
# Container round trip (reuses PC1's container and read-back)
# --------------------------------------------------------------------------


@pytest.mark.parametrize("w,h", [(24, 24), (48, 24), (24, 48), (48, 48)])
@pytest.mark.parametrize("swap", [False, True])
def test_round_trip_each_cpic_size(w, h, swap):
    src = frame_of(ega_grid(w, h, seed=w * 100 + h))
    glib, written = gcc.convert_frame(src, swap)
    gcc.verify_cpic(glib, written)
    items = gcc.decode_cpic(glib)
    assert len(items) == 2
    for width, height, idx in items:
        assert (width, height) == (w, h)
        assert idx == list(written.indices)
    if swap:
        assert list(written.indices) == list(gcc.apply_swap(src, True).indices)
    else:
        assert list(written.indices) == list(src.indices)


def test_leaf_has_two_items():
    glib, _ = gcc.convert_frame(frame_of(ega_grid(24, 24, seed=5)), False)
    top = prequant.parse_glib(glib)
    assert top is not None and top[0] == 2


def test_both_items_are_the_same_picture_as_the_source():
    src = frame_of(ega_grid(24, 48, seed=6))
    glib, written = gcc.convert_frame(src, False)
    _count, offs = prequant.parse_glib(glib)
    item0 = glib[offs[0]:offs[1]]
    item1 = glib[offs[1]:offs[2]]
    assert item0 == item1 == gpc.picture_item(written)
    for _w, _h, idx in gcc.decode_cpic(glib):
        assert idx == list(written.indices)


def test_no_palette_item_in_the_leaf():
    glib, _ = gcc.convert_frame(frame_of(ega_grid(24, 24, seed=7)), True)
    _count, offs = prequant.parse_glib(glib)
    for i in range(2):
        flags = glib[offs[i] + 7]
        assert flags & 15 != 8, "item %d is a palette block" % i
        assert flags == gpc.PICTURE_FLAGS
    _clut, found = artview.clut_of(glib)
    assert found == 0


def test_verify_refuses_the_old_palette_then_picture_layout():
    src = frame_of(ega_grid(24, 24, seed=8))
    old = gpc.picture_glib(src)
    with pytest.raises(gcc.Refusal):
        gcc.verify_cpic(old, src)


def test_verify_refuses_a_leaf_whose_items_differ():
    a = frame_of(ega_grid(24, 24, seed=9))
    b = frame_of(ega_grid(24, 24, seed=10))
    glib = gpc.glib_leaf([gpc.picture_item(a), gpc.picture_item(b)])
    with pytest.raises(gcc.Refusal):
        gcc.verify_cpic(glib, a)


# --------------------------------------------------------------------------
# Collisions
# --------------------------------------------------------------------------


def test_plan_names_accepts_distinct_names():
    got = gcc.plan_names([("CPIC1", 4, 0, "cpic1004.ctl"), ("CPIC1", 5, 1, "cpic1005.ctl")])
    assert set(got) == {"cpic1004.ctl", "cpic1005.ctl"}


def test_plan_names_refuses_a_repeated_block_id_across_files():
    items = [("CPIC1", 4, 0, "cpic1004.ctl"), ("CPIC2", 4, 8, "cpic1004.ctl")]
    with pytest.raises(gcc.Refusal) as exc:
        gcc.plan_names(items)
    assert "collision" in str(exc.value)


# --------------------------------------------------------------------------
# Swap test: pure matcher and verdict rule
# --------------------------------------------------------------------------


def test_exact_hits_finds_a_planted_picture():
    pic = ega_grid(6, 5, seed=11)
    screen = [[(x * 7 + y * 3) % 16 for x in range(40)] for y in range(30)]
    for r, row in enumerate(pic):
        for c, v in enumerate(row):
            screen[10 + r][20 + c] = v
    rows = [bytes(r) for r in screen]
    tmpl = [bytes(r) for r in pic]
    hits = gcc.exact_hits(rows, tmpl)
    assert (20, 10) in hits


def test_mismatch_at_counts_changed_pixels():
    pic = [[1, 2], [3, 4]]
    screen = [bytes([1, 9, 0]), bytes([3, 4, 0])]
    assert gcc.mismatch_at(screen, [bytes([1, 2]), bytes([3, 4])], 0, 0) == 1


@pytest.mark.parametrize("ident,swap,verdict", [
    (0, 1, "SUPPORTED"), (1, 0, "CONTRADICTED"), (0, 0, "INCONCLUSIVE"), (2, 2, "INCONCLUSIVE"),
])
def test_swap_verdict_rule(ident, swap, verdict):
    assert gcc.swap_verdict(ident, swap) == verdict


def _screen_with(pic_rows, at, seed_bg=3):
    """A 200x320 screen, background cycling 1..7 (no 0 or 8), with pic_rows planted at `at`."""
    rng = random.Random(seed_bg)
    screen = [[rng.choice([1, 2, 3, 4, 5, 6, 7]) for _ in range(320)] for _ in range(200)]
    x0, y0 = at
    for r, row in enumerate(pic_rows):
        for c, v in enumerate(row):
            screen[y0 + r][x0 + c] = v
    return [("synthetic", [bytes(r) for r in screen])]


def _cpic_install(tmp_path, blocks_by_file):
    files = {}
    for name, blocks in blocks_by_file.items():
        files[name + ".DAX"] = dax([(bid, frame17_block(g)) for bid, g in blocks])
    return install_with(tmp_path, files)


def test_swap_test_supports_a_picture_seen_only_swapped(tmp_path):
    # A picture with 0s and 8s on a screen that shows the SWAPPED picture.
    grid = [[0, 0, 8, 5, 0, 9, 8, 0],
            [8, 4, 0, 0, 7, 8, 0, 1],
            [0, 6, 8, 2, 0, 0, 3, 8],
            [5, 0, 0, 8, 9, 1, 0, 4],
            [0, 8, 2, 0, 0, 6, 8, 0],
            [7, 0, 3, 8, 1, 0, 0, 5],
            [8, 2, 0, 0, 4, 8, 9, 0],
            [0, 9, 6, 1, 8, 0, 2, 3]]
    grid = [[v for v in row] for row in grid]
    inst = _cpic_install(tmp_path, {"CPIC1": [(4, grid), (5, ega_grid(8, 8, seed=3))]})
    swapped = gcc.apply_swap(frame_of(grid), True)
    rows = [list(swapped.indices[r * 8:(r + 1) * 8]) for r in range(8)]
    screens = _screen_with(rows, (50, 40))
    report = gcc.swap_test(inst, screens, shots_read=1)
    assert report["exact_counts"]["swap_only"] == 1
    assert report["exact_counts"]["identity_only"] == 0
    assert report["verdict"] == "SUPPORTED"
    assert report["rows"][0]["swap_first"]["x"] == 50
    assert report["rows"][0]["mismatch_identity_at_swap_hit"] == sum(1 for v in grid for c in v if c in (0, 8))


def test_swap_test_contradicts_when_identity_is_seen(tmp_path):
    grid = [[0, 0, 8, 5, 0, 9, 8, 0],
            [8, 4, 0, 0, 7, 8, 0, 1],
            [0, 6, 8, 2, 0, 0, 3, 8],
            [5, 0, 0, 8, 9, 1, 0, 4],
            [0, 8, 2, 0, 0, 6, 8, 0],
            [7, 0, 3, 8, 1, 0, 0, 5],
            [8, 2, 0, 0, 4, 8, 9, 0],
            [0, 9, 6, 1, 8, 0, 2, 3]]
    inst = _cpic_install(tmp_path, {"CPIC2": [(4, grid)]})
    rows = [grid[r] for r in range(8)]
    screens = _screen_with(rows, (7, 9))
    report = gcc.swap_test(inst, screens, shots_read=1)
    assert report["verdict"] == "CONTRADICTED"


def test_swap_test_counts_identical_pictures_once(tmp_path):
    grid = [[0, 0, 8, 5, 0, 9, 8, 0],
            [8, 4, 0, 0, 7, 8, 0, 1],
            [0, 6, 8, 2, 0, 0, 3, 8],
            [5, 0, 0, 8, 9, 1, 0, 4],
            [0, 8, 2, 0, 0, 6, 8, 0],
            [7, 0, 3, 8, 1, 0, 0, 5],
            [8, 2, 0, 0, 4, 8, 9, 0],
            [0, 9, 6, 1, 8, 0, 2, 3]]
    inst = _cpic_install(tmp_path, {"CPIC1": [(4, grid)], "CPIC2": [(4, grid)], "CPIC4": [(4, grid)]})
    report = gcc.swap_test(inst, _screen_with([grid[r] for r in range(8)], (0, 0)), shots_read=1)
    assert report["pictures_tested"] == 1
    assert report["blocks_duplicate_content"] == 2


def test_swap_test_excludes_flat_fills(tmp_path):
    flat = [[5] * 8 for _ in range(8)]
    inst = _cpic_install(tmp_path, {"CPIC1": [(1, flat)]})
    report = gcc.swap_test(inst, _screen_with([[5] * 8 for _ in range(8)], (0, 0)), shots_read=1)
    assert report["blocks_flat_excluded"] == 1
    assert report["pictures_tested"] == 0
    assert report["verdict"] == "INCONCLUSIVE"


# --------------------------------------------------------------------------
# Synthetic install: block selection, listing, conversion, collisions
# --------------------------------------------------------------------------


def test_convert_block_by_id_writes_cpic_name(tmp_path):
    grid = ega_grid(24, 24, seed=21)
    inst = _cpic_install(tmp_path, {"CPIC2": [(7, grid)]})
    name, glib, written = gcc.convert_block(inst, "CPIC2", block_id=7, swap=False)
    assert name == "cpic1007.ctl"
    gcc.verify_cpic(glib, written)
    assert [idx for _w, _h, idx in gcc.decode_cpic(glib)] == [list(written.indices)] * 2
    assert list(written.indices) == [v for row in grid for v in row]


def test_convert_block_id_override_and_swap_flag(tmp_path):
    grid = [[0, 8, 1, 2, 3, 4, 5, 6]] * 8
    inst = _cpic_install(tmp_path, {"CPIC3": [(3, grid)]})
    name, glib, written = gcc.convert_block(inst, "CPIC3", block_id=3, picture_id=77, swap=True)
    assert name == "cpic1077.ctl"
    assert written.indices[:2] == bytes([8, 0])


def test_repeated_block_id_needs_index(tmp_path):
    inst = _cpic_install(tmp_path, {"CPIC1": [(4, ega_grid(8, 8, 1)), (4, ega_grid(8, 8, 2))]})
    with pytest.raises(gcc.Refusal):
        gcc.convert_block(inst, "CPIC1", block_id=4)
    name, _glib, _w = gcc.convert_block(inst, "CPIC1", index=1)
    assert name == "cpic1004.ctl"


def test_missing_file_and_missing_block_are_refused(tmp_path):
    inst = _cpic_install(tmp_path, {"CPIC1": [(4, ega_grid(8, 8, 1))]})
    with pytest.raises(gcc.Refusal):
        gcc.convert_block(inst, "CPIC5", block_id=4)
    with pytest.raises(gcc.Refusal):
        gcc.convert_block(inst, "CPIC1", block_id=9)


def test_convert_all_writes_one_file_and_refuses_inner_collision(tmp_path):
    inst = _cpic_install(tmp_path, {"CPIC1": [(1, ega_grid(8, 8, 1)), (2, ega_grid(8, 8, 2))]})
    got = gcc.convert_all(inst, "CPIC1", swap=False)
    assert sorted(n for n, *_ in got) == ["cpic1001.ctl", "cpic1002.ctl"]
    # A block id that repeats inside one file collides on the output name: refuse.
    twice = _cpic_install(tmp_path / "again", {"CPIC1": [(1, ega_grid(8, 8, 1)), (1, ega_grid(8, 8, 2))]})
    with pytest.raises(gcc.Refusal):
        gcc.convert_all(twice, "CPIC1", swap=False)


def test_list_reports_ok_and_refused_blocks(tmp_path):
    good = frame17_block(ega_grid(16, 8, 1))
    bad = b"\x01\x00\x02\x00\x03\x00\x04\x00" + bytes(9) + b"\x00" * 7
    inst = install_with(tmp_path, {"CPIC1.DAX": dax([(1, good), (2, bad)])})
    rows = gcc.list_blocks(inst, "CPIC1")
    assert rows[0].ok and (rows[0].width, rows[0].height) == (16, 8)
    assert not rows[1].ok


def test_cli_out_dir_must_sit_under_data(tmp_path, capsys):
    inst = _cpic_install(tmp_path, {"CPIC1": [(4, ega_grid(8, 8, 1))]})
    rc = gcc.main(["--install", str(inst), "--file", "CPIC1", "--block", "4",
                   "--out", str(tmp_path / "plain")])
    assert rc == 2
    assert "data" in capsys.readouterr().err


def test_cli_end_to_end_writes_and_refuses_nonempty(tmp_path, capsys):
    inst = _cpic_install(tmp_path, {"CPIC1": [(4, ega_grid(24, 24, 1))]})
    out = out_dir(tmp_path)
    rc = gcc.main(["--install", str(inst), "--file", "CPIC1", "--block", "4",
                   "--no-swap-0-8", "--out", str(out)])
    assert rc == 0
    assert (out / "cpic1004.ctl").is_file()
    rc = gcc.main(["--install", str(inst), "--file", "CPIC1", "--block", "4",
                   "--no-swap-0-8", "--out", str(out)])
    assert rc == 2


def test_cli_check_collisions_exits_two_on_repeated_ids(tmp_path, capsys):
    inst = _cpic_install(tmp_path, {"CPIC1": [(4, ega_grid(8, 8, 1))],
                                    "CPIC2": [(4, ega_grid(8, 8, 2))]})
    assert gcc.main(["--install", str(inst), "--check-collisions"]) == 2
    assert "cpic1004.ctl" in capsys.readouterr().out


def test_cli_list_exits_zero(tmp_path, capsys):
    inst = _cpic_install(tmp_path, {"CPIC1": [(4, ega_grid(8, 8, 1))]})
    assert gcc.main(["--install", str(inst), "--file", "CPIC1", "--list"]) == 0
    assert "idx" in capsys.readouterr().out


# --------------------------------------------------------------------------
# Real install (skips when absent)
# --------------------------------------------------------------------------


def _real_files():
    if not REAL_INSTALL.is_dir():
        return []
    wanted = {"CPIC%d.DAX" % n for n in range(1, 9)}
    return sorted(p.name for p in REAL_INSTALL.iterdir() if p.name.upper() in wanted)


@pytest.mark.skipif(not _real_files(), reason="retail Pool of Radiance install not present")
def test_real_install_every_cpic_block_converts_and_reads_back():
    files = _real_files()
    assert len(files) == 8
    total = 0
    for name in files:
        pic = name.rsplit(".", 1)[0]
        data, entries, base = gpc.load_dax(gpc.resolve_source(REAL_INSTALL, pic))
        for e in entries:
            src = gcc.frame0(gpc.raw_of(data, base, e))
            assert (src.width, src.height) in {(24, 24), (24, 48), (48, 24), (48, 48)}
            for swap in (False, True):
                glib, written = gcc.convert_frame(src, swap)
                gcc.verify_cpic(glib, written)
                items = gcc.decode_cpic(glib)
                assert len(items) == 2, "%s block %d" % (name, e.block_id)
                for width, height, idx in items:
                    assert (width, height) == (src.width, src.height), "%s block %d" % (name, e.block_id)
                    assert idx == list(written.indices), "%s block %d swap %s" % (name, e.block_id, swap)
            total += 1
    assert total == 218


@pytest.mark.skipif(not _real_files(), reason="retail Pool of Radiance install not present")
def test_real_install_name_collisions_refused_across_files_and_clean_per_file():
    items = gcc.all_name_items(REAL_INSTALL)
    assert len(items) == 218
    with pytest.raises(gcc.Refusal):
        gcc.plan_names(items)
    for pic in ("CPIC%d" % n for n in range(1, 9)):
        per_file = [i for i in items if i[0] == pic]
        gcc.plan_names(per_file)


@pytest.mark.skipif(not (_real_files() and COMBAT_JSON.is_file()),
                    reason="retail install or combat screenshot index not present")
def test_real_swap_test_verdict_matches_default():
    shots = gcc.combat_screens()
    screens, read = gcc.load_screens(shots)
    if not screens:
        pytest.skip("combat screenshots not present under data/work/por-text")
    report = gcc.swap_test(REAL_INSTALL, screens, read)
    assert report["verdict"] in {"SUPPORTED", "CONTRADICTED", "INCONCLUSIVE"}
    assert report["blocks_total"] == 218
    assert gcc.SWAP_0_8_DEFAULT == (report["verdict"] == "SUPPORTED"), \
        "SWAP_0_8_DEFAULT must follow the swap-test verdict (%s)" % report["verdict"]
