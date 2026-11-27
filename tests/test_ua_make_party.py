"""Tests for tools/ua_make_party.py (original DOS Unlimited Adventures .CCH files).

Synthetic round trips always run. The tests that read the real game-written
samples (data/work/ua-party-samples/TESTA.CCH, TESTB.CCH) skip when that folder
is absent; they are the only evidence that the layout matches the original.
The savegame tests read the install's HEIRS save (G:\\Games\\Unlimited Adventures)
read only, and skip when G: is absent.
Nothing here writes under data/ or a retail install: every write goes to tmp_path,
and the refusal tests only build paths, never create them.
"""
import hashlib
import os
import re
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
import ua_make_party as U  # noqa: E402

ROOT = Path(TESTS).resolve().parent
SAMPLES = ROOT / "data" / "work" / "ua-party-samples"
HAVE_SAMPLES = (SAMPLES / "TESTA.CCH").is_file() and (SAMPLES / "TESTB.CCH").is_file()
needs_samples = pytest.mark.skipif(not HAVE_SAMPLES,
                                   reason="game-written samples absent (data/work/ua-party-samples)")

HEIRS_SAVE = Path(r"G:\Games\Unlimited Adventures\HEIRS.DSN\SAVE\SAVGAMA.CSV")
HAVE_HEIRS = HEIRS_SAVE.is_file()
needs_heirs = pytest.mark.skipif(not HAVE_HEIRS,
                                 reason="HEIRS save absent (G:\\Games\\Unlimited Adventures)")

# In-game values from the orchestrator's MANIFEST.txt (the ground truth for the samples).
MANIFEST_EXPECT = {
    "TESTA.CCH": dict(name="TESTA", race=5, gender=0, align=0, cls=2, level=4, age=29,
                      stats=(16, 16, 13, 18, 15, 14), hp=37, ac=6, thac0=18, plat=100, xp=15000),
    "TESTB.CCH": dict(name="TESTB", race=5, gender=0, align=0, cls=2, level=4, age=28,
                      stats=(17, 15, 13, 13, 14, 16), hp=27, ac=10, thac0=17, plat=100, xp=15000),
}


def _spec(name="ALPHA", **kw):
    base = dict(name=name, race=5, cls=2, level=4, stats=(16, 16, 13, 18, 15, 14),
                age=25, align=0, hp=30, thac0=18, ac=6, move=6, xp=15000, plat=100)
    base.update(kw)
    return U.finalize(U.CharSpec(**base))


def _kit(count=3, slots=b"\x7c\x00\x03\x57", encumber=b"\xa3\x02", armed=bytes(8)):
    return U.Kit(items=bytes(range(18)) * count, count=count,
                 slots=(slots * 14)[:56], encumber=encumber, armed=armed)


# ------------------------------------------------------------- layout pins ----

def test_base_record_and_item_size_match_the_sample_arithmetic():
    # 452 = 398 + 3 * 18: the sample with rec[193] == 3 is exactly that long.
    assert U.expected_length(3) == 452
    assert U.expected_length(0) == 398
    # CCHFORM.TXT line 254: 18 bytes per item.
    assert U.ITEM_SIZE == 18 and U.RECORD_BASE == 398


def test_special_ability_records_add_ten_bytes_each():
    # CCHFORM.TXT lines 261-271: each special-ability record is 10 bytes.
    assert U.ABILITY_SIZE == 10
    assert U.expected_length(3, 1) == 462
    assert U.expected_length(0, 3) == 428


@pytest.mark.parametrize("count", range(0, 7))
def test_built_length_follows_item_count(count):
    spec = _spec()
    if count:
        spec = U.finalize(U.CharSpec(**{**spec.__dict__, "kit": _kit(count)}))
    data = U.build_record(spec)
    assert len(data) == U.expected_length(count)
    assert data[U.OFF_ITEM_COUNT] == count


def test_fields_sit_at_the_offsets_the_samples_show():
    rec = U.build_record(_spec("TESTA", age=29, hp=37, thac0=18, ac=6, xp=15000, plat=100,
                               stats=(16, 16, 13, 18, 15, 14)))
    assert rec[88] == 5                          # race Human
    assert rec[89] == 2                          # class Fighter
    assert rec[92] == 0                          # gender Male
    assert rec[93] == 0                          # alignment Lawful Good
    assert rec[82] == 29                         # age (NOT a max-HP word)
    assert rec[96:101] == b"TESTA" and rec[101] == 0
    assert rec[112] == 16 and rec[113] == 16     # STR raw / modified
    assert rec[118] == 18 and rec[119] == 18     # DEX (strided)
    assert rec[129] == 37                        # max HP
    assert rec[159] == 4                         # Fighter level row 157 + 2
    assert rec[68:72] == (15000).to_bytes(4, "little")
    assert rec[76:78] == (100).to_bytes(2, "little")
    assert rec[382] == 1                         # active
    assert rec[384] == 60 - 18                   # THAC0 raw = 60 - THAC0
    assert rec[385] == 65 - 6                    # AC raw = 65 - AC (samples; hackdoc says 60)
    assert rec[395] == 37                        # current HP
    assert rec[396] == 6                         # movement


def test_parse_inverts_build_for_every_claimed_field():
    spec = _spec("PARSEME", race=5, cls=5, level=7, age=33, stats=(3, 18, 9, 10, 11, 12),
                 align=U.parse_align("CE"), hp=44, thac0=12, ac=-2, move=9, xp=123456,
                 plat=65535)
    info = U.parse_cch(U.build_record(spec))
    assert info["name"] == "PARSEME"
    assert info["race"] == 5 and info["class"] == 5
    assert info["level"] == 7 and info["age"] == 33 and info["cur_level"] == 7
    assert info["stats"] == info["stats_current"] == (3, 18, 9, 10, 11, 12)
    assert info["align"] == 8                    # CE = chaotic(2)*3 + evil(2)
    assert info["hp"] == info["max_hp"] == 44
    assert info["thac0"] == 12 and info["ac"] == -2 and info["move"] == 9
    assert info["xp"] == 123456 and info["plat"] == 65535
    assert info["alive"] == 1 and info["status"] == 0 and info["items"] == 0


def test_parse_rejects_wrong_length():
    data = U.build_record(_spec())
    with pytest.raises(U.FormatError):
        U.parse_cch(data + b"\0")
    with pytest.raises(U.FormatError):
        U.parse_cch(data[:-1])
    with pytest.raises(U.FormatError):
        U.parse_cch(data[:100])


def test_parse_accepts_one_special_ability_record_for_an_elf_only_by_length():
    # Hand-made: a Human Fighter base with race byte set to Elf (0) needs one 10-byte record.
    base = bytearray(U.build_record(_spec()))
    base[88] = 0
    assert U.parse_cch(bytes(base) + bytes(10))["abilities"] == 1
    with pytest.raises(U.FormatError):
        U.parse_cch(bytes(base))


# ------------------------------------------- the hackdoc-driven fields (fixes) ----

def test_current_level_byte_follows_the_level_not_a_constant():
    # Regression: byte 137 ("current level", CCHFORM.TXT line 135) was a constant 4.
    rec = U.build_record(_spec("LVL6", level=6))
    assert rec[137] == 6
    assert rec[159] == 6                         # Fighter row


def test_level_mirror_at_146_plus_class_is_not_written_any_more():
    # Regression: the old "146 + class" mirror wrote Read Languages (146, line 144),
    # reserved 147-149 and the pre-draining rows 150-152 for other classes.
    for cls in (0, 5, 6):
        rec = U.build_record(_spec("MIRR", cls=cls, level=6))
        assert rec[146] == 0, cls                # thief skill: never a level
        assert rec[149] == 0                     # "set to zero for new character"
        for off in (150, 151, 152):              # pre-draining levels: zero (no drain)
            assert rec[off] == 0, (cls, off)


@pytest.mark.parametrize("cls, expect", [(2, 6), (0, 1), (5, 1), (6, 1)])
def test_warrior_level_148_follows_the_game_written_rule(cls, expect):
    # SAVGAMA.CSV: Fighter, Paladin, Ranger at level 6 hold 6; Thief (7), Magic-User (6)
    # and C/MU hold 1. The Cleric row (1) is a hypothesis: no game-written single Cleric.
    rec = U.build_record(_spec("WARR", cls=cls, level=6))
    assert rec[148] == expect


@pytest.mark.parametrize("cls, expect", [(0, 2), (2, 8), (5, 1), (6, 4)])
def test_item_use_indicator_by_class(cls, expect):
    # CCHFORM.TXT lines 180-188; savegame: Fighter 8, Thief 4, Magic-User 1.
    rec = U.build_record(_spec("ITEMU", cls=cls))
    assert rec[183] == expect


def test_base_thac0_and_base_ac_bytes_follow_the_hackdoc():
    rec = U.build_record(_spec("BASE", level=4))
    assert rec[127] == 60 - 18                   # base THAC0 18 at level 4 (both samples: 42)
    assert rec[179] == 60 - 10                   # base AC 10 (both samples: 50)


def test_adjusted_thac0_is_separate_from_base_thac0():
    # TESTB: base THAC0 18 (127 = 42) with the STR bonus giving adjusted 17 (384 = 43).
    rec = U.build_record(_spec("TESTB", level=4, thac0=17))
    assert rec[127] == 42 and rec[384] == 43


@pytest.mark.parametrize("hp, con, expect", [(37, 15, 33), (27, 14, 27), (30, 18, 14)])
def test_hp_as_rolled_byte_184_follows_the_con_hypothesis(hp, con, expect):
    # TESTA (max 37, CON 15, level 4) rolled 33; TESTB (27, CON 14) rolled 27.
    stats = (16, 16, 13, 18, con, 14)
    rec = U.build_record(_spec("ROLL", hp=hp, stats=stats))
    assert rec[184] == expect
    assert rec[129] == hp and rec[395] == hp


def test_hp_too_small_for_con_is_refused():
    with pytest.raises(U.PartyError, match="184"):
        U.finalize(U.CharSpec(name="LOWHP", hp=3, level=4, stats=(10, 10, 10, 10, 18, 10)))


def test_kit_copies_the_full_slot_block_and_the_armed_block():
    # Regression: only bytes 8..11 were copied; the item-slot flags 12..63 and the
    # armed block 387..394 were left zero beside a 3-item kit (CCHFORM.TXT 18-34, 387-394).
    kit = U.load_kit(SAMPLES / "TESTA.CCH") if HAVE_SAMPLES else _kit()
    rec = U.build_record(_spec("KIT", kit=kit))
    assert rec[8:64] == kit.slots
    assert rec[387:395] == kit.armed
    assert rec[194] == U.HANDS_FULL_WITH_KIT     # two hands full with a kit (sample)


def test_no_kit_means_no_slots_no_armed_block_and_no_hands_full():
    rec = U.build_record(_spec("NOKIT"))
    assert rec[8:64] == bytes(56)                # nothing equipped
    assert rec[387:395] == bytes(8)              # no armed block without a weapon
    assert rec[194] == 0 and rec[193] == 0


def test_status_byte_is_okay_and_combat_mode_is_pc():
    rec = U.build_record(_spec("STAT"))
    assert rec[94] == 0                          # Status 0 = Okay (CCHFORM.TXT line 90)
    assert rec[95] == 0                          # Combat mode 0 = PC/NPC (line 100)


def test_alignment_table_matches_the_hackdoc():
    # CCHFORM.TXT lines 87-89: LG=0 NG=3 CG=6 / LN=1 TN=4 CN=7 / LE=2 NE=5 CE=8.
    hackdoc = {"LG": 0, "NG": 3, "CG": 6, "LN": 1, "NN": 4, "CN": 7, "LE": 2, "NE": 5, "CE": 8}
    for name, value in hackdoc.items():
        assert U.parse_align(name) == value, name


@pytest.mark.parametrize("race, cls, cls_name, extra", [
    (1, 2, "Fighter", "HalfElf"),
    (0, 0, "Cleric", "Elf"),
    (2, 2, "Fighter", "Dwarf"),
    (3, 2, "Fighter", "Gnome"),
    (4, 2, "Fighter", "Halfling"),
    (5, 3, "Paladin", "Paladin"),
    (5, 4, "Ranger", "Ranger"),
])
def test_races_and_classes_that_need_ability_records_are_refused(race, cls, cls_name, extra):
    # CCHFORM.TXT lines 257-259: +3 Dwarf/Gnome, +1 Elf/Half-Elf/Halfling, +1 Paladin/Ranger.
    with pytest.raises(U.PartyError, match="special-ability"):
        U.finalize(U.CharSpec(name="ABIL", race=race, cls=cls))


@pytest.mark.parametrize("cls", ["Cleric", "Fighter", "Magic-User", "Thief"])
def test_human_classes_without_ability_records_are_generated(cls):
    spec = U.finalize(U.CharSpec(name="HUMAN", race=5, cls=cls))
    assert U.ability_count(spec.race, spec.cls) == 0


@pytest.mark.parametrize("cls", ["Knight", "Monk", 1, 7])
def test_knight_and_monk_are_not_used_and_refused(cls):
    # CCHFORM.TXT lines 54 and 60: "Knight (Not Used)", "Monk (Not Used)".
    with pytest.raises(U.PartyError, match="Not Used"):
        U.finalize(U.CharSpec(name="NOTUSED", cls=cls))


def test_female_is_written_as_one():
    # CCHFORM.TXT line 86: 1 = Female. The savegame's LADY ILLIS, CLARANA and STRANILLA hold 1.
    rec = U.build_record(_spec("FEMALE", gender="female"))
    assert rec[92] == 1
    assert U.parse_cch(rec)["gender"] == 1


def test_parse_length_uses_the_savegame_stride_rule():
    # SAVGAMA.CSV record lengths: Human Fighter 6 items = 506; Ranger (Half-Elf) 6 items = 526;
    # Elf Thief 4 items = 480. The rule is 398 + 18 per item + 10 per ability.
    plain = bytearray(398); plain[88] = 5; plain[89] = 2          # Human Fighter, no items
    assert U.record_length(bytes(plain)) == 398
    fighter = bytearray(398); fighter[193] = 6; fighter[88] = 5; fighter[89] = 2
    ranger = bytearray(398); ranger[193] = 6; ranger[88] = 1; ranger[89] = 4
    thief = bytearray(398); thief[193] = 4; thief[88] = 0; thief[89] = 6
    assert U.record_length(bytes(fighter)) == 506
    assert U.record_length(bytes(ranger)) == 526
    assert U.record_length(bytes(thief)) == 480


# -------------------------------------------------------------- round trip ----

def test_round_trip_six_characters_into_a_new_folder(tmp_path):
    out = tmp_path / "party"
    specs = [U.CharSpec(name=f"P{i}", level=i + 1, stats=(10 + i % 5,) * 6) for i in range(6)]
    results = U.make_party(specs, out)
    assert len(results) == 6
    files = sorted(p.name for p in out.glob("*.CCH"))
    assert files == [f"P{i}.CCH" for i in range(6)]
    for path, data, spec in results:
        assert path.read_bytes() == data
        info = U.parse_cch(path.read_bytes())
        assert info["name"] == spec.name
        assert info["level"] == spec.level
        assert info["cur_level"] == spec.level
        assert info["stats"] == spec.stats
        assert info["hp"] == spec.hp
        assert info["items"] == 0 and len(data) == 398
    assert (out / "MANIFEST.txt").is_file()


def test_manifest_hashes_match_the_written_files(tmp_path):
    out = tmp_path / "m"
    U.make_party([U.CharSpec(name="HASHA"), U.CharSpec(name="HASHB")], out)
    text = (out / "MANIFEST.txt").read_text(encoding="utf-8")
    assert U.UNVERIFIED in text
    for name in ("HASHA.CCH", "HASHB.CCH"):
        digest = hashlib.sha256((out / name).read_bytes()).hexdigest()
        assert re.search(rf"{name}\s+398\s+{digest}", text), name


def test_dry_run_writes_nothing(tmp_path):
    out = tmp_path / "dry"
    results = U.make_party([U.CharSpec(name="DRYRUN")], out, write=False)
    assert len(results) == 1
    assert not out.exists()


# ---------------------------------------------------------------- refusals ----

@pytest.mark.parametrize("root", U.RETAIL_ROOTS)
def test_refuses_a_destination_inside_a_retail_install(root, tmp_path):
    target = Path(root) / "SAVE"
    with pytest.raises(U.PartyError, match="retail install"):
        U.make_party([U.CharSpec(name="NOPE")], target)
    assert not (target / "NOPE.CCH").exists()


def test_refuses_the_install_root_itself():
    with pytest.raises(U.PartyError):
        U.check_out_dir(Path(U.RETAIL_ROOTS[0]))


def test_default_output_is_inside_data_work(tmp_path):
    assert U.DEFAULT_OUT == ROOT / "data" / "work" / "ua-party"


def test_never_overwrites_an_existing_character(tmp_path):
    out = tmp_path / "keep"
    out.mkdir()
    (out / "KEEPME.CCH").write_bytes(b"original")
    with pytest.raises(U.PartyError, match="overwrite"):
        U.make_party([U.CharSpec(name="KEEPME")], out)
    assert (out / "KEEPME.CCH").read_bytes() == b"original"
    assert not (out / "MANIFEST.txt").exists()


def test_never_overwrites_an_existing_manifest(tmp_path):
    out = tmp_path / "man"
    out.mkdir()
    (out / "MANIFEST.txt").write_text("keep")
    with pytest.raises(U.PartyError):
        U.make_party([U.CharSpec(name="NEWONE")], out)
    assert not (out / "NEWONE.CCH").exists()
    assert (out / "MANIFEST.txt").read_text() == "keep"


def test_a_failed_check_writes_no_file(tmp_path):
    out = tmp_path / "atomic"
    specs = [U.CharSpec(name="GOODONE"), U.CharSpec(name="BAD NAME")]
    with pytest.raises(U.PartyError):
        U.make_party(specs, out)
    assert not out.exists() or not any(out.iterdir())


@pytest.mark.parametrize("kw, msg", [
    (dict(name="TOOLONGNAME"), "characters"),
    (dict(name="BAD NAME"), "letters and digits"),
    (dict(name=""), "characters"),
    (dict(name="X", race=6), "race index"),
    (dict(name="X", race="Dragon"), "unknown"),
    (dict(name="X", cls=8), "dual"),
    (dict(name="X", cls="Druid"), "unknown"),
    (dict(name="X", level=0), "level"),
    (dict(name="X", level=21), "level"),
    (dict(name="X", stats=(2, 10, 10, 10, 10, 10)), "3..18"),
    (dict(name="X", stats=(10, 10, 10, 10, 10)), "six"),
    (dict(name="X", align=9), "alignment"),
    (dict(name="X", gender="dragon"), "gender"),
    (dict(name="X", gender=2), "gender"),
    (dict(name="X", hp=0, level=40), "level"),
])
def test_bad_input_is_refused(kw, msg):
    base = dict(name="OKAY", stats=(10, 10, 10, 10, 10, 10))
    base.update(kw)
    with pytest.raises(U.PartyError, match=msg):
        U.finalize(U.CharSpec(**base))


def test_count_out_of_range_is_refused(tmp_path):
    with pytest.raises(U.PartyError):
        U.make_party([], tmp_path / "x")
    with pytest.raises(U.PartyError):
        U.make_party([U.CharSpec(name=f"C{i}") for i in range(7)], tmp_path / "y")


def test_duplicate_names_are_refused(tmp_path):
    with pytest.raises(U.PartyError, match="duplicate"):
        U.make_party([U.CharSpec(name="SAME"), U.CharSpec(name="same")], tmp_path / "d")


def test_cli_dry_run_and_refusal(tmp_path, capsys):
    out = tmp_path / "cli"
    assert U.main(["--out", str(out), "--count", "2", "--names", "ONE,TWO", "--dry-run"]) == 0
    assert not out.exists()
    assert "Label: unverified-in-game" in capsys.readouterr().out
    assert U.main(["--out", str(Path(U.RETAIL_ROOTS[0])), "--names", "NOPE"]) == 2
    assert U.main(["--out", str(out), "--names", "ONE,TWO,THREE", "--count", "2"]) == 2
    assert U.main(["--out", str(out), "--race", "Dwarf", "--dry-run"]) == 2


# ----------------------------------------------------- real game samples ----

@needs_samples
@pytest.mark.parametrize("fname", sorted(MANIFEST_EXPECT))
def test_sample_parses_to_the_manifest_values(fname):
    exp = MANIFEST_EXPECT[fname]
    info = U.parse_cch((SAMPLES / fname).read_bytes())
    assert info["name"] == exp["name"]
    assert info["race"] == exp["race"]
    assert info["gender"] == exp["gender"]
    assert info["align"] == exp["align"]
    assert info["class"] == exp["cls"]
    assert info["level"] == exp["level"]
    assert info["age"] == exp["age"]
    assert info["stats"] == exp["stats"]
    assert info["hp"] == exp["hp"] and info["max_hp"] == exp["hp"]
    assert info["ac"] == exp["ac"]
    assert info["thac0"] == exp["thac0"]
    assert info["plat"] == exp["plat"]
    assert info["xp"] == exp["xp"]
    assert info["items"] == 3
    assert len((SAMPLES / fname).read_bytes()) == 452


@needs_samples
def test_sample_size_is_base_plus_items():
    for fname in MANIFEST_EXPECT:
        data = (SAMPLES / fname).read_bytes()
        assert len(data) == U.expected_length(data[U.OFF_ITEM_COUNT])


@needs_samples
@pytest.mark.parametrize("fname", sorted(MANIFEST_EXPECT))
def test_generated_record_is_byte_identical_to_the_game_written_sample(fname):
    """The whole record, not a subset: generator output == the game's bytes (452 of 452).

    The kit is the sample's own (its slot flags, armed block and items), and the
    adjusted THAC0 is the manifest value. Any difference means the generator no longer
    matches the original.
    """
    exp = MANIFEST_EXPECT[fname]
    sample = (SAMPLES / fname).read_bytes()
    spec = _spec(exp["name"], race=exp["race"], cls=exp["cls"], level=exp["level"],
                 stats=exp["stats"], age=exp["age"], align=exp["align"],
                 hp=exp["hp"], thac0=exp["thac0"], ac=exp["ac"], xp=exp["xp"],
                 plat=exp["plat"], move=6, kit=U.load_kit(SAMPLES / fname))
    gen = U.build_record(spec)
    assert len(gen) == len(sample) == 452
    diff = [i for i in range(len(sample)) if gen[i] != sample[i]]
    assert diff == [], (fname, diff)


@needs_samples
def test_kit_copy_from_a_sample_reproduces_its_inventory_block():
    kit = U.load_kit(SAMPLES / "TESTA.CCH")
    assert kit.count == 3 and len(kit.items) == 54
    spec = _spec("KITTED", kit=kit)
    data = U.build_record(spec)
    sample = (SAMPLES / "TESTA.CCH").read_bytes()
    assert len(data) == 452
    assert data[398:] == sample[398:]
    assert data[8:64] == sample[8:64]
    assert data[387:395] == sample[387:395]
    assert U.parse_cch(data)["items"] == 3


@needs_samples
def test_the_sample_slot_and_armed_bytes_are_as_the_hackdoc_describes():
    # Slot words are non-zero for an occupied slot (CCHFORM.TXT 18-34: "any other non-zero value").
    sample = (SAMPLES / "TESTA.CCH").read_bytes()
    assert any(sample[8:64])
    assert sample[387:395] == bytes([0, 0, 1, 0, 6, 0, 2, 0])   # armed 1D6+2 (the wielded item)
    assert sample[171:179] == bytes(U.UNARMED)                    # unarmed 1D2 (both samples)


# -------------------------------------------------------- savegame (read only) ----

def _fighter_record(name="SAVEME", items=0, abilities_race=5):
    base = bytearray(398)
    base[96:96 + len(name)] = name.encode()
    base[88] = abilities_race
    base[89] = 2
    base[193] = items
    return bytes(base) + bytes(18 * items + 10 * U.ability_count(abilities_race, 2))


def _synthetic_save(records):
    data = bytearray(10285)
    data[31] = len(records)
    data[1037] = len(records)
    pos = U.SAVE_PARTY_START
    for rec in records:
        data[pos:pos + len(rec)] = rec
        pos += len(rec)
    return bytes(data)


def test_savegame_walks_synthetic_records_by_the_stride():
    save = _synthetic_save([_fighter_record("ONE", 2), _fighter_record("TWO", 0, abilities_race=0)])
    park = U.parse_savegame(save)
    assert [r["length"] for r in park["records"]] == [398 + 36, 398 + 10]
    assert park["party_end"] == U.SAVE_PARTY_START + 434 + 408
    assert park["party_size"] == 2


def test_savegame_round_trip_passes_on_synthetic_records():
    save = _synthetic_save([_fighter_record("ONE", 2)])
    assert all(ok for _off, ok, _note in U.savegame_round_trip(save))


def test_savegame_refuses_a_truncated_party():
    save = bytearray(_synthetic_save([_fighter_record("ONE", 2)]))
    save[31] = save[1037] = 3                    # claims three records; only one fits
    with pytest.raises(U.FormatError):
        U.parse_savegame(bytes(save[:1039 + 400]))


@needs_heirs
def test_heirs_savegame_header_and_party_walk():
    data = HEIRS_SAVE.read_bytes()
    park = U.parse_savegame(data)
    assert park["file_length"] == 10285
    assert park["header"]["party_size"] == 6 and park["party_size_1037"] == 6
    assert park["header"]["facing"] == 4 and park["header"]["current_module"] == 5
    assert park["header"]["dungeon_flag"] == 1
    # Initiation bytes read 0 / 255, which the hackdoc reads as "not initiated" (lines 140-154).
    assert park["header"]["initiation_1034"] == 255 and park["header"]["initiation_1031"] == 0
    assert [r["length"] for r in park["records"]] == [506, 516, 526, 480, 480, 480]
    assert park["party_end"] == 4027
    # Each record starts 96 bytes before its name (the stride check against the names).
    assert [r["offset"] + 96 for r in park["records"]] == [1135, 1641, 2157, 2683, 3163, 3643]


@needs_heirs
def test_heirs_records_decode_to_the_stride_rule_and_the_derived_fields():
    recs = U.parse_savegame(HEIRS_SAVE.read_bytes())["records"]
    names = [r["fields"]["name"] for r in recs]
    assert names == ["BARBARUS", "LADY ILLIS", "MALTIER", "NIVLOC", "CLARANA", "STRANILLA"]
    # Ability records: Dwarf/Gnome +3, Elf/Half-Elf/Halfling +1, Paladin/Ranger +1 (lines 257-259).
    assert [r["abilities"] for r in recs] == [0, 1, 2, 1, 1, 1]
    # Item-use indicator (CCHFORM.TXT 180-188): Fighter 8, Paladin 64, Ranger 64, Thief 4,
    # C/MU 2+1 = 3, Magic-User 1.
    assert [r["fields"]["item_use"] for r in recs] == [8, 64, 64, 4, 3, 1]
    # Warrior level (148): Fighter, Paladin, Ranger at 6 hold 6; Thief, C/MU, Magic-User hold 1.
    assert [r["fields"]["warrior"] for r in recs] == [6, 6, 6, 1, 1, 1]
    # Current level (137): the highest active class (C/MU shows its Magic-User level 5).
    assert [r["fields"]["cur_level"] for r in recs] == [6, 6, 6, 7, 5, 6]
    # Gender: LADY ILLIS, CLARANA and STRANILLA are 1 (Female).
    assert [r["fields"]["gender"] for r in recs] == [0, 1, 0, 0, 1, 1]
    # Items at 193 and the count of 10-byte abilities give the lengths above.
    assert [r["items"] for r in recs] == [6, 6, 6, 4, 4, 4]


@needs_heirs
def test_heirs_savegame_round_trip_is_identical_for_every_party_record():
    data = HEIRS_SAVE.read_bytes()
    rows = U.savegame_round_trip(data)
    assert rows and all(ok for _off, ok, _note in rows), [r for r in rows if not r[1]]
    recs = U.parse_savegame(data)["records"]
    for rec in recs:
        assert U.regenerate_record(rec["raw"]) == rec["raw"]


@needs_heirs
def test_heirs_names_recur_after_the_party_at_a_398_stride_and_only_four_fit():
    park = U.parse_savegame(HEIRS_SAVE.read_bytes())
    hits = park["tail_name_hits"]
    assert hits["BARBARUS"] == [8731]
    assert hits["LADY ILLIS"] == [9129] and hits["MALTIER"] == [9527] and hits["NIVLOC"] == [9925]
    assert "CLARANA" not in hits and "STRANILLA" not in hits      # past the 10,285-byte end


@needs_heirs
def test_savegame_cli_is_read_only_and_checks(tmp_path, capsys):
    before = hashlib.sha256(HEIRS_SAVE.read_bytes()).hexdigest()
    assert U.main(["savegame", str(HEIRS_SAVE), "--check"]) == 0
    out = capsys.readouterr().out
    assert "round trip: PASS" in out and "nothing is written" in out
    assert hashlib.sha256(HEIRS_SAVE.read_bytes()).hexdigest() == before


def test_savegame_cli_refuses_a_missing_file(tmp_path, capsys):
    assert U.main(["savegame", str(tmp_path / "missing.CSV")]) == 2


# ------------------------------------- T13.11: AC, base AC, movement, THAC0, damage ----
# Live result (original DOS FRUA, zero-item characters): the displayed AC does NOT follow
# byte 385. Displayed AC = 10 - DEX adjustment (hypothesis). Movement shows 12 regardless
# of byte 396. THAC0 and damage follow STR at the measured points. See the format note.

def _argv_specs(argv):
    args = U.build_arg_parser().parse_args(argv)
    return args, U.specs_from_args(args)


def test_default_record_bytes_are_pinned_before_the_t1311_edits():
    # Sha-256 of the 398-byte VBASE and of the --ac 7 character, taken from the generator
    # BEFORE the T13.11 edits. The default output must not move.
    _args, specs = _argv_specs(["--names", "VBASE"])
    rec = U.build_record(U.finalize(specs[0]))
    assert hashlib.sha256(rec).hexdigest() == (
        "19b84b4a018f6ae06c55e4d6801d6b98df3d69bf74c587ff2354b2f9f6a678de")
    assert rec[179] == 50 and rec[385] == 55 and rec[384] == 42 and rec[396] == 6
    _args, specs = _argv_specs(["--names", "ACONE", "--ac", "7"])
    rec = U.build_record(U.finalize(specs[0]))
    assert hashlib.sha256(rec).hexdigest() == (
        "2d4ba0977fa680c628b2f87ca4564e300a861e588b3e8ab1a860d3a36de10005")


def test_ac_option_still_writes_byte_385_as_before():
    _args, specs = _argv_specs(["--names", "ACW", "--ac", "7"])
    assert U.build_record(U.finalize(specs[0]))[385] == 65 - 7


def test_ac_option_prints_the_no_visible_effect_warning(tmp_path, capsys):
    out = tmp_path / "acw"
    assert U.main(["--out", str(out), "--names", "ACW", "--ac", "7", "--dry-run"]) == 0
    err = capsys.readouterr().err
    assert "WARNING: --ac 7 writes byte 385 (58) only" in err
    assert "NO visible effect on the displayed AC (T13.11" in err
    assert not out.exists()


def test_default_run_prints_no_option_warning(tmp_path, capsys):
    assert U.main(["--out", str(tmp_path / "d"), "--names", "DEF", "--dry-run"]) == 0
    assert "WARNING" not in capsys.readouterr().err


@pytest.mark.parametrize("dex, expect", [(10, 10), (13, 10), (16, 8), (18, 6),
                                         (15, None), (17, None), (3, None), (19, None)])
def test_predicted_shown_ac_uses_only_the_measured_dex_values(dex, expect):
    assert U.predicted_shown_ac(dex, 0) == expect


def test_predicted_shown_ac_refuses_to_guess_when_items_are_carried():
    assert U.predicted_shown_ac(18, 3) is None


def test_manifest_predicts_the_displayed_ac_from_dex_labelled_as_a_hypothesis(tmp_path):
    specs = [U.CharSpec(name=f"D{dex}", stats=(10, 10, 10, dex, 15, 10))
             for dex in (10, 13, 16, 18, 15)]
    results = U.make_party(specs, tmp_path / "dex", write=False)
    text = "\n".join(U.manifest_lines([(p.name, d, s) for p, d, s in results]))
    assert "AC shown 10  hypothesis (T13.11 fit): 10 - DEX adjustment 0 at DEX 10" in text
    assert "D13.CCH: AC shown 10  hypothesis (T13.11 fit)" in text
    assert "D16.CCH: AC shown 8  hypothesis (T13.11 fit)" in text
    assert "D18.CCH: AC shown 6  hypothesis (T13.11 fit)" in text
    assert "D15.CCH: AC shown not measured (DEX 15" in text
    assert "REFUTED: displayed AC = 65 - raw" in text
    assert "NO visible effect on the displayed AC (T13.11)" in text


def test_manifest_movement_thac0_and_damage_give_only_the_measured_points(tmp_path):
    specs = [U.CharSpec(name="STRA", stats=(18, 10, 10, 10, 15, 10)),
             U.CharSpec(name="STRB", stats=(12, 10, 10, 10, 15, 10))]
    results = U.make_party(specs, tmp_path / "str", write=False)
    text = "\n".join(U.manifest_lines([(p.name, d, s) for p, d, s in results]))
    assert "sheet shows 12 regardless of byte 396 (T13.11)" in text
    assert "STR 10 -> 18, STR 16 -> 18, STR 18 -> 17" in text
    assert "STR 10 -> 1D2, STR 16 -> 1D2+1, STR 18 -> 1D2+2" in text
    assert "at STR 18 (measured points only): THAC0 17, damage 1D2+2" in text
    assert "at STR 12 (measured points only): THAC0 not measured, damage not measured" in text


def test_base_ac_writes_byte_179_and_changes_no_other_byte():
    _args, specs = _argv_specs(["--names", "BASEN", "--base-ac", "5"])
    rec = U.build_record(U.finalize(specs[0]))
    default = U.build_record(U.finalize(U.CharSpec(name="BASEN")))
    assert rec[179] == 60 - 5 == 55
    assert rec[385] == default[385] == 55            # 385 is left as it was
    assert [i for i in range(len(rec)) if rec[i] != default[i]] == [179]
    assert U.parse_cch(rec)["base_ac"] == 5


@pytest.mark.parametrize("n", [-10, 10])
def test_base_ac_bounds_are_accepted(n):
    rec = U.build_record(U.finalize(U.CharSpec(name="EDGE", base_ac=n)))
    assert rec[179] == 60 - n


@pytest.mark.parametrize("n", [11, -11, 60])
def test_base_ac_out_of_range_is_refused(n, tmp_path, capsys):
    with pytest.raises(U.PartyError, match="base AC"):
        U.finalize(U.CharSpec(name="OUT", base_ac=n))
    out = tmp_path / "range"
    assert U.main(["--out", str(out), f"--base-ac={n}", "--names", "OUT", "--dry-run"]) == 2
    assert not out.exists()
    assert "must be -10..10" in capsys.readouterr().err


def test_base_ac_is_labelled_untested_in_help_manifest_and_warning(tmp_path, capsys):
    help_text = U.build_arg_parser().format_help()
    assert "--base-ac" in help_text and "UNTESTED" in help_text[help_text.index("--base-ac"):]
    assert "NO visible effect" in help_text and "COMPATIBILITY ONLY" in help_text
    results = U.make_party([U.CharSpec(name="BASEM", base_ac=5)], tmp_path / "bm", write=False)
    text = "\n".join(U.manifest_lines([(p.name, d, s) for p, d, s in results]))
    assert "UNTESTED --base-ac 5: byte 179 = 55" in text and "NOT measured" in text
    assert U.main(["--out", str(tmp_path / "bw"), "--names", "BW", "--base-ac", "5",
                   "--dry-run"]) == 0
    assert "WARNING: --base-ac 5 is UNTESTED" in capsys.readouterr().err
