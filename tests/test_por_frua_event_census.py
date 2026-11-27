"""Tests for tools/por_frua_event_census.py (the FRUA event census).

Synthetic by default: designs and the root MONST.GLB bank are built here with
tools/dsn.py + tools/geo.py, so nothing copyrighted is needed. The real-data
test runs only when OPENUA_FRUA_DOS names a DOS install folder (the one that
holds HEIRS.DSN, TUTORIAL.DSN and DISK2/MONST.GLB) and is skipped otherwise.
The census only reads that folder; the test checks that it stays unchanged.
"""
import os
import struct

import pytest

import por_frua_event_census as census
from dsn import demo_design
from geo import Geo, EVENT_SIZE


# ---- helpers ----------------------------------------------------------------

def _set_event(g, idx, raw):
    o = idx * EVENT_SIZE
    g.encr[o:o + EVENT_SIZE] = bytes(raw)


def _ev(**kw):
    """A 20-byte event from named byte offsets, e.g. _ev(0=11, 14=6)."""
    b = bytearray(EVENT_SIZE)
    for k, v in kw.items():
        b[int(k[1:]) if k.startswith("b") else int(k)] = v
    return bytes(b)


def _hlib(records):
    """An HLIB 'DATA' bank: item 0 is the [id, index] directory (records[0])."""
    count = len(records)
    head = 16 + 4 * (count + 1)
    offs, body, pos = [], b"", head
    for r in records:
        offs.append(pos)
        body += r
        pos += len(r)
    offs.append(pos)
    hdr = (b"HLIB" + struct.pack("<IH", pos, count) + b"\x00\x01" + b"DATA"
           + struct.pack("<%dI" % (count + 1), *offs))
    return hdr + body


def _packbits(raw):
    """Mac PackBits (the encoder side of jt1171): runs of 3+ equal bytes become a
    repeat (x = 257 - n), the rest literal runs of up to 128 bytes (x = n - 1)."""
    out = bytearray()
    i = 0
    lit = bytearray()

    def flush():
        while lit:
            chunk = bytes(lit[:128])
            del lit[:128]
            out.append(len(chunk) - 1)
            out.extend(chunk)

    while i < len(raw):
        j = i
        while j < len(raw) and raw[j] == raw[i] and j - i < 128:
            j += 1
        if j - i >= 3:
            flush()
            out.append(257 - (j - i))
            out.append(raw[i])
            i = j
        else:
            lit.append(raw[i])
            i += 1
    flush()
    return bytes(out)


def _raw_monster(name, at=96):
    """A 450-byte monster record with the NUL-terminated name at +96 (boot.c)."""
    rec = bytearray(450)
    rec[at:at + len(name)] = name.encode("ascii")
    rec[135], rec[137], rec[395] = 8, 14, 63     # dmg, THAC0, HP, as in MONST101.DAT
    return bytes(rec)


def _monster_record(name):
    """A root-bank item: big-endian 450, then the PackBits stream of the record."""
    rec = _raw_monster(name)
    return struct.pack(">H", 450) + _packbits(rec)


def _root_bank(path, entries):
    """entries: [(monster_id, item_index, name)] -> writes DISK2/MONST.GLB-shaped bank."""
    max_index = max(i for _, i, _ in entries)
    items = [b""] * (max_index + 1)
    for mid, index, name in entries:
        items[index] = _monster_record(name)
    directory = struct.pack("<H", len(entries))
    for mid, index, _ in entries:
        directory += struct.pack("<HH", mid, index)
    items[0] = directory
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(_hlib(items))
    return path


def _write_design(folder, areas, design_monsters=None):
    os.makedirs(folder, exist_ok=True)
    for num, g in areas.items():
        with open(os.path.join(folder, "GEO%03d.DAT" % num), "wb") as f:
            f.write(g.build())
    for mid, rec in (design_monsters or {}).items():
        with open(os.path.join(folder, "MONST%03d.DAT" % mid), "wb") as f:
            f.write(rec)
    return folder


def _area(w=8, h=8):
    return Geo.blank(w, h)


def _rt(g, idx):
    """Round-trip status for event idx of an in-memory area."""
    return census.roundtrip(g.build(), idx)


# ---- round-trip classification ------------------------------------------------

def test_setter_built_combat_roundtrips_exact():
    g = _area()
    g.set_combat(0, [(1, 3)], text_id=5)
    st, detail, new = _rt(g, 0)
    assert st == "exact" and detail == {}
    assert new == bytes(g.event(0))


def test_combat_config_byte_is_same_decode_not_decode_changed():
    # ev[7] carries the sprite bit and combat config; geo.py does not decode
    # it, so set_combat drops it. The decoded fight must come back the same.
    g = _area()
    raw = bytearray(_ev(**{"0": 1, "8": 2, "9": 1, "7": 0x50}))
    _set_event(g, 0, raw)
    st, detail, new = _rt(g, 0)
    assert st == "same-decode"
    assert new[7] == 0 and raw[7] == 0x50


def test_surprise_flags_in_count_byte_are_same_decode():
    g = _area()
    _set_event(g, 0, _ev(**{"0": 1, "8": 0xE2, "9": 1}))   # flags 0xE0 + count 2
    st, _, new = _rt(g, 0)
    assert st == "same-decode"
    assert new[8] == 0x02        # flag bits dropped, count and id kept


def test_passage_confirm_bit_is_decode_changed():
    # bit5 of ev[7] asks a yes/no before the transfer; set_passage always
    # writes "no prompt", so the decoded confirm flips. This is a setter gap.
    g = _area(8, 8)
    _set_event(g, 0, _ev(**{"0": 11, "7": 0x20 | 0x04, "8": 2, "9": 3, "14": 6}))
    st, detail, _ = _rt(g, 0)
    assert st == "decode-changed"
    assert detail["keys"] == ["body.confirm"]


def test_conditional_message_type14_is_type_variant():
    # set_message always writes type 2; the decoded meaning is unchanged.
    g = _area()
    _set_event(g, 0, _ev(**{"0": 14, "8": 2}))
    st, _, new = _rt(g, 0)
    assert st == "type-variant"
    assert new[0] == 2


def test_within_area_passage_and_marker_passage_have_no_setter():
    g = _area()
    _set_event(g, 0, _ev(**{"0": 34, "8": 1, "9": 1, "14": 0}))     # dest 0
    _set_event(g, 1, _ev(**{"0": 11, "12": 1, "13": 3, "14": 2}))   # marker
    assert _rt(g, 0)[0] == "no-setter"
    assert "dest_area 0" in _rt(g, 0)[1]
    assert _rt(g, 1)[0] == "no-setter"
    assert "marker" in _rt(g, 1)[1]


def test_count_without_monster_id_is_dropped_and_is_same_decode():
    # A slot with a count but monster id 0 is not a group; re-encode drops it.
    g = _area()
    _set_event(g, 0, _ev(**{"0": 1, "8": 0x08, "9": 0, "10": 0x03, "11": 0}))
    assert g.combat(0)["groups"] == []           # both slots decode to nothing
    st, _, new = _rt(g, 0)
    assert st == "same-decode"
    assert new[8] == 0 and new[10] == 0


def test_passage_landing_axis_is_col_at_8_row_at_9():
    # Recipe check: the engine's landing is ev[8]=col, ev[9]=row. geo.py's
    # set_passage takes x=row, y=col, so to land on col=5,row=2 pass x=2, y=5.
    g = _area(8, 8)
    g.set_passage(0, dest_area=6, x=2, y=5, facing=2)
    raw = bytes(g.event(0))
    assert raw[8] == 5 and raw[9] == 2
    p = g.passage(0)
    assert (p["x"], p["y"], p["facing"]) == (2, 5, 2)
    assert raw[7] & 0x0C == 0x04        # facing E = (2<<1)&0x0c


# ---- the recipes (field values, as set_* would emit them) ---------------------

@pytest.mark.parametrize("monster,count", [(1, 1), (1, 4), (3, 6), (3, 31)])
def test_recipe_combat_stock_monsters(monster, count):
    g = _area()
    g.set_combat(0, [(monster, count)], text_id=0, picture=0, random=False)
    raw = bytes(g.event(0))
    assert raw[0] == 1 and raw[8] == count and raw[9] == monster
    assert all(b == 0 for b in raw[10:20])
    assert g.combat(0)["groups"] == [(monster, count)]


def test_recipe_combat_more_than_31_is_two_groups():
    g = _area()
    g.set_combat(0, [(1, 31), (1, 9)])
    assert g.combat(0)["groups"] == [(1, 31), (1, 9)]


def test_recipe_hook_and_passage_wiring():
    g = _area(8, 8)
    walls = (0xE1, 0, 0, 0)
    g.set_cell(3, 3, walls=walls, special=1)            # cell (3,3) -> event 0
    g.set_passage(0, dest_area=6, x=4, y=2, facing=0)   # lands col=2 row=4
    assert g.cell_special(3, 3) == 1
    assert g.cell(3, 3)[:4] == bytes(walls)
    assert g.passage(0)["dest_area"] == 6


# ---- the root bank and monster names -----------------------------------------

def test_root_loader_follows_the_directory_not_the_item_number(tmp_path):
    bank = _root_bank(str(tmp_path / "MONST.GLB"),
                      [(1, 1, "KOBOLD"), (7, 2, "ORC"), (9, 3, "GOBLIN")])
    mon = census.load_root_monsters(bank)
    assert mon[1]["name"] == "KOBOLD" and mon[1]["index"] == 1
    assert mon[7]["name"] == "ORC" and mon[7]["index"] == 2   # id 7 -> item 2
    assert 2 not in mon and 3 not in mon   # item numbers are not ids


def test_packbits_decodes_literal_repeat_and_noop_runs():
    # literal run of 3 bytes, a repeat of 4 x 0x41, a no-op (0x80), a 2-byte literal
    src = bytes([2, 1, 2, 3, 257 - 4, 0x41, 0x80, 1, 9, 8])
    assert census.unpack_bits(src, 9) == bytes([1, 2, 3, 0x41, 0x41, 0x41, 0x41, 9, 8])
    with pytest.raises(ValueError):
        census.unpack_bits(bytes([5, 1, 2]), 6)      # literal run past the stream
    with pytest.raises(ValueError):
        census.unpack_bits(bytes([0]), 4)            # stream ends early


def test_packbits_helper_round_trips_long_runs():
    raw = bytes([7]) * 300 + bytes(range(50)) + bytes(200)
    assert census.unpack_bits(_packbits(raw), len(raw)) == raw


def test_monster_record_raw_450_or_packed_with_450_header():
    raw = _raw_monster("ORC")
    assert census.monster_record(raw) == raw                     # design file: raw
    assert census.monster_record(_monster_record("ORC")) == raw  # root item: packed
    with pytest.raises(ValueError):                              # header is not 450
        census.monster_record(struct.pack(">H", 449) + _packbits(raw))
    with pytest.raises(ValueError):                              # over-long file
        census.monster_record(raw + b"\x00")


def test_monster_name_is_the_c_string_at_plus_96_only():
    # a longer printable run at +0 must not win: the field is +96, not a longest run
    rec = bytearray(_raw_monster("ORC"))
    rec[0:14] = b"ZZZZZZZZZZZZZZ"
    assert census.monster_name(bytes(rec)) == "ORC"
    assert census.monster_name(_raw_monster("ORC CHIEFTAIN")) == "ORC CHIEFTAIN"
    # the name's NUL is the end: text after it in the field is not part of it
    rec = bytearray(_raw_monster("KOBOLD"))
    rec[103:109] = b"junk!!"                                         # after the NUL at +102
    assert census.monster_name(bytes(rec)) == "KOBOLD"


def test_monster_name_refuses_when_no_clean_name():
    assert census.monster_name(_raw_monster("ORC", at=100)) is None  # +96..+99 empty
    assert census.monster_name(b"\x00" * 450) is None                # empty field
    rec = bytearray(450)
    rec[96:118] = b"A" * 22                                          # no NUL in the 22 bytes boot.c reads
    assert census.monster_name(bytes(rec)) is None
    rec[96:118] = b"A" * 15 + b"\x00" + b"B" * 6                     # NUL at +111: a 15-char name
    assert census.monster_name(bytes(rec)) == "A" * 15
    rec = bytearray(_raw_monster("ORC"))
    rec[97] = 0x01                                                   # non-printable byte
    assert census.monster_name(bytes(rec)) is None
    assert census.monster_name(b"\x01") is None


def test_root_loader_ignores_longer_runs_outside_the_name_field(tmp_path):
    junk = bytearray(_raw_monster("WIGHT"))
    junk[0:12] = b"GEBGEBGEBGEB"                 # a longer printable run, not the name
    items = [struct.pack("<H", 1) + struct.pack("<HH", 22, 1),
             struct.pack(">H", 450) + _packbits(bytes(junk))]
    path = tmp_path / "MONST.GLB"
    path.write_bytes(_hlib(items))
    mon = census.load_root_monsters(str(path))
    assert mon[22]["name"] == "WIGHT"
    assert mon[22]["candidates"] == ["WIGHT"]
    assert mon[22]["length"] == len(items[1])


def test_root_loader_rejects_non_bank(tmp_path):
    p = tmp_path / "X.GLB"
    p.write_bytes(b"NOPE" + b"\x00" * 64)
    with pytest.raises(ValueError):
        census.load_root_monsters(str(p))


def test_design_monster_file_overrides_root_by_id(tmp_path):
    install = tmp_path / "install"
    bank = _root_bank(str(install / "DISK2" / "MONST.GLB"), [(101, 1, "VAMPIRE LORD")])
    root = census.load_root_monsters(bank)
    design = tmp_path / "SYN.DSN"
    rec = _raw_monster("Khulzond")
    g = _area()
    g.set_combat(0, [(101, 2)])
    _write_design(str(design), {1: g}, {101: rec})
    rep = census.census_design(str(design), root)
    row = rep["monsters"][0]
    assert row["id"] == 101 and row["name"] == "Khulzond"
    assert row["source"].startswith("design MONST101.DAT")


def test_unresolved_monster_is_reported_not_guessed(tmp_path):
    g = _area()
    g.set_combat(0, [(99, 1)])
    design = _write_design(str(tmp_path / "SYN.DSN"), {1: g})
    rep = census.census_design(design, {})
    assert rep["monsters"][0]["source"].startswith("UNRESOLVED")
    assert rep["monsters"][0]["name"] is None


# ---- whole-design census -----------------------------------------------------

def test_census_on_demo_design_end_to_end(tmp_path):
    install = tmp_path / "install"
    bank = _root_bank(str(install / "DISK2" / "MONST.GLB"), [(1, 1, "KOBOLD")])
    root = census.load_root_monsters(bank)
    d = demo_design("DEMO")
    folder = str(tmp_path / "DEMO.DSN")
    d.write(str(tmp_path))
    rep = census.census_design(folder, root)

    assert rep["areas"] == [5, 6]
    assert rep["parse_errors"] == []
    # entry message, south combat, east passage (area 5) + entry message (6)
    assert len(rep["hooks"]) == 4
    assert rep["dangling"] == []
    assert rep["hook_types"] == {"Message / Text": 2, "Combat": 1,
                                 "Passage / level change": 1}
    # the demo's events all re-encode to the same bytes
    assert all(e["rt"] == "exact" for e in rep["events"])
    assert rep["landing"]["checked"] == 1 and rep["landing"]["labelled_fits"] == 1
    m = rep["monsters"][0]
    assert (m["id"], m["name"], m["source"]) == (1, "KOBOLD", "root MONST.GLB item 1")


def test_census_writes_nothing_to_inputs(tmp_path):
    install = tmp_path / "install"
    bank = _root_bank(str(install / "DISK2" / "MONST.GLB"), [(1, 1, "KOBOLD")])
    g = _area()
    g.set_combat(0, [(1, 2)], text_id=0)
    design = _write_design(str(tmp_path / "SYN.DSN"), {5: g})

    def snap(root):
        out = {}
        for dp, _, fns in os.walk(root):
            for fn in fns:
                p = os.path.join(dp, fn)
                st = os.stat(p)
                with open(p, "rb") as f:
                    out[p] = (f.read(), st.st_mtime_ns, st.st_size)
        return out

    before = snap(str(tmp_path))
    dump = str(tmp_path / "out" / "dump.txt")
    assert census.main([design, "--install", str(install), "--dump", dump]) == 0
    after = snap(str(tmp_path))
    changed = [p for p in before if p in after and before[p] != after[p]]
    assert changed == []                         # inputs byte- and mtime-identical
    assert os.path.isfile(dump)
    assert "COMBAT MONSTERS" in open(dump, encoding="utf-8").read()


def test_dump_refused_inside_design_folder(tmp_path):
    g = _area()
    design = _write_design(str(tmp_path / "SYN.DSN"), {1: g})
    with pytest.raises(SystemExit):
        census.main([design, "--dump", os.path.join(design, "dump.txt")])


# ---- real install (skipped unless OPENUA_FRUA_DOS is set) ---------------------

_REAL = os.environ.get("OPENUA_FRUA_DOS")
real_only = pytest.mark.skipif(not _REAL, reason="set OPENUA_FRUA_DOS to the DOS install")


@real_only
def test_real_heirs_census_pins():
    install = _REAL
    root = census.load_root_monsters(os.path.join(install, census.ROOT_MONST_REL))
    rep = census.census_design(os.path.join(install, "HEIRS.DSN"), root)
    assert rep["parse_errors"] == []
    assert len(rep["areas"]) == 26
    for t, row in rep["types"].items():
        assert sum(row[s] for s in census.RT_STATUSES) == row["n"]
    changed = [e for e in rep["events"] if e["rt"] == "decode-changed"]
    assert all(e["type"] == 11 and e["rt_detail"]["keys"] == ["body.confirm"]
               for e in changed)
    assert len(changed) == 2
    assert rep["types"][14]["type-variant"] == 3
    mons = {m["id"]: m for m in rep["monsters"]}
    assert mons[3]["name"] == "ORC" and mons[3]["source"].startswith("root")
    assert mons[101]["source"].startswith("design MONST101.DAT")
    assert rep["landing"]["labelled_fits"] == rep["landing"]["checked"] == 135


@real_only
def test_real_root_bank_names_from_the_name_field():
    # evidence for monster_name: all 127 root items expand to 450 bytes and carry a
    # clean name at +96; KOBOLD 1, GOBLIN 2, ORC 3; the design samples agree.
    root = census.load_root_monsters(os.path.join(_REAL, census.ROOT_MONST_REL))
    assert sorted(root) == list(range(1, 128))
    assert all(m["name"] for m in root.values())
    assert all(m["candidates"] == [m["name"]] for m in root.values())
    assert (root[1]["name"], root[2]["name"], root[3]["name"]) == ("KOBOLD", "GOBLIN", "ORC")
    design = census.load_design_monsters(os.path.join(_REAL, "HEIRS.DSN"))
    assert {k: v["name"] for k, v in design.items()} == {
        101: "Khulzond", 102: "mordroka", 108: "keremish", 109: "xelez-dar"}


@real_only
def test_real_tutorial_census_pins():
    install = _REAL
    root = census.load_root_monsters(os.path.join(install, census.ROOT_MONST_REL))
    rep = census.census_design(os.path.join(install, "TUTORIAL.DSN"), root)
    assert rep["areas"] == [40]
    assert rep["types"][34]["no-setter"] == 1
