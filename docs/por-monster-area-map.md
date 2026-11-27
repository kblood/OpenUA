# Pool of Radiance monsters per area: LOAD_MONSTER map (T12.11, M6 / M5)

Status: MAP-HYPOTHESIS, `playable: false`. Read only. Nothing here is a FRUA module, event or encounter; no monster is loaded, and no FRUA monster is chosen for an unmapped PoR name.

Tool: [tools/por_monster_area_map.py](../tools/por_monster_area_map.py). Tests: [tests/test_por_monster_area_map.py](../tests/test_por_monster_area_map.py). The per-block output is git-ignored under `data/work/por-monster-area-map/run1/` (names included there, not here). The re-run (T12.13) is `run2/`, with the same tables plus the reviewed suggestion table.

## Question

For each PoR script block (ECL1 to ECL8, 29 blocks), which monsters does it load, and which FRUA stock monster does each PoR monster map to by exact name? The first operand of `LOAD_MONSTER` (opcode 0x0B, GoldBox-derived name) is the monster id only as a hypothesis, so the first step is to test that reading against the monster catalogue.

## What was run

```
python tools/por_monster_area_map.py --install "G:/Games/Pool of Radiance" --frua "G:/Games/Unlimited Adventures" --out data/work/por-monster-area-map/run1
python tools/por_monster_area_map.py --install "G:/Games/Pool of Radiance" --frua "G:/Games/Unlimited Adventures" --out data/work/por-monster-area-map/run2
```

Inputs (sha256 in the git-ignored JSON): `ECL1.DAX` to `ECL8.DAX` (29 blocks), `MON1CHA.DAX` to `MON8CHA.DAX` (172 records, 285 bytes each), `DISK2/MONST.GLB` (127 FRUA monsters, sha256 `b402b28f…`, the same file in run1 and run2). Exit 0 for both runs. The install was not written.

Tests: `python -m pytest tests/test_por_monster_area_map.py -q -p no:cacheprovider` gives **23 passed, 1 skipped** with `OPENUA_POR_INSTALL` and `OPENUA_FRUA_DOS` unset (the real-data test skips). With both set (`G:/Games/Pool of Radiance`, `G:/Games/Unlimited Adventures`) it gives **24 passed**. The synthetic tests build small DAX, ECL, MON and HLIB files in `tmp_path`, and cover the join, the verdict rule, the controls, the name rule (including a FRUA record with a longer printable run at its start), the review table, the fight groups, refusals, determinism and no write to the install. The FRUA fixture records are real-format: big-endian 450, then PackBits, with the name at +96.

## Method

1. **Walk.** Each ECL block is walked with `tools/por_ecl.py` `walk_block` under both framings, separately. The monster-related opcodes kept are LOAD_MONSTER 0x0B, SETUP_MONSTER 0x0C, APPROACH 0x0D, CLEARMONSTERS 0x1C, PARTY_SURPRISE 0x22, SURPRISE 0x23, COMBAT 0x24, ENCOUNTER_MENU 0x29 and PARLAY 0x2C. Their names are the decoder's table, unverified.
2. **Join.** A literal operand (decoder codes 0x00 and 0x02) is joined to the TOC block ids of the MON archives. The rule: the same-numbered archive first (`same-area`); else the one other archive that holds the id (`other-area`); else `ambiguous-other-areas` or `unresolved`. Area n is ECL n and MON n. Global resolution (any archive) is reported beside it.
3. **Controls.** Each literal value is also tested shifted by +50 (mod 256), and as a uniform random value 0..127 from a fixed seed.
4. **Verdict rule.** Operand 0 is an id when, over all literal operand-0 values, the same-area rate is at least 0.9 and exceeds the shifted control by at least 0.5; and on the sites where operand 0 and operand 2 differ, operand 0 is at least 0.9 and operand 2 is at least 0.5 lower. **The rule was written after an exploratory look at ECL2/20 and at the GoldBox claim that LOAD_MONSTER (#5,#1,#5) names monster 5, so this is not a blind test.**
5. **Name join.** A PoR record's name is normalised (upper case, single spaces) and matched exactly to the FRUA names read by `tools/por_frua_event_census.py` `load_root_monsters`. Since T12.13 the FRUA name is the structured name field (see "FRUA name field" below), not the longest regex candidate. A name shared by two FRUA ids is `ambiguous`. A name with no exact match is `unmapped`, with near-miss suggestions (abbreviation expansion such as LDR to LEADER, or difflib ratio at least 0.8). Suggestions are never applied. The `unmapped_review` table (below) lists the closest stock names for every unmapped PoR name, each `reviewed: false`.
6. **Observed fights.** For each fight, every SETUP_MONSTER with the fight's picture block opens a candidate group: the LOAD sites after the last CLEARMONSTERS before the next COMBAT. Picture blocks come from [por-setup-monster-picture-rule.md](por-setup-monster-picture-rule.md) and [por-event-picture-match.md](por-event-picture-match.md): 129 to block 4, 134 to block 0.

## Operand reading (LOAD_MONSTER)

Literal values joined to the MON block ids of the same area.

| framing | operand | literal | same-area | shifted control | random control | global (any archive) |
|---|---|---:|---:|---:|---:|---:|
| conservative | 0 | 28 | 28/28 (1.000) | 4/28 (0.143) | 3/28 (0.107) | 1.000 |
| conservative | 1 (count) | 25 | 8/25 (0.320) | 3/25 (0.120) | 4/25 (0.160) | 0.960 |
| conservative | 2 (picture) | 28 | 19/28 (0.679) | 4/28 (0.143) | 4/28 (0.143) | 0.964 |
| spec-menus | 0 | 206 | 206/206 (1.000) | 13/206 (0.063) | 29/206 (0.141) | 1.000 |
| spec-menus | 1 (count) | 193 | 56/193 (0.290) | 45/193 (0.233) | 35/193 (0.181) | 0.974 |
| spec-menus | 2 (picture) | 208 | 136/208 (0.654) | 13/208 (0.062) | 34/208 (0.164) | 0.962 |

Differing sites (operand 0 is not operand 2): conservative 13, spec-menus 90. Operand 0 resolves on 13/13 and 90/90 of them. Operand 2 resolves on 4/13 (0.308) and 18/90 (0.200), close to its random control (0.164). That is the confound check: operand 2 looks id-like only where it equals operand 0.

Resolution of operand 0 (spec-menus): 206 `same-area`, no `other-area`, no ambiguous, no unresolved, 20 variable. So the same-area rule resolves every literal id, and the global check adds nothing for operand 0. Operand 1 (count) resolves to another area's archive 30 times and is ambiguous 102 times, and does not separate from its controls.

**Verdict: SUPPORTED for both framings, by the rule above.** Reading (hypothesis, not established): operand 0 is a monster id, operand 1 a count, operand 2 a picture block. The reading of operand 2 as a picture comes from the GoldBox claim and from rule R in [por-setup-monster-picture-rule.md](por-setup-monster-picture-rule.md); this run does not test it against the art.

## Observed fights (ECL2 block 20)

| fight | picture block | observed lower bound | candidate groups (SETUP offset: total, names) | agrees with the observed lower bound and names? |
|---|---:|---:|---|---|
| value 129, cell (11,0) | 4 | 4 | 1316: 4 (ORC family); 4255: 24 (ORC family); 4691: 34 (ORC family) | Yes for all three; only 1316 gives exactly 4 |
| value 134, cell (7,0) | 0 | 12 | 3023: 16 (KOBOLD family: one leader, fifteen kobolds) | Yes as a lower bound; the walk reaches 3023 only under spec-menus |

- The 129 group at 1316 is 1376 (id 13, count 1, picture 4) and 1383 (id 4, count 3, picture 4), then COMBAT at 1390. Both names are ORC family; the observed count of 4 equals its total. The other two picture-4 groups are also ORC family and larger, so the observed count cannot choose between them.
- The 134 group at 3023 is 3079 (id 11, count 1, picture 1) and 3086 (id 0, count 15, picture 0), then COMBAT at 3093. Its total is 16, and the observed 12 is a lower bound. The observed seventh, differently coloured sprite may be the leader (picture 1), but that is not established.
- Under conservative framing the walk stops at offset 1751, so 3023 is never reached. Only the 129 candidates appear there.

## Per-area totals

Counts only (names are in the git-ignored output).

| area | framing | LOAD sites | distinct ids | mapped to FRUA | unmapped | ambiguous | sum of literal counts | variable-count sites |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | spec-menus | 14 | 6 | 3 | 3 | 0 | 89 | 2 |
| 2 | spec-menus | 52 | 26 | 13 | 13 | 0 | 262 | 8 |
| 3 | spec-menus | 15 | 8 | 0 | 8 | 0 | 82 | 3 |
| 4 | spec-menus | 25 | 15 | 9 | 6 | 0 | 69 | 5 |
| 5 | spec-menus | 11 | 7 | 2 | 5 | 0 | 23 | 1 |
| 6 | spec-menus | 55 | 15 | 0 | 15 | 0 | 514 | 4 |
| 7 | spec-menus | 8 | 4 | 1 | 3 | 0 | 24 | 2 |
| 8 | spec-menus | 46 | 13 | 6 | 7 | 0 | 292 | 8 |
| 2 | conservative | 5 | 4 | 2 | 2 | 0 | 22 | 0 |
| 4 | conservative | 16 | 11 | 6 | 5 | 0 | 62 | 2 |
| 6 | conservative | 8 | 4 | 0 | 4 | 0 | 106 | 2 |

Totals. Spec-menus: 226 LOAD sites in 21 blocks, 94 distinct (area, id) pairs, 34 mapped, 60 unmapped. Conservative: 29 sites in 6 blocks; areas 1, 3, 5, 7 and 8 have no LOAD site in their conservative walks. "Distinct ids" counts a PoR id once per area, not once per fight. The sum of counts is not a fight size: it adds the count operand over every LOAD site.

Catalogue (MON records, exact name join): 55 of 172 records map to a FRUA name (MON1 6/15, MON2 13/28, MON3 3/20, MON4 14/26, MON5 5/19, MON6 0/22, MON7 6/24, MON8 8/18). None is ambiguous. Spec-menus map rows: 42 mapped, 67 unmapped, 11 unresolved (variable id). Suggestions were produced for one distinct name only, and it is a close match that was not applied.

## FRUA name field (T12.13)

The FRUA name was a regex guess before (the longest printable run in the record). It is now read from the record's name field. Evidence:

- **The stored item is packed.** `MONST.GLB` is an HLIB `DATA` bank with 128 items. Item 0 is the directory (127 pairs `(k, k)`). Each monster item is 83 to 125 bytes, and starts with a big-endian `u16` `0x01C2` = **450**, then a Mac PackBits stream. That is the layout `src/engine/boot.c` L6028 reads: a file of exactly 450 bytes is raw, a shorter one is packed behind the big-endian length, and `jt1171` (`_UnpackBits`) expands it. The PackBits rule was taken from `jt1171`'s body (`x < 128`: x+1 literal bytes; `x > 128`: next byte repeated 257-x times; `x == 128`: no-op).
- **The name is the NUL-terminated C-string at +96 of the expanded record.** `boot.c` `load_monsters` reads `rec[96 + c]` until a NUL (copying at most 22 bytes, `c < 22`). `docs/decompilation.md` gives the same `+96` for the four design samples (Khulzond, mordroka, keremish, xelez-dar; raw 450-byte files).
- **All 127 records check out.** Each decodes to exactly 450 bytes; each has a printable name of 3 to 15 characters that ends in a NUL at +99..+111; and the bytes from that NUL to +111 are zero in every record. KOBOLD is id 1, GOBLIN id 2, ORC id 3. Names such as `ORC CHIEFTAIN`, `HOBGOBLIN LDR` and `RAIZEL` are the expected monster and NPC names.
- **The old regex gave the right names for these 127, by luck of length.** 26 ids had more than one regex candidate (for example `geb` beside WIGHT, `yzss` and `gXb` beside LICH, `IdZ` beside GREEN DRAGON, `AMT` beside GRUNSCHKA). The old rule took the longest candidate, and the name was the longest in every case. A junk run longer than the name would have been chosen; none occurs in this bank.
- **Design files use the same field.** `load_design_monsters` now calls the same `monster_name`. A design `MONSTnnn.DAT` is raw 450 bytes; a shorter file is treated as packed and must carry the 450 header, otherwise it has no name. The four HEIRS samples read `Khulzond`, `mordroka`, `keremish`, `xelez-dar`.

Not verified: that the name on disk is the name the screen shows (a runtime check would do it). The layout is fixed by the engine's own reader, not by a screen capture.

## Re-run (run2) and what changed

| measure | run1 (regex name) | run2 (name field) |
|---|---:|---:|
| FRUA monsters read / unnamed | 127 / n.a. | 127 / 0 |
| spec-menus: distinct (area, id) pairs | 94 | 94 |
| spec-menus: mapped / unmapped | 34 / 60 | 34 / 60 |
| conservative: distinct / mapped / unmapped | 19 / 8 / 11 | 19 / 8 / 11 |
| catalogue (MON records) mapped | 55 of 172 | 55 of 172 |
| spec-menus map rows: mapped / unmapped / unresolved | 42 / 67 / 11 | 42 / 67 / 11 |

**The mapping did not change.** Every per-block row, per-area total, catalogue count and operand reading is identical between run1 and run2 (compared field by field in the JSON). The reason is above: the regex's longest candidate equalled the structured name for all 127 monsters. The change is in how the name is read, not in what it maps to. Beyond the tables, every other JSON field (framings, operand readings, catalogue, loss report, the ECL and MON inputs) is identical between run1 and run2; the only additions are `unmapped_review`, the FRUA `unnamed` and `name_field` inputs, and a `method.frua_name_field` note.

## Unmapped PoR names: reviewed suggestions (`reviewed: false`)

`unmapped_review` in the JSON (and its section in the Markdown) lists every distinct unmapped PoR name in the catalogue: 73 names. For each, the top three FRUA stock names, each with its reason:

- 43 of the 73 are loaded by a LOAD_MONSTER site in some block (the `loaded in a map row` column).
- 23 have at least one suggestion. 50 have none: no stock name shares a word with them, and none reaches the 0.8 difflib cutoff.
- Only one has a suggestion at ratio 0.8 or more: `LIZARDMAN` to `LIZARD MAN` (0.947). Most others are shares-a-word matches below the cutoff, such as `ORC LEADER` to `ORC CHIEFTAIN` (0.522), `KOBOLD LEADER` to `KOBOLD` (0.632), or `GOBLIN GUARD` to `GOBLIN` (0.667).
The abbreviation rule is exercised on a synthetic name in `test_review_table_ranks_expansion_then_ratio_and_is_never_applied` (`HOBGOBLIN LDR` to `HOBGOBLIN LEADER`, ranked first with the reason "same name after abbreviation expansion"). The real table does not show it as a suggestion, because no real unmapped PoR name expands to a stock name.

Every row is `reviewed: false`. None is applied, and none changes a count above.

## Loss report

Not compared, and so not claimed:

- **Stats** (THAC0, AC, HP, hit dice, abilities, saves, damage). The FRUA stats are not read here, and the PoR fields are candidates from `monster.ts`.
- **Attacks and special abilities.** Not decoded.
- **Pictures.** Operand 2 is a hypothesis; the FRUA picture is not read.
- **Group sizes.** The count is the literal operand at each site, not a fight size. Variable counts are not summed.
- **Sites beyond a walk stop.** Conservative walks cover 0.113 of a block on average and stop at a menus framing in 25 blocks. Spec-menus walks cover 0.642 on average, stop at an unknown opcode in 26 blocks, stop at a truncated operand in 2, and reach the end in 1; 9 of 29 blocks are covered to at least 0.99. Monster sites after a stop are not seen, and the number of them is not measured here.
- **Variable operands.** Not joined.
- **Names.** Exact normalised match only; suggestions are never applied.

## Established

- All 29 ECL blocks and 172 MON records read through the existing decoders. The FRUA bank yields 127 names.
- Operand 0 of LOAD_MONSTER resolves to a same-area MON block id on every literal site (206 of 206 under spec-menus, 28 of 28 under conservative). The controls: under spec-menus, shifted 6% and random 14%; under conservative, shifted 14% and random 11%. On the differing sites operand 0 resolves 90 of 90, against operand 2 at 20%. By the stated rule, operand 0 is supported as a monster id.
- Operand 1 does not separate from its controls, so it is not treated as an id.
- The ECL2 block 20 group at offset 1316 (picture 4) is 4 ORC-family monsters, equal to the observed lower bound of the 129 fight. The group at 3023 (picture 0) is 16 KOBOLD-family monsters, consistent with the observed 12 lower bound of the 134 fight.
- 55 of 172 PoR records, and 34 of 94 loaded (area, id) pairs under spec-menus, match a FRUA stock name exactly. These are the same numbers in run1 (regex name) and run2 (name field).
- The FRUA name field: the C-string at +96 of the PackBits-expanded 450-byte record, for all 127 root monsters, with KOBOLD 1, GOBLIN 2, ORC 3 (see "FRUA name field").

## Not established

- **Which group the screen showed.** The observed counts are lower bounds, and all three candidate groups for picture 4 fit them. The 1316 group is the only one whose total equals the observed count, but with a lower bound that equality is not evidence for it.
- **The picture links** 129 to block 4 and 134 to block 0. These come from earlier notes, not from this run.
- **The operand reading as a semantic fact.** The verdict is a pre-stated rule applied to two controls and one block. The rule was written after looking at ECL2/20. A held-out check on other areas is still needed.
- **The opcode names** (LOAD_MONSTER, SETUP_MONSTER, CLEARMONSTERS, COMBAT). They come from the decoder's table and are unverified.
- **The FRUA name on screen.** The name field is established from the bytes and the engine's reader (see "FRUA name field"), not from a screen capture. The PoR name field (`monster.ts` candidate layout, 285 bytes) is still a candidate layout, not verified against the screen.
- **Exact FRUA equivalence.** An exact name is treated as the same monster. That is a naming match only. Stats, pictures and behaviour are not compared.
- **Coverage of the walks.** The per-area totals count only the instructions before each walk's stop, so they are lower bounds of what each block loads, not of the game's encounters.

## Found but not fixed

- Fixed in T12.13: `tools/por_frua_event_census.py` named each FRUA id by its longest regex candidate. It now reads the name field (see "FRUA name field"). All 127 names were checked. The mapping is unchanged (see "Re-run").
- `tests/test_por_encounter_events.py` (not edited here): two tests write 27-byte fake `MONST003.DAT` files with the name at +4 and expect `load_design_monsters` to read `ORC` / `GOBLIN` from them. The census now reads design monsters from the engine's layout (a raw 450-byte file, name at +96), so those 27-byte files have no name. `test_monster_resolves_from_design_file` and `test_monster_name_mismatch_in_design_is_refused` fail for that reason. The fixture needs a 450-byte record with the name at +96, which is the owner's file to change.
- `tools/por_monster_layout_check.py` has its own DAX loader that duplicates `tools/por_monster_decode.py`. I imported the decode module and did not use the layout-check helpers.
- ECL7 blocks 22 and 23 show SETUP_MONSTER operands with codes that are not literal (for example `(16, 248)`). Their walks stop at offsets 143 and 118, just after that SETUP_MONSTER, on an unknown opcode 0x80. This is probably a framing error in the decoder. I did not investigate it.
- The opcode table has no names for several of the opcodes the walks reach (0x63, 0x64, 0x6C and others). Those are outside this tool's scope.

## Next

- Run the same join on a held-out set of areas, with the verdict rule fixed in advance, before treating operand 0 as an id in the FRUA conversion.
- Compare the 1316 group with a runtime capture of the 129 fight, to see whether the screen shows four monsters.
- Decide the FRUA mapping for the unmapped names (ORC LEADER, GOBLIN GUARD, KOBOLD LEADER and others) by hand, in a reviewed table. The `unmapped_review` table is the starting point, with `reviewed: false` on every row. No suggestion is applied automatically.
