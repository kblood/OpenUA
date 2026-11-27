# UA party generator (`tools/ua_make_party.py`)

Writes ready-made characters (`<NAME>.CCH`) for the **original DOS** Unlimited
Adventures, so a converted module (PORSLICE.DSN from `tools/por_slice_build.py`)
can be entered and walked without creating characters by hand. The layout and the
evidence for every field (with the hackdoc line for each) are in
[ua-character-format.md](ua-character-format.md).

**Status: unverified-in-game.** No generated file has been loaded by the original
game yet. Every output says so in its manifest. The tool also has a read-only
**savegame reader** (`savegame` subcommand, section 6). It does not write a save.

## 1. Commands

Run from the repo root. Use `python -I` (isolated mode) as the house rule for
tools that read files.

```sh
# validate and print the manifest, write nothing
python -I tools/ua_make_party.py --dry-run --count 3 --names PARTY1,PARTY2,PARTY3

# default output: data/work/ua-party (base record, 398 bytes, no items)
python -I tools/ua_make_party.py --count 3 --names PARTY1,PARTY2,PARTY3 --level 4

# the same party with the 3-item starting kit copied from a game-written sample (452 bytes)
python -I tools/ua_make_party.py --out data/work/ua-party-kit --count 3 \
    --names PARTY1,PARTY2,PARTY3 --kit-from data/work/ua-party-samples/TESTA.CCH

# six characters, custom stats, another alignment, a female Magic-User
python -I tools/ua_make_party.py --out data/work/ua-party-6 --count 6 \
    --level 5 --stats 16,14,12,15,13,10 --align NG

# EXPERIMENTAL, UNTESTED in-game: byte 179 as the base-AC control (writes 60 - 5 = 55 to byte 179)
python -I tools/ua_make_party.py --out data/work/ua-party-b5 --names BASE5 --base-ac 5 \
    --stats 10,10,10,10,15,10

# read a savegame (never written); --check runs the codec round trip
python -I tools/ua_make_party.py savegame "G:\Games\Unlimited Adventures\HEIRS.DSN\SAVE\SAVGAMA.CSV" --check
```

Options (see `--help`):

| Option | Default | Notes |
|---|---|---|
| `--out DIR` | `data/work/ua-party` | created if absent; **new files only**; refused inside `G:\Games\Unlimited Adventures` or `G:\Games\Pool of Radiance` |
| `--count N` | 1 | 1..6 |
| `--names A,B,...` | `PARTY1`… | 1..8 letters/digits each, upper-cased; one per character |
| `--race` | Human | **Human only** is generated. Elf, Half-Elf, Dwarf, Gnome and Halfling need special-ability records the tool does not write (refused, section 5) |
| `--class` | Fighter | `Cleric Fighter Magic-User Thief` are generated (single class). `Paladin` and `Ranger` need an ability record (refused). `Knight` and `Monk` are "Not Used" in the hackdoc (refused) |
| `--level` | 4 | 1..20; written to the class's level row (157 + class), to the current-level byte 137, and to the warrior level 148 where it applies |
| `--stats` | 16,16,13,18,15,14 | STR,INT,WIS,DEX,CON,CHA, each 3..18, applied to every character |
| `--age` | 25 | |
| `--gender` | male | `male` (0) or `female` (1). Female is in CCHFORM.TXT line 86 and the savegame |
| `--align` | LG | law then good: `LG LN LE NG NN NE CG CN CE` (the hackdoc table, section 2 of the format note) |
| `--hp` | 8 × level | max HP (byte 129) and current HP (395); **unverified** default. The byte 184 "HP as rolled" = max − level × max(0, CON − 14), a hypothesis |
| `--thac0` | 22 − level | the adjusted THAC0 (384). The base THAC0 (127) is 60 − `22 − level`. **Unverified** beyond level 4 |
| `--ac` | (10) | **Compatibility only.** Writes byte 385 = `65 − AC` (10 → 55) and prints a warning. **T13.11: no visible effect** on the displayed AC, which follows DEX and items (format note, section 5, row 1). Do not use it to set AC |
| `--base-ac N` | (not set: byte 179 = 50) | **UNTESTED, not verified in-game.** Writes byte 179 = `60 − N` (CCHFORM.TXT line 177), the candidate base-AC control. Leaves byte 385 unchanged. N must be −10..10 (refused outside). Prints a warning. Check it with section 3.1 before relying on it |
| `--move` | 6 | adjusted movement (396). The base (136) is 12, as in every game-written record. **T13.11: the sheet shows 12 regardless of byte 396**, so this value is written but not seen on the sheet |
| `--xp` | 15000 | the game seeds 15000 at creation in both samples |
| `--plat` | 100 | |
| `--kit-from FILE` | none | copies the item-slot flags (8..63), the armed block (387..394), the encumbrance (86..87) and the items (398...) of a game-written `.CCH`. Refused for a sample with ability records |
| `--dry-run` | off | validates and prints the manifest, writes nothing |

The tool writes `<NAME>.CCH` per character and `MANIFEST.txt` (file, bytes,
SHA-256, and the values). It exits 0 on success and 2 on any refusal. Nothing is
written when any check fails.

Fixed by the hackdoc review (format note section 5): the current level (137) follows
the level instead of a constant 4; the "146 + class" level mirror is gone (it wrote
Read Languages and pre-draining rows); the item-use indicator (183) follows the class;
the base THAC0 (127) and base AC (179) bytes are written; the kit copies the whole
slot block and the armed block; a dwarf, elf, half-elf, halfling, paladin or ranger is refused
(the old output was the wrong length); knight and monk are refused.

T13.11 (live, original DOS FRUA, zero-item characters) changed what the generator may claim. The
displayed AC does not follow byte 385, so the 65 − raw and 60 − raw mappings are refuted. The
manifest now predicts the displayed AC from DEX (`10 − DEX adjustment`, hypothesis, measured DEX 10, 13,
16 and 18 only; other DEX values say "not measured"). It states that the sheet shows movement 12
regardless of byte 396, and gives THAC0 and damage at the measured STR points only (STR 10, 16, 18).
`--ac` still writes byte 385 for compatibility and warns. `--base-ac` is the one new option, and it is
UNTESTED. Default output is unchanged: the default records are byte-identical to the earlier generator
(pinned by a test).

## 2. What the tests check

```sh
python -m pytest tests/test_ua_make_party.py -q -p no:cacheprovider
```

- **Layout pins**: each claimed field at its hackdoc offset (one test per fix, section 1).
- **Byte identity with the game's own files**: TESTA and TESTB are rebuilt with their own
  kit and the manifest's values, and the output matches the game's 452 bytes **exactly**.
  (Skipped if `data/work/ua-party-samples` is absent.)
- **Round trip**: generate six characters, parse them back with the tool's own reader.
- **Manifest SHA-256** matches the written files.
- **Refusals**: a retail install destination, an existing `.CCH` or `MANIFEST.txt`, bad names,
  out-of-range stats/levels, a bad gender value, Knight and Monk, the ability-record races and
  classes, a 184 "HP as rolled" that would be below 1, dual-class indices, duplicates, and the
  all-or-nothing behaviour.
- **Savegame** (skipped if `G:\Games\Unlimited Adventures` is absent): the HEIRS save's header and
  party walk (six records, stride 506, 516, 526, 480, 480, 480, party end 4027), the ability counts,
  the item-use, warrior and current-level bytes, the gender, the names found after the party, and the
  codec round trip. The savegame command is read-only, and a test checks the file's hash is unchanged.

## 3. Live validation checklist (for the orchestrator)

Live work only; this tool and its tests do not drive DOSBox-X.

1. **Place the files** in the isolated copy only, never in the retail install:
   `data/work/frua-dos/game/PORSLICE.DSN/SAVE/`. This is the folder where the
   game wrote TESTA and TESTB, so the design is the same one the characters are for.
   Use the **398-byte** variant first (`data/work/ua-party`), so a failure is not
   confounded by the kit. If the 398-byte form does not load, try
   `data/work/ua-party-kit` (452 bytes).
2. **Boot** the frua-dos copy and open the Training Hall (Play the Game path).
3. **Add Character** → the prompt should list PARTY1, PARTY2, PARTY3.
   - Failure signatures: "Please insert save disk." or "No characters to load."
     → the folder or the name pattern is wrong (see the read-location question in
     ua-character-format.md section 1). Check where the game lists `.CCH` files.
   - A list that appears but then loops → the record is rejected (length or a field).
4. **View Character** on each added character. Success, with the generated values:
   - Name PARTY1 (etc.), Human, Male, Lawful Good, Fighter, Level 4.
   - STR 16 INT 16 WIS 13 DEX 18 CON 15 CHA 14 (the abilities must not read 0 or 3).
   - Max HP = current HP = 32 (the generator default; any non-zero value that
     matches the "HP X/X" display is a pass for the field, not for the number).
   - THAC0 18 at STR 16 (a measured point, from the v2 sheet). STR 18 shows 17 (T13.11).
   - **AC 6** at DEX 18 (hypothesis, `10 − DEX adjustment 4`). Byte 385 has no effect on the sheet
     (T13.11), so the raw value is not the test. Record the shown AC; a different value is a new data
     point, not a fit.
   - Platinum 100, XP 15000, **movement 12** (the sheet shows 12 whatever byte 396 holds, T13.11).
5. **Party and walk**: add all three to the party, then step the converted module
   for a few squares. The party should move and the sheets should stay put.
6. **Save**: Save Current Game writes `SAVGAMx.CSV`. Keep that file, and run
   `python -I tools/ua_make_party.py savegame <that file> --check` on it; then byte-diff
   it against the HEIRS save and the TESTA/TESTB records before deciding anything about
   building a save (format note section 3.4).

Record what happened per step in the thread, with the file SHA-256s from the
manifest. A failure at step 3 says the location is wrong; a failure at step 4 says
which field; step 5 says whether combat-facing fields are usable.

### 3.1 Next live check: is byte 179 the base-AC control? (UNTESTED, not run)

Not run. Same rules as section 3: isolated copy only, zero items, and the sheet read from View
Character. T13.11 left byte 179 (`60 − base AC`, CCHFORM.TXT line 177) as the only candidate for the
base AC. Make two characters that differ only in byte 179 (the test pins that they differ at 179 alone):

```sh
python -I tools/ua_make_party.py --out data/work/ua-party-b5  --names BASE5  --base-ac 5 --stats 10,10,10,10,15,10
python -I tools/ua_make_party.py --out data/work/ua-party-b10 --names BASE10 --stats 10,10,10,10,15,10
```

Both have DEX 10 (measured adjustment 0), so the hypothesis predicts exactly the base: **BASE5 shows AC 5**
and **BASE10 shows AC 10**. Both carry byte 385 = 55. Copy both files into the same SAVE folder (the names
differ, so nothing is overwritten), then run Add Character and View Character on each.

- BASE5 shows 5 and BASE10 shows 10: byte 179 is the base-AC control. The next check is DEX 18 with
  `--base-ac 5`: the hypothesis predicts 5 − 4 = 1, which would show whether the DEX adjustment subtracts
  from the base.
- BASE5 shows 10: byte 179 is not the control. Record that. Do not use `--base-ac` to set AC.
- Any other value: record it with the file SHA-256s. It is not one of the hypotheses; do not fit it.

Either way, the result goes into the format note (rows 179 and 385) with its label.

## 4. What is evidenced and what is not

**verified-on-original** (the game's own file and the manifest agree): the `<NAME>.CCH`
name and folder, the 398 + 18n length, race (Human), class (Fighter), gender (male),
alignment (LG), the ability pairs, max and current HP, the Fighter level row, THAC0 (adjusted),
XP, platinum, age (byte 82), alive, the item count, the unarmed 1D2 damage die, and the icon 0.
Details and the per-field labels: [ua-character-format.md](ua-character-format.md).

**from-hackdocs** (named or defined in CCHFORM.TXT, not yet seen in-game): the rest of the
field map, the 10-byte special-ability records and their race and class counts, the 18-byte item,
the item-use indicator by class, the warrior level, the base THAC0 and base AC bytes.

Not evidenced:
- **AC**: byte 385 does not set the displayed AC (T13.11, verified-on-original (DOS FRUA)). The displayed
  AC is a hypothesis, `10 − DEX adjustment − item armour`, from DEX 10, 13, 16 and 18 with zero items. Item
  armour is not measured. Byte 179 (`--base-ac`) is UNTESTED as the control.
- **Movement**: the sheet shows 12 regardless of byte 396 (T13.11). The dungeon effect of 396 is not tested.
- **Default HP, THAC0, AC and movement** for classes other than the Human Fighter. The HP-as-rolled
  formula (CON) fits six of seven savegame records.
- **Saves (131-135)** for any class other than the Fighter row (written as the Fighter sample row).
- **Thief skills (139-146)** for a Thief: written as zero (the savegame's Thief has read languages 35).
- **Exceptional strength (124-125)**: written as zero, so an STR 18 Fighter has no percentile.
- **Items**: the default has none (398 bytes). Whether a 0-item character loads is untested.
  The kit variant copies the sample's three items; their contents are not decoded.
- **The savegame**: read, not built. Section 6 says what is missing.

## 5. Refusals (what the tool will not do)

- Write inside `G:\Games\Unlimited Adventures` or `G:\Games\Pool of Radiance`.
- Overwrite any existing `.CCH` or `MANIFEST.txt`.
- A race or class that needs **special-ability records** (CCHFORM.TXT lines 257-259): Dwarf and
  Gnome (3 each), Elf, Half-Elf and Halfling (1 each), Paladin and Ranger (1 each). Their record codes
  are not in the hackdocs, so a file without them has the wrong length.
- **Knight** and **Monk** ("Not Used", CCHFORM.TXT lines 54 and 60), and a dual- or multi-class
  character (classes 8..16), or a Monster (race 6).
- A 184 "HP as rolled" below 1 (a high CON with a low max HP), and any value outside the ranges in
  section 1. Other in-range values are written and labelled unverified in the manifest.

## 6. The savegame reader (`savegame` subcommand)

`python -I tools/ua_make_party.py savegame <SAVGAMx.CSV> [--check]` reads a DOS savegame
(SAVGAM.TXT layout) **read only** and prints:

- the header fields at their SAVGAM.TXT offsets, with the line numbers;
- the party walk: each record's start, length (398 + 18 × items + 10 × abilities), items, ability
  count, name, race, class, level, current level, warrior level, age, alignment, gender, the six
  stat pairs, HP max/current/rolled, THAC0 and the raw AC byte;
- the names that appear again after the party block, with their offsets;
- what is not decoded.

`--check` runs the **codec round trip**: each record's claimed fields are encoded from their decoded
values into a zero buffer and compared with the source bytes; `regenerate_record` must return the
source record. On the HEIRS save every row passes. This proves the field codec inverts the decoder on
six real records. It does not prove that a new save loads.

What a save needs before a builder can be written (also in format note section 3.4): the tail after the
party (2,466 non-zero bytes after 4027, and a second copy of four names at a 398-byte stride), the
game-pointer bytes 0-7, the non-Fighter record bytes, and a live save-and-diff to settle the tail's role.
