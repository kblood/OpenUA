# Observed text table, GEO1/18 with the entry-event rule (T3.17, with ev-t318)

Status: DERIVED TABLE, labels: hypothesis. `playable: false`. Date: 2026-11-21.
Tool: [`tools/por_observed_text_table_a1.py`](../tools/por_observed_text_table_a1.py). Test: `tests/test_por_observed_text_table_a1.py`. Output (git-ignored): `data/work/por-observed-text-table-a1/observed-text-table-a1.json` and `.md`.

This is the GEO1/18 counterpart of [`por-observed-text-table.md`](por-observed-text-table.md) (GEO2/20). It is built independently from the same kind of inputs: the event-probe runs, the text-gate JSON and the retail GEO block. It adds one rule that the GEO2/20 table did not need: the first step after a fresh area entry runs the entry event (value 128) instead of the stepped cell's own event. It does not edit the plan, the GEO2/20 tool or its note.

Three runs now feed the table: `ev-geo1-18`, `ev-t316` and `ev-t318` (added 2026-11-21, the patched ECL1/18 save with Enter after-keys). The per-run numbers of the first two runs are unchanged by the third; only the aggregate per-value numbers move.

## Question

With the save whose embedded ECL body is ECL1/18, which plane-2 value gives which text, once the entry event is taken out of the picture?

## Result

- **Records:** 49 event records in three runs (30 + 8 + 11). 36 are ok walks in the same block (gate ECL block `ECL1.DAX/18`). 28 of those 36 are ENTRY-masked: the step ran the entry event, so the cell's own event was not observed in that step. 8 ok walks are OWN (the after-byte equals the cell's plane-2).
- **Failed OWN records (listed, not counted):** 2. `ev-t316#6` (value 130, abnormal-stuck) and `ev-t318#3` (value 134, abnormal-stuck, carries a specific string).
- **Values:** GEO1/18 has 12 distinct nonzero plane-2 values in 179 cells. Seven of them (130, 132, 134, 135, 136, 137, 138; 118 of the 179 cells) have **no OWN ok walk**. Their own text is unknown from this data. Three values have an OWN walk with a specific string (3, 5, 128). Values 1 and 11 have an OWN walk with no text.
- **Thin** (fewer than 3 specific-text OWN walks): values 3 and 5. Value 128 is no longer thin: see the note on 128 below.
- **Conflicts:** none. No value has two different non-empty OWN text sets.
- **Unclassified steps:** 0. **Note-vs-GEO plane-2 disagreements:** 0.
- **Plan checks:** 26 checks, 25 match, 1 discrepancy (the string count, below). Three checks are added for the ev-t318 live observations (records, ok, failed) and three for its cells 1 to 3.
- **Refused joins:** 4 (ev-t318 cells 4 to 7). They are failed approach-readback records with no RAM dump: the step never ran, and the gate skipped them. They are listed under "Refused joins" and not counted. The refusal rule is unchanged.

Command that produced the numbers:

    python -I tools/por_observed_text_table_a1.py --install "<POOLRAD folder>"

### Per-run counts

| Run | Role | Records | ok | failed | not-run | ok walks | OWN ok | ENTRY-masked ok | ENTRY-masked failed | OWN failed (listed only) | unclassified |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ev-geo1-18 | reload before each cell (30 cells) | 30 | 29 | 1 | 0 | 29 | 2 | 27 | 1 | 0 | 0 |
| ev-t316 | no reload between cells (8 cells, 6 processed) | 8 | 5 | 1 | 2 | 5 | 4 | 1 | 0 | 1 | 0 |
| ev-t318 | patched ECL1/18 save, Enter after-keys (11 cells, 2 ok, 1 failed) | 11 | 2 | 5 | 4 | 2 | 2 | 0 | 0 | 1 | 0 |

## Method

- **Plane-2.** Read from the install's `GEO1.DAX` block 18 through `tools/por_map.py` (`parse_dax`, `select_block`, `rle_decode`, `decode_gen1_geo`), at index `y * 16 + x`, as `planes[2]`. The `plane2=N` in the note is only compared.
- **Join.** `(run, index)` to the gate cell. `block`, `x`, `y` and `facing` must agree, and the gate cell must be `compared`. An ok record with no gate cell, a disagreement or another ECL block is a refusal and is not counted. A failed record whose gate cell is not compared is also a refusal (the existing rule, kept as it was); those are the four ev-t318 approach-readback cells.
- **Text.** The gate's `exact_strings` for the cell, with the PRESS prompt excluded (generic). No other exclusion.
- **Step byte.** The byte at linear `0x1B4B1` in the record's `after` RAM dump (the dump taken before the Enter keys). Its sha256 is checked against the record. Hypothesis: this is the plane-2 event byte the script reads. The plan's T3.16 values (0x80, 0x03, 0x05, 0x0B, 0x80, 0x82) are reproduced, and the ev-t318 live bytes (0x80 at cell 1, 0x01 at cell 2, 0x86 at cell 3) match their plane-2.
- **Classes**, per step:
  - **ENTRY**: after-byte 0x80, own plane-2 not 128, and the text is exactly the value-128 text (four strings, below).
  - **OWN**: after-byte equals own plane-2. Empty text is allowed.
  - **UNCLASSIFIED**: anything else. Counted and listed, never placed in the table.
- **Failed records** get the same class, but only ok walks enter the table. A failed OWN record is listed under its value (`failed_own_walks`, the Markdown "OWN texts" column, and a finding), never counted.

The value-128 text (`ENTRY_TEXT`, the plaza event) is four exact strings, taken from the plan (T3.16, T3.5d) and from the gate for ev-t316 cell 1; ev-t318 cell 1 shows the same four:

- THE PLAZA AHEAD IS CROWDED WITH MONSTERS. HOW WILL YOU PROCEDE?
- STRIDE BOLDLY FORWARD!
- SNEAK, REMAINING UNSEEN
- DISGUISE PARTY AS MONSTERS.

## The table (ok walks, same block, OWN texts per value)

| Value | GEO cells | ok walks | OWN | ENTRY-masked | OWN texts (cells) | Status | Thin |
| ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| 1 | 3 | 5 | 1 | 4 | none (ev-t318 cell 2, byte 0x01) | own-no-text | no |
| 3 | 1 | 2 | 1 | 1 | OVER THIS DOOR IS A CRUDE SIGN SAYING, 'THE PITT.' (1) | own-specific | yes |
| 5 | 1 | 2 | 1 | 1 | THIS IS A SMALL SHRINE. SYMBOLS OF BANE HAVE REPLACED THOSE OF ILMATER. (1) | own-specific | yes |
| 11 | 54 | 5 | 1 | 4 | none | own-no-text | no |
| 128 | 2 | 4 | 4 | 0 | the four entry strings (3 cells) and no text (1 cell) | own-specific, entry text flagged | no |
| 130 | 1 | 1 | 0 | 1 | none in an ok walk; the OWN text is in failed ev-t316#6: YOU OPENED THE DOOR INTO A DRUNK BUCCANEER. | entry-masked-only | no |
| 132 | 1 | 1 | 0 | 1 | - | entry-masked-only | no |
| 134 | 1 | 1 | 0 | 1 | none in an ok walk; the OWN text is in failed ev-t318#3: A ROBED ORC IS SITTING HERE. WHAT DO YOU DO? / WHAT DO YOU DO? | entry-masked-only | no |
| 135 | 15 | 4 | 0 | 4 | - | entry-masked-only | no |
| 136 | 14 | 3 | 0 | 3 | - | entry-masked-only | no |
| 137 | 80 | 4 | 0 | 4 | - | entry-masked-only | no |
| 138 | 6 | 4 | 0 | 4 | - | entry-masked-only | no |

**Value 1** (new in this run): ev-t318 cell 2 is the second step of the run. Its after-byte is 0x01, equal to its own plane-2, and it shows no text. So value 1's own event is observed, with no text. Its four earlier walks (three in ev-geo1-18, one in ev-t316 cell 1) were ENTRY-masked.

**Value 128.** The three OWN walks with text all carry the plaza text: ev-geo1-18 cells 5 and 15, and ev-t318 cell 1. ev-t316 cell 5 shows no text, because the entry event had already fired in that run. Their own plane-2 is 128, so the byte rule classes them OWN, but the text is the entry text. The table keeps the rule's answer and flags the walks, so value 128's own text is **not established**: it cannot be told apart from the entry event in those steps. The "thin" flag on 128 cleared only because the ev-t318 walk is a third entry-text OWN walk (3 is not below the threshold). That is a count of entry-text walks, not evidence of a specific own text, so 128 is still not established.

**Value 130.** The only OWN text is in ev-t316 cell 6, a failed record (abnormal-stuck). The table does not count failed records, so 130 has no ok OWN walk. Its one ok walk (ev-geo1-18 cell 6) is ENTRY-masked.

**Value 134** (new in this run). ev-t318 cell 3 is at (14,8), facing 0. Its after-byte is 0x86, equal to its plane-2 134, so it is OWN by the byte rule. Its record is `abnormal-stuck` ("stuck on abnormal screen ... none restored the menu"). The failed-record rule applies: the record is listed under value 134 with its two texts, it is not counted, and value 134 stays `entry-masked-only` (its one ok walk, ev-geo1-18 cell 8, is ENTRY-masked). The finding "Values whose only OWN text comes from a failed record" names 134. The text is an observation, not a table entry.

**Two texts in one record** (ev-t318#3). The gate reports `A ROBED ORC IS SITTING HERE. WHAT DO YOU DO?` and `WHAT DO YOU DO?` as two full matches. The second is the tail of the first. Either the screen shows one printed line and the gate found the tail as a separate decode, or two strings were printed. The table cannot tell which, so it counts both as the gate reports them, and reports the tail case as a finding (1 record: ev-t318#3).

## Entry-event rule: what it says and its limits

Rule (hypothesis, plan T3.16): the first step after a fresh area entry runs the entry event (128's text) instead of the stepped cell's own event, and the after-byte is 0x80. Supporting evidence in this data:

- ev-geo1-18 (reload before each cell): all 30 cells show the plaza text. Their after-bytes are 0x80 in all 29 ok records.
- ev-t316 (no reload): cell 1 (plane-2 1) shows the plaza text with after-byte 0x80. Cells 2 to 6 show their own texts (3, 5) or none (11, 128), with after-bytes equal to their plane-2 (0x03, 0x05, 0x0B, 0x80), and cell 6 (130) reads 0x82.
- ev-t318 (patched save, Enter after-keys): cell 1 (plane-2 128) shows the plaza text with after-byte 0x80, which the byte rule cannot tell from the entry event. Cell 2, the next step, shows no text with after-byte 0x01 (its own plane-2): the entry event did not repeat on the second step. Cell 3 is OWN (0x86), and its failed record does not bear on the rule.

Limits, stated so they are not read as more than they are:

1. **Few cells per run.** The rule rests on one run of 8 records (6 processed), one run of 11 records (2 ok), and the 30-cell reload run. Cells 7 and 8 of ev-t316 were not run (RAM-dump cap); ev-t318 stopped after cell 3 (abnormal-stuck, then four approach-readback failures and an abort at the consecutive-failure limit). One area (GEO1/18), one save family. It is not shown for other blocks.
2. **Stuck screens.** ev-t316 cell 6 (plane-2 130) and ev-t318 cell 3 (plane-2 134) end in `abnormal-stuck`, an encounter or door scene. ev-geo1-18 cell 10 (plane-2 136) ends `undecodable-after`: its after-dump byte is 0x80 with the entry text, but the screenshot could not be decoded, so the record is not counted. Failed records are listed in the JSON and the Markdown only.
3. **Text may still be printing.** The after dump is taken a fixed delay after the step. The gate needs exact strings, so a partly printed text yields fewer strings, not false ones. A text that has not started printing would read as "no text" in that step. This was not checked against the screenshots.
4. **The after-keys dump.** In ev-t316 cell 1, the dump after the two Enter keys has byte 0x01, which is that cell's own plane-2. So the own event appears in the byte after the Enter keys. The text of that step was not gated (the gate reads the before and after dumps), so the own text of cell 1 is not established. This is the one ENTRY-masked walk where the own byte was observed. It is reported as a finding, not counted as OWN.
5. **Value-128 coincidence** (above): the entry event and value 128 share the plaza text, so in a reload run, or on the first step of a load, a 128 cell cannot be told from the entry.

## Discrepancies with the plan

Checks use the numbers in T3.5d and T3.16. One check does not match:

- **"4 new ECL1/18 strings" (T3.16).** The plan counts four. The gate data now holds **nine** distinct exact strings across the three runs, of which six are in ok walks:
  - ev-geo1-18 and ev-t316 (unchanged, seven): the four entry strings, plus OVER THIS DOOR IS A CRUDE SIGN SAYING, 'THE PITT.' (value 3), THIS IS A SMALL SHRINE. SYMBOLS OF BANE HAVE REPLACED THOSE OF ILMATER. (value 5) and YOU OPENED THE DOOR INTO A DRUNK BUCCANEER. (value 130, failed record).
  - ev-t318 (two more, both from the failed record ev-t318#3, value 134): A ROBED ORC IS SITTING HERE. WHAT DO YOU DO? and WHAT DO YOU DO?.

  The plan's "4" counts the entry set only. The plan's line should read "four entry strings plus own strings (six in ok walks; nine in all gated records, two of them from one failed record)". Not corrected here.

Other plan statements were reproduced: the 8 records and their statuses (cells 1 to 5 ok, cell 6 abnormal-stuck, 7 and 8 not run at the RAM-dump cap); the after-bytes 0x80, 0x03, 0x05, 0x0B, 0x80, 0x82; the twelve plane-2 values in ev-geo1-18; and the 29 ok, 1 failed (undecodable-after) count of T3.5d. The ev-t318 live observations (cell 1: 128, 0x80, entry set; cell 2: 1, 0x01, no text; cell 3: 134, 0x86, abnormal-stuck, the orc text; 2 ok, 5 failed) are checked and match.

## What this does not establish

- The mapping from plane-2 value to text for any value with no OWN ok walk (seven values, 118 cells). Those cells have an ENTRY-masked walk or nothing at all.
- Value 128's own text. Its OWN walks carry the entry text or none.
- Whether the orc text (value 134) is the event's own text: it is a failed record and the screen was stuck.
- The mechanism behind the entry event (T2.15 and T3.15 hypotheses stand as they are).
- Playability. Nothing here is playable; the table is a derived observation.

## Provenance

Inputs (repo-relative, sha256 in the JSON):

- `data/work/por-text/ev-geo1-18/events.json` and `data/work/por-text/gate-geo1-18-ecl1/text-gate.json`
- `data/work/por-text/ev-t316/events.json` and `data/work/por-text/gate-t316/text-gate.json`
- `data/work/por-text/ev-t318/events.json` and `data/work/por-text/gate-t318/text-gate.json`. The gate was checked by re-running `tools/por_text_gate.py` on `ev-t318` with `--ecl-block-map data/work/por-text/map-t316.json` (GEO1.DAX/18 to ECL1.DAX/18); the re-run's `text-gate.json` matched the saved one cell for cell. Its verdict is `gate-not-met`, which is expected for one run and is not used here.
- The install's `GEO1.DAX` (POOLRAD folder, read only): raw block sha256 in the JSON.

Each step's RAM dump is read from the run folder (`ram/cellNNN-after.bin`) and checked against the sha256 recorded in its record.

Tests: `tests/test_por_observed_text_table_a1.py` (synthetic fixtures, including a third synthetic run for the own no-text and failed-OWN rules, plus one real-data test that skips when the install or the run folders are absent). The real-data test pins the numbers above and asserts that the single mismatch is the string-count check.

Labels: the observed strings are `[live]` observations from the gate; the byte-to-event mapping and the ENTRY/OWN split are hypotheses. `playable` is false.
