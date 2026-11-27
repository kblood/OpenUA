# Original DOS Unlimited Adventures: character (.CCH) and savegame format

Target: the **DOS** release (CKIT.EXE v1.2, the install at `G:\Games\Unlimited Adventures`).
This is NOT the Mac layout in `docs/char-record-layout.md`; section 4 lists the differences.

Revision 3 (2026-11-26, T13.11). Revision 2 (T13.7) added the hackdoc citations, resolved the
constant bytes, corrected the Stage-1 table and reported every disagreement. Revision 3 adds the
first live readings of the displayed AC, movement, THAC0 and damage (original DOS FRUA, zero-item
characters). They **refute** the AC mappings `65 − raw` and `60 − raw`; see rows 179, 385, 396 and
section 5. The generator is `tools/ua_make_party.py`; the tests are `tests/test_ua_make_party.py`.

## 0. Sources and labels

| Source | Path | Used for |
|---|---|---|
| Hackdocs (David Knott and others, read only) | `D:\Modding\GoldBoxEditor\hackdocs\CCHFORM.TXT`, `SAVGAM.TXT` | the field map; cited as **CCHFORM.TXT line N** / **SAVGAM.TXT line N** (grep line numbers) |
| Game-written samples | `data/work/ua-party-samples/TESTA.CCH`, `TESTB.CCH` (452 bytes each, SHA-256 in `MANIFEST.txt`) | byte values |
| In-game manifest | `data/work/ua-party-samples/MANIFEST.txt` | the values the game DISPLAYED for TESTA and TESTB |
| Game-written savegame | `G:\Games\Unlimited Adventures\HEIRS.DSN\SAVE\SAVGAMA.CSV` (10,285 bytes, read only) | six party records with items, abilities, levels of several classes |
| Previous Stage-1 table | the earlier text of this file (never committed; overwritten by this revision) | compared, not trusted |

Labels used in the tables:

- **verified-on-original**: a game-written byte, and the value the game DISPLAYED (MANIFEST) matches.
- **verified-on-original (DOS FRUA, T13.11)**: read off the original game's character sheet in the live
  T13.11 run (zero-item characters, measured points only, never extrapolated). Nothing is labelled this
  way unless it was on a sheet.
- **sample-only**: a game-written byte in TESTA/TESTB, not shown in the manifest (value as written).
- **savegame-rule**: the same byte in the six HEIRS records follows the stated rule (game-written; not manifest).
- **from-hackdocs**: the hackdoc names or defines the byte (line cited). Not confirmed in-game.
- **CONFLICT**: two sources disagree. Both are reported; the tool keeps the one the game wrote.
- **hypothesis**: fits the data we have, untested.
- **not-known**: no source explains it.

What changed since Stage 1: the hackdoc corpus IS present (the Stage-1 note saying it was
absent was wrong). The HEIRS record stride is now explained, so the savegame is partly decoded
(section 3).

## 1. Where the game writes and reads character files

**Name and folder: verified-on-original.** `<design>.DSN\SAVE\<NAME>.CCH`, written when Create
Character asks `SAVE <NAME>?` and is answered YES (the manifest). The 8-character limit comes from the
CKIT.EXE prompt "Too long by %d characters" (Stage 1, from reference source).

**Read (Add Character): hypothesis.** Not observed. The live test is in `docs/ua-make-party.md` section 3.

## 2. The character record (.CCH)

**File length = 398 + 18 × items + 10 × special abilities.** Items are byte 193 (verified-on-original:
452 = 398 + 3 × 18 for TESTA and TESTB, and the manifest says they carry three items).
The 18-byte item and the 10-byte ability sizes come from the hackdoc (CCHFORM.TXT lines 254 and 261-271).
The savegame confirms both sizes (section 3).

The table gives, per field: the hackdoc line (from-hackdocs), the two samples, the savegame (six records),
the manifest, and the label. "A / B" is TESTA / TESTB.

### 2.1 Identity, stats, XP and money

| Offset | Size | Field | from-hackdocs (CCHFORM.TXT line N) | A / B | Savegame (HEIRS) | Manifest | Label |
|---|---|---|---|---|---|---|---|
| 0-3 | long | pointer to next character | 12-13: "always zero for new characters" | 0 / 0 | non-zero (game addresses) | — | from-hackdocs; savegame shows game pointers, not decoded |
| 4-7 | long | special-ability flags | 14-17: 0 if no abilities; any non-zero value if one or more | 0 / 0 | 0 for BARBARUS (no ability); non-zero for the five with abilities | — | from-hackdocs; **savegame-rule** (the zero/non-zero split matches all six) |
| 68-71 | long LE | XP total (current) | 36 | 15000 / 15000 | 50000, 50000, 50000, 50000, 25000, 50000 | Exp 15000 | **verified-on-original** (LE from the bytes 98 3A 00 00) |
| 72-75 | long | XP before draining | 37 | 0 / 0 | not read | — | from-hackdocs; sample-only 0 |
| 76-77 | word LE | platinum | 38 | 100 / 100 | 100 in all six | Plat 100 | **verified-on-original** (LE: 64 00) |
| 78-81 | word x2 | gems, jewels | 39-40 | 0 / 0 | not read | — | from-hackdocs |
| 82 | byte (word) | age in years | 41 ("82-83 Age") | 29 / 28 | 29, 30, 32, 128, 48, 172 (byte 83 = 0 in all) | Age 29 / 28 | **verified-on-original** for byte 82; word form not contradicted |
| 84-85 | word | XP for killing | 42: zero for a PC | 0 / 0 | — | — | from-hackdocs |
| 86-87 | word LE | encumbrance in coins | 43-45: "current encumbrance in coins", reset by UA | 675 / 675 | not read | — | from-hackdocs; **CONFLICT** with Stage 1 ("carried weight", hypothesis): the hackdoc says coins |
| 88 | byte | race | 46-52: 0 Elf, 1 Half-Elf, 2 Dwarf, 3 Gnome, 4 Halfling, 5 Human, 6 Monster | 5 / 5 | 5, 5, 1, 0, 1, 0 | Human | **verified-on-original** (5); the other indices are **savegame-rule** (1, 0 seen) |
| 89 | byte | class | 53-69: 0 Cleric, 1 Knight (Not Used), 2 Fighter, 3 Paladin, 4 Ranger, 5 Magic-User, 6 Thief, 7 Monk (Not Used), 8-16 multi-class | 2 / 2 | 2, 3, 4, 6, 11, 5 | Fighter | **verified-on-original** (2); 3, 4, 5, 6, 11 **savegame-rule** |
| 90 | byte | undead type | 70-83: 0 = not undead | 0 / 0 | 0 | — | from-hackdocs |
| 91 | byte | ??? | 84: "not needed for new characters" | 0 / 0 | — | — | from-hackdocs |
| 92 | byte | gender | 85-86: 0 Male, 1 Female | 0 / 0 | 0, 1, 0, 0, 1, 1 | MALE | **verified-on-original** (0); **savegame-rule** (1 = Female) |
| 93 | byte | alignment | 87-89: 0 LG, 1 LN, 2 LE, 3 NG, 4 TN, 5 NE, 6 CG, 7 CN, 8 CE | 0 / 0 | 6, 0, 6, 7, 4, 6 | LAWFUL GOOD | **verified-on-original** (0); the table is from-hackdocs and the savegame agrees on 4, 6, 7 |
| 94 | byte | status | 90-99: 0 Okay, 1 Animated, 4 Unconscious, 6 Dead, ... | 0 / 0 | 0 in all six | — | from-hackdocs; Stage 1 called it "conscious flag" (naming CONFLICT, value 0 agrees) |
| 95 | byte | combat mode | 100-102: 0 PC/NPC, 1 Monster | 0 / 0 | — | — | from-hackdocs |
| 96-110 | 15 bytes | name, NUL-terminated | 103-104 | "TESTA", "TESTB" | six names | TESTA / TESTB | **verified-on-original** |

### 2.2 Abilities, saves and combat

| Offset | Size | Field | from-hackdocs (CCHFORM.TXT line N) | A / B | Savegame (HEIRS) | Manifest | Label |
|---|---|---|---|---|---|---|---|
| 112+2i | byte | ability i, raw (STR INT WIS DEX CON CHA) | 105-110: "raw/modified" | 16,16,13,18,15,14 / 17,15,13,13,14,16 | e.g. 18,17,14,16,17,13 | matches | **verified-on-original** |
| 113+2i | byte | ability i, modified | 105-110 | equal to raw at creation | equal to raw in all six | matches | **verified-on-original** (equal at creation) |
| 124-125 | word | exceptional strength (percentile) | 111 | 0 / 0 | 2B 2B, 32 32, 40 40 for STR-18 fighter types; 0 for others | — | from-hackdocs; **gap**: the generator writes 0, so an STR-18 Fighter has no percentile (the game rolls it) |
| 126 | byte | ??? | 112: zero for a new character | 0 / 0 | — | — | from-hackdocs |
| 127 | byte | 60 − base THAC0 | 113: "reset by UA program" | 42 / 42 | 44 (Fighter L6), 44, 44, 41, 42, 41 | — | from-hackdocs; **sample-only** (42 = base 18 at L4; the manifest shows adjusted 18 / 17) |
| 128 | byte | cure disease count | 114-117: 0 cannot, 1+ times | 0 / 0 | 0, 1 (Paladin), 0, ... | — | from-hackdocs; savegame: Paladin = 1 |
| 129 | byte | max HP | 118 | 37 / 27 | 78, 84, 77, 56, 40, 36 | HP 37 / 27 | **verified-on-original** |
| 130 | byte | size (combat icon) | 119-128: 1 small, 2 tall, 3 wide, 4 big, 5 huge; +128 = "large even if 1x1" | 1 / 1 | 1 in all six | — | from-hackdocs; sample-only 1 = small |
| 131-135 | 5 bytes | saves: paralysis/poison/death; petrification/polymorph; rod/staff/wand; breath; spell | 129-133 | 13,14,15,16,16 / same | Fighter L6: 11,12,13,13,14; Paladin L6: 9,9,11,11,12; Thief L7: 0,0,0,0,0 | — | names from-hackdocs; the **values** are sample-only for the Fighter L4 row. Not known for other classes (the savegame varies) |
| 136 | byte | movement rate, base | 134 | 12 / 12 | 12 in all six | — | from-hackdocs; **sample-only** and savegame 12 |
| 137 | byte | current level (highest active class) | 135 | 4 / 4 | 6, 6, 6, 7, 5, 6 | — | from-hackdocs; savegame-rule: equals the level (C/MU shows its Magic-User level 5) |
| 138 | byte | level in former class | 136 | 0 / 0 | 0 | — | from-hackdocs |
| 139-146 | bytes | thief skills (pick pocket 139, open lock 140, find traps 141, move silently 142, hide 143, hear noise 144, climb walls 145, read languages 146) | 137-144 | 0 / 0 | Thief: 146 = 35 | — | from-hackdocs; savegame-rule (the Thief's 146 is a skill, not a level) |
| 147 | byte | reserved (128 + morale) | 147: zero | 0 / 0 | 0 | — | from-hackdocs |
| 148 | byte | warrior level ("equivalent fighter level for sweep") | 148 | 4 / 4 | 6, 6, 6, 1, 1, 1 (Fighter, Paladin, Ranger = level; Thief, Magic-User, C/MU = 1) | — | from-hackdocs; **savegame-rule** (the Cleric row is a hypothesis: 1) |
| 149 | byte | ??? | 151: zero for a new character | 0 / 0 | — | — | from-hackdocs |
| 150-156 | bytes | level rows, pre-draining (C, Kn, F, P, R, MU, T) | 152-158 | 0 | 0 | — | from-hackdocs; zero in all records (no draining) |
| 157-163 | bytes | level rows, current (C, Kn, F, P, R, MU, T) | 159-165 | 159 = 4 (Fighter) / 4 | 159=6 (F), 160=6 (P), 161=6 (R), 162=5 or 6 (MU), 163=7 (T) | Level 4 | **verified-on-original** for the Fighter row (159); the other rows **savegame-rule** |
| 164-170 | bytes | level rows, before changing class (Human) | 166-172 | 0 | 0 | — | from-hackdocs |
| 171-172 | 2 bytes | attacks per two rounds, unarmed (1st, 2nd) | 173 | 2, 0 / 2, 0 | 2, 0 in all six | — | from-hackdocs; **sample-only** and savegame |
| 173-174 | word | unarmed damage: dice count | 174 | 1 / 1 | 1 in all six | 1D2+1 (dice part) | from-hackdocs; **verified-on-original** for the dice part |
| 175-176 | word | unarmed damage: die type | 175 | 2 / 2 | 2 in all six | 1D2+1 (die part) | from-hackdocs; **verified-on-original** for the die part |
| 177-178 | word | unarmed damage bonus (stored) | 176 | 0 / 0 | 0 in all six | sheet: 1D2 at STR 10, 1D2+1 at STR 16, 1D2+2 at STR 18 (T13.11; the STR 16 point is v2) | from-hackdocs. The stored bonus is 0, and the sheet's bonus follows STR. **verified-on-original (DOS FRUA, T13.11)** at the three STR points; DEX 10 to 18 made no difference at STR 10. The bonus is not in these bytes (section 5, row 8) |
| 179 | byte | 60 − base AC (not reset by UA) | 177 | 50 / 50 | — (not read) | — | from-hackdocs; **sample-only** 50 = base AC 10. **UNTESTED** as the AC control: the candidate that might set the displayed AC. `--base-ac N` writes 60 − N here (experimental, not verified in-game). The live check is in `ua-make-party.md` section 3.1 |
| 180-181 | word | ??? | 178: zero | 0 / 0 | 0 | — | from-hackdocs |
| 182 | byte | pre-drain HP total | 179 | 0 / 0 | — | — | from-hackdocs; sample-only 0 |
| 183 | byte | item-use indicator (1 MU, 2 Cleric, 4 Thief, 8 Fighter, 16 Knight, 64 Paladin/Ranger; add for multi-class) | 180-188 | 8 / 8 | 8, 64, 64, 4, 3, 1 | — | from-hackdocs; **savegame-rule** (the table is confirmed for six records) |
| 184 | byte | HP as rolled (ignores CON and draining) | 196 | 33 / 27 | 60, 60, 56, 42, 30, 24 | (not shown) | from-hackdocs; **hypothesis** for the value: max − level × max(0, CON − 14) fits 6 of 7 savegame records and both samples (the Ranger, CON 17, is off by 3) |
| 185-187 | bytes | ??? | 197: zero | 0 | 0 | — | from-hackdocs |
| 188 | byte | icon ID (0-48) | 198 | 0 / 0 | 7, 10, 14, 18, 24, 33 | "icon default" | from-hackdocs; **verified-on-original** for 0 (default icon) |
| 189 | byte | march order (8 = not begun; 0-7 = position) | 199 | 8 / 8 | 0, 1, 2, 3, 4, 5 (in party order) | — | from-hackdocs; **sample-only** 8; **savegame-rule** 0-5 |
| 190 | byte | ??? | 202: zero | 0 | 0 | — | from-hackdocs |
| 191 | byte | special ability flags (1 Dispel Evil, 2 Mammal, 4, 8, 16, 32, 64, 128 Dwarf bonus) | 203-211 | 2 / 2 | 2 in all six | — | from-hackdocs; **sample-only and savegame**: 2 (Mammal) for every record |
| 192 | byte | more ability flags (2 = may be held or charmed) | 212-219 | 2 / 2 | 2 in all six | — | from-hackdocs; sample-only and savegame |
| 193 | byte | items carried (bundles) | 220 | 3 / 3 | 6, 6, 6, 4, 4, 4 | — | **verified-on-original** (length rule) |
| 194 | byte | number of hands full | 221 | 2 / 2 | 2, 2, 2, 1, 2, 1 | — | from-hackdocs; sample-only 2 with a kit; the generator writes 2 only with a kit |
| 195 | byte | total magic protective bonus | 222 | 0 / 0 | 0 (STRANILLA 1) | — | from-hackdocs |
| 196 | byte | magic resistance % | 223 | 0 / 0 | 0 | — | from-hackdocs |
| 197 | byte | train for level (0 no, 1 yes; auto-reset) | 224-226 | 0 / 0 | — | — | from-hackdocs |
| 198-338 | 141 bytes | memorized spells (one byte each) | 228 | zero | non-zero only for the C/MU and Magic-User records | — | from-hackdocs; **savegame-rule** that casters have them |
| 339-354 | 16 bytes | spell book (bit per spell) | 229-232 | zero | non-zero for C/MU and Magic-User | — | from-hackdocs |
| 355-361 | 7 bytes | cleric spells, levels 1-7 | 233 | zero | C/MU: 355, 356, 357 non-zero | — | from-hackdocs |
| 362-363 | bytes | not used | 234 | — | — | — | from-hackdocs |
| 364-366 | 3 bytes | druid spells, levels 1-3 | 235 | zero | — | — | from-hackdocs |
| 367-372 | bytes | not used | 236 | — | — | — | from-hackdocs |
| 373-381 | 9 bytes | mage spells, levels 1-9 | 237 | zero | C/MU and Magic-User: 373-375 non-zero | — | from-hackdocs |
| 382 | byte | active flag (0 down, 1 active) | 240 | 1 / 1 | 1 in all six | — | **verified-on-original** (value 1) |
| 383 | byte | ??? | 242: zero | 0 | 0 | — | from-hackdocs |
| 384 | byte | 60 − adjusted THAC0 (reset by UA) | 243 | 42 / 43 | — | THAC0 18 / 17 | **verified-on-original** for the byte (THAC0 = 60 − raw, TESTA/TESTB). **Sheet, T13.11 (verified-on-original (DOS FRUA, T13.11))**: the displayed THAC0 is 18 at STR 10 (DEX 10 to 18, unchanged), 18 at STR 16 (v2), and 17 at STR 18. The generator writes 42 for every default character, so the STR 18 character shows 17 from a byte that says 18. The STR hit bonus is applied by the game, not in this byte (**hypothesis**) |
| 385 | byte | 60 − AC (per the hackdoc) | 244 | 59 / 55 | 63, 64, 65, 60, 63, 59 | AC 6 / 10 (manifest); roster 1 / 5 (v2 note) | **REFUTED as the displayed AC** (T13.11, verified-on-original (DOS FRUA, T13.11)): raw 55 and raw 50 both show AC 10 at DEX 10 with no items, and GENA/GENB (raw 55, DEX 18) show AC 6. Neither `65 − raw` nor `60 − raw` fits. The tool still writes `65 − --ac` here, for compatibility, with a warning. **Displayed AC, hypothesis**: `10 − DEX adjustment − item armour`, with DEX 10 → 0, 13 → 0, 16 → 2, 18 → 4 (measured; 16 and 18 are AD&D 1e values recalled from memory, matched by the two measured points). Other DEX values: not measured. Item armour: not measured |
| 386 | byte | "set to 48 for new character" | 245 | 52 / 52 | 57, 57, 57, 54, 55, 53 | — | **CONFLICT**: hackdoc 48, both samples 52. The generator writes 52 (the game's bytes); the savegame changes it with play |
| 387-394 | 8 bytes | armed block (repeats 171-178 for a wielded weapon) | 246 | 0,0 / 1,0 / 6,0 / 2,0 → d6+2 (both samples) | d8+4 (BARBARUS, LADY ILLIS, MALTIER), d8+3 (NIVLOC), d6+3 (CLARANA), d4+2 (STRANILLA) (the wielded item) | — | from-hackdocs; **sample-only**: the item in hand. The generator copies it only from a kit; with no kit it writes zeros |
| 395 | byte | current HP | 247 | 37 / 27 | 78, 84, 77, 56, 40, 36 | HP 37 / 27 | **verified-on-original** |
| 396 | byte | movement rate (adjusted) | 248 | 6 / 6 | 9, 9, 9, 12, 12, 12 | — | from-hackdocs. **Sheet, verified-on-original (DOS FRUA, T13.11)**: the sheet shows **12** for every zero-item character with 396 = 6 written (STR 10 to 18, DEX 10 to 18), and GENA/GENB (v2, 396 = 6) also show 12. The sheet does **not** show 396. Whether 396 drives movement in the dungeon is **UNTESTED**. The savegame values (9 with six items, 12 for Elves) are savegame-rule only; the cause is not established |
| 397 | byte | monster slot (0 for a PC) | 249 | 0 / 0 | — | — | from-hackdocs |

### 2.3 Inventory and special-ability records (after byte 397)

- **Items**: 18 bytes each (CCHFORM.TXT line 254; ITEM.TXT "each record comprising 18 bytes"). Both
  samples carry three items; the 54 bytes are identical in A and B (the same starting kit). The item
  contents are not decoded.
- **Special-ability records**: 10 bytes each (CCHFORM.TXT lines 261-271). The count is by race and class
  (lines 257-259): **Dwarf or Gnome +3, Elf, Half-Elf or Halfling +1, Paladin or Ranger +1**. The savegame
  shows exactly these counts: BARBARUS (Human Fighter) 0, LADY ILLIS (Human Paladin) 1, MALTIER (Half-Elf
  Ranger) 2, NIVLOC (Elf Thief) 1, CLARANA (Half-Elf C/MU) 1, STRANILLA (Elf Magic-User) 1.
  The **order** of the item and ability blocks in the file is not established (the hackdoc names only the sizes).

  **The record codes are now partly named.** SPECAB.TXT (David Knott, "Special Ability/Effect Codes") lists
  the default racial and class abilities, and the savegame's records use them:

  | Record in the savegame | Code | SPECAB.TXT line | Name |
  |---|---|---|---|
  | NIVLOC, STRANILLA (Elf) | 95 (0x5F) | 413 | Elf MR, default racial ability for Elf |
  | CLARANA, MALTIER (Half-Elf) | 18 (0x12) | 84 | Half-Elf MR, default racial ability |
  | LADY ILLIS (Paladin) | 8 (0x08) | 41 | Protected from Evil, default class ability for Paladin |
  | MALTIER (Ranger), second record | 105 (0x69) | 454 | Ranger Damage Bonus, default class ability |

  For Dwarf (THAC0 26, AC bonus 47 are racial defaults), Gnome (THAC0 7, AC bonus 48; "Short Guy MR" 97
  is listed for several races) and Halfling (no entry found), the full default sets and their counts
  (3, 3 and 1) are **not established**, so the tool still refuses them. The tool does not write any ability
  record. Note: the record's bytes 8-9 are 0x44 0x61 in the first of MALTIER's two records, not the 254 / 104
  "another follows" marker that CCHFORM.TXT lines 270-271 give (the last record has 0 / 0). In the base record,
  bytes 6-7 of every character with an ability are 44 61, and bytes 4-5 vary (00 00, 0A 00, 1E 00, 28 00, 32 00).
  This is a disagreement with the hackdoc's flag reading; not decoded.

Slot words 8-63 (CCHFORM.TXT lines 18-35): each 4-byte word is 0 when that slot is empty and non-zero
when it holds an item ("any other non-zero value"). They are NOT stale pointers, as Stage 1 suggested.
TESTA and TESTB have non-zero words in the same slots (8-11, 12-15, 16-19, 20-23) with different values.
A kit copy must copy all of 8..63, not only 8..11 (fixed in the generator).

## 3. The savegame (SAVGAMx.CSV)

Source: SAVGAM.TXT (David Knott, with notes by Merric Blackman and Michael Messinger; the hackdoc
itself says it is incomplete). The file is `<design>.DSN\SAVE\SAVGAMA.CSV` (10,285 bytes in HEIRS).
`VAULTA.DAT` is 916 bytes and is not decoded.

### 3.1 Header (SAVGAM.TXT offsets), read on the HEIRS save

| Offset | Field | SAVGAM.TXT line | HEIRS value | Reading |
|---|---|---|---|---|
| 16 | facing (0 N ... 4 S ... 7 NW) | 32 | 4 | south |
| 17 | game speed | 36 | 4 | — |
| 18 | current module (1-4 overland; 5+ dungeons) | 37 | 5 | dungeon 5 |
| 21 | initiated flag (4 if initiated) | 42 | 0 | — |
| 31 | party size | 58 | 6 | six records (matches 1037) |
| 33 | dungeon flag | 62 | 1 | dungeon |
| 66-67 | party column / row (dungeon) | 93-94 | 0 / 0 | — |
| 133 | initiation flag | 107 | 0 | — |
| 1024-1025 | party column / row | 128-129 | 0 / 0 | — |
| 1026 | facing (as 16) | 130 | 4 | agrees with 16 |
| 1029 | overland flag (3 overland, 4 otherwise) | 135 | 4 | not overland |
| 1031, 1033, 1035 | initiation (2 / 240 / 240 if initiated) | 140, 145, 151 | 0 / 0 / 0 | not initiated |
| 1034, 1036 | initiation (254 / 254 if initiated; 255 otherwise) | 148, 154 | 255 / 255 | not initiated |
| 1037 | party size | 157 | 6 | agrees with 31 |
| 1039 | start of the CCH records for the party | 161 | record 0 begins here | — |

The five initiation bytes agree: this HEIRS save reads as "not initiated".

### 3.2 The party block: the stride, now explained

The records start at 1039 and follow each other with no gap. Each record's length is
**398 + 18 × items + 10 × abilities** (the stride rule, §2). Stage 1 saw the strides 506, 516,
526, 480, 480 and could not explain the +10 and +20. They are the ability records:

| # | start | length | items (193) | abilities | name (offset−96 = start) |
|---|---|---|---|---|---|
| 0 | 1039 | 506 | 6 | 0 | BARBARUS (Human Fighter) |
| 1 | 1545 | 516 | 6 | 1 | LADY ILLIS (Human Paladin, female) |
| 2 | 2061 | 526 | 6 | 2 | MALTIER (Half-Elf Ranger) |
| 3 | 2587 | 480 | 4 | 1 | NIVLOC (Elf Thief) |
| 4 | 3067 | 480 | 4 | 1 | CLARANA (Half-Elf C/MU) |
| 5 | 3547 | 480 | 4 | 1 | STRANILLA (Elf Magic-User) |

The walk ends at 4027 (the party end). Each start equals the name offset minus 96 for all six,
which confirms the walk. The bytes after 4027 are NOT filler (2,466 non-zero bytes). SAVGAM.TXT line 164
calls them filler. The six names also recur further on: BARBARUS at 8731, LADY ILLIS 9129, MALTIER 9527,
NIVLOC 9925 (a 398-byte stride). CLARANA and STRANILLA would fall at 10323 and 10721, past the
10,285-byte end, so only four fit. The Stage-1 claim that all six recur at 8731..9925 was wrong.

### 3.3 What the tool does with a savegame, and what it does not

`python -I tools/ua_make_party.py savegame <SAVGAMx.CSV> [--check]` reads the file and never writes it:

- prints the header, the party walk, the decoded records, and the tail name hits;
- `--check` runs a **codec round trip**: each record's claimed fields are encoded from their decoded
  values into a zero buffer and compared with the source bytes, and `regenerate_record` must give back
  the source. Every row passes on the HEIRS save (`tests/test_ua_make_party.py`, skipped without G:).

This proves the field codec inverts the decoder on the six real records. It does **not** prove that a
new save can be built. The claim is limited to the claimed fields; the rest of each record is carried
through unchanged and not decoded (saves for non-Fighters, spell blocks, the ability codes, bytes 0-7,
the armed block of a non-kit record, and the whole tail).

### 3.4 What is missing before a save can be built

1. **The tail** (4027..10284): 2,466 non-zero bytes, a second copy of four party names at a 398 stride,
   and an unknown role. A builder cannot place a shorter party without knowing whether the tail shifts or
   is fixed-offset. Stage 1 said the same; the hackdoc says "filler", which the bytes contradict.
2. **Record bytes 0-7 and the ability codes**: pointers and flags written by the game; not decoded.
3. **Non-Fighter record bytes**: saves 131-135, base THAC0 and the armed block differ by class and level.
4. **Whether the game accepts a hand-built save** (the header flags, the second copy, `VAULTA.DAT`).

**Live experiment needed** (for the orchestrator; not run here): in a copy of the design, create TESTA and
TESTB (the samples are already game-written), play to a known state, use **Save Current Game**, and
byte-diff the new `SAVGAMA.CSV` against `HEIRS` and against the sample records. The diff settles the
tail's role and the party-size bytes. Then load a hand-built copy of that save and check it.

## 4. How the DOS file differs from `docs/char-record-layout.md` (Mac)

| Item | Mac doc says | DOS samples and hackdoc show | Verdict |
|---|---|---|---|
| Max HP | word at 82 (`CHAR_MAXHP` 82/83) | byte 129 (CCHFORM line 118); byte 82 is age | DOS differs; `boot.c` already uses 129 |
| AC | byte 385 is "60 − shown" | the samples fit 65 − shown, the hackdoc says 60 − AC (line 244). **T13.11: the displayed AC does not follow 385 at all.** Displayed AC = 10 − DEX adjustment − armour (hypothesis) | **refuted**: both mappings (section 5, row 1) |
| THAC0 | byte 384, displayed 60 − x | 384 = 60 − adjusted (line 243); 127 = 60 − base | agrees |
| Race, class, gender, alignment, name, abilities, XP, platinum, level, alive, HP, movement, item count | as the Mac doc | agree on every sampled value | agrees |
| File length | 398 base (port `.CHR`) | 398 + 18 × items + 10 × abilities | DOS adds both |
| File name | `CHAR%04d.CHR` (port) | `<NAME>.CCH` in `SAVE` | DOS differs |

## 5. Disagreements (every one, both sides reported)

Hackdoc = CCHFORM.TXT or SAVGAM.TXT. Stage 1 = the previous table. Samples = TESTA/TESTB and the HEIRS savegame.
"Samples support" says which side the game's bytes back.

| # | Field | Hackdoc says | Stage 1 said | Samples (and savegame) show | Samples support | Tool now |
|---|---|---|---|---|---|---|
| 1 | AC (385) | 60 − AC (line 244) | 65 − raw (hypothesis) | The TESTA/TESTB manifest shows AC 6 / 10 with raw 59 / 55. A later roster reading shows AC 1 / 5 for the same two (v2 note; the worn kit state is not recorded). **T13.11 (live):** raw 55 and raw 50 both show AC 10 at DEX 10 with no items, so the byte is not the displayed AC | **Neither mapping**: `65 − raw` and `60 − raw` are refuted (verified-on-original (DOS FRUA, T13.11)) | `--ac` writes `65 − AC` to 385 only, with a warning that it has no visible effect. Displayed AC: hypothesis (`10 − DEX − armour`); armour not measured |
| 2 | 386 | "set to 48 for new character" (line 245) | 0x34 constant | 52 / 52; savegame 53-57 | **samples (52)** | writes 52 |
| 3 | 146 + class | 146 = Read Languages (thief skill, line 144); 148 = warrior level (line 148) | "level mirror at 146 + class" (hypothesis) | 146 = 0 for Fighter; 146 = 35 in the Thief; 152 = 0 in the Thief (level 7) | **hackdoc** (the mirror is refuted) | mirror removed |
| 4 | 12-23 | slot flags: non-zero when an item is held (lines 18-23) | "stale Mac pointers" (not known) | non-zero in the same slots for both samples | **hackdoc** | whole slot block 8..63 copied from a kit |
| 5 | 4-7 | special-ability flags, 0 if none (line 14) | "spell-list head" (from reference source), zero | 0 for BARBARUS (no ability); non-zero for the five with abilities (the bytes read 00004461, 0A004461, ...) | **hackdoc** (the rule matches all six); the zero value agrees, the name is the hackdoc's | written as 0 (no abilities are generated) |
| 6 | 94 | status, 0 = Okay (line 90) | "conscious flag" | 0 in all six | value agrees; **name** is the hackdoc's | status |
| 7 | 86-87 | encumbrance in coins, reset by UA (line 43) | "carried weight" (hypothesis) | 675 with the three-item kit | not decided by the samples; **hackdoc** wording | copied from a kit only |
| 8 | 177-178 and the +1 damage | damage bonus, stored (line 176) | "1D2+1: not stored" | stored bonus 0; the manifest shows +1 | **samples store 0**. **T13.11 (sheet):** 1D2 at STR 10, 1D2+1 at STR 16 (v2), 1D2+2 at STR 18: the bonus follows STR, not these bytes | unchanged (0); the measured STR points are in the manifest notes only |
| 9 | 184 | HP as rolled, ignoring CON and draining (line 196) | "not known; 33 / 27" | 33 / 27 for TESTA / TESTB (max 37 / 27); savegame differences fit CON | **hackdoc** and the CON hypothesis | written (hypothesis) |
| 10 | Race 6, Monster | "Monster" (line 52) | — | not generated | — | refused |
| 11 | Knight (1), Monk (7) | "Not Used" (lines 54, 60) | in the class table | not seen | **hackdoc** | refused |
| 12 | Dwarf, Gnome, Elf, Half-Elf, Halfling, Paladin, Ranger | +1 to +3 ability records (lines 257-259) | "length 398 + 18 × items" | the savegame has the records and its strides include them | **hackdoc** (and the savegame) | refused (the old output was the wrong length) |
| 13 | Gender 1 | Female (line 86) | refused (not observed) | 1 in LADY ILLIS, CLARANA, STRANILLA (game-written, not manifest) | **savegame** | accepted |
| 14 | 137 | current level (line 135) | constant 4 | 6 in a level-6 party | **hackdoc** | = level (a bug fixed) |
| 15 | 148 | warrior level (line 148) | 146+class mirror | 6 for Fighter / Paladin / Ranger; 1 for Thief / MU / C/MU | **savegame** | rule added |
| 16 | 183 | item-use indicator (lines 180-188) | "bonus sum" (not known); constant 8 | 8, 64, 64, 4, 3, 1 | **hackdoc** and savegame | by class |
| 17 | Byte 179 | 60 − base AC (line 177) | "the Mac doc says base AC; not confirmed" | 50 / 50 (base 10) | **hackdoc** | written |
| 18 | Savegame tail | "data after the last CCH record is filler" (SAVGAM.TXT line 164) | filler not discussed | 2,466 non-zero bytes after 4027; a second copy of names | **samples** (the tail is not filler) | reported, not decoded |
| 19 | Second party copy | (not in the hackdoc) | "six names at 8731..9925" | four names at 8731..9925; the last two fall past EOF | **samples** | corrected |
| 20 | Savegame header | party size at 31 (line 58) | "party count hypothesis" | 6 at 31 and at 1037 | **hackdoc** (now agrees) | decoded |
| 21 | Record stride | "398 + 18 per item" (line 254) | "+10 or +20 unexplained" | the +10 steps are the ability records of the hackdoc rule | **hackdoc** (matches all six records) | the stride rule |
| 22 | Movement (396) | adjusted movement (line 248) | "6 for a Human Fighter" | 6 (Human kit), 9 (Human, six items), 12 (Elves). **T13.11 (sheet):** 12 for every zero-item character whatever 396 holds (6 written) | **T13.11 for the sheet**; the load-dependence is still from the savegame | default 6 kept; the sheet ignores 396; dungeon effect UNTESTED |
| 25 | THAC0 at STR 18 (sheet) | 60 − adjusted THAC0 (384) (line 243) | 384 = 60 − THAC0 | the generator writes 42 (THAC0 18) and the STR 18 sheet shows 17 (T13.11). TESTB's 43 shows 17 | **T13.11** (measured STR points) | 384 written as the default; the STR bonus is not in the byte (hypothesis) |
| 23 | Exceptional STR (124-125) | percentile (line 111) | "zero" | non-zero for STR-18 Fighter types in the savegame | **savegame** | generator writes 0; gap |
| 24 | Corpus | (present) | "hackdoc corpus not present" (Stage 1) | present at D:\Modding\GoldBoxEditor\hackdocs | — | — |

Where the hackdoc and the samples agree (the bulk), the tool's value is kept and labelled from-hackdocs.
Where they disagree, the tool keeps the value the game wrote (rows 1, 2, 8, 9, 18) and reports the other side.

## 6. What is not known and what would settle it

- AC: byte 385 is refuted as the input (T13.11, row 1). Open: the item armour values (not measured); DEX 15, 17 and 19+ (not measured); and whether byte 179 is the base-AC control. The live check is `--base-ac 5` at DEX 10, which should show AC 5 (`ua-make-party.md` section 3.1). The displayed-AC formula stays a hypothesis.
- 386: why 52 at creation in both samples when the hackdoc says 48 (row 2). A different version of the game is possible; unknown.
- The saves (131-135) for classes other than the Fighter row: from the savegame only, and they vary with level.
- Base THAC0 (127) for levels other than 4: the savegame shows 16 at level 6 for a Fighter; the generator's `22 − level` is not that progression.
- Movement (396): the sheet ignores it (T13.11); its dungeon effect is untested. The armed block (387-394) with no kit.
- The HP-rolled rule (184) fits 6 of 7 savegame records; the Ranger does not fit.
- The item and ability order in the file (count-only sizes are given).
- The female Fighter's and other races' saves, thief skills and spells: not generated.
- The savegame tail and the whole save: section 3.4.
