Status: static locator and manifest proposal for FRUA area 10; `playable: false`. Nothing is loaded, emulated, patched or written under the install; no design was changed.

# Pool of Radiance random encounters: where the code is, what it needs, what FRUA can express (T12.23)

Date 2026-11-25. Tool: [tools/por_random_encounters.py](../tools/por_random_encounters.py). Tests: [tests/test_por_random_encounters.py](../tests/test_por_random_encounters.py). Output (git-ignored, retail text): `data/work/por-random-encounters/` (`por_random_encounters.json`, `por_random_encounters.md`, `manifest.json`).

Question: the original showed two random encounters on value-0 cells of the slums (ECL2/20, GEO2/20, FRUA area 10): goblins ("YOU HAVE SURPRISED A PARTY OF") and kobolds ("YOU SPY A GROUP OF SEEDY-LOOKING ..."). Route evidence is in [por-route-live.md](por-route-live.md). Which script code prints them, under what trigger and odds, with which monster groups, and what FRUA can express?

## Answer in brief

- **Found.** The encounter code is in ECL2 block 20. A cell's plane-2 byte (its low 7 bits) selects a handler. Handler 0 holds the encounter: gates, a roll, a kind pick, a name, group tables, a surprise outcome, an opener and a menu.
- **Trigger (static).** On arrival on a cell whose plane-2 value has low 7 bits 0 (values 0 and 128: 98 + 16 = 114 cells in GEO2/20), four gates are checked (a flag, the k = 0 test, a counter, and the roll threshold). A roll then has to reach 13 or more. The roll is RANDOM 0..13 plus a bonus of +4 when `[6DCA] = 1` and +5 when `[4A0B] = 0xFF`. The bonus states are not measured, so the chance is a range: 1/14 to 10/14 per check (inclusive RANDOM), or 0 to 9/13 (exclusive). No single number is supported.
- **Groups (static + name join).** RANDOM 0..2 picks the kind. The kind names are KOBOLDS., GOBLINS., ORCS. Group table `[9827]` holds the monster ids 0, 2, 4, which in the MON2 record names are KOBOLD, GOBLIN GUARD and ORC. FRUA exact stock ids: KOBOLD = 1, ORC = 3. GOBLIN GUARD has no exact FRUA name (FRUA GOBLIN = 2 is not applied).
- **FRUA mechanism.** A per-cell event (cell byte 4 = event index + 1, 100 events) of type 33 (one group picked uniformly from up to six slots) gated by condition type 5 (a percent roll, `jt485(100) <= param`). It can express the roll and the group pick. It cannot express the PoR state gates, the pre-combat menu, the surprise outcome, or the PoR openers.
- **Per area.** Five of the 29 ECL blocks have the full shape (ECL2/20 and ECL8/29 with four openers and three names; ECL6/25, ECL7/26 and ECL8/27 with printed openers and a longer name list). Five more are partial: ECL1/18 has the name dispatch and a menu but no roll and no opener; ECL2/9, ECL2/15, ECL4/21 and ECL5/4 have printed text and menus but no dispatch. Nineteen are absent in the decoded walk.
- **Side finding (T12.19).** The cell-dispatch rule (H-T, [por-ecl-cell-dispatch.md](por-ecl-cell-dispatch.md)) found no qualifying ON_GOTO in ECL2/20. The reason: after the AND writes `[6E82]`, a linear search copies it into `[9800]` (0x00A4 to 0x00C7), and the 21-entry ON_GOTO selects on `[9800]`, not on `[6E82]`. The H-T rule did not model that search. This is a lead for the H-T owner; no shared file was edited.

## Code path, ECL2 block 20 (offsets are block offsets; decoded with `spec-menus`)

| step | offset | instruction | reading |
|---|---|---|---|
| header slot 1 | 0x0077 | `SAVE`, `PICTURE`, `AND [0xC04F] & 0x7F -> [6E82]` at 0x0089 | cell entry reads the plane-2 word |
| search | 0x00A4 to 0x00C7 | `SAVE [9800]=0`; loop: `COMPARE [9800],[6E82]; IF_EQ; GOTO 0x00CB`; bound `COMPARE [9800],0x14; IF_GT -> EXIT`; `ADD [9800]+1; GOTO 0x00AA` | finds k = `[6E82]` |
| dispatch | 0x00CB | `ON_GOTO [9800]`, 21 entries | entry 0 = 0x01A7 (k = 0), entry 1 = 0x051C (k = 1, the orc fight of value 129) |
| entry 0 | 0x01A7 | `PARTYSTRENGTH [9808]` | start of the encounter handler |
| gate | 0x01B1 | `COMPARE [4ABB],0xFE; IF_GE -> EXIT` | exit when `[4ABB] >= 0xFE` (flag, unknown) |
| message | 0x01B9 | `COMPARE [4A00],0xFF; IF_NE -> PRINTCLEAR` | first-entry text of the slums, once |
| latch | 0x0226 | `SAVE 0xFF -> [4A00]` | set after the first pass |
| gate | 0x0232 | `COMPARE 0,[6E82]; IF_NE -> EXIT` | continue only when k = 0 |
| gate | 0x023A | `COMPARE [4A80],0x0F; IF_GE -> EXIT` | exit when `[4A80] >= 15` (counter; see below) |
| roll | 0x023C | `RANDOM 0x0D -> [980F]` | 0..13 (inclusive, H-RND) |
| bonus | 0x0248 | `COMPARE [6DCA],1; IF_EQ; ADD +4 -> [980F]` | +4 when `[6DCA] = 1` |
| bonus | 0x0258 | `COMPARE [4A0B],0xFF; IF_EQ; ADD +5 -> [980F]` | +5 when `[4A0B] = 0xFF` |
| threshold | 0x0262 | `COMPARE [980F],0x0C; IF_LE -> EXIT` | continue only when the sum is 13 or more (H-CMP) |
| strength | 0x026A to 0x0283 | `DIVIDE 3`, `MULTIPLY 2`, `+5 if [4A0B]=0xFF` on `[9808]` | party strength for the later bugbear test |
| kind | 0x028C | `RANDOM 0x02 -> [6E7F]` | 0..2, uniform under H-RND |
| name | 0x0292 | `ON_GOTO [6E7F]`, 3 entries: 0x02A1 `SAVE 'KOBOLDS.'`, 0x02B3 `'GOBLINS.'`, 0x02C5 `'ORCS.'` -> `[9890]` | the kind name |
| groups | 0x02D1 to 0x02F9 | five `GETTABLE` by `[6E7F]`, tables at 0xB6E3, B6E6, B6E9, B6EC, B6EF | see the table below |
| surprise | 0x0303, 0x030A | `PARTY_SURPRISE [9802],[9803]`; `SURPRISE [9802],[9803],0,0` | outcome read as `[6DCB]` at 0x0315 (the write is inside the engine; not established) |
| branch | 0x0315 | `[6DCB] = 1` falls through to a direct fight (`SETUP_MONSTER [9827], 2, [6E80]` at 0x0320) | an ambush, no menu |
| branch | 0x0376, 0x0381 | `[6DCB] = 3` -> 0x0403 ("BUMP INTO SOME"); `[6DCB] = 2` -> 0x04BC ("SURPRISED A PARTY OF") | fixed openers |
| branch | 0x038C | otherwise `RANDOM 0x01 -> [9802]`: 0 -> 0x045A ("SPY A GROUP OF SEEDY-LOOKING"); 1 -> 0x039D ("APPROACHED BY SOME ANGRY") | 1/2 each under H-RND |
| menu | 0x03C7, 0x041F, 0x0480, 0x04E0 | `ENCOUNTER_MENU` (14 operands); the opener is in `[982C]` | the four openers each have one menu |
| choice | 0x03F1, 0x0448, 0x04AA, 0x050A | `ON_GOTO [9802]`, 4 entries | the menu's result selects the outcome (labels not decoded) |

The name in the text is built from `[9890]` (copied to `[984A]` before the menu). The openers are stored as SAVEs into `[982C]`, the prefix the menu reads.

Consistency with the route ([por-route-live.md](por-route-live.md)): the goblin encounter at (14,7) is the `[6DCB] = 2` opener with kind 1 (GOBLINS.); the kobold encounter at (13,7) is the `[9802] = 0` opener with kind 0 (KOBOLDS.). Both paths exist in the code. The two menus have identical decoded operands, but the route showed different choice labels (PARLAY and ADVANCE). That difference is not in the ECL operands; it is engine-side and not established.

### Gates and their status

- Reading: IF_* runs the next instruction when the condition holds (H-IF). Supported inside ECL2/20 by the search loop, which only works this way.
- Reading: COMPARE a, b; IF_op tests "a op b" (H-CMP). Supported by the loop bound (`[9800] > 20` must exit, so `IF_GT` with a = `[9800]`). The same convention is used for IF_LE.
- `[4ABB]`, `[4A80]`, `[4A00]`, `[4A0B]`, `[6DCA]`: written or read in this block at the sites cited. Their values during play are not measured. `[6DCA]` is never written in ECL2/20. `[4A80]` is cleared at 0x0E4B and incremented at 0x182C and 0x1847, in branches that follow a COMBAT at 0x180E. `[4A0B]` is set to 0xFB at 0x0D44 and to 0xFF at 0x0E51, after the old-woman encounter.
- `[6DCB]`: read at 0x0315, 0x0376, 0x0381; written by `SAVE 0` at several sites (0x0151, 0x0553 and others). The SURPRISE result is assumed to land there. Not established.

## Odds

Per check on a k = 0 cell that passes the gates: the encounter happens when `value + bonus >= 13` (value from RANDOM 0..13). The bonus states are not measured.

| reading of RANDOM 13 | no bonus | +4 ([6DCA]=1) | +5 ([4A0B]=FF) | both |
|---|---|---|---|---|
| inclusive, 0..13 (14 values) | 1/14 (7.1 %) | 5/14 (35.7 %) | 6/14 (42.9 %) | 10/14 (71.4 %) |
| exclusive, 0..12 (13 values) | 0 | 4/13 (30.8 %) | 5/13 (38.5 %) | 9/13 (69.2 %) |

- The kind is then uniform over three (inclusive) or over two (exclusive: ORCS can never be picked).
- The opener choice does not change whether an encounter happens, only which text and menu follow. Under inclusive RANDOM, the ambush (`[6DCB] = 1`) and the openers all start a fight. The probability of each `[6DCB]` value is not established.
- Value 128 is in the same handler (`128 & 0x7F = 0`), with no 0x80 test on this path. Under the static reading, the six route arrivals on value-128 cells were eligible. Their silence is arithmetic, not a contradiction: with per-check chance p, six misses have probability (1-p)^6, about 0.64 at 1/14, 0.07 at 5/14, 0.03 at 6/14, 0.0005 at 10/14. So the observation supports a low chance or a closed gate. It does not decide the reading.

## Monster groups

Table `[9827]` (GETTABLE at 0x02F9, table at block offset 0x1DF1, one byte per kind, three bytes per table). Its use as operand 0 of ENCOUNTER_MENU and SETUP_MONSTER makes it the monster-id role. The role is read from those encounter sites only, because `[6E80]` is also a LOAD_MONSTER id elsewhere (0x18B2), so the role test counts the encounter sites and nothing else.

| kind | text | `[9827]` value | MON2 record name (exact) | FRUA stock (exact name) |
|---|---|---:|---|---|
| 0 | KOBOLDS. | 0 | KOBOLD | 1 (KOBOLD), mapped |
| 1 | GOBLINS. | 2 | GOBLIN GUARD | none exact (FRUA GOBLIN is 2 by word only; not applied) |
| 2 | ORCS. | 4 | ORC | 3 (ORC), mapped |

Other tables (role not established, reported as hypotheses): `[6E80]` = 0, 2, 4 is the picture candidate (ENCOUNTER_MENU and SETUP_MONSTER operand 2). `[9805]` and `[9806]` = 6, 6, 9 are read as counts (hypothesis; 9 is not a MON2 record id, so these are not ids). `[6DC1]` = 2, 2, 2 is constant and unexplained.

The kind's text agrees with the first word of the record name for all three (KOBOLDS. with KOBOLD, GOBLINS. with GOBLIN, ORCS. with ORC). That is agreement of words, not identity.

## Per area (all 29 ECL blocks)

Static verdict on the decoded walk (`spec-menus`). Shape = opener (a SAVE into the menu prefix, or a PRINTCLEAR text before the menu) + a name dispatch (ON whose entries SAVE one-word monster names) + a RANDOM whose variable is that ON's selector + ENCOUNTER_MENU.

| area | block | verdict | openers | kind names | dispatch entries | coverage |
|---|---:|---|---|---|---:|---:|
| 2 | 20 | same-shape | 4 SAVE-prefix | GOBLINS., KOBOLDS., ORCS. | 3 | 0.999 |
| 8 | 29 | same-shape | 4 SAVE-prefix | GNOLLS, KOBOLDS., LIZARDMEN. | 3 | 0.989 |
| 6 | 25 | same-shape | 4 PRINTCLEAR | ANHKHEG, CENTAURS, QUICKLINGS, SOLDIERS, THIEVES, THRI-KREENS, TIGERS | 20 | 0.969 |
| 7 | 26 | same-shape | 4 PRINTCLEAR | BANDITS, DRIDERS, KOBOLDS, MERCHANTS, NOMADS, STIRGES | 18 | 0.903 |
| 8 | 27 | same-shape | 4 PRINTCLEAR | GNOLLS, HIPPOGRIFFS, KOBOLDS, MINOTAURS, TROLLS, WYVERNS | 20 | 0.958 |
| 1 | 18 | partial | none | GOBLINS, HOBGOBLINS, OGRES, ORCS | 9 | 0.99 |

- ECL1/18 has the name dispatch and a menu but no RANDOM feeding the dispatch and no opener in the walk. Partial.
- Blocks with a menu and no name dispatch (ECL2/9, ECL2/15, ECL4/10, ECL4/21, ECL5/4, ECL5/6, ECL7/17) are partial or absent: other text and other menus.
- The ECL6/25, ECL7/26 and ECL8/27 family is the same code shape with a longer kind table (18 to 20 entries) and printed openers. Only the locator was run on them: their odds, menus and monster ids are not traced.
- Nineteen blocks are absent. Several stop early in the decoder (coverage down to 0.45 in ECL5/4). Absence is a verdict on the decoded part. The raw columns in the JSON search the block bytes for the packed text; the kind-name hits in other blocks sit in fixed fight text ("A SCREAMING HORDE OF KOBOLDS ATTACKS THE PARTY"), not in an encounter.

## FRUA: what exists in the engine and the format

All citations were checked by reading the source line (the test `test_frua_citations_still_match_the_source`).

- **Cell to event.** A MAP cell's byte 4 is the event index + 1 (0 = none), read on landing (`src/engine/boot.c:18266`, `special = jt201(...)`). The production branch dispatches it on every landing (`boot.c:18434`, `l709e(special)`). Events live in ENCR: 100 events x 20 bytes (`docs/geo-format.md:128`; `tools/geo.py` EVENT_SIZE = 20).
- **Gate and roll.** `l694e` (`boot.c:4329`) is the validity gate and the condition evaluator; it is called before each dispatch (`boot.c:4775`). Gate C: a once-only event (bit 0 of byte 1) that already fired is invalid (`boot.c:4352`). Condition type 5 is the percent roll: `case 5: if (jt485(100) <= ev[2]) result = 1;` (`boot.c:4366`; `docs/geo-format.md:150`). So the chance for parameter p is (p+1)/100.
- **Combat.** Type 1 runs all groups; type 33 picks one (`docs/geo-format.md:182`). `case 33: l159a(ev, 1)` (`boot.c:4844`). The pick is `sel[jt485(nsel)]` over the valid slots, a slot being valid when its count (`& 31`) and id are non-zero (`boot.c:53606`). The pick is uniform over valid slots.
- **Slot format.** Six slots at `ev[8+2s]` (count, 1..31; `tools/geo.py:316`) and `ev[9+2s]` (monster id 1..255, the MONST library; `tools/geo.py:317`). Six slots maximum (`tools/geo.py:300`). Combat decoder: `tools/geo.py:273` `combat()`; builder `set_combat` at `tools/geo.py:295`.
- **Picture, text, surprise.** Picture byte 6 (0 none, below 240 sprite, 240 and above big picture); text id bytes 4 and 5 (a little-endian index into the area's string table); surprise bits in byte 8 (`docs/geo-format.md`, combat layout).
- **Rest-time roll.** `l0e3e` (`boot.c:78842`) is a random-encounter roll per zone, called only from the rest loop (`boot.c:79163`). Zone = cell byte 5, bits 2 to 4 (`docs/geo-format.md`). It runs while resting, not on a step. It is not the walking encounter the PoR code implements.

### What FRUA cannot express (static)

- The PoR state gates: a counter (`[4A80] < 15`), flags that latch (`[4ABB]`, `[4A00]`), and the bonuses from `[6DCA]` and `[4A0B]`. FRUA conditions are: always; design flag set/clear (`rec[param+69]`); party class/state bands; percent; facing; once-only. There is no counter. A design flag can emulate a latch, not a count.
- The ENCOUNTER_MENU choice. A type 33 event goes straight into combat; `l159a`'s selection is over group slots, not over menu choices.
- The surprise roll and the openers. No FRUA equivalent is documented; the surprise bits are a separate field.
- The PoR picture ids (0, 2, 4) and the PoR openers as text. The openers must be authored in the area's string table (not done here).

## Manifest proposal: FRUA area 10 (`manifest.json`)

Not applied. Every field carries a label. `design_changed: false`.

| field | proposal | label | basis |
|---|---|---|---|
| area | 10 = GEO2/20 | observed | [por-game-module.md](por-game-module.md) |
| cells | plane-2 & 0x7F == 0: 98 at value 0 + 16 at value 128 = 114 | observed (count), static (rule) | census of GEO2 block 20 |
| event | one shared type-33 event index for all k=0 cells | hypothesis (design choice) | `special` is an index; sharing is allowed |
| condition | type 5, param 7 (8 % per check) | static (type), hypothesis (param) | 7 is nearest to the PoR no-bonus inclusive reading (1/14) |
| once-only | false | hypothesis | PoR re-rolls on each eligible arrival |
| chain | 0 | static | no follow-on |
| slots | 3: KOBOLD (id 1, count 6), GOBLIN (id unset, count 6), ORC (id 3, count 9) | observed (ids 1 and 3, by exact name), hypothesis (counts, slot 2 id) | the table reads and the name join |
| picture | 0 | hypothesis | PoR picture ids are not mapped |
| text | 0 (none) | static | no FRUA string for the openers |
| surprise bits | 0 | hypothesis | no mapping |

Open decision for the owner: slot 2 (GOBLIN GUARD). The name is not exact in FRUA. The closest stock name is GOBLIN (id 2). Using it is a choice, not a finding; the manifest leaves it unset.

Expected outcome of the proposal, if the reading holds: about 8 % of eligible arrivals start a fight of one random kind. The PoR chance with the bonuses is higher (up to 71 % under the inclusive reading). A single FRUA parameter cannot match all bonus states, so the proposal is a lower bound.

## Limits

- The trigger is static. Reach from the header slots is not the same as a step in play. Slot 1 is taken as the cell entry on the evidence of the plane-2 read; the entry trigger (step, turn, or both) is not established.
- Gate state values, the SURPRISE outcome distribution, and the menu labels are not measured.
- Operand roles (RANDOM range, COMPARE order, IF arms) are hypotheses with the readings above; the search loop supports H-IF and H-CMP, and H-RND is supported only by the ON counts (n+1 entries after RANDOM n at three sites).
- The GETTABLE tables are read as one byte per kind, three kinds per table (H-TAB). The byte values for the monster-id role match the MON2 record names; a different element size would change the table reading.
- ECL6/25, ECL7/26, ECL8/27 and ECL8/29 are located, not traced.
- The tool's roll check is by offset for ECL2/20 only (`ROLL_SITE`). It refuses (status `shape-mismatch`) if the layout differs.
- No runtime evidence: no emulator, no route re-run.

## Live check (how to confirm or reject)

1. **Reading of RANDOM (cheap).** An orc random encounter (kind 2) would contradict the exclusive reading (RANDOM 2 then never gives 2). Count kinds over about 60 encounters with the route driver (see [por-route-live.md](por-route-live.md)); both kobold and goblin outcomes alone do not decide it.
2. **Roll value.** Read `[980F]` at the threshold (0x0262). A value of 13 with no bonus would contradict the exclusive reading, and would confirm the inclusive reading.
3. **Gate state.** The route dumps exist (`data/work/por-route-live/run1/`: `records.jsonl` and a 1 MiB dump per key). The DS offsets of `[4A80]`, `[4A0B]`, `[6DCA]`, `[4ABB]` are not mapped to them yet; map them first (e.g. from the known plane-2 byte, which the route doc matched at `0x1B4B1`), then log the four values at each arrival on a value-0 cell. That gives the odds per bonus state.
4. **Frequency.** Walk to one value-0 cell and back about 100 times with the same party (save/load between runs): the per-arrival encounter rate is then measurable and comparable with the table above.

## Not established

- That slot 1 runs on every landing (versus only on some events).
- The bonus states and the gate counter values during play.
- The SURPRISE outcome distribution, the menu choice labels and what the engine does with `[6DCB]`.
- The roles of the count tables `[9805]`, `[9806]` and the constant `[6DC1]`.
- The FRUA picture and text mapping of the PoR openers.
- Whether the same encounter families (ECL6/25, ECL7/26, ECL8/27, ECL8/29) are reached in play, and their odds.

## Found and not fixed

- The H-T rule ([por-ecl-cell-dispatch.md](por-ecl-cell-dispatch.md)) does not model the linear search in ECL2/20. Its "no qualifying ON" result for ECL2/20 has this explanation. Not edited (shared doc).
- The decoder stops before the end of the block in 24 of the 29 blocks, so the absent verdicts are coverage-limited (see the per-area `decoded / len` column in the JSON).
- The PRINTCLEAR opener rule is broad (any text printed before a menu variable). It gives the same-shape verdict to the ECL6/7/8 blocks; the menus there were not traced.

## Reproduce

```sh
python tools/por_random_encounters.py --install "G:/Games/Pool of Radiance" --frua "G:/Games/Unlimited Adventures" -o data/work/por-random-encounters
python -m pytest tests/test_por_random_encounters.py -q -p no:cacheprovider
```

Test counts: **18 passed, 3 skipped** with `OPENUA_POR_INSTALL` and `OPENUA_FRUA_DOS` unset; **21 passed** with both set (and 21 passed with only `OPENUA_POR_INSTALL`). The real-install tests check the block shape, the offsets above, the table values and the names, two byte-identical runs, that the install hashes are unchanged, and the refusal of an output folder inside the install. The synthetic tests cover the assembler-built shape, the string-absent, unresolved-selector and roll-variable negatives, table bounds (out of block, in header), the monster join (exact, unmatched, no record, no id role), the 6-bit packing, the odds, the roll shape check, output refusals, and the FRUA citations.

## Files

- `tools/por_random_encounters.py` (new): the locator, the join, the manifest builder. Reads ECL and MON through `por_ecl`, `por_ecl_cell_dispatch`, `por_monster_area_map` and `por_plane2_census`.
- `tests/test_por_random_encounters.py` (new).
- `docs/por-random-encounters.md` (this file, new).
- `data/work/por-random-encounters/` (git-ignored): `por_random_encounters.json`, `por_random_encounters.md`, `manifest.json`.
