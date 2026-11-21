"""Tests for tools/por_area_save.py (area-art / map override written into a COPY of a save).

Everything here is synthetic: a tmp install with small fake GEO/WALLDEF/ECL DAX archives (built with
the DAX layout that tools/por_map.parse_dax reads) and a fake 13,137-byte template save with the
verified layout. No process is started; an autouse fixture makes any subprocess call fail the test.
The retail install is never touched; the tests only read it through tmp copies.
"""
import hashlib
import io
import json
import os
import struct
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_area_save as pas  # noqa: E402

SAVE_LEN = 13137
DOCUMENTED = {0, 3621, 395, 485, 1013, 1014, 1015, 1016, 1017, 1018,
              5518, 5525, 5527, 5529, 12801, 12802, 12803}
POSE = (5, 5, 2)
DEFAULT_SETS = (2, 4, 1)


# ---------------------------------------------------------------- fixtures / builders

@pytest.fixture(autouse=True)
def no_processes(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("process started in a synthetic test")
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)


def rle_literal(raw: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out += bytes((len(chunk) - 1,)) + chunk
    return bytes(out)


def make_dax(blocks) -> bytes:
    """blocks: list of (block_id, raw bytes). Literal RLE, contiguous data chain."""
    toc = bytearray()
    data = bytearray()
    for bid, raw in blocks:
        comp = rle_literal(raw)
        toc += struct.pack("<BIHH", bid, len(data), len(raw), len(comp))
        data += comp
    return struct.pack("<H", len(toc)) + bytes(toc) + bytes(data)


def geo_raw(closed=True, open_cells=(37,)) -> bytes:
    """A 1026-byte Gen1 GEO block. With closed=True every cell has wall slot 1 on all four edges
    except the cells in open_cells, which have slot 0 everywhere (open)."""
    p0 = bytearray([0x11] * 256)     # N high nibble, E low nibble
    p1 = bytearray([0x11] * 256)     # S high nibble, W low nibble
    p2 = bytearray(256)
    p3 = bytearray(256)
    if not closed:
        p0 = bytearray(256)
        p1 = bytearray(256)
    for i in open_cells:
        p0[i] = 0
        p1[i] = 0
    return struct.pack("<H", 1024) + bytes(p0) + bytes(p1) + bytes(p2) + bytes(p3)


def ecl_block(g, sets, filler=b"\x00" * 7, tail=b"\x00" * 5) -> bytes:
    s1, s2, s3 = sets
    return (filler + bytes((0x21, 0x00, g, 0x00, 0x02, 0x00, 0xFF, 0x37, 0x00))
            + bytes((s1, 0x00, s2, 0x00, s3)) + tail)


def make_save(pose=POSE, area=2, g=20, sets=DEFAULT_SETS) -> bytes:
    """The fake template: the verified layout, with deterministic filler everywhere else."""
    buf = bytearray((i * 31 + 7) % 251 for i in range(SAVE_LEN))
    buf[0] = area
    buf[3621] = area
    buf[395] = g
    buf[485] = g
    for off, v in zip(pas.WALLDEF_WORD_OFFSETS, sets):
        buf[off:off + 2] = struct.pack("<H", v)
    init = bytes((0x21, 0x00, g, 0x00, 0x02, 0x00, 0xFF, 0x37, 0x00,
                  sets[0], 0x00, sets[1], 0x00, sets[2]))
    buf[5516:5516 + len(init)] = init
    buf[12801:12804] = bytes(pose)
    return bytes(buf)


def make_install(root: Path, *, sub="POOLRAD", geo_closed=True, geo_corrupt=False,
                 saves=("A", "J")) -> Path:
    inst = root / "install"
    folder = inst / sub if sub else inst
    folder.mkdir(parents=True)
    for n in range(1, 9):
        geo_blocks = [(20, geo_raw(geo_closed)), (21, geo_raw(geo_closed))]
        if geo_corrupt and n == 4:
            geo_blocks = [(20, b"\x00" * 1026)] + geo_blocks[1:]
        (folder / f"GEO{n}.DAX").write_bytes(make_dax(geo_blocks))
        (folder / f"WALLDEF{n}.DAX").write_bytes(make_dax(
            [(k, bytes((k, k + 1)) * 4) for k in (1, 2, 3, 4, 5)]))
    (folder / "ECL2.DAX").write_bytes(make_dax([(20, ecl_block(20, (2, 4, 1)))]))
    (folder / "ECL4.DAX").write_bytes(make_dax([(21, ecl_block(21, (3, 5, 2)))]))
    if "A" in saves:
        (folder / "SAVGAMA.DAT").write_bytes(make_save())
    if "J" in saves:
        (folder / "SAVGAMJ.DAT").write_bytes(make_save())
    return inst


def snapshot(root: Path) -> dict:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def run_main(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = pas.main(argv)
    return code, out.getvalue(), err.getvalue()


def out_dir(tmp_path: Path) -> Path:
    d = tmp_path / "overlay"
    d.mkdir(parents=True, exist_ok=True)
    return d


def area4_plan(inst, **kw):
    kw.setdefault("sets", "auto")
    kw.setdefault("pos", "7,9,4")
    return pas.plan_save(inst, area=4, block=21, **kw)


# ---------------------------------------------------------------- the patch set

def test_patch_offsets_are_exactly_the_documented_set(tmp_path):
    inst = make_install(tmp_path)
    plan = area4_plan(inst)
    tmpl = make_save()
    changed = {i for i in range(SAVE_LEN) if plan.out_bytes[i] != tmpl[i]}
    assert changed <= DOCUMENTED
    assert {o for o, _, _ in plan.patches} == DOCUMENTED
    assert len(plan.patches) == 17


def test_nothing_outside_the_documented_offsets_changes(tmp_path):
    inst = make_install(tmp_path)
    plan = area4_plan(inst)
    tmpl = make_save()
    assert len(plan.out_bytes) == SAVE_LEN
    for i in range(SAVE_LEN):
        if i not in DOCUMENTED:
            assert plan.out_bytes[i] == tmpl[i], i


def test_patched_values_at_each_documented_offset(tmp_path):
    inst = make_install(tmp_path)
    plan = area4_plan(inst)
    b = plan.out_bytes
    assert b[0] == 4 and b[3621] == 4
    assert b[395] == 21 and b[485] == 21 and b[5518] == 21
    assert struct.unpack_from("<H", b, 1013)[0] == 3
    assert struct.unpack_from("<H", b, 1015)[0] == 5
    assert struct.unpack_from("<H", b, 1017)[0] == 2
    assert (b[5525], b[5527], b[5529]) == (3, 5, 2)
    assert tuple(b[12801:12804]) == (7, 9, 4)


def test_walldef_words_are_u16_little_endian_including_255(tmp_path):
    inst = make_install(tmp_path)
    # 255 is "empty" and must be written as a u16: FF 00.
    plan = pas.plan_save(inst, area=4, block=21, sets="255,3,127", pos="1,1,0")
    assert plan.out_bytes[1013:1015] == b"\xff\x00"
    assert plan.out_bytes[1015:1017] == b"\x03\x00"
    assert plan.out_bytes[1017:1019] == b"\x7f\x00"
    assert (plan.out_bytes[5525], plan.out_bytes[5527], plan.out_bytes[5529]) == (255, 3, 127)


def test_patch_list_records_old_and_new_from_the_template(tmp_path):
    inst = make_install(tmp_path)
    plan = area4_plan(inst)
    tmpl = make_save()
    for off, old, new in plan.patches:
        assert old == tmpl[off]
        assert new == plan.out_bytes[off]
    assert [p[0] for p in plan.patches] == sorted(DOCUMENTED)


def test_pose_defaults_are_the_documented_offsets(tmp_path):
    inst = make_install(tmp_path)
    plan = pas.plan_save(inst, area=4, block=21, sets="3,5,2", pos="0,0,6")
    assert tuple(plan.out_bytes[12801:12804]) == (0, 0, 6)


# ---------------------------------------------------------------- template verification

def _tamper(tmp_path, offset, value, name="SAVGAMA.DAT"):
    inst = make_install(tmp_path, saves=())
    data = bytearray(make_save())
    data[offset] = value
    (inst / "POOLRAD" / name).write_bytes(bytes(data))
    return inst


@pytest.mark.parametrize("offset,bad", [
    (0, 3), (3621, 9), (395, 19), (485, 21),
    (1013, 3), (1015, 0), (1017, 2),
    (5516, 0x22), (5517, 1), (5518, 19), (5519, 1), (5520, 3), (5521, 1), (5522, 0xFE),
    (5523, 0x36), (5524, 1), (5525, 3), (5526, 1), (5527, 5), (5528, 1), (5529, 2),
])
def test_template_field_mismatch_is_refused(tmp_path, offset, bad):
    inst = _tamper(tmp_path, offset, bad)
    with pytest.raises(pas.SaveRefused, match="template is not the verified layout"):
        area4_plan(inst)


def test_template_mismatch_names_the_offset(tmp_path):
    inst = _tamper(tmp_path, 5520, 3)
    with pytest.raises(pas.SaveRefused) as info:
        area4_plan(inst)
    assert "5520" in str(info.value)


def test_template_wrong_length_refused(tmp_path):
    inst = make_install(tmp_path, saves=())
    (inst / "POOLRAD" / "SAVGAMA.DAT").write_bytes(make_save()[:-1])
    with pytest.raises(pas.SaveRefused, match="13136 bytes, expected 13137"):
        area4_plan(inst)


def test_template_missing_refused(tmp_path):
    inst = make_install(tmp_path, saves=("J",))
    with pytest.raises(pas.SaveRefused, match="SAVGAMA.DAT is not in"):
        area4_plan(inst)


def test_template_j_works_and_is_named_in_the_plan(tmp_path):
    inst = make_install(tmp_path)
    plan = pas.plan_save(inst, area=4, block=21, pos="7,9,4", template="J")
    assert plan.template == "J"
    assert plan.template_file == "SAVGAMJ.DAT"
    assert plan.template_sha256 == hashlib.sha256(make_save()).hexdigest()
    assert {o for o, _, _ in plan.patches} == DOCUMENTED


def test_unknown_template_refused(tmp_path):
    inst = make_install(tmp_path)
    with pytest.raises(pas.SaveRefused, match="not A or J"):
        pas.plan_save(inst, area=4, block=21, pos="1,1,0", template="X")


# ---------------------------------------------------------------- sets

def test_auto_sets_read_from_ecl_of_the_area(tmp_path):
    inst = make_install(tmp_path)
    plan = area4_plan(inst)     # ECL4 block 21 says (3,5,2); ECL2 says (2,4,1)
    assert plan.sets == (3, 5, 2)
    assert plan.sets_source == "auto"


def test_auto_sets_absent_refused(tmp_path):
    inst = make_install(tmp_path)
    (inst / "POOLRAD" / "ECL4.DAX").write_bytes(make_dax([(21, b"\x00" * 40)]))
    with pytest.raises(pas.SaveRefused, match="no ECL init for GEO block 21"):
        area4_plan(inst)


def test_auto_sets_ambiguous_refused(tmp_path):
    inst = make_install(tmp_path)
    two = ecl_block(21, (3, 5, 2)) + ecl_block(21, (4, 4, 4))
    (inst / "POOLRAD" / "ECL4.DAX").write_bytes(make_dax([(21, two)]))
    with pytest.raises(pas.SaveRefused, match="ambiguous"):
        area4_plan(inst)


def test_auto_sets_ambiguous_even_when_identical_refused(tmp_path):
    inst = make_install(tmp_path)
    two = ecl_block(21, (3, 5, 2)) * 2
    (inst / "POOLRAD" / "ECL4.DAX").write_bytes(make_dax([(21, two)]))
    with pytest.raises(pas.SaveRefused, match="ambiguous"):
        area4_plan(inst)


def test_explicit_sets_used(tmp_path):
    inst = make_install(tmp_path)
    plan = pas.plan_save(inst, area=4, block=21, sets="2,3,1", pos="0,0,0")
    assert plan.sets == (2, 3, 1)
    assert plan.sets_source == "explicit"


def test_explicit_set_not_in_walldef_refused(tmp_path):
    inst = make_install(tmp_path)
    with pytest.raises(pas.SaveRefused, match="WALLDEF4.DAX has no block 9"):
        pas.plan_save(inst, area=4, block=21, sets="9,3,1", pos="0,0,0")


def test_empty_sets_127_and_255_allowed_and_listed(tmp_path):
    inst = make_install(tmp_path)
    plan = pas.plan_save(inst, area=4, block=21, sets="127,255,1", pos="0,0,0")
    assert plan.sets == (127, 255, 1)
    assert plan.empty_sets == [127, 255]


def test_sets_malformed_refused(tmp_path):
    inst = make_install(tmp_path)
    for bad in ("1,2", "1,2,3,4", "a,b,c", "1,2,256", "-1,2,3", ""):
        with pytest.raises(pas.SaveRefused, match="--sets"):
            pas.plan_save(inst, area=4, block=21, sets=bad, pos="0,0,0")


# ---------------------------------------------------------------- area / block

@pytest.mark.parametrize("area", [0, 9, -1])
def test_area_out_of_range_refused(tmp_path, area):
    inst = make_install(tmp_path)
    with pytest.raises(pas.SaveRefused, match="not 1..8"):
        pas.plan_save(inst, area=area, block=21, sets="1,2,3", pos="0,0,0")


def test_block_not_in_geo_refused(tmp_path):
    inst = make_install(tmp_path)
    with pytest.raises(pas.SaveRefused, match="GEO4.DAX has no block 99"):
        pas.plan_save(inst, area=4, block=99, sets="1,2,3", pos="0,0,0")


@pytest.mark.parametrize("block", [-1, 256])
def test_block_id_out_of_range_refused(tmp_path, block):
    inst = make_install(tmp_path)
    with pytest.raises(pas.SaveRefused, match="block id 0..255"):
        pas.plan_save(inst, area=4, block=block, sets="1,2,3", pos="0,0,0")


def test_corrupt_geo_block_refused(tmp_path):
    inst = make_install(tmp_path, geo_corrupt=True)
    with pytest.raises(pas.SaveRefused, match="GEO4.DAX block 20"):
        pas.plan_save(inst, area=4, block=20, sets="1,2,3", pos="0,0,0")


def test_geo_block_is_written_at_all_three_places(tmp_path):
    inst = make_install(tmp_path)
    plan = area4_plan(inst)
    assert plan.out_bytes[395] == plan.out_bytes[485] == plan.out_bytes[5518] == 21


# ---------------------------------------------------------------- pos

def test_default_pos_is_first_open_cell_facing_north(tmp_path):
    inst = make_install(tmp_path)
    plan = pas.plan_save(inst, area=4, block=21, sets="3,5,2")
    # open_cells default (37,) -> x = 37 % 16 = 5, y = 37 // 16 = 2
    assert plan.pos == (5, 2, 0)
    assert plan.pos_source == "default"


def test_default_pos_refused_when_no_open_edge(tmp_path):
    inst = make_install(tmp_path)
    # GEO4 block 21 with every edge walled (no open cell): the default pos must be refused.
    closed = make_dax([(21, geo_raw(closed=True, open_cells=())), (20, geo_raw(True))])
    (inst / "POOLRAD" / "GEO4.DAX").write_bytes(closed)
    with pytest.raises(pas.SaveRefused, match="no cell with an open edge"):
        pas.plan_save(inst, area=4, block=21, sets="3,5,2")


@pytest.mark.parametrize("bad", ["16,0,0", "0,16,0", "-1,0,0", "0,0,1", "0,0,8", "1,2", "a,b,c", "1,2,3,4"])
def test_pos_validation_refused(tmp_path, bad):
    inst = make_install(tmp_path)
    with pytest.raises(pas.SaveRefused, match="--pos"):
        pas.plan_save(inst, area=4, block=21, sets="3,5,2", pos=bad)


@pytest.mark.parametrize("facing", [0, 2, 4, 6])
def test_pos_facing_values_accepted(tmp_path, facing):
    inst = make_install(tmp_path)
    plan = pas.plan_save(inst, area=4, block=21, sets="3,5,2", pos=f"15,15,{facing}")
    assert plan.pos == (15, 15, facing)
    assert plan.pos_source == "explicit"


# ---------------------------------------------------------------- out path rules

def test_out_inside_install_refused(tmp_path):
    inst = make_install(tmp_path)
    for target in (inst / "POOLRAD" / "SAVGAM2.DAT", inst / "SAVGAMA.DAT"):
        with pytest.raises(pas.SaveRefused, match="inside the install directory"):
            pas.check_out(inst, target, force=False, allow_other_name=False)


def test_out_existing_refused_then_force_replaces(tmp_path):
    inst = make_install(tmp_path)
    od = out_dir(tmp_path)
    target = od / "SAVGAMA.DAT"
    target.write_bytes(b"old")
    with pytest.raises(pas.SaveRefused, match="already exists"):
        pas.check_out(inst, target, force=False, allow_other_name=False)
    assert pas.check_out(inst, target, force=True, allow_other_name=False) == target.resolve()


def test_existing_sidecar_refused_without_force(tmp_path):
    inst = make_install(tmp_path)
    od = out_dir(tmp_path)
    (od / "SAVGAMA.DAT.json").write_text("{}", encoding="utf-8")
    with pytest.raises(pas.SaveRefused, match="sidecar"):
        pas.check_out(inst, od / "SAVGAMA.DAT", force=False, allow_other_name=False)


@pytest.mark.parametrize("name", ["foo.dat", "SAVGAM.DAT", "SAVGAM12.DAT", "SAVE.DAT"])
def test_out_name_must_match_savgam(tmp_path, name):
    inst = make_install(tmp_path)
    with pytest.raises(pas.SaveRefused, match="SAVGAM"):
        pas.check_out(inst, out_dir(tmp_path) / name, force=False, allow_other_name=False)


@pytest.mark.parametrize("name", ["SAVGAMA.DAT", "savgamj.dat", "SAVGAM1.DAT", "SAVGAM8.dat"])
def test_out_name_savgam_pattern_accepted(tmp_path, name):
    inst = make_install(tmp_path)
    p = pas.check_out(inst, out_dir(tmp_path) / name, force=False, allow_other_name=False)
    assert p.name == name


def test_other_name_allowed_with_flag(tmp_path):
    inst = make_install(tmp_path)
    p = pas.check_out(inst, out_dir(tmp_path) / "foo.dat", force=False, allow_other_name=True)
    assert p.name == "foo.dat"


def test_out_parent_missing_refused(tmp_path):
    inst = make_install(tmp_path)
    with pytest.raises(pas.SaveRefused, match="does not exist"):
        pas.check_out(inst, tmp_path / "nope" / "SAVGAMA.DAT", force=False, allow_other_name=False)


# ---------------------------------------------------------------- CLI

def _argv(inst, out, *extra, area="4", block="21"):
    return ["--install", str(inst), "--out", str(out), "--area", area, "--block", block, *extra]


def test_cli_success_exit_0_and_writes_save_and_sidecar(tmp_path):
    inst = make_install(tmp_path)
    out = out_dir(tmp_path) / "SAVGAMA.DAT"
    code, stdout, _ = run_main(_argv(inst, out, "--pos", "7,9,4"))
    assert code == 0
    assert out.read_bytes() == area4_plan(inst).out_bytes
    assert (out.parent / "SAVGAMA.DAT.json").is_file()
    assert pas.describe_overlay_hint() in stdout


def test_cli_refused_exit_2_writes_nothing(tmp_path):
    inst = make_install(tmp_path)
    out = out_dir(tmp_path) / "SAVGAMA.DAT"
    code, _, stderr = run_main(_argv(inst, out, "--sets", "9,9,9", "--pos", "0,0,0"))
    assert code == 2
    assert "REFUSED" in stderr and "WALLDEF4.DAX has no block 9" in stderr
    assert not out.exists() and not (out.parent / "SAVGAMA.DAT.json").exists()


def test_cli_dry_run_writes_nothing_but_prints_patches(tmp_path):
    inst = make_install(tmp_path)
    od = out_dir(tmp_path)
    out = od / "SAVGAMA.DAT"
    code, stdout, _ = run_main(_argv(inst, out, "--pos", "7,9,4", "--dry-run"))
    assert code == 0
    assert list(od.iterdir()) == []
    assert "dry run: nothing written" in stdout
    assert "patches: 17 bytes" in stdout
    assert "395" in stdout and "12801" in stdout


def test_cli_dry_run_still_validates_and_refuses(tmp_path):
    inst = _tamper(tmp_path, 0, 7)
    od = out_dir(tmp_path)
    code, _, stderr = run_main(_argv(inst, od / "SAVGAMA.DAT", "--pos", "0,0,0", "--dry-run"))
    assert code == 2
    assert "byte 0 is 7" in stderr
    assert list(od.iterdir()) == []


def test_cli_bad_template_choice_exits_2(tmp_path):
    inst = make_install(tmp_path)
    with pytest.raises(SystemExit) as info:
        run_main(_argv(inst, out_dir(tmp_path) / "SAVGAMA.DAT", "--template", "X"))
    assert info.value.code == 2


def test_cli_template_j_writes_j_derived_save(tmp_path):
    inst = make_install(tmp_path)
    out = out_dir(tmp_path) / "SAVGAMJ.DAT"
    code, _, _ = run_main(_argv(inst, out, "--pos", "7,9,4", "--template", "J"))
    assert code == 0
    doc = json.loads(out.with_name("SAVGAMJ.DAT.json").read_text(encoding="utf-8"))
    assert doc["template"]["name"] == "J"
    assert doc["template"]["file"] == "SAVGAMJ.DAT"


def test_cli_force_replaces_existing_output(tmp_path):
    inst = make_install(tmp_path)
    out = out_dir(tmp_path) / "SAVGAMA.DAT"
    out.write_bytes(b"old")
    assert run_main(_argv(inst, out, "--pos", "7,9,4"))[0] == 2
    assert run_main(_argv(inst, out, "--pos", "7,9,4", "--force"))[0] == 0
    assert out.read_bytes() == area4_plan(inst).out_bytes


def test_overlay_hint_text_is_exact():
    assert pas.describe_overlay_hint() == (
        "Place the output at data/work/dosbox-x/overlay/POOLRAD/SAVGAMA.DAT (the DOSBox overlay "
        "write dir shadows the retail file; the retail file is never modified). Remove it "
        "afterwards to get the original save back.")


def test_overlay_hint_not_printed_on_dry_run(tmp_path):
    inst = make_install(tmp_path)
    _, stdout, _ = run_main(_argv(inst, out_dir(tmp_path) / "SAVGAMA.DAT", "--pos", "0,0,0", "--dry-run"))
    assert pas.describe_overlay_hint() not in stdout


# ---------------------------------------------------------------- sidecar

def test_sidecar_fields(tmp_path):
    inst = make_install(tmp_path)
    od = out_dir(tmp_path)
    run_main(_argv(inst, od / "SAVGAMA.DAT", "--pos", "7,9,4"))
    doc = json.loads((od / "SAVGAMA.DAT.json").read_text(encoding="utf-8"))
    out_bytes = (od / "SAVGAMA.DAT").read_bytes()
    assert doc["schema"] == "openua.por-area-save"
    assert doc["tool"] == "por_area_save/1"
    assert doc["status"] == "observed-live-areas-1-2-4"
    assert doc["playable"] is False
    assert doc["note"] == pas.HYPOTHESIS_NOTE
    assert doc["template"] == {"name": "A", "file": "SAVGAMA.DAT",
                               "sha256": hashlib.sha256(make_save()).hexdigest()}
    assert doc["output"]["sha256"] == hashlib.sha256(out_bytes).hexdigest()
    assert doc["output"]["length"] == SAVE_LEN
    assert doc["area"] == 4 and doc["block"] == 21
    assert doc["sets"] == [3, 5, 2] and doc["sets_source"] == "auto"
    assert doc["empty_sets"] == []
    assert doc["pos"] == {"x": 7, "y": 9, "facing": 4, "source": "explicit"}
    assert len(doc["byte_patches"]) == 17
    assert doc["byte_patches"][0] == [0, 2, 4]


def test_sidecar_is_deterministic_across_runs(tmp_path):
    inst = make_install(tmp_path)
    a = out_dir(tmp_path / "one")
    b = out_dir(tmp_path / "two")
    run_main(_argv(inst, a / "SAVGAMA.DAT", "--sets", "127,255,1", "--pos", "3,3,2"))
    run_main(_argv(inst, b / "SAVGAMA.DAT", "--sets", "127,255,1", "--pos", "3,3,2"))
    assert (a / "SAVGAMA.DAT").read_bytes() == (b / "SAVGAMA.DAT").read_bytes()
    assert (a / "SAVGAMA.DAT.json").read_bytes() == (b / "SAVGAMA.DAT.json").read_bytes()


def test_sidecar_records_empty_sets_and_explicit_source(tmp_path):
    inst = make_install(tmp_path)
    od = out_dir(tmp_path)
    run_main(_argv(inst, od / "SAVGAMA.DAT", "--sets", "127,255,1", "--pos", "3,3,2"))
    doc = json.loads((od / "SAVGAMA.DAT.json").read_text(encoding="utf-8"))
    assert doc["sets_source"] == "explicit"
    assert doc["empty_sets"] == [127, 255]


def test_sidecar_pos_default_source(tmp_path):
    inst = make_install(tmp_path)
    od = out_dir(tmp_path)
    run_main(_argv(inst, od / "SAVGAMA.DAT", "--sets", "3,5,2"))
    doc = json.loads((od / "SAVGAMA.DAT.json").read_text(encoding="utf-8"))
    assert doc["pos"] == {"x": 5, "y": 2, "facing": 0, "source": "default"}


# ---------------------------------------------------------------- install untouched

def test_install_files_unchanged_after_success(tmp_path):
    inst = make_install(tmp_path)
    before = snapshot(inst)
    run_main(_argv(inst, out_dir(tmp_path) / "SAVGAMA.DAT", "--pos", "7,9,4"))
    assert snapshot(inst) == before


def test_install_files_unchanged_after_refusal_and_dry_run(tmp_path):
    inst = make_install(tmp_path)
    before = snapshot(inst)
    run_main(_argv(inst, out_dir(tmp_path) / "SAVGAMA.DAT", "--sets", "9,9,9", "--pos", "0,0,0"))
    run_main(_argv(inst, out_dir(tmp_path) / "SAVGAMA.DAT", "--pos", "7,9,4", "--dry-run"))
    assert snapshot(inst) == before


def test_install_flat_layout_without_poolrad_subfolder(tmp_path):
    inst = make_install(tmp_path, sub="")
    plan = pas.plan_save(inst, area=4, block=21, sets="auto", pos="1,2,0")
    assert plan.sets == (3, 5, 2)


def test_install_not_a_folder_refused(tmp_path):
    with pytest.raises(pas.SaveRefused, match="is not a folder"):
        pas.plan_save(tmp_path / "missing", area=4, block=21, sets="1,2,3", pos="0,0,0")


# ---------------------------------------------------------------- --ecl-body (replace the embedded ECL body)

REGION_START, REGION_LEN = 5119, 7679
OPERANDS = {5518, 5525, 5527, 5529}


def add_ecl(inst, name, blocks):
    (inst / "POOLRAD" / name).write_bytes(make_dax(blocks))


def body_bytes(n, seed=0):
    return bytes((i * 17 + seed) % 251 for i in range(n))


def with_init_at(body, at=397, g=0xEE, sets=(0xEE, 0xEE, 0xEE)):
    """A copy of body with the ECL init shape written at `at` (397 = the real shape)."""
    b = bytearray(body)
    s1, s2, s3 = sets
    b[at:at + 14] = bytes((0x21, 0x00, g, 0x00, 0x02, 0x00, 0xFF, 0x37, 0x00, s1, 0x00, s2, 0x00, s3))
    return bytes(b)


def init_body(n=REGION_LEN, seed=0, g=0xEE, sets=(0xEE, 0xEE, 0xEE)):
    return with_init_at(body_bytes(n, seed=seed), 397, g, sets)


def test_region_constants_match_the_verified_template_layout():
    assert pas.ECL_BODY_START == REGION_START == 5119
    assert pas.ECL_BODY_LENGTH == REGION_LEN == 7679
    assert pas.ECL_INIT_OFFSET - pas.ECL_BODY_START == pas.INIT_IN_BLOCK == 397
    assert pas.ECL_BODY_START + pas.ECL_BODY_LENGTH - 1 == 12797
    assert pas.ECL_BODY_REGION == frozenset(range(5119, 12798))


@pytest.mark.parametrize("text, want", [("2/20", (2, 20)), (" 4 / 21 ", (4, 21)),
                                        ("8/0", (8, 0)), ("1/255", (1, 255))])
def test_parse_ecl_body_accepts_area_slash_block(text, want):
    assert pas.parse_ecl_body(text) == want


@pytest.mark.parametrize("text, why", [
    ("2", "expected AREA/BLOCK"), ("2-20", "expected AREA/BLOCK"), ("", "expected AREA/BLOCK"),
    ("x/1", "expected AREA/BLOCK"), ("2/-1", "expected AREA/BLOCK"),
    ("0/20", "area 0 is not 1..8"), ("9/20", "area 9 is not 1..8"),
    ("2/256", "block 256 is not a block id 0..255"),
])
def test_parse_ecl_body_refuses_by_name(text, why):
    with pytest.raises(pas.SaveRefused) as info:
        pas.parse_ecl_body(text)
    assert why in str(info.value)


def test_body_is_written_at_5119_header_kept_and_the_rest_zero_padded(tmp_path):
    inst = make_install(tmp_path)
    body = body_bytes(100)
    add_ecl(inst, "ECL3.DAX", [(9, body)])
    plan = pas.plan_save(inst, area=4, block=21, sets="auto", pos="7,9,4", ecl_body="3/9")
    region = plan.out_bytes[REGION_START:REGION_START + REGION_LEN]
    assert region[:2] == make_save()[REGION_START:REGION_START + 2]
    assert region[2:100] == body[2:]
    for i in range(100, REGION_LEN):
        if REGION_START + i in OPERANDS:
            continue
        assert region[i] == 0, i


def test_a_full_length_body_fills_the_region_with_no_padding(tmp_path):
    inst = make_install(tmp_path)
    body = body_bytes(REGION_LEN, seed=5)
    add_ecl(inst, "ECL3.DAX", [(9, body)])
    plan = pas.plan_save(inst, area=4, block=21, sets="auto", pos="7,9,4", ecl_body="3/9")
    region = plan.out_bytes[REGION_START:REGION_START + REGION_LEN]
    for i in range(2, REGION_LEN):
        if REGION_START + i not in OPERANDS:      # the init operands are written after the body
            assert region[i] == body[i], i
    assert plan.ecl_body["length"] == REGION_LEN


def test_init_operands_are_written_after_the_body_and_win(tmp_path):
    inst = make_install(tmp_path)
    body = bytearray(init_body(REGION_LEN, seed=9))
    for off in OPERANDS:
        body[off - REGION_START] = 0xEE          # the body holds a value at each operand offset
    add_ecl(inst, "ECL3.DAX", [(9, bytes(body))])
    plan = pas.plan_save(inst, area=4, block=21, sets="auto", pos="7,9,4", ecl_body="3/9")
    assert plan.ecl_body["init_patched"] is True
    assert plan.out_bytes[5518] == 21            # the GEO block operand, not 0xEE
    assert plan.out_bytes[5525] == 3 and plan.out_bytes[5527] == 5 and plan.out_bytes[5529] == 2


def test_changed_bytes_are_inside_the_documented_set_or_the_region(tmp_path):
    inst = make_install(tmp_path)
    add_ecl(inst, "ECL3.DAX", [(9, init_body(REGION_LEN))])
    plan = pas.plan_save(inst, area=4, block=21, sets="auto", pos="7,9,4", ecl_body="3/9")
    tmpl = make_save()
    changed = {i for i in range(SAVE_LEN) if plan.out_bytes[i] != tmpl[i]}
    assert changed <= DOCUMENTED | set(pas.ECL_BODY_REGION)
    assert changed & set(pas.ECL_BODY_REGION)    # the body really did change something
    assert {p[0] for p in plan.patches} == pas.DOCUMENTED_OFFSETS


def test_body_too_long_refused_by_name(tmp_path):
    inst = make_install(tmp_path)
    add_ecl(inst, "ECL3.DAX", [(10, body_bytes(REGION_LEN + 1))])
    with pytest.raises(pas.SaveRefused) as info:
        pas.plan_save(inst, area=4, block=21, sets="auto", pos="7,9,4", ecl_body="3/10")
    assert "ECL3.DAX block 10 decodes to 7680 bytes" in str(info.value)
    assert "holds 7679" in str(info.value)


def test_body_too_short_refused_by_name(tmp_path):
    inst = make_install(tmp_path)
    add_ecl(inst, "ECL3.DAX", [(11, b"\x01")])
    with pytest.raises(pas.SaveRefused) as info:
        pas.plan_save(inst, area=4, block=21, sets="auto", pos="7,9,4", ecl_body="3/11")
    assert "too short" in str(info.value)


def test_body_missing_file_or_block_refused_by_name(tmp_path):
    inst = make_install(tmp_path)
    with pytest.raises(pas.SaveRefused, match="ECL3.DAX is not in the install folder"):
        pas.plan_save(inst, area=4, block=21, sets="auto", pos="7,9,4", ecl_body="3/9")
    add_ecl(inst, "ECL3.DAX", [(9, body_bytes(40))])
    with pytest.raises(pas.SaveRefused, match="ECL3.DAX has no block 99"):
        pas.plan_save(inst, area=4, block=21, sets="auto", pos="7,9,4", ecl_body="3/99")


def test_default_plan_has_no_body_and_is_unchanged(tmp_path):
    inst = make_install(tmp_path)
    add_ecl(inst, "ECL3.DAX", [(9, body_bytes(40))])
    plan = pas.plan_save(inst, area=4, block=21, sets="auto", pos="7,9,4")
    assert plan.ecl_body is None
    assert plan.out_bytes == area4_plan(inst).out_bytes


def test_sidecar_records_the_body_as_one_entry_not_as_byte_patches(tmp_path):
    inst = make_install(tmp_path)
    body = init_body(500)
    add_ecl(inst, "ECL3.DAX", [(9, body)])
    od = out_dir(tmp_path)
    code, _, _ = run_main(_argv(inst, od / "SAVGAMA.DAT", "--pos", "7,9,4", "--ecl-body", "3/9"))
    assert code == 0
    doc = json.loads((od / "SAVGAMA.DAT.json").read_text(encoding="utf-8"))
    assert doc["ecl_body"] == {
        "source": "ECL3.DAX/9",
        "length": 500,
        "sha256": hashlib.sha256(body).hexdigest(),
        "region_start": 5119,
        "region_length": 7679,
        "header_bytes_from_template": 2,
        "note": pas.ECL_BODY_NOTE,
        "init_patched": True,
        "init_patched_reason": "init pattern found at region offset 397; init operands patched",
    }
    assert "not proven" in doc["ecl_body"]["note"]
    assert len(doc["byte_patches"]) == 17
    assert all(off in pas.DOCUMENTED_OFFSETS for off, _, _ in doc["byte_patches"])
    assert doc["schema_version"] == 1 and doc["playable"] is False and doc["note"] == pas.HYPOTHESIS_NOTE
    assert doc["output"]["sha256"] == hashlib.sha256((od / "SAVGAMA.DAT").read_bytes()).hexdigest()


def test_default_sidecar_has_no_ecl_body_key(tmp_path):
    inst = make_install(tmp_path)
    od = out_dir(tmp_path)
    run_main(_argv(inst, od / "SAVGAMA.DAT", "--pos", "7,9,4"))
    doc = json.loads((od / "SAVGAMA.DAT.json").read_text(encoding="utf-8"))
    assert "ecl_body" not in doc
    assert sorted(doc) == sorted(["area", "block", "byte_patches", "empty_sets", "note", "output",
                                  "playable", "pos", "schema", "schema_version", "sets", "sets_source",
                                  "status", "template", "tool"])


def test_cli_ecl_body_writes_save_and_sidecar_and_dry_run_names_the_body(tmp_path):
    inst = make_install(tmp_path)
    add_ecl(inst, "ECL3.DAX", [(9, body_bytes(40))])
    od = out_dir(tmp_path)
    code, stdout, _ = run_main(_argv(inst, od / "SAVGAMA.DAT", "--pos", "7,9,4", "--ecl-body", "3/9",
                                     "--dry-run"))
    assert code == 0 and "ecl body: ECL3.DAX/9 (40 bytes" in stdout and list(od.iterdir()) == []
    code, _, _ = run_main(_argv(inst, od / "SAVGAMA.DAT", "--pos", "7,9,4", "--ecl-body", "3/9"))
    assert code == 0 and (od / "SAVGAMA.DAT").is_file()


def test_cli_bad_ecl_body_exits_2_and_writes_nothing(tmp_path):
    inst = make_install(tmp_path)
    od = out_dir(tmp_path)
    code, _, stderr = run_main(_argv(inst, od / "SAVGAMA.DAT", "--pos", "7,9,4", "--ecl-body", "3"))
    assert code == 2 and "--ecl-body '3': expected AREA/BLOCK" in stderr
    assert list(od.iterdir()) == []


def test_default_output_is_the_documented_patch_set_byte_for_byte(tmp_path):
    # Independent of plan_save's patch code: the template with the area-4 values written by hand.
    inst = make_install(tmp_path)
    expect = bytearray(make_save())
    expect[0] = expect[3621] = 4
    expect[395] = expect[485] = expect[5518] = 21
    expect[1013:1015], expect[1015:1017], expect[1017:1019] = b"\x03\x00", b"\x05\x00", b"\x02\x00"
    expect[5525], expect[5527], expect[5529] = 3, 5, 2
    expect[12801:12804] = bytes((7, 9, 4))
    plan = area4_plan(inst)
    assert plan.ecl_body is None and plan.out_bytes == bytes(expect)
    assert len(plan.patches) == 17 and {p[0] for p in plan.patches} == DOCUMENTED


def test_foreign_body_without_init_is_preserved_byte_for_byte_inside_the_region(tmp_path):
    inst = make_install(tmp_path)
    body = body_bytes(REGION_LEN, seed=5)       # full length; no init shape at 397
    add_ecl(inst, "ECL3.DAX", [(9, body)])
    plan = pas.plan_save(inst, area=4, block=21, sets="auto", pos="7,9,4", ecl_body="3/9")
    assert plan.ecl_body["init_patched"] is False
    region = plan.out_bytes[REGION_START:REGION_START + REGION_LEN]
    assert region[:2] == make_save()[REGION_START:REGION_START + 2]     # the template's header
    assert region[2:] == body[2:]                                       # everything else: the body's bytes
    for off in OPERANDS:
        assert plan.out_bytes[off] == body[off - REGION_START]
    # The out-of-region fields are still patched.
    b = plan.out_bytes
    assert b[0] == 4 and b[3621] == 4 and b[395] == 21 and b[485] == 21
    assert [struct.unpack_from("<H", b, o)[0] for o in (1013, 1015, 1017)] == [3, 5, 2]
    assert tuple(b[12801:12804]) == (7, 9, 4)


def test_no_init_body_omits_the_four_operands_from_the_patch_list(tmp_path):
    inst = make_install(tmp_path)
    add_ecl(inst, "ECL3.DAX", [(9, body_bytes(REGION_LEN))])
    plan = pas.plan_save(inst, area=4, block=21, sets="auto", pos="7,9,4", ecl_body="3/9")
    assert {p[0] for p in plan.patches} == pas.DOCUMENTED_OFFSETS - OPERANDS
    assert len(plan.patches) == 13
    assert {p[0] for p in plan.patches} <= DOCUMENTED


@pytest.mark.parametrize("at", [396, 398])
def test_init_shape_must_sit_at_region_offset_397_exactly(tmp_path, at):
    inst = make_install(tmp_path)
    add_ecl(inst, "ECL3.DAX", [(9, with_init_at(body_bytes(REGION_LEN), at=at))])
    plan = pas.plan_save(inst, area=4, block=21, sets="auto", pos="7,9,4", ecl_body="3/9")
    assert plan.ecl_body["init_patched"] is False


def test_init_shape_02_byte_is_literal(tmp_path):
    inst = make_install(tmp_path)
    b = bytearray(init_body(REGION_LEN))
    b[397 + 4] = 0x03                            # the literal 02 in the shape is now 03
    add_ecl(inst, "ECL3.DAX", [(9, bytes(b))])
    plan = pas.plan_save(inst, area=4, block=21, sets="auto", pos="7,9,4", ecl_body="3/9")
    assert plan.ecl_body["init_patched"] is False


def test_init_shape_with_any_g_and_sets_counts_as_present(tmp_path):
    inst = make_install(tmp_path)
    add_ecl(inst, "ECL3.DAX", [(9, init_body(REGION_LEN, g=7, sets=(1, 200, 255)))])
    plan = pas.plan_save(inst, area=4, block=21, sets="auto", pos="7,9,4", ecl_body="3/9")
    assert plan.ecl_body["init_patched"] is True
    assert {p[0] for p in plan.patches} == pas.DOCUMENTED_OFFSETS


def test_cli_warns_in_plan_output_and_sidecar_records_the_reason(tmp_path):
    inst = make_install(tmp_path)
    add_ecl(inst, "ECL3.DAX", [(9, body_bytes(REGION_LEN))])
    od = out_dir(tmp_path)
    code, stdout, _ = run_main(_argv(inst, od / "SAVGAMA.DAT", "--pos", "7,9,4", "--ecl-body", "3/9",
                                     "--dry-run"))
    assert code == 0 and "WARNING: the body has no init pattern" in stdout
    assert list(od.iterdir()) == []
    code, _, _ = run_main(_argv(inst, od / "SAVGAMA.DAT", "--pos", "7,9,4", "--ecl-body", "3/9"))
    doc = json.loads((od / "SAVGAMA.DAT.json").read_text(encoding="utf-8"))
    assert doc["ecl_body"]["init_patched"] is False
    assert doc["ecl_body"]["init_patched_reason"] == pas.INIT_MISSING_REASON
    assert len(doc["byte_patches"]) == 13
    assert not any(off in OPERANDS for off, _, _ in doc["byte_patches"])


def test_cli_with_init_body_prints_no_warning(tmp_path):
    inst = make_install(tmp_path)
    add_ecl(inst, "ECL3.DAX", [(9, init_body(REGION_LEN))])
    od = out_dir(tmp_path)
    code, stdout, _ = run_main(_argv(inst, od / "SAVGAMA.DAT", "--pos", "7,9,4", "--ecl-body", "3/9"))
    assert code == 0 and "WARNING" not in stdout


# Real-install checks (read only). Skipped unless OPENUA_POR_INSTALL names the Pool of Radiance
# POOLRAD folder, the same convention as the other por_* retail tests.
RETAIL = os.environ.get("OPENUA_POR_INSTALL")


@pytest.mark.skipif(not RETAIL, reason="set OPENUA_POR_INSTALL to the PoR POOLRAD folder")
def test_real_template_region_equals_ecl2_20_except_bytes_0_and_1():
    import por_map as pm
    inst = Path(RETAIL)
    save = (inst / "SAVGAMA.DAT").read_bytes()
    assert len(save) == SAVE_LEN
    data = (inst / "ECL2.DAX").read_bytes()
    entries, base = pm.parse_dax(data)
    entry = next(e for e in entries if e.block_id == 20)
    block = pm.rle_decode(data[base + entry.data_offset:base + entry.data_offset + entry.comp_size],
                          entry.raw_size)
    region = save[REGION_START:REGION_START + REGION_LEN]
    assert len(block) == REGION_LEN == len(region)
    assert [i for i in range(REGION_LEN) if region[i] != block[i]] == [0, 1]


@pytest.mark.skipif(not RETAIL, reason="set OPENUA_POR_INSTALL to the PoR POOLRAD folder")
def test_real_install_body_plan_for_area2_block9_with_the_ecl2_20_body():
    plan = pas.plan_save(Path(RETAIL), area=2, block=9, sets="1,9,23", pos="0,0,0", ecl_body="2/20")
    assert plan.ecl_body["source"] == "ECL2.DAX/20" and plan.ecl_body["length"] == REGION_LEN
    assert len(plan.out_bytes) == SAVE_LEN
