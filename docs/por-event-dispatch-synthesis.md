# How a GEO cell's event byte reaches ECL: synthesis of the existing notes (T2.19)

Status: SYNTHESIS, read-only. `playable: false`. No new run, no new tool, no mapping, no module.
Date: 2026-11-20. Scope: the notes listed in the question, plus the notes they cite. Nothing here
re-derives a result; each claim is classed by the evidence the note itself gives.

**Evidence classes** (one per claim row):

- `static`: bytes read from the pinned retail `GAME.OVR`, `START.EXE` or an ECL block, or a linear walk of them.
- `capture`: a RAM dump or debugger capture from a run (memory bytes at an unknown instant unless stated).
- `live`: a live run of the game, including observed screens, text and per-cell outcomes.
- `goldbox-text`: a claim cited from the GoldBox research notes. Those files are not in this checkout (the
  `pool-ecl-dispatch-map.md` cited below is absent from `docs/engine/research/`), so the text is taken as cited.

**Relation to the live mapping** (the 2026-11-20 result in section 1): `supports`, `conflicts`, or `neutral`.
Where a claim is a hypothesis, the claim text says so.

---

## 1. The live mapping being explained

With the ECL2/20 body loaded, GEO cells with plane-2 values 128, 129, 130, 137 and 141 produced the
ECL2/20 event texts below (`docs/por-conversion-plan.md`, T2.14; `docs/por-ecl-event-dispatch.md`).

| Plane-2 value | Cells in `ev-oos-ceiling` | Text (prefix) |
|---:|---:|---|
| 128 | 7 | YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN |
| 129 | 6 | SEVERAL ORCS ARE ARGUING OVER SOME PAPERS. |
| 130 | 7 | A HEALTHY-LOOKING GOBLIN IS INSTRUCTING A GROUP OF YOUNG WARRIORS |
| 137 | 7 | A LARGE ORC RAISES HIS HEAD AND SNARLS, |
| 141 | 1 | GUARDS RUN TO INTERCEPT YOU. |

Corrections to the figures as recorded elsewhere (see section 4):

- The plan's T2.14 entry says "35 cells". Its own per-value counts sum to **28**, and the run file
  `data/work/por-text/ev-oos-ceiling/events.json` holds 28 records (27 `ok`, 1 `failed`). This note uses 28.
- The 141 cell is the one `failed` record. Its `detail` reads `stuck on abnormal screen at (13,13) facing 2`
  (reason `abnormal-stuck`), and its note reads `test plane2=141`. So the 141 text was read from a stuck screen,
  and it is not an ok-cell observation.
- The live result is one-to-one across 7 GEO blocks (T2.14), but the 7 blocks are mapped to ECL2.DAX/20 by hand
  in the gate. The gate does not test a block's own ECL.

---

## 2. Claims in the existing notes

### 2a. ECL side: header, entry slots, dispatch

| ID | Claim | Source | Evidence | Relation to live mapping |
| --- | --- | --- | --- | --- |
| C1 | The ECL header is magic `0x1388` and five 4-byte far pointers; the body starts at block byte 22. The parse is validated on 29 of 29 retail blocks. | `docs/por-ecl-decoder.md`; `docs/por-ecl-entry-origin-probe.md` | static | neutral (fixes the slot table the id tests use) |
| C2 | The five header records are stored at DS `0x49E3, 0x49E5, 0x49E7, 0x49E9, 0x49EB`. Nine call sites push one fixed slot each before `call 0x3EB7`. Slot choice is by call site, not by a value read at run time. | `docs/por-ecl-entry-origin-probe.md` section 5 | static | neutral (constrains any slot-indexed reading; the ids 129 to 141 have no slot) |
| C3 | The slot-to-offset base `0x98FE` is conditional and not promoted. | `docs/por-ecl-entry-origin-probe.md`; `docs/por-ecl-decoder.md` section 6 | static | neutral (every id-to-offset test depends on it) |
| C4 | The VM step copies the stream byte at `[0x49DE] + [0x49ED] + 0x6700` into `[0x6F7F]`. The dispatcher `0x3C73` routes on that byte with a `cmp al,imm` chain. The byte is an opcode from the stream. No decoded store puts a GEO value into `[0x6F7F]`. | `docs/por-ecl-handler-cursor-probe.md`; `docs/por-ecl-menu-framing-probe.md` | static | conflicts with a dispatcher keyed by the cell byte; it does not exclude a separate engine table |
| C5 | Entry 130 (H1, slot `id - 128`, offset `(vaddr - 0x98FE)`) does not reach the goblin text within 12 linear instructions. H2 and H4 fail by construction. H3 has no support. H5 matches only id 136 (the magic low byte). | `docs/por-ecl-entry-table.md` | static | conflicts (slot and raw-offset forms only) |
| C6 | Literal compares on 128 to 141 in ECL2/20: one, COMPARE 128 at `0x181A`, whose next string is `YOU HIDE.`. None on 129, 130, 137 or 141. Hypothesis D is contradicted in literal form under the pre-registered rule. | `docs/por-ecl-event-dispatch.md` | static | conflicts (literal form only; variable and table routes are not tested) |
| C7 | Each observed text sits in its own PRINTCLEAR operand in the ECL2/20 linear walk (0x01BA, 0x052C, 0x058A, 0x10A7, 0x125B). So the texts are in the body that was loaded. | `docs/por-ecl-event-dispatch.md`; `docs/por-ecl-entry-table.md` | static | supports (the texts come from the loaded ECL2/20 body; how an id picks one is not shown) |
| C8 | ECL2#20's `ON_GOTO` selector is the variable `[0x9800]` in what the decoder note calls a bounded linear search. The note says it is not equated with a GEO cell descriptor. | `docs/por-ecl-decoder.md` (ON_GOTO paragraph, section 4) | static | supports as a hypothesis: a search over a variable is a route an id lookup could take. **HYPOTHESIS**, untested by D or M (both are literal-only). |
| C9 | The ECL2/20 spec-menus linear walk has 762 instructions and covers 0.9993 of the body. ECL1/18 covers 0.9903. The framing is census-supported, not proven. | `docs/por-ecl-event-dispatch.md`; `docs/por-ecl-decoder.md` | static | neutral (sets how strong the literal absence in C6 is) |
| C10 | Candidate control flow beyond the linear order exists in other blocks: 4 candidate-only `0x37` sites in ECL1 #24, ECL6 #25, ECL7 #26 and ECL8 #27 (conditional base). None is in ECL2 block 20. The ECL2/20 candidate walk has no recorded count. | `docs/por-ecl-cfg-loadpieces-census.md`; `docs/por-ecl-cfg-probe.md` | static | neutral (shows linear walks can miss targets in other blocks; says nothing about block 20's id route) |
| C11 | The ECL1/18 plaza compares (literals 132 at `0x002D` and 138 at `0x003A`) have the plaza menu text as their next string. The id that `up` carries is not known, so the compare cannot be tied to the plaza. | `docs/por-ecl-event-dispatch.md`; `docs/por-ecl-menu-exceptions.md` | static | neutral |
| C12 | The 0x21 arm is a direct `E8` edge to handler `0x19BA`. Its four far calls to START stub 6 are on the 0x37 side of that shared handler, not the 0x21 arm. Reachability of the arm from a PoR root is not established. | `docs/por-ecl-21-dispatch-probe.md` | static | neutral |
| C13 | Earlier text called stub 6 a "GEO loader" and the route an "ECL 0x21 route to the GEO loader". That was withdrawn on 2026-11-18. Stub 6 enters the WALLDEF wrapper at `GAME.OVR:0x2F6FF`. The GEO fill at `0x2F9BE` is not shown to be reached. | `docs/por-ecl-21-stub6-dump-probe.md` (correction block); `docs/por-ecl-stub6-key-arg-probe.md` | capture | neutral (removes a route; does not add one) |

### 2b. GEO side: the byte, the getter, the writers, the buffer

| ID | Claim | Source | Evidence | Relation to live mapping |
| --- | --- | --- | --- | --- |
| C14 | The party x and y are the bytes at DGROUP `0x6AAD` and `0x6AAE` (ECL words `0xC04B` and `0xC04C`). They are the X and Y arguments of the writer family's callee. A cell lookup keyed by party x and y is therefore the decoded shape. | `docs/por-geo-descriptor-probe.md` (lines on the X and Y arguments) | static | supports (the cell is found by party position, as the live result needs) |
| C15 | The ECL memory getter at `GAME.OVR:0x82DF` returns one byte for ECL words `0xC04B` to `0xC04F`, mapped to DGROUP `0x6AAD` to `0x6AB1`. Its guard is `cmp [bp+6],0xC04B`. The getter is the only decoded route from word `0xC04F` to a byte in `0x6AB1`. | `docs/por-geo-descriptor-probe.md` (getter table) | static | neutral (a route, not a value) |
| C16 | Five writers store `AL` into DGROUP `0x6AB1` after a far call `03D5:0034`. That call is VROOMM stub 4, proc `0x057A` (`GAME.OVR` file `0x2EE71`). The callee returns `0` or `ES:[DI+0x200]`, with `DI = 16*Y + X`. The pointer comes from DGROUP `0x6A5C`. Identity is shown for two caller groups in one dump. | `docs/por-geo-callee-identity-probe.md`; `docs/por-geo-descriptor-probe.md` | capture | supports (a decoded route from a GEO-indexed byte into `0x6AB1`) |
| C17 | The 1 KiB buffer at `0x6A5C` is filled from `block + 2` by four 256-byte copies through `0x0AF8:0x1685`, called from `GAME.OVR:0x2F9BE`. So `+0x200` is the third 256-byte plane. The copy is conditional on a dump-backed helper identity. Whether `block` is a GEO block is not established. | `docs/por-geo-buffer-fill-probe.md`; `docs/por-geo-copy-helper-probe.md` | static | supports (the geometry fits plane 2 at `+0x200`; the identity is open) |
| C18 | **HYPOTHESIS.** The callee's `+0x200 + 16*Y + X` byte is GEO plane 2 of the party's cell, and it is the byte the writers store into `0x6AB1`. The notes list this as the open link. | `docs/por-geo-descriptor-probe.md` (consumer chain table); `docs/por-geo-buffer-fill-probe.md` | static | supports if true; the link is untested, and it is the one a byte check can test (experiment E2) |
| C19 | Nothing decoded reads GEO plane 2 and writes it to `0x6AB1`. The consumer is "not established". `tools/por_map.py` still zeroes plane 2 in `build_openua_geo`. | `docs/por-geo-descriptor-probe.md`; `docs/por-geo-plane2-observe.md` | static | neutral (a gap, not a contrary result) |
| C20 | A mask compare `cmp [0x6AB1],0x7F; jbe` sits right after a writer call at `0x2DD27`. | `docs/por-geo-descriptor-probe.md` | static | neutral |
| C21 | ECL word `0xC04F` is read by compare-like instructions in ECL1/18 at `0x002D` (literal 132), `0x003A` (literal 138) and `0x04F4`. It is read by ANDs with literal `0x7F` at ECL1/18 `0x01B9` and ECL2/20 `0x006D` and `0x0089`. No compare on `0xC04F` tests 129, 130, 137 or 141. | `docs/por-ecl-var-refs.md`; `docs/por-ecl-masked-dispatch.md` | static | conflicts (with reading `0xC04F` as the id the observed texts are selected by) |
| C22 | The literal-128 compare in ECL2/20 reads word `0x6DC7`. The id-137 compares in ECL1/18 read `0x4A1A`. The ids are compared through different memory words. | `docs/por-ecl-var-refs.md` (id-range table) | static | conflicts (with one event variable at `0xC04F`) |
| C23 | **HYPOTHESIS M**: AND with `0x7F` on `0xC04F`, then compares on masked literals 0 to 13. Contradicted under the pre-registered rule. Literals 2 and 13 (ids 130 and 141) have no compare in any window. | `docs/por-ecl-masked-dispatch.md` | static | conflicts (window form); 130 and 141 untested |

### 2c. Live side: the dumps, the cells, the outcomes

| ID | Claim | Source | Evidence | Relation to live mapping |
| --- | --- | --- | --- | --- |
| C24 | The party x, y and facing are at linear `0x1B4AD`, `0x1B4AE`, `0x1B4AF`. This was observed in a live run (2026-11-19). | `docs/por-runtime-observations.md`; `docs/por-event-var-finder.md` | live | supports (locates the cell the live walks stood on) |
| C25 | Live DS `0x14A0` is the only base that puts `0x1B4AD` to `0x1B4AF` on DGROUP `0x6AAD` to `0x6AAF`. It comes from one quoted capture. The START literal `0x0C7C` differs by `0x0824`. | `docs/por-ecl-var-refs.md`; `docs/por-door-ds-entry-probe.md` | live | neutral (fixes the base of the chain from `0x1B4B1` to `0xC04F`; one run) |
| C26 | Linear `0x01B4B1` equals DGROUP `0x6AB1`, which is ECL word `0xC04F`, under the C25 base. | `docs/por-ecl-var-refs.md` | live | supports (joins the live byte to the ECL word; depends on C25) |
| C27 | After the step, the byte at linear `0x01B4B1` equals the cell's plane-2 byte. Passes are 27 of 27 ok cells in `ev-oos-ceiling` (four values, not 141), 40 of 40 in `ev-reload1`, 59 of 59 in `ev-reload2`. It is absent in `ev-geo1-18`. A label-shuffle control gives 0 passes. | `docs/por-event-var-finder.md` | live | supports (the byte the live mapping needs is the one that changes at the step) |
| C28 | **HYPOTHESIS.** `0x01B4B1` is a copy of the cell's descriptor, not the event id. No cell with event id different from plane 2 has been observed, so the two readings cannot be separated. | `docs/por-event-var-finder.md` ("What this does and does not show") | live | neutral (limits C27) |
| C29 | Dark top row: 10 of 10 measurable shots on plane-2 129, 137, 141 in `ev-reload1`; 0 of 73 on other values. Out of sample (T2.9): 129 at 6 of 6 dark, 137 at 7 of 7 dark, 128 controls 0 of 5 dark, 141 unmeasurable. | `docs/por-ceiling-outcomes.md`; `docs/por-conversion-plan.md` (T2.9 entry) | live | supports (an association with the same plane-2 values; no cause claimed) |
| C30 | The ceiling note's "Next test (not run)" and "No new cell has been walked" were written before T2.9 ran that test on 2026-11-20. | `docs/por-ceiling-outcomes.md`; `docs/por-conversion-plan.md` (T2.9 entry) | live | neutral (a stale statement, see section 4) |
| C31 | The T2.13 reading that an entry slot "runs on each step" and the script compares the cell's id with constants 128 to 141 is an orchestrator reading. The ECL1/18 plaza text firing on the first `up` in every cell is the reading's observation. | `docs/por-conversion-plan.md` (T2.13 entry) | live | neutral (a reading; the static notes do not show it; see section 4) |

### 2d. GoldBox-cited text

| ID | Claim | Source | Evidence | Relation to live mapping |
| --- | --- | --- | --- | --- |
| C32 | GoldBox G3: ECL `0xC04F` is DGROUP `0x6AB1`, role "current GEO cell descriptor". The address is consistent with the bytes. The role is not checked. | `docs/por-geo-descriptor-probe.md` (G3, citing `docs/engine/research/pool-ecl-dispatch-map.md`, absent here) | goldbox-text | supports (the cited text names `0xC04F` as the GEO descriptor word; the role is unverified) |
| C33 | GoldBox G5: ECL1#18 at `9AB7` reads `[C04F]` with `AND #7F`. That matches the ECL1/18 AND at `0x01B9` only under the conditional base `0x98FE`. | `docs/por-ecl-var-refs.md`; `docs/por-geo-descriptor-probe.md` (G5, "not checked here") | goldbox-text | supports (conditional on `0x98FE`) |
| C34 | GoldBox G1 and G2: the GEO descriptor values the notes cite (`0x86` at GEO1#18 (14,8); `0x83` at GEO2#20 (13,10)) are consistent with the retail bytes. | `docs/por-geo-descriptor-probe.md` | goldbox-text | neutral (confirms the byte values, not their use) |

---

## 3. Hypotheses, labelled

None of these is established. Each is a label, not a result.

- **H-A, engine-native table keyed by the cell byte.** START or GAME.OVR code maps the plane-2 byte directly to a
  text or screen, without the ECL id. Its only decoded neighbour is the dispatcher `0x3C73`, which is keyed by
  opcode (C4), so H-A has no decoded instance yet.
- **H-B, script control flow the linear walk does not follow.** The ECL reads a value (the byte at `0xC04F` or an
  id variable) and branches through an `ON_GOTO` or search that the linear walk does not link to the texts (C8,
  C9, C10). Not shown.
- **H-C, copy versus id.** `0x01B4B1` (and `0xC04F`) holds a copy of the cell byte, and the script or engine reads
  the copy (C27, C28). Not separated.
- **H-D, literal id compares.** Contradicted in literal form (C6). Open only for variable or table forms.
- **H-E, masked compares.** Contradicted in window form (C23). Open for 130 and 141.
- **H-F, slot route.** Contradicted for H1 (C5). Open only for other slot rules.
- **H-G, the `+0x200` link.** The writers' callee returns plane 2 (C18). Not tested.

---

## 4. Conflicts and stale statements between the notes

1. **Cell count.** `docs/por-conversion-plan.md` T2.14 says 35 cells. Its per-value counts give 28, and the run file has
   28 records. The 35 is not reproduced anywhere in the notes or the run file. Use 28.
2. **The 141 record.** T2.9 calls the 141 cell "unmeasurable (view covered)". The run file calls the same record
   `failed` with `abnormal-stuck`. T2.14 still counts its text (GUARDS RUN) as one cell. `docs/por-event-var-finder.md`
   excludes it, so that note lists four values for `ev-oos-ceiling` where T2.14 lists five. The five-value live
   mapping therefore rests on four ok cells plus one stuck-screen record.
3. **"Dispatch key" is used for two things.** `docs/por-converter.md` (around the plane-2 item in the next-steps list)
   calls plane 2 "the search/event dispatch key". `docs/por-ecl-handler-cursor-probe.md` calls the `[0x6F7F]` byte the
   dispatcher key, and that byte is an ECL opcode. The converter wording is a label, not a result, and should not be
   read as the same key.
4. **"Entry slot runs on each step".** The T2.13 entry states this as the orchestrator's reading. The entry-origin probe
   shows nine fixed call sites and says reachability is not established. No note shows a per-step call.
5. **Stale ceiling note.** `docs/por-ceiling-outcomes.md` (2026-11-20) still says no new cell was walked and lists the
   129/137/141 test as not run. T2.9 ran it the same day and it held (C29). The note's state in the index is `current`,
   and its text does not reflect T2.9.
6. **Offset wording.** `docs/por-event-var-finder.md` says `0x01B4B1` is "2 bytes after the x,y,facing bytes". The
   bytes are at `0x1B4AD` to `0x1B4AF`, so `0x01B4B1` is 4 bytes after x and 2 bytes after facing. Wording only.
7. **G5 status.** `docs/por-geo-descriptor-probe.md` says G5 is "not checked here". `docs/por-ecl-var-refs.md` says it
   agrees under base `0x98FE`. Both are true. The agreement is conditional (C33).
8. **Coverage of id tests.** The literal test (D) and the masked test (M) do not look at the `ON_GOTO` search on
   `[0x9800]` (C8). Neither contradiction reaches that route.
9. **Plaza `up`.** The plaza reading in T2.13 and T2.15 is not tied to a known id for `up` (C11). Do not cite it as a
   confirmed dispatch.

---

## 5. Three cheapest next experiments

Ordered by cost. Each one is chosen so its result separates H-A (engine-native table keyed by the cell byte) from H-B
(script control flow the linear walk does not follow).

**E2. Offline byte check of the `+0x200` link (static, existing dumps, no emulator).** Use the per-cell before and after
dumps in `data/work/por-text/ev-oos-ceiling/ram`. For each ok cell, read the 1 KiB buffer pointer at DGROUP `0x6A5C` from
the same dump. Compare the byte at `ptr + 0x200 + 16*y + x` with that cell's plane-2 byte from the GEO block (the decoder
in `tools/por_plane2_census.py`). Result that separates:

- Equal in every ok cell: the cell byte reaches `0x6AB1` through engine code before any script reads it. Then the
  dispatch sits downstream of `0xC04F`, and H-B or a table read of the copy is the live route (C18 becomes supported).
- Not equal: the cell byte does not reach `0x6AB1` on this path. Then the live route runs some other way, and H-A
  (a direct engine table on the cell byte) is the leading candidate. C18 is falsified.

**E1. Static: what the `ON_GOTO` search on `[0x9800]` scans (static, ECL2/20 body and GAME.OVR).** Locate the loop that
the selector `[0x9800]` feeds and the table it scans. Check whether that table holds the keys 128 to 141 in the ECL2/20
body. Result that separates:

- Keys 128 to 141 in a table inside the ECL2/20 body: the id is looked up by script code, which is H-B. The linear walk
  missed it because the search branches on data.
- No such keys in the body, and the scanned table lives in GAME.OVR or START keyed by a byte: H-A.
- The search scans something else (the entry vaddrs, or a menu): both H-A and H-B are weakened, and the id route is
  still open.

**E3. Live: RAM-poke discriminator (live, needs DOSBox-X; the user is told first, as for T2.9).** Stand the party on a
plane-2 130 cell (goblin text), and before the step into the cell poke linear `0x01B4B1` to 129 (the slums or orcs
value, chosen so the texts differ). Step in and read the text. Result that separates:

- The 129 text (the orcs): the script reads the RAM byte at event time, so the variable route is live (H-B, with the
  read byte at `0xC04F`).
- The 130 text (the goblin): the engine either resolves the event from the cell before the script runs, or it
  re-copies the byte from the cell first. Read this with E2. If E2 shows the copy, the re-copy explains it. If E2
  shows no copy, H-A is supported.

Caveat: the harness already edits RAM (`emulator_ram_edited` in the run files), so the poke is within that practice.
Keep it to one cell first.

---

## 6. Not established, not claimed

- No mapping from plane-2 value to ECL offset, slot, id or opcode. Every rule above is a hypothesis.
- No opcode semantics. Mnemonics are the decoder's labels.
- No runtime reachability of any ECL offset, entry slot or handler, and no far-call execution.
- The `+0x200` buffer link (C18) and the block identity of the copy source (C17) are not established.
- The conditional base `0x98FE` and the live DS `0x14A0` (one capture) are assumptions in the chain.
- No GoldBox text is verified here. The cited GoldBox notes are taken as cited (`goldbox-text`).
- `playable: false` throughout.

Related notes: [`por-conversion-plan.md`](por-conversion-plan.md) (T2.9, T2.13 to T2.19),
[`por-ceiling-outcomes.md`](por-ceiling-outcomes.md), [`por-plane2-census.md`](por-plane2-census.md),
[`por-ecl-entry-table.md`](por-ecl-entry-table.md), [`por-ecl-event-dispatch.md`](por-ecl-event-dispatch.md),
[`por-ecl-var-refs.md`](por-ecl-var-refs.md), [`por-ecl-masked-dispatch.md`](por-ecl-masked-dispatch.md),
[`por-event-var-finder.md`](por-event-var-finder.md), [`por-ecl-entry-origin-probe.md`](por-ecl-entry-origin-probe.md),
[`por-ecl-decoder.md`](por-ecl-decoder.md), [`por-geo-descriptor-probe.md`](por-geo-descriptor-probe.md),
[`por-geo-callee-identity-probe.md`](por-geo-callee-identity-probe.md),
[`por-geo-buffer-fill-probe.md`](por-geo-buffer-fill-probe.md),
[`por-ecl-21-stub6-dump-probe.md`](por-ecl-21-stub6-dump-probe.md),
[`por-ecl-handler-cursor-probe.md`](por-ecl-handler-cursor-probe.md),
[`por-notes-index.md`](por-notes-index.md).
