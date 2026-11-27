#!/usr/bin/env python3
"""Generate ready-made party characters (.CCH) for ORIGINAL DOS Unlimited Adventures.

    python -I tools/ua_make_party.py --out data/work/ua-party --count 3 --level 4
    python -I tools/ua_make_party.py savegame data/work/SAVGAMA.CSV [--check]

Writes `<NAME>.CCH` files in the layout the DOS game itself writes when you
Create Character and answer SAVE <NAME>? YES. Evidence and per-field labels are
in docs/ua-character-format.md; the usage and the live checklist are in
docs/ua-make-party.md. The field offsets were cross-checked against the hackdocs
(CCHFORM.TXT, SAVGAM.TXT in D:\\Modding\\GoldBoxEditor\\hackdocs); the line numbers
are cited next to each field in the format note.

EVERY CLAIM THIS TOOL MAKES ABOUT A FILE IS 'unverified-in-game' until the
original game loads it (Add Character). The manifest it prints says so.

Scope, stated plainly:
  * Characters only, written with `make_party`. The `savegame` subcommand only
    READS a SAVGAMx.CSV (header, party walk, field codec round trip); it never
    writes a save. Building a save is not established (see the doc).
  * Single-class characters only, from the faithful class table (0..7). Knight (1)
    and Monk (7) are "Not Used" in CCHFORM.TXT and are refused.
  * Races and classes that need special-ability records (Dwarf, Gnome, Elf,
    Half-Elf, Halfling, Paladin, Ranger: CCHFORM.TXT lines 257-259) are REFUSED:
    the 10-byte record codes are not in the hackdocs, and a file without them has
    the wrong length. Human Cleric/Fighter/Magic-User/Thief are generated.
  * Male and female (CCHFORM.TXT line 86; the female byte is seen in the savegame).

Layout, in short (398-byte base record + 18 bytes per inventory item):
    88 race, 89 class, 82 age, 92 gender, 93 alignment, 94 status, 96 name,
    112+2i / 113+2i ability i (raw / modified), 129 max HP, 137 current level,
    157+class level row, 148 warrior level, 68 XP (long, little-endian),
    76 platinum (word, little-endian), 382 active, 384 THAC0 raw (= 60 - THAC0),
    385 AC raw (= 65 - --ac; T13.11: NO visible effect on the displayed AC),
    179 base AC raw (= 60 - --base-ac; UNTESTED option, the candidate control),
    395 current HP, 396 movement (T13.11: the sheet shows 12 regardless),
    193 inventory item count, 184 HP as rolled.
The displayed AC (T13.11, zero-item characters) is a HYPOTHESIS: 10 - DEX adjustment
(DEX 10, 13, 16, 18 measured), not the raw byte 385. See the manifest and the format note.
Retail installs are never written to; --out must not sit inside one.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "data" / "work" / "ua-party"

# Retail installs. Read-only reference: nothing is ever written under these.
RETAIL_ROOTS = (
    r"G:\Games\Unlimited Adventures",
    r"G:\Games\Pool of Radiance",
)

RECORD_BASE = 398          # CCHFORM.TXT line 254
ITEM_SIZE = 18             # CCHFORM.TXT line 254 (also ITEM.TXT: 18-byte records)
ABILITY_SIZE = 10          # CCHFORM.TXT lines 261-271
MAX_COUNT = 6
MAX_NAME = 8
UNVERIFIED = "unverified-in-game"

# ---- field offsets (CCHFORM.TXT line numbers in the comments) ----
OFF_SLOTS = 8              # 8..63: item-slot flags (line 18-34); copied from a kit
SLOTS_END = 64
OFF_XP = 68                # long LE (line 36); samples 15000
OFF_XP_DRAIN = 72          # long, XP before draining (line 37); samples 0
OFF_PLAT = 76              # word LE (line 38); samples 100
OFF_AGE = 82               # word (line 41); samples: byte 82 = 29/28, byte 83 = 0
OFF_ENCUMBER = 86          # word LE, coins (line 43); samples 675; reset by UA
OFF_RACE = 88              # line 46
OFF_CLASS = 89             # line 53
OFF_GENDER = 92            # line 85
OFF_ALIGN = 93             # line 87
OFF_STATUS = 94            # line 90; 0 = Okay
OFF_NAME = 96              # 15 chars + NUL (line 103)
OFF_STAT = 112             # 6 pairs (lines 105-110): raw at 112+2i, modified at 113+2i
OFF_MAX_HP = 129           # line 118
OFF_THAC0_BASE = 127       # 60 - base THAC0 (line 113); reset by UA
OFF_CURE = 128             # line 114
OFF_SIZE = 130             # line 119; 1 = small
OFF_SAVES = 131            # 131..135 (lines 129-133)
OFF_MOVE_BASE = 136        # line 134
OFF_CUR_LEVEL = 137        # line 135
OFF_WARRIOR = 148          # line 148
OFF_LEVEL = 157            # current level row: 157 + class (lines 159-165)
OFF_UNARMED = 171          # 171..178 (lines 173-176): attacks, dice, die, bonus
OFF_BASE_AC = 179          # 60 - base AC (line 177); not reset by UA
OFF_ITEM_USE = 183         # line 180
OFF_HP_ROLLED = 184        # line 196
OFF_ICON = 188             # line 198
OFF_MARCH = 189            # line 199
OFF_FLAGS1 = 191           # line 203
OFF_FLAGS2 = 192           # line 212
OFF_ITEM_COUNT = 193       # line 220
OFF_HANDS = 194            # line 221
OFF_ALIVE = 382            # line 240 (Active flag)
OFF_THAC0 = 384            # 60 - adjusted THAC0 (line 243)
OFF_AC = 385               # line 244: "60 - AC" in the hackdoc; see AC_RAW_BASE
OFF_ARMED = 387            # 387..394 (line 246): armed repeat of 171..178
OFF_HP = 395               # current HP (line 247)
OFF_MOVE = 396             # adjusted movement (line 248)
OFF_SPELL_HEAD_SAFE = 4    # 4..7 special-ability flags (line 14); zero without abilities

THAC0_RAW_BASE = 60        # CCHFORM.TXT lines 113, 243
AC_RAW_BASE = 65           # byte 385 = 65 - --ac (the samples' value; hackdoc says 60 - AC).
                           # T13.11: byte 385 has NO visible effect on the displayed AC.

# ---- T13.11 (live, original DOS FRUA, zero-item characters, read off the sheets) ----
# HYPOTHESIS fitted to the measured points: displayed AC = 10 - DEX adjustment - item armour.
# The DEX values are the only ones measured; 16 and 18 come from the AD&D 1e table from
# memory and match the two measured points. Any other DEX is 'not measured'.
DEX_AC_ADJ_MEASURED = {10: 0, 13: 0, 16: 2, 18: 4}
# Sheet values, measured at these STR points only (T13.11, and v2 for STR 16).
STR_THAC0_MEASURED = {10: 18, 16: 18, 18: 17}
STR_DAMAGE_MEASURED = {10: "1D2", 16: "1D2+1", 18: "1D2+2"}
BASE_AC_RANGE = (-10, 10)  # --base-ac: an AD&D base AC; 10 is the unarmoured base

# Race and class tables (CCHFORM.TXT lines 46-69).
RACES = ("Elf", "HalfElf", "Dwarf", "Gnome", "Halfling", "Human")   # 0..5; 6 = Monster (not generated)
CLASSES = ("Cleric", "Knight", "Fighter", "Paladin", "Ranger",
           "Magic-User", "Thief", "Monk")                           # 0..7 (single class)
CLASS_NOT_USED = {1: "Knight", 7: "Monk"}                           # lines 54 and 60
_LAW = {"L": 0, "N": 1, "C": 2}
_GOOD = {"G": 0, "N": 1, "E": 2}
ALIGN_NAMES = tuple(a + b for a in "LNC" for b in "GNE")            # LG=0 ... CE=8 (lines 87-89)

# Special-ability records a race or class needs (CCHFORM.TXT lines 257-259).
_RACE_ABILITIES = {0: 1, 1: 1, 2: 3, 3: 3, 4: 1}   # Elf, Half-Elf, Dwarf, Gnome, Halfling
_CLASS_ABILITIES = {3: 1, 4: 1}                      # Paladin, Ranger

# Item-use indicator by single class (CCHFORM.TXT lines 180-188). Savegame: Fighter 8,
# Paladin 64, Ranger 64, Thief 4, Magic-User 1; the multi-class C/MU record holds 3 = 2 + 1.
ITEM_USE_BY_CLASS = {0: 2, 2: 8, 3: 64, 4: 64, 5: 1, 6: 4}

# Classes whose warrior level (148) equals their level. Savegame: Fighter, Paladin and
# Ranger at level 6 hold 6; Thief (7), Magic-User (6) and C/MU hold 1.
WARRIOR_CLASSES = (2, 3, 4)

BASE_AC = 10               # the unarmoured base; both samples hold 179 = 50 = 60 - 10
BASE_MOVE = 12             # 136 in every game-written record (samples and savegame)
ICON_DEFAULT = 0           # the manifest: "icon (default in both)"; byte 188 = 0 in both
MARCH_NOT_STARTED = 8      # line 199: 8 = has not begun adventuring
UNARMED = (2, 0, 1, 0, 2, 0, 0, 0)    # 171..178 in both samples and in all six savegame records
HANDS_FULL_WITH_KIT = 2    # 194 in both samples (three items)

# Fighter level-4 save row (131..135) from both samples. Only the Fighter row has a
# sample; other classes are NOT verified (the savegame holds different values).
SAVES_FIGHTER_L4 = (13, 14, 15, 16, 16)

# Constants observed in every game-written Human Fighter sample with no field meaning
# claimed beyond the hackdoc name. Written so the record matches the original's shape.
NOT_KNOWN_CONSTANTS = {
    OFF_CURE: 0,                       # cure disease: 0 for a Fighter (line 114)
    OFF_STATUS: 0,                     # 0 = Okay (line 90)
    OFF_ICON: ICON_DEFAULT,
    OFF_MARCH: MARCH_NOT_STARTED,
    OFF_FLAGS1: 0x02,                  # bit 2 = Mammal (line 203); human, see the doc
    OFF_FLAGS2: 0x02,                  # bit 2 = May be Held or Charmed (line 212)
    OFF_SIZE: 1,                       # 1 = small combat icon (line 120)
    OFF_MOVE_BASE: BASE_MOVE,
    OFF_ALIVE: 1,                      # Active flag (line 240)
}
for _i, _v in enumerate(SAVES_FIGHTER_L4):
    NOT_KNOWN_CONSTANTS[OFF_SAVES + _i] = _v
for _i, _v in enumerate(UNARMED):
    NOT_KNOWN_CONSTANTS[OFF_UNARMED + _i] = _v
NOT_KNOWN_CONSTANTS[386] = 0x34    # 386: hackdoc says 48, both samples say 52 (CONFLICT, see doc)

DEFAULT_STATS = (16, 16, 13, 18, 15, 14)   # the Human Fighter sample's spread (TESTA)


class PartyError(ValueError):
    """Bad input or a refused write. The message is shown to the user."""


class FormatError(ValueError):
    """A .CCH or savegame byte string that does not fit the layout."""


@dataclass(frozen=True)
class Kit:
    """Inventory block copied verbatim from a game-written .CCH (verified bytes)."""
    items: bytes          # count * 18 bytes, starting at 398
    count: int
    slots: bytes          # bytes 8..63 as the game wrote them (item-slot flags)
    encumber: bytes       # bytes 86..87 as the game wrote them
    armed: bytes          # bytes 387..394 as the game wrote them


@dataclass
class CharSpec:
    name: str
    race: int = 5
    cls: int = 2
    level: int = 4
    stats: tuple = DEFAULT_STATS
    age: int = 25
    gender: int = 0
    align: int = 0                 # linear 0..8 (LG = 0)
    hp: int = 0                    # 0 -> default_hp(level)
    thac0: int = 0                 # adjusted THAC0; 0 -> default_thac0(level)
    ac: int = 10                   # byte 385 = 65 - ac; NO visible effect (T13.11)
    move: int = 6
    xp: int = 15000
    plat: int = 100
    kit: Optional[Kit] = None
    base_ac: int = BASE_AC         # UNTESTED: byte 179 = 60 - base_ac; default 10 -> 50


# ---------------------------------------------------------------- defaults ----

def default_hp(level: int) -> int:
    """UNVERIFIED default. No hackdoc formula. The Fighter L4 samples had 37 and 27."""
    return min(255, 8 * level)


def default_thac0(level: int) -> int:
    """UNVERIFIED beyond level 4. Matches both Fighter L4 samples (base THAC0 18).

    No table in the hackdocs. The savegame's level-6 Fighter has base THAC0 16
    (127 = 44), so this formula is not the original's progression.
    """
    return max(1, 22 - level)


def con_hp_bonus(con: int) -> int:
    """HYPOTHESIS: hit points per level from CON (fits 6 of 7 game-written records).

    Sample and savegame data: CON 14 -> 0, 15 -> +1, 16 -> +2, 17 -> +3, 18 -> +4 per
    level. The Ranger at CON 17 is the exception (3.5 per level). Used only to write the
    'HP as rolled' byte 184 = max HP - level x bonus.
    """
    return max(0, con - 14)


def ability_count(race: int, cls: int) -> int:
    """Special-ability records a race and class add to the file (CCHFORM.TXT 257-259)."""
    return _RACE_ABILITIES.get(race, 0) + _CLASS_ABILITIES.get(cls, 0)


def record_length(base: bytes) -> int:
    """Length of one party record from its 398-byte base (items at 193, abilities by race/class)."""
    return RECORD_BASE + ITEM_SIZE * base[OFF_ITEM_COUNT] + ABILITY_SIZE * ability_count(
        base[OFF_RACE], base[OFF_CLASS])


# -------------------------------------------------------------- validation ----

def _name_key(value: str, names: Sequence[str]) -> int:
    lowered = {n.lower(): i for i, n in enumerate(names)}
    key = value.strip().lower()
    if key in lowered:
        return lowered[key]
    if key.isdigit() and int(key) < len(names):
        return int(key)
    raise PartyError(f"unknown value {value!r}; choose one of {', '.join(names)}")


def parse_race(value) -> int:
    if isinstance(value, int):
        if 0 <= value < len(RACES):
            return value
        raise PartyError(f"race index {value} out of range 0..{len(RACES) - 1} "
                         "(6 = Monster is not a generated character)")
    aliases = {"half-elf": "halfelf", "half elf": "halfelf"}
    return _name_key(aliases.get(str(value).strip().lower(), str(value)), RACES)


def parse_class(value) -> int:
    if isinstance(value, int):
        if 0 <= value < len(CLASSES):
            return value
        raise PartyError(
            f"class index {value} out of range 0..{len(CLASSES) - 1} "
            "(dual/multi-class 8..16 are not generated)")
    aliases = {"mu": "magic-user", "magic user": "magic-user", "magicuser": "magic-user"}
    return _name_key(aliases.get(str(value).strip().lower(), str(value)), CLASSES)


def parse_align(value) -> int:
    if isinstance(value, int):
        if 0 <= value <= 8:
            return value
        raise PartyError(f"alignment index {value} out of range 0..8")
    key = str(value).strip().upper()
    if key not in ALIGN_NAMES:
        raise PartyError(f"alignment {value!r}: use two letters, law then good: "
                         f"{' '.join(ALIGN_NAMES)}")
    return _LAW[key[0]] * 3 + _GOOD[key[1]]


def parse_gender(value) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        if value in (0, 1):
            return value
        raise PartyError("gender must be male (0) or female (1)")
    key = str(value).strip().lower()
    if key in ("male", "0"):
        return 0
    if key in ("female", "1"):
        return 1
    raise PartyError(f"gender {value!r}: use male or female")


def check_name(name: str) -> str:
    text = name.strip().upper()
    if not (1 <= len(text) <= MAX_NAME):
        raise PartyError(f"name {name!r}: 1 to {MAX_NAME} characters (the file is <NAME>.CCH)")
    if not all(c.isascii() and (c.isalnum()) for c in text):
        raise PartyError(f"name {name!r}: letters and digits only (it becomes the file name)")
    return text


def check_stats(stats: Sequence[int]) -> tuple:
    if len(stats) != 6:
        raise PartyError("stats need six values: STR INT WIS DEX CON CHA")
    for label, v in zip(("STR", "INT", "WIS", "DEX", "CON", "CHA"), stats):
        if not (3 <= int(v) <= 18):
            raise PartyError(f"{label} {v}: must be 3..18")
    return tuple(int(v) for v in stats)


def check_range(label: str, value: int, lo: int, hi: int) -> int:
    if not (lo <= int(value) <= hi):
        raise PartyError(f"{label} {value}: must be {lo}..{hi}")
    return int(value)


def finalize(spec: CharSpec) -> CharSpec:
    """Validate and fill defaults. Returns a new spec; raises PartyError."""
    name = check_name(spec.name)
    race = parse_race(spec.race)
    cls = parse_class(spec.cls)
    if cls in CLASS_NOT_USED:
        raise PartyError(f"class {CLASS_NOT_USED[cls]} is 'Not Used' in CCHFORM.TXT "
                         "(lines 54 and 60); not generated")
    need = ability_count(race, cls)
    if need:
        raise PartyError(
            f"{RACES[race]} {CLASSES[cls]} needs {need} special-ability record(s) of "
            f"{ABILITY_SIZE} bytes (CCHFORM.TXT lines 257-259). The codes are only partly "
            "known (SPECAB.TXT; the savegame shows Elf 95, Half-Elf 18, Paladin 8, Ranger 105), "
            "and the full default set and the item/ability order are not established, so this "
            "tool refuses rather than write a file of the wrong length. Use a Human Cleric, "
            "Fighter, Magic-User or Thief.")
    level = check_range("level", spec.level, 1, 20)
    stats = check_stats(spec.stats)
    age = check_range("age", spec.age, 15, 255)
    hp = spec.hp or default_hp(level)
    hp = check_range("HP", hp, 1, 255)
    rolled = hp - level * con_hp_bonus(stats[4])
    if rolled < 1:
        raise PartyError(f"HP {hp} at level {level} with CON {stats[4]}: the HP-as-rolled "
                         f"byte (184) would be {rolled}; raise --hp or lower the level")
    thac0 = spec.thac0 or default_thac0(level)
    thac0 = check_range("THAC0", thac0, 0, 60)
    ac = check_range("AC", spec.ac, -10, 20)
    base_ac = check_range("base AC (--base-ac)", spec.base_ac, *BASE_AC_RANGE)
    move = check_range("movement", spec.move, 0, 255)
    xp = check_range("XP", spec.xp, 0, 2**31 - 1)
    plat = check_range("platinum", spec.plat, 0, 65535)
    align = spec.align if isinstance(spec.align, int) else parse_align(spec.align)
    check_range("alignment", align, 0, 8)
    return CharSpec(name=name, race=race, cls=cls, level=level, stats=stats, age=age,
                    gender=parse_gender(spec.gender), align=align, hp=hp, thac0=thac0,
                    ac=ac, move=move, xp=xp, plat=plat, kit=spec.kit, base_ac=base_ac)


# ------------------------------------------------------------- build/parse ----

def expected_length(count: int, abilities: int = 0) -> int:
    return RECORD_BASE + ITEM_SIZE * count + ABILITY_SIZE * abilities


def build_record(spec: CharSpec) -> bytes:
    """Return the .CCH bytes for one validated spec (use finalize() first)."""
    kit = spec.kit
    items = kit.items if kit else b""
    count = kit.count if kit else 0
    rec = bytearray(RECORD_BASE + len(items))
    for pos, value in NOT_KNOWN_CONSTANTS.items():
        rec[pos] = value
    if kit:
        rec[OFF_SLOTS:SLOTS_END] = kit.slots
        rec[OFF_ENCUMBER:OFF_ENCUMBER + 2] = kit.encumber
        rec[OFF_ARMED:OFF_ARMED + 8] = kit.armed
        rec[OFF_HANDS] = HANDS_FULL_WITH_KIT
    rec[OFF_AGE] = spec.age
    rec[OFF_XP:OFF_XP + 4] = spec.xp.to_bytes(4, "little")
    rec[OFF_XP_DRAIN:OFF_XP_DRAIN + 4] = b"\0\0\0\0"      # samples: 0 before draining
    rec[OFF_PLAT:OFF_PLAT + 2] = spec.plat.to_bytes(2, "little")
    rec[OFF_RACE] = spec.race
    rec[OFF_CLASS] = spec.cls
    rec[OFF_GENDER] = spec.gender
    rec[OFF_ALIGN] = spec.align
    name = spec.name.encode("ascii")
    rec[OFF_NAME:OFF_NAME + len(name)] = name          # rest of the 16-byte field stays 0
    for i, score in enumerate(spec.stats):
        rec[OFF_STAT + 2 * i] = score                  # raw
        rec[OFF_STAT + 2 * i + 1] = score              # modified, equal at creation
    rec[OFF_MAX_HP] = spec.hp
    rec[OFF_THAC0_BASE] = THAC0_RAW_BASE - default_thac0(spec.level)   # base THAC0 (127)
    rec[OFF_CUR_LEVEL] = spec.level                    # 137: current level (not a constant)
    rec[OFF_LEVEL + spec.cls] = spec.level             # the class's own level row
    rec[OFF_WARRIOR] = spec.level if spec.cls in WARRIOR_CLASSES else 1
    rec[OFF_BASE_AC] = THAC0_RAW_BASE - spec.base_ac   # 179 = 60 - base AC (line 177); UNTESTED as control
    rec[OFF_ITEM_USE] = ITEM_USE_BY_CLASS[spec.cls]    # 183 by class (hackdoc 180-188)
    rec[OFF_HP_ROLLED] = spec.hp - spec.level * con_hp_bonus(spec.stats[4])   # 184 (hypothesis)
    rec[OFF_ALIVE] = 1
    rec[OFF_THAC0] = THAC0_RAW_BASE - spec.thac0
    rec[OFF_AC] = (AC_RAW_BASE - spec.ac) & 0xFF
    rec[OFF_HP] = spec.hp
    rec[OFF_MOVE] = spec.move
    rec[OFF_ITEM_COUNT] = count
    rec[RECORD_BASE:] = items
    return bytes(rec)


def decode_base(base: bytes) -> dict:
    """Decode the 398-byte base record (no length check). Used by parse_cch and savegame."""
    cls = base[OFF_CLASS]
    name = base[OFF_NAME:OFF_NAME + 16].split(b"\0", 1)[0].decode("ascii", "replace")
    return {
        "name": name,
        "race": base[OFF_RACE],
        "class": cls,
        "gender": base[OFF_GENDER],
        "align": base[OFF_ALIGN],
        "status": base[OFF_STATUS],
        "age": base[OFF_AGE],
        "level": base[OFF_LEVEL + cls] if cls <= 7 else None,
        "cur_level": base[OFF_CUR_LEVEL],
        "warrior": base[OFF_WARRIOR],
        "xp": int.from_bytes(base[OFF_XP:OFF_XP + 4], "little"),
        "plat": int.from_bytes(base[OFF_PLAT:OFF_PLAT + 2], "little"),
        "stats": tuple(base[OFF_STAT + 2 * i] for i in range(6)),
        "stats_current": tuple(base[OFF_STAT + 2 * i + 1] for i in range(6)),
        "max_hp": base[OFF_MAX_HP],
        "hp_rolled": base[OFF_HP_ROLLED],
        "hp": base[OFF_HP],
        "thac0": THAC0_RAW_BASE - base[OFF_THAC0],
        "thac0_base": THAC0_RAW_BASE - base[OFF_THAC0_BASE],
        # "ac" is the byte-385 reading (65 - raw). T13.11: NOT the displayed AC.
        "ac": AC_RAW_BASE - base[OFF_AC],
        "ac_raw": base[OFF_AC],
        "base_ac": THAC0_RAW_BASE - base[OFF_BASE_AC],   # byte 179 reading (60 - raw), UNTESTED
        "move": base[OFF_MOVE],
        "move_base": base[OFF_MOVE_BASE],
        "alive": base[OFF_ALIVE],
        "item_use": base[OFF_ITEM_USE],
        "items": base[OFF_ITEM_COUNT],
        "abilities": ability_count(base[OFF_RACE], cls),
    }


def parse_cch(data: bytes) -> dict:
    """Read a .CCH with the same layout build_record writes. Raises FormatError."""
    if len(data) < RECORD_BASE:
        raise FormatError(f"{len(data)} bytes: shorter than the {RECORD_BASE}-byte base record")
    count = data[OFF_ITEM_COUNT]
    abilities = ability_count(data[OFF_RACE], data[OFF_CLASS])
    if len(data) != expected_length(count, abilities):
        raise FormatError(f"{len(data)} bytes, but {count} item(s) and {abilities} special "
                          f"ability record(s) say {expected_length(count, abilities)}")
    return decode_base(data[:RECORD_BASE])


def load_kit(path: Path) -> Kit:
    """Read a game-written .CCH and keep its inventory block (read only)."""
    data = Path(path).read_bytes()
    info = parse_cch(data)
    count = info["items"]
    if count == 0:
        raise PartyError(f"{path}: the sample has no inventory items to copy")
    if info["abilities"]:
        raise PartyError(f"{path}: the sample has special-ability records; the order of "
                         "items and abilities in the file is not established, so no kit is copied")
    return Kit(items=data[RECORD_BASE:RECORD_BASE + ITEM_SIZE * count], count=count,
               slots=data[OFF_SLOTS:SLOTS_END], encumber=data[OFF_ENCUMBER:OFF_ENCUMBER + 2],
               armed=data[OFF_ARMED:OFF_ARMED + 8])


# ------------------------------------------------------------ output paths ----

def _norm(path) -> str:
    return os.path.normcase(os.path.realpath(os.path.abspath(str(path))))


def check_out_dir(out: Path) -> Path:
    """Refuse a destination inside a retail install. Returns the resolved path."""
    target = _norm(out)
    for root in RETAIL_ROOTS:
        base = _norm(root)
        if target == base or target.startswith(base + os.sep):
            raise PartyError(f"refusing to write inside the retail install {root}")
    return Path(os.path.abspath(str(out)))


def plan_files(spec_list: Sequence[CharSpec], out: Path) -> list:
    names = [s.name for s in spec_list]
    if len(set(names)) != len(names):
        raise PartyError("duplicate names in the party")
    return [out / f"{n}.CCH" for n in names]


# ---------------------------------------------------------------- manifest ----

def predicted_shown_ac(dex: int, items: int) -> Optional[int]:
    """HYPOTHESIS (T13.11 fit) for the displayed AC. None = not measured: no guess is made.

    Only zero-item characters at a measured DEX get a number; item armour is not measured.
    """
    if items or dex not in DEX_AC_ADJ_MEASURED:
        return None
    return BASE_AC - DEX_AC_ADJ_MEASURED[dex]


def _sheet_points(table: dict, stat: int) -> str:
    return f"{table[stat]}" if stat in table else "not measured"


def _notes_lines() -> list:
    return [
        "Predictions for the SHEET (View Character), not the file bytes. Source: T13.11 live",
        "run in the original DOS FRUA, zero-item characters (v2 for STR 16). Measured points only.",
        "  AC shown: hypothesis (T13.11 fit) = 10 - DEX adjustment - item armour.",
        "    DEX 10 -> 0, 13 -> 0, 16 -> 2, 18 -> 4 (measured; 16 and 18 match the AD&D 1e",
        "    values recalled from memory, which the two measured points confirm).",
        "    Byte 385 has NO visible effect on AC: raw 55 and raw 50 both show 10 at DEX 10.",
        "    REFUTED: displayed AC = 65 - raw and displayed AC = 60 - raw.",
        "  Movement: sheet shows 12 regardless of byte 396 (T13.11).",
        "  THAC0, measured STR points only: STR 10 -> 18, STR 16 -> 18, STR 18 -> 17.",
        "    The default level-4 character writes byte 384 = 42 (THAC0 18); the STR 18 sheet still shows 17.",
        "  Damage, measured STR points only: STR 10 -> 1D2, STR 16 -> 1D2+1, STR 18 -> 1D2+2.",
        "  UNTESTED: byte 179 (--base-ac) as the AC control; byte 396 in the dungeon.",
    ]


def _character_lines(fname: str, spec: CharSpec) -> list:
    dex, strength = spec.stats[3], spec.stats[0]
    items = spec.kit.count if spec.kit else 0
    shown = predicted_shown_ac(dex, items)
    if items:
        ac_txt = "not predicted (kit present; item armour not measured)"
    elif shown is None:
        ac_txt = f"not measured (DEX {dex}; the hypothesis covers DEX 10, 13, 16 and 18)"
    else:
        ac_txt = (f"{shown}  hypothesis (T13.11 fit): 10 - DEX adjustment "
                  f"{DEX_AC_ADJ_MEASURED[dex]} at DEX {dex}, zero items")
    if spec.base_ac == BASE_AC:
        base_txt = (f"byte 179 = {THAC0_RAW_BASE - spec.base_ac} (base AC {spec.base_ac}, default; "
                    "not tested as a control)")
    else:
        base_txt = (f"UNTESTED --base-ac {spec.base_ac}: byte 179 = "
                    f"{THAC0_RAW_BASE - spec.base_ac}. If 179 is the control, the sheet would show "
                    f"AC {spec.base_ac} at DEX 10 with no items. NOT measured.")
    return [
        f"  {fname}: AC shown {ac_txt}",
        f"    byte 385 = {(AC_RAW_BASE - spec.ac) & 0xFF} (65 - --ac {spec.ac}): "
        "NO visible effect on the displayed AC (T13.11)",
        f"    {base_txt}",
        f"    movement: sheet shows 12 regardless of byte 396 (T13.11); file byte 396 = {spec.move}",
        f"    at STR {strength} (measured points only): THAC0 {_sheet_points(STR_THAC0_MEASURED, strength)}, "
        f"damage {_sheet_points(STR_DAMAGE_MEASURED, strength)}",
    ]


def manifest_lines(entries: Sequence[tuple]) -> list:
    """entries: (filename, data, spec). Returns human text lines."""
    lines = [
        "UA party (DOS .CCH) generated by tools/ua_make_party.py",
        f"Label: {UNVERIFIED} (no file here has been loaded by the original game)",
        "",
        f"{'file':<12} {'bytes':>6}  {'sha256':<64}  name     race      class       "
        f"lvl  align  str int wis dex con cha  hp  thac0 ac(hyp) move396  xp",
    ]
    for fname, data, spec in entries:
        digest = hashlib.sha256(data).hexdigest()
        items = spec.kit.count if spec.kit else 0
        shown = predicted_shown_ac(spec.stats[3], items)
        ac_txt = "n/m" if shown is None else str(shown)
        lines.append(
            f"{fname:<12} {len(data):>6}  {digest}  {spec.name:<8} "
            f"{RACES[spec.race]:<9} {CLASSES[spec.cls]:<11} {spec.level:>3}  "
            f"{ALIGN_NAMES[spec.align]:<5}  "
            + " ".join(f"{s:>3}" for s in spec.stats)
            + f"  {spec.hp:>3} {spec.thac0:>5} {ac_txt:>7} {spec.move:>7} {spec.xp:>6}")
    lines.append("")
    lines.extend(_notes_lines())
    lines.append("")
    lines.append("Per character (n/m or 'not measured' means no guess is made):")
    for fname, _data, spec in entries:
        lines.extend(_character_lines(fname, spec))
    return lines


# --------------------------------------------------------------- top level ----

def make_party(specs: Sequence[CharSpec], out: Path, write: bool = True) -> list:
    """Validate, check the destination, and (optionally) write new files only.

    Returns a list of (path, bytes, spec). Writes nothing when any check fails.
    """
    if not (1 <= len(specs) <= MAX_COUNT):
        raise PartyError(f"count must be 1..{MAX_COUNT}")
    final = [finalize(s) for s in specs]
    out = check_out_dir(out)
    if out.exists() and not out.is_dir():
        raise PartyError(f"{out} exists and is not a folder")
    paths = plan_files(final, out)
    manifest = out / "MANIFEST.txt"
    clashes = [p for p in paths + [manifest] if p.exists()]
    if clashes:
        raise PartyError("refusing to overwrite: " + ", ".join(str(p) for p in clashes))
    results = []
    for path, spec in zip(paths, final):
        data = build_record(spec)
        check = parse_cch(data)
        if check["name"] != spec.name or check["race"] != spec.race or check["class"] != spec.cls:
            raise PartyError(f"internal round-trip failure for {spec.name}")
        results.append((path, data, spec))
    if not write:
        return results
    out.mkdir(parents=True, exist_ok=True)
    written = []
    try:
        for path, data, _spec in results:
            with open(path, "xb") as fh:           # exclusive create: never overwrite
                fh.write(data)
            written.append(path)
        text = "\n".join(manifest_lines([(p.name, d, s) for p, d, s in results])) + "\n"
        with open(manifest, "x", encoding="utf-8") as fh:
            fh.write(text)
    except FileExistsError as exc:
        for path in written:                       # undo our own partial output
            path.unlink(missing_ok=True)
        raise PartyError(f"a file appeared during the write: {exc}") from exc
    return results


# ------------------------------------------------------------- savegame read ----
# SAVGAM.TXT (hackdocs): the header offsets and the party block. Read only.

SAVE_PARTY_START = 1039    # SAVGAM.TXT line 161: "Char 1 Start ... CCH records for party"
SAVE_NAME_TO_BASE = 96     # the name field's offset inside a CCH record

SAVE_HEADER = (            # (label, offset, SAVGAM.TXT line)
    ("facing", 16, 32),
    ("game_speed", 17, 36),
    ("current_module", 18, 37),
    ("initiated", 21, 42),
    ("party_size", 31, 58),
    ("dungeon_flag", 33, 62),
    ("overland_flag_35", 35, 66),
    ("party_column_dungeon", 66, 93),
    ("party_row_dungeon", 67, 94),
    ("initiation_133", 133, 107),
    ("party_column", 1024, 128),
    ("party_row", 1025, 129),
    ("facing_1026", 1026, 130),
    ("overland_1029", 1029, 135),
    ("initiation_1031", 1031, 140),
    ("initiation_1033", 1033, 145),
    ("initiation_1034", 1034, 148),
    ("initiation_1035", 1035, 151),
    ("initiation_1036", 1036, 154),
    ("party_size_1037", 1037, 157),
)

# Fields of a party record that this tool encodes from decoded values. Every other
# byte is carried through from the source unchanged and is NOT decoded.
CLAIMED_OFFSETS = (
    68, 69, 70, 71,                      # XP (long LE)
    76, 77,                              # platinum (word LE)
    82,                                  # age
    88, 89, 92, 93, 94,                  # race, class, gender, alignment, status
    *range(96, 112),                     # name
    *range(112, 124),                    # six stat pairs
    129, 137, 382, 384, 385, 395, 396,   # max HP, cur level, active, THAC0, AC, HP, move
    193,                                 # item count
)


def savegame_header(data: bytes) -> dict:
    """Read the SAVGAM.TXT header fields that the file defines. Raises FormatError."""
    if len(data) < SAVE_PARTY_START:
        raise FormatError(f"{len(data)} bytes: shorter than the {SAVE_PARTY_START}-byte header")
    return {label: data[off] for label, off, _line in SAVE_HEADER}


def encode_claimed(out: bytearray, fields: dict) -> None:
    """Write the CLAIMED fields of one base record from decoded values (the codec)."""
    out[OFF_AGE] = fields["age"]
    out[OFF_XP:OFF_XP + 4] = fields["xp"].to_bytes(4, "little")
    out[OFF_PLAT:OFF_PLAT + 2] = fields["plat"].to_bytes(2, "little")
    out[OFF_RACE] = fields["race"]
    out[OFF_CLASS] = fields["class"]
    out[OFF_GENDER] = fields["gender"]
    out[OFF_ALIGN] = fields["align"]
    out[OFF_STATUS] = fields["status"]
    out[OFF_NAME:OFF_NAME + 16] = fields["name"].encode("ascii", "replace")[:16].ljust(16, b"\0")
    for i in range(6):
        out[OFF_STAT + 2 * i] = fields["stats"][i]
        out[OFF_STAT + 2 * i + 1] = fields["stats_current"][i]
    out[OFF_MAX_HP] = fields["max_hp"]
    out[OFF_CUR_LEVEL] = fields["cur_level"]
    out[OFF_ALIVE] = fields["alive"]
    out[OFF_THAC0] = THAC0_RAW_BASE - fields["thac0"]
    out[OFF_AC] = fields["ac_raw"]
    out[OFF_HP] = fields["hp"]
    out[OFF_MOVE] = fields["move"]
    out[OFF_ITEM_COUNT] = fields["items"]
    if fields["class"] <= 7:
        out[OFF_LEVEL + fields["class"]] = fields["level"]


def regenerate_record(raw: bytes) -> bytes:
    """Rebuild one party record from its decoded fields, keeping the undecoded bytes.

    The claimed fields are re-encoded; every other byte (and the item and ability
    blocks) is carried through from `raw`. This is a codec round trip, not a model of
    the whole record.
    """
    fields = decode_base(raw[:RECORD_BASE])
    out = bytearray(raw)
    encode_claimed(out, fields)
    return bytes(out)


def claimed_from_zero(raw: bytes) -> dict:
    """Encode the claimed fields into a zero buffer; return {offset: byte} for the claimed set.

    A test compares these with the source bytes at the same offsets: equality means the
    encoder reproduces the game's bytes from the decoded values alone.
    """
    fields = decode_base(raw[:RECORD_BASE])
    buf = bytearray(RECORD_BASE)
    encode_claimed(buf, fields)
    return {off: buf[off] for off in CLAIMED_OFFSETS}


def parse_savegame(data: bytes) -> dict:
    """Walk the party block of a SAVGAMx.CSV. Read only. Raises FormatError.

    The records are walked with the stride the hackdocs give: 398 + 18 per item
    (byte 193) + 10 per special ability (race and class, CCHFORM.TXT 257-259).
    """
    header = savegame_header(data)
    party_size = data[31]
    records = []
    pos = SAVE_PARTY_START
    for index in range(party_size):
        if pos + RECORD_BASE > len(data):
            raise FormatError(f"party record {index} starts at {pos}, past the end of the file")
        base = data[pos:pos + RECORD_BASE]
        length = record_length(base)
        if pos + length > len(data):
            raise FormatError(f"party record {index} ({length} bytes at {pos}) runs past the end")
        records.append({
            "index": index,
            "offset": pos,
            "length": length,
            "items": base[OFF_ITEM_COUNT],
            "abilities": ability_count(base[OFF_RACE], base[OFF_CLASS]),
            "fields": decode_base(base),
            "raw": data[pos:pos + length],
        })
        pos += length
    names = [r["fields"]["name"] for r in records]
    tail_hits = {}
    for name in names:
        if not name:
            continue
        hits, start = [], pos
        needle = name.encode("ascii", "replace") + b"\0"
        while True:
            found = data.find(needle, start)
            if found < 0:
                break
            hits.append(found)
            start = found + 1
        if hits:
            tail_hits[name] = hits
    return {
        "header": header,
        "party_size": party_size,
        "party_size_1037": data[1037],
        "records": records,
        "party_end": pos,
        "file_length": len(data),
        "tail_name_hits": tail_hits,
    }


def savegame_round_trip(data: bytes) -> list:
    """Return (offset, ok, note) rows for the round-trip checks on a savegame.

    1. The two party-size bytes (31 and 1037) agree.
    2. Each record's claimed fields, encoded from its decoded values alone, equal the
       source bytes at the claimed offsets.
    3. regenerate_record(raw) == raw for every party record (identity).
    """
    rows = []
    park = parse_savegame(data)
    rows.append((31, park["party_size"] == park["party_size_1037"],
                 f"party size {park['party_size']} at 31 and {park['party_size_1037']} at 1037"))
    for rec in park["records"]:
        raw = rec["raw"]
        zero = claimed_from_zero(raw)
        bad = [off for off in CLAIMED_OFFSETS if zero[off] != raw[off]]
        rows.append((rec["offset"], not bad,
                     f"{rec['fields']['name']}: claimed-field encode {'ok' if not bad else 'differs at ' + str(bad)}"))
        same = regenerate_record(raw) == raw
        rows.append((rec["offset"], same, f"{rec['fields']['name']}: regenerate identity"))
    return rows


def savegame_report(data: bytes) -> list:
    """Text lines describing a savegame: header, party walk, tail hits, what is not decoded."""
    park = parse_savegame(data)
    h = park["header"]
    lines = [
        f"savegame: {park['file_length']} bytes (read only; nothing is written)",
        "header (SAVGAM.TXT offsets; line in brackets):",
    ]
    for label, off, line in SAVE_HEADER:
        lines.append(f"  {off:>5}  {label:<22} = {data[off]:>3}   [line {line}]")
    lines.append(f"party: {park['party_size']} record(s) from offset {SAVE_PARTY_START}, "
                 f"ends at {park['party_end']}")
    lines.append(f"  {'#':>1} {'offset':>6} {'length':>6} {'items':>5} {'abil':>4}  "
                 f"{'name':<11} race cls  lvl  cur  age  align sex  stats(raw)           HP max/cur/rolled  THAC0 AC_raw")
    for rec in park["records"]:
        f = rec["fields"]
        lines.append(
            f"  {rec['index']:>1} {rec['offset']:>6} {rec['length']:>6} {rec['items']:>5} "
            f"{rec['abilities']:>4}  {f['name']:<11} {f['race']:>4} {f['class']:>3}  "
            f"{str(f['level']):>3} {f['cur_level']:>4} {f['age']:>4}  {f['align']:>5} "
            f"{f['gender']:>3}  {','.join(str(s) for s in f['stats']):<20} "
            f"{f['max_hp']:>3}/{f['hp']:>3}/{f['hp_rolled']:>3}  {f['thac0']:>5} {f['ac_raw']:>6}")
    lines.append("names found again after the party block (NOT decoded; SAVGAM.TXT line 164 "
                 "says the tail is filler):")
    for name, hits in park["tail_name_hits"].items():
        lines.append(f"  {name}: {hits}")
    if not park["tail_name_hits"]:
        lines.append("  none")
    lines.append("not decoded: record bytes 0-3 and 4-7 (game pointers / ability flags), "
                 "spell blocks 198-381, saves 131-135 for non-Fighter, ability records, "
                 "the 1039..end tail, the VAULT file.")
    return lines


# ---------------------------------------------------------------- CLI ----

def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(DEFAULT_OUT),
                    help=f"output folder (default {DEFAULT_OUT.relative_to(ROOT)}); "
                         "new files only, never inside a retail install")
    ap.add_argument("--count", type=int, default=1, help=f"1..{MAX_COUNT}")
    ap.add_argument("--names", default="",
                    help="comma list of names, up to 8 letters/digits each; "
                         "default PARTY1.. / the count")
    ap.add_argument("--race", default="Human",
                    help=f"one of {', '.join(RACES)} (only Human has no special-ability records)")
    ap.add_argument("--class", dest="cls", default="Fighter",
                    help=f"one of {', '.join(CLASSES)} (Knight and Monk are not used)")
    ap.add_argument("--level", type=int, default=4, help="1..20 (applies to the class row)")
    ap.add_argument("--stats", default=",".join(str(s) for s in DEFAULT_STATS),
                    help="STR,INT,WIS,DEX,CON,CHA (3..18 each), applied to every character")
    ap.add_argument("--age", type=int, default=25)
    ap.add_argument("--gender", default="male", help="male or female")
    ap.add_argument("--align", default="LG",
                    help="two letters, law then good: LG LN LE NG NN NE CG CN CE")
    ap.add_argument("--hp", type=int, default=0, help="max HP; 0 = default_hp(level) [unverified]")
    ap.add_argument("--thac0", type=int, default=0,
                    help="adjusted THAC0; 0 = default_thac0(level) [unverified beyond L4]")
    ap.add_argument("--ac", type=int, default=None,
                    help="COMPATIBILITY ONLY: writes byte 385 = 65 - AC (default 10 -> 55). "
                         "T13.11: it has NO visible effect on the displayed AC, and a warning "
                         "is printed when it is given. The displayed AC follows DEX and items.")
    ap.add_argument("--base-ac", type=int, default=None, metavar="N",
                    help="UNTESTED (not verified in-game): displayed-AC target at DEX 10 with no "
                         "items. Writes byte 179 = 60 - N (CCHFORM.TXT line 177), the candidate "
                         f"control. Leaves byte 385 unchanged. N in {BASE_AC_RANGE[0]}..{BASE_AC_RANGE[1]}. "
                         "A warning is printed when it is given.")
    ap.add_argument("--move", type=int, default=6)
    ap.add_argument("--xp", type=int, default=15000,
                    help="experience (the game seeds 15000 at creation in both samples)")
    ap.add_argument("--plat", type=int, default=100)
    ap.add_argument("--kit-from", default="",
                    help="copy the inventory block and its slot flags of a game-written .CCH")
    ap.add_argument("--dry-run", action="store_true",
                    help="validate and print the manifest; write nothing")
    return ap


def specs_from_args(args) -> list:
    if not (1 <= args.count <= MAX_COUNT):
        raise PartyError(f"--count must be 1..{MAX_COUNT}")
    names = [n for n in (args.names.split(",") if args.names else []) if n.strip()]
    if names and len(names) != args.count:
        raise PartyError(f"--names gives {len(names)} names for --count {args.count}")
    if not names:
        names = [f"PARTY{i + 1}" for i in range(args.count)]
    stats = tuple(int(x) for x in args.stats.split(",") if x.strip())
    kit = load_kit(Path(args.kit_from)) if args.kit_from else None
    base = dict(race=parse_race(args.race), cls=parse_class(args.cls), level=args.level,
                stats=stats, age=args.age, gender=parse_gender(args.gender),
                align=parse_align(args.align), hp=args.hp, thac0=args.thac0,
                ac=10 if args.ac is None else args.ac,
                move=args.move, xp=args.xp, plat=args.plat, kit=kit,
                base_ac=BASE_AC if args.base_ac is None else args.base_ac)
    return [CharSpec(name=n, **base) for n in names]


def option_warnings(args) -> list:
    """Warnings for the options that do not do what their names suggest (stderr)."""
    out = []
    if args.ac is not None:
        out.append(f"WARNING: --ac {args.ac} writes byte 385 ({AC_RAW_BASE - args.ac}) only. "
                   "It has NO visible effect on the displayed AC (T13.11, original DOS FRUA): "
                   "the sheet's AC follows DEX and items, not byte 385.")
    if args.base_ac is not None:
        out.append(f"WARNING: --base-ac {args.base_ac} is UNTESTED. It writes byte 179 = "
                   f"{THAC0_RAW_BASE - args.base_ac} (60 - N) and leaves byte 385 unchanged. "
                   "Byte 179 is a candidate control, not verified in-game.")
    return out


def _savegame_main(argv: Sequence[str]) -> int:
    ap = argparse.ArgumentParser(prog="ua_make_party.py savegame",
                                 description="Read a DOS SAVGAMx.CSV (read only).")
    ap.add_argument("path", help="a SAVGAMx.CSV file (never written)")
    ap.add_argument("--check", action="store_true",
                    help="run the codec round trip and exit 0 only if every row passes")
    args = ap.parse_args(list(argv))
    try:
        data = Path(args.path).read_bytes()
        for line in savegame_report(data):
            print(line)
        if args.check:
            rows = savegame_round_trip(data)
            failed = [r for r in rows if not r[1]]
            for off, ok, note in rows:
                print(f"  {'PASS' if ok else 'FAIL'} @{off}: {note}")
            print("round trip: " + ("PASS" if not failed else f"FAIL ({len(failed)} row(s))"))
            return 0 if not failed else 2
    except (FormatError, OSError) as exc:
        print(f"ua_make_party savegame: {exc}", file=sys.stderr)
        return 2
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "savegame":
        return _savegame_main(argv[1:])
    args = build_arg_parser().parse_args(argv)
    try:
        specs = specs_from_args(args)
        results = make_party(specs, Path(args.out), write=not args.dry_run)
    except (PartyError, FormatError, OSError, ValueError) as exc:
        print(f"ua_make_party: {exc}", file=sys.stderr)
        return 2
    for warning in option_warnings(args):
        print(warning, file=sys.stderr)
    verb = "would write" if args.dry_run else "wrote"
    print(f"ua_make_party: {verb} {len(results)} character(s) to {Path(args.out).resolve()}")
    for line in manifest_lines([(p.name, d, s) for p, d, s in results]):
        print(line)
    print(f"Label: {UNVERIFIED}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
