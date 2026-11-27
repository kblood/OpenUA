# G7: Greybox claims on PoR ECL event selection, checked against OpenUA

Status: **analysis only. `playable: false`. No claim here is accepted or runtime-verified.**
Date: 2026-11-24. Task G7.

Scope: how a map cell's event value (GEO plane-2, e.g. 128..149 in ECL2/20) selects ECL code;
the ECL entry table and header; opcodes for text, pictures and combat. Greybox was read only.

Method and limits:

- Read, not run: the Greybox research notes named in the task, plus `packages/engine/src/ecl/vm.ts`
  and `disassemble.ts` where they mention Pool. The Greybox PoR module plan was read for claims;
  it makes none on event selection.
- OpenUA notes were read under `docs/`. Nothing was executed. No tool was run against the POOLRAD
  install, no emulator was started, and no commit was made.
- Every test in section 9 is a proposal. None has been run in this session.
- Path convention: `GB:` means `C:\Modding\GoldBox\`; bare paths are relative to `C:\Modding\OpenUA\`.
  Line numbers are from the files as read today.

Title tags: **PoR** = Pool of Radiance. **CoK / CoAB / DoK** = other Gold Box titles, which
Greybox uses as its reference. A PoR verdict that rests on a CoK or CoAB source is labelled
as such.

---

## 1. Does Greybox answer the event-id mapping?

**No.** Greybox does not map the fourteen plane-2 ids (128..141) to ECL code for ECL2/20 or any
other block. It makes one narrower, static claim, and it makes a general mechanism claim for
another title.

What Greybox does claim for PoR:

- **One path.** Cell `(14,8)` of `GEO1.DAX#18` has raw descriptor `0x86`. In `ECL1.DAX#18`,
  `search_location` (vaddr `0x9AB7`, block offset `0x1B9`) runs `AND [0xC04F],#7F -> [0x6E79]`
  and then `ON_GOTO [0x6E79]` at `0x9AC0`. Selector 6 reaches `0xAEDB`, which leads to an
  ORC LEADER encounter (`GB: natural-route:84-91`).
  This is one cell, one table entry, and a static decode. It is not a value-to-code table.
- **A mechanism, not a table.** The cell value is masked to its low seven bits and used as an
  index. OpenUA already saw the same `AND` at the same offset (`docs/por-ecl-var-refs.md:88`),
  but never followed it to the `ON_GOTO`. Its literal-compare test excluded this route by design
  (`docs/por-ecl-event-dispatch.md:189`).
- **The DOS run did not execute it.** Greybox's own trace says the original staging never
  dispatches `ECL1#18`, and the route ends in a generic random encounter
  (`GB: pool-runtime-ecl-host-selector.md:14-16`, `pool-runtime-route-overlay-trace.md:10`).

What Greybox claims for CoK, not PoR: per-step `SearchLocation`, an `ON_GOTO` selected by the
backdrop byte masked with `& 63`, and a 0-based table (`GB: ecl-krynn-gen1-opcodes.md:185-202`).
This is a different mask width from PoR's `0x7F`, so it cannot be copied across without a test
(claims A4, A5).

**Effect on OpenUA's conclusions.** This does not overturn the literal-compare result
(`docs/por-ecl-event-dispatch.md:147-152`), which still stands for literal constants. The Greybox
mechanism is indirect, through a masked variable, which that test was not built to see. It also
does not overturn the header-slot result (`docs/por-ecl-entry-table.md:144-156`), but it shows
that test used the wrong model: Greybox's slot 2 is `pre_camp_check`, not an event slot (B6).

**Test that would confirm Greybox's mapping against the retail bytes.** The path claim is
confirmed by T1 (ON_GOTO entry 6 equals `0xAEDB`) and T2 (the `PRINTCLEAR` text at `0xAEED`
equals the text OpenUA recorded for plane-2 134 at cell `(14,8)`). A general mapping would also
need T3 and T4 (the mask is `0x7F` everywhere, and a goblin entry for value 130 exists in
ECL2/20). T2 is the sharpest single check: if it fails, the `134 -> case 6` reading is wrong.

---

## 2. Summary

42 claims were checked: **18 AGREES, 4 DISAGREES, 20 NEW.**

- **Agree:** the header and slot values (`0x9914, 0x9975, 0x9A0E, 0x9A49, 0x9A5E`), the
  `0x6700` fetch addend and the resulting `0x98FE` arithmetic, the `0xC04B..0xC04F` to
  `0x6AAD..0x6AB1` address map, the `AND C04F,#7F` bytes at ECL1#18 offset `0x1B9`, the 6-bit
  codec mapping, 3-operand `SETUP_MONSTER` on Pool, and the arities of `0x22`, `0x23`, `0x25`,
  `0x2B`, `0x24` and the item opcodes.
- **Disagree:** (B4) Greybox states the `0x98FE` base as established; OpenUA says it is
  conditional and the writer has not been located. (B6) Greybox's per-step slot model
  contradicts OpenUA's H1 premise (an id selects a slot). (B7) Greybox calls `0x74D3` the
  operand parser; OpenUA refuses that label as PoR fact. (C4) Greybox's engine decoder ends a
  string at value 0; PoR code skips it. On the census this makes no difference (zeros are
  trailing only).
- **New (not in OpenUA):** the masked `ON_GOTO` route (A2, A3, A5), the mask width (A4), the
  `0xC04F` cell-byte label (A8), the 0-based selector (A5), the dispatcher gap list (B8), the
  string-memory windows (C6), the combat-picture source (D3), the combat and item identities
  (E2 to E5, F2).

---

## 3. Claims: how a cell's event value selects ECL code

| ID | Claim | Greybox source | Title | OpenUA note | Verdict | Test |
|---|---|---|---|---|---|---|
| A1 | `search_location` in ECL1#18 starts with `AND [0xC04F],#7F -> [0x6E79]` at block offset `0x1B9` (vaddr `0x9AB7`). | `GB: pool-natural-encounter-route.md:63-64` | PoR | `docs/por-ecl-var-refs.md:88` (same AND, `0x01B9`, literal `0x7F`, memory `0x6E79`); `:114-116` | **AGREES** (instruction and operands) | none |
| A2 | The AND result is the selector of `ON_GOTO [0x6E79]` at vaddr `0x9AC0` (block `0x1C2`). Selector 6 reaches `0xAEDB`. | `GB: pool-natural-encounter-route.md:65, :86` | PoR | `por-ecl-var-refs.md:88` (ON_GOTO at `0x01C2` follows the AND); `por-ecl-event-dispatch.md:189` (indirect route not tested) | **NEW** | T1, T2 |
| A3 | The low seven bits of the cell byte are the event index: values 128..149 map to 0..21. | `GB: natural-route:64` (the `#7F` operand; the index reading is Greybox's inference) | PoR | `docs/por-converter.md:232-235` (plane2 & 0x7F "consistent with" one encounter selector; not promoted); `por-ecl-decoder.md:367-368` | **NEW** | T3, T4 |
| A4 | PoR masks with `0x7F`. The CoK analogue masks the backdrop with `& 63` / `& 0x3f`. | `GB: natural-route:64`; `GB: ecl-krynn-gen1-opcodes.md:193, :205` | PoR (`0x7F`); CoK (`0x3F`) | none on mask width | **NEW** | T3 |
| A5 | `ON_GOTO` is 0-based: value `v` branches to `a[2+v]`; out-of-range falls through; a sentinel target means "no event". | `GB: ecl-krynn-gen1-opcodes.md:197-202` | CoK (other title) | `por-ecl-decoder.md:84` (PoR: count is literal operand 1; entries parse). The layout agrees; the 0-based reading is untested. | **NEW** (for PoR) | T1, T4 |
| A6 | `SearchLocation` runs every time the party enters a cell; the engine runs the PoR dialect in every per-cell VM; `primeSearchLocation` seeds `0xC04F` with the cell's backdrop byte, which is the Pool default. | `GB: ecl-krynn-gen1-opcodes.md:187-188`; `GB: natural-route:42-44`; `GB: packages/engine/src/ecl/disassemble.ts:71-73` | CoK (run model); PoR (engine configuration) | `docs/por-cell-buffer-check.md:8-11, :85-86` (route to `0x6AB1` inconclusive). No OpenUA note shows a DOS per-cell entry. | **NEW** | T5, T7 |
| A7 | Address map: ECL `0xC04B..0xC04F` maps to DGROUP `0x6AAD..0x6AB1`. | `GB: pool-ecl-dispatch-map.md:18-24` | PoR | `docs/por-ecl-getter-decode.md:31-33` (D5 `0x6AAD`; D6 `0x6AB1` for ECL `0xC04F`); `por-ecl-var-refs.md:28` | **AGREES** | none |
| A8 | `0xC04F` is "mapWallRoof / current GEO cell descriptor", the per-cell byte. | `GB: pool-ecl-dispatch-map.md:24`; `GB: disassemble.ts:71-73` ("backdrop byte") | PoR (label) | `por-cell-buffer-check.md:9, :85-86` (route inconclusive); `por-ecl-var-refs.md:155` (not claimed that `6AB1` is plane-2); `por-converter.md:784` (plane 2 is "event/backdrop byte"); `por-door-reader-branch-probe.md:151` | **NEW** (label; the identity with plane 2 is unproven on both sides) | T5 |
| A9 | `0xC04D` is `mapDirection`, stored as a cardinal 0/2/4/6, and ECL reads it divided by 2. | `GB: pool-ecl-dispatch-map.md:22` | PoR | `por-ecl-var-refs.md:126-127` (`0xC04D` is the facing byte, 8 hits); `por-door-reader-branch-probe.md:146` (`6AAF` is a direction index into a DS table) | **NEW** (facing identity agrees; the cardinal and "/2" detail is Greybox-only) | T16 |
| A10a | Cell `(14,8)` of GEO1#18 holds raw `0x86` (plane-2 134). | `GB: natural-route:84-85` | PoR | `docs/por-abnormal-shot-owner.md:131` (ev-t318 record 3: cell `(14,8)`, plane-2 134); `por-observed-text-table-a1.md:17, :67` (GEO1/18 scope) | **AGREES** | none |
| A10b | The cell is reachable from spawn `(9,2)` in 11 legal steps. | `GB: natural-route:85` | PoR | none | **NEW** | T19 |

Note on A2 and A3: `docs/por-ecl-var-refs.md:116-118` records that the AND's destination is "not
established". Greybox reads `[0x6E79]` as the destination. The `ON_GOTO` at `0x01C2` reading
`0x6E79` is the data-flow test that settles it (T1).

---

## 4. Claims: entry table, header, dispatch and base

| ID | Claim | Greybox source | Title | OpenUA note | Verdict | Test |
|---|---|---|---|---|---|---|
| B1 | Header: 2-byte magic and five far pointers; body at byte 22; slot vaddrs `0x9914, 0x9975, 0x9A0E, 0x9A49, 0x9A5E`; header at DGROUP `0x49E3`. | `GB: pool-runtime-ecl-host-selector.md:7`; `GB: disassemble.ts:36-38` | PoR | `docs/por-ecl-entry-table.md:30-31, :55-57` (same five vaddrs); `por-ecl-entry-origin-probe.md` (`push [0x49E3..0x49EB]`) | **AGREES** (values) | none |
| B2 | Exact header match of the saved block is `ECL2.DAX#20`. | `GB: pool-runtime-ecl-host-selector.md:9` | PoR | `por-ecl-entry-table.md:17-19` (block 20 is the goblin body) | **AGREES** | none |
| B3 | Address rule: `file_offset = ((vaddr+0x6700)&0xffff)+2 = (vaddr - 0x98FE) mod 65536`. Examples: `0x9971 -> 0x73`, `0x0201 -> 0x6903`. | `GB: pool-natural-encounter-route.md:26-31` | PoR | `docs/por-ecl-base-probe.md:17-22` (the `0x6700` addend is established by bytes); `por-ecl-decoder.md:88, :236-237` (the same `0x6702` identity) | **AGREES** (arithmetic; same value as OpenUA's conditional base) | none |
| B4 | The `0x98FE` base is "retail DAX member decoding removes a two-byte prefix", so the base is established. | `GB: pool-natural-encounter-route.md:22-24`; `GB: disassemble.ts:36-38` | PoR | `docs/por-ecl-base-probe.md:25-27` (origin shift not established; the writer of the decoded block not located); `por-ecl-decoder.md:86-87, :240-241` (CONDITIONAL, not promoted); `por-ecl-entry-table.md:32` | **DISAGREES** (status: Greybox asserts what OpenUA lists as open) | T8 |
| B5 | Slot names: `vm_run_1`, `search_location`, `pre_camp_check`, `camp_interrupted`, `initial_entry`. | `GB: pool-runtime-ecl-host-selector.md:7` | PoR (names are positional from the CoK order, `GB: ecl-krynn-gen1-opcodes.md:180-183`) | `por-ecl-entry-table.md:36-39` (slots unnamed) | **NEW** | T7 |
| B6 | Per-step code runs from slot 1 (`search_location`, `0x9975`). The event id is not a slot index. | `GB: pool-runtime-ecl-host-selector.md:14-16`; `GB: natural-route:53` | PoR | `por-ecl-entry-table.md:49` (H1: slot = id - 128); `:144-156` (H1 contradicted); `:36-39` (five slots, fourteen ids) | **DISAGREES** with OpenUA's H1 premise. The H1 falsification stands, but its test used slot 2 (`0x9A0E`), which Greybox names `pre_camp_check`. | T7 |
| B7 | `0x74D3` is "the operand parser": an exact cluster across five titles, with 42 inbound VROOMM calls, and "the strongest executable join". | `GB: pool-behavior-clusters.md:14, :31-33`; `GB: natural-route:22` | PoR (label); cross-title (cluster) | `docs/por-ecl-21-dispatch-probe.md:21-23` (the GoldBox label "is not used here as PoR fact"); `por-candidate-procs.md:120-122` (structural reference only); `por-ecl-21-operand-helper-dump-probe.md:36, :73` (body byte-identical to `0x74D3..0x7608`) | **DISAGREES** (the label's status; the byte range agrees) | T18 |
| B8 | Pool dispatcher `0x3C73` (273 instructions; similarity 0.9733 to CoAB's `0x3CAB`) dispatches 49 opcodes. Thirteen in `0x00..0x3D` are missing: `0x04-06, 0x11, 0x16-1A, 0x1F, 0x21, 0x25, 0x2F`. | `GB: pool-ecl-dispatch-map.md:5-10`; `GB: pool-behavior-clusters.md:24` (`ON_GOTO` is inside the dispatcher) | PoR (+ CoAB comparison) | `docs/por-ecl-opcode-ledger.md:35` (`0x11` PRINT, 197 spec-menus instructions); `:40` (IF_EQ 488); `:51` (LOAD_FILES 42); `:55` (ON_GOTO 281); `:65` (AND 190). All are used in the linear walk. | **NEW** (the gap is reported without an explanation; the missing opcodes are heavily used) | T9 |
| B9 | Pool ECL dialect is the Gen1 framing with the `0x6700` addend: `ECL_POOL = {headerLen 22, vbase 0x98FE, hasMagic}`. | `GB: disassemble.ts:135-136` | PoR | `docs/por-ecl-base-probe.md:17-20`; `por-ecl-decoder.md:88` | **AGREES** | none |

Note on B8: `docs/por-ecl-21-dispatch-probe.md` already declines to use the GoldBox opcode map as
PoR fact, so the missing-opcode list has no independent check. Greybox says "missing in range",
not "not implemented". The gap is real in the table; whether those opcodes run through an inline
compare chain is open (T9).

---

## 5. Claims: opcode arity and text

### 5a. Arity (dialect frames)

| ID | Claim | Greybox source | Title | OpenUA note | Verdict | Test |
|---|---|---|---|---|---|---|
| R1 | `0x22` PARTY_SURPRISE takes two operands on Pool (14/14 clean); the zero-operand frame is the short dialect only. | `GB: vm.ts:1748-1751`; `GB: disassemble.ts:146` | PoR | `docs/por-ecl-opcode-ledger.md:52` (2 fixed) | **AGREES** | none |
| R2 | `0x23` SURPRISE takes four operands on Pool (22/22 reachable sites decode clean). The zero-operand claim at `disassemble.ts:158` is DoK. | `GB: disassemble.ts:158-164` | PoR (+ DoK) | `ledger:53` (4 fixed) | **AGREES** | none |
| R3 | `0x31` is SPRITE_OFF on the Pool long dialect. As a menu frame it yields 100/161 with desync garbage. | `GB: vm.ts:1569-1579`; `GB: disassemble.ts:184-193` | PoR | `ledger:67` (SPRITE_OFF, 0 fixed, unverified) | **NEW** (mnemonic and arity agree; the desync counts are Greybox-only) | T10 |
| R4 | `0x25` ON_GOTO: `a[0]` selector, `a[1]` count, targets follow. | `GB: ecl-krynn-gen1-opcodes.md:197-198` | CoK (layout) | `por-ecl-decoder.md:84`; `ledger:55` (count at operand 1) | **AGREES** | none |
| R5 | `0x2B` HORIZONTAL_MENU has destination and count; the route menu has three choices. | `GB: natural-route:70` (`HORIZONTAL_MENU [6E79], 3 choices`); `GB: disassemble.ts:174-177` | PoR | `ledger:61` (2 fixed, count at operand 1) | **AGREES** | none |

### 5b. Text: opcodes, codec and string operands

| ID | Claim | Greybox source | Title | OpenUA note | Verdict | Test |
|---|---|---|---|---|---|---|
| C1 | PRINT is `0x11` and PRINTCLEAR is `0x12` (`ovr003 CMD_Print` / `CMD_PrintClear`). | `GB: decompile-ovr008-ecl-strings.md:78` | CoAB (other title) | `ledger:35-36`: `0x12` owns 20 on-screen strings; `0x11` owns one. The string ownership is independent evidence; the names are GoldBox-derived. | **AGREES** (number). Only `0x12` has independent text evidence. | none |
| C2 | The route's text is `PRINTCLEAR` at `0xAEED`. The order is SETUP `#4`, then PRINTCLEAR, then HORIZONTAL_MENU. | `GB: natural-route:68-70` | PoR | `ledger:36` (`0x12` owns on-screen strings); `por-setup-monster-picture-rule.md:67-87` (SETUP within the 15 instructions before the event text) | **AGREES** (structure) | none |
| C3 | 6-bit codec: pack `v >= 0x40 -> v-0x40 & 0x3F`; unpack `v <= 0x1F -> v+0x40`; four chars in three bytes, MSB-first. | `GB: decompile-ovr008-ecl-strings.md:20-21, :31-37`; `GB: disassemble.ts:1108-1124` | CoAB (applied to PoR by the engine) | `docs/por-ecl-codec-static-probe.md:17-21` (PoR code: MSB-first; `v+0x40` for `v <= 0x1F`; unpacker `0x8626`, map `0x7BA6`); `por-ecl-codec-candidates.md:40` | **AGREES** | none |
| C4 | Value 0 "is a terminator/skip"; the decoder returns at 0. | `GB: decompile-ovr008-ecl-strings.md:25`; `GB: disassemble.ts:1108, :1123` (`if (v === 0) return out; // terminator`) | CoAB (the engine decoder used for PoR) | `docs/por-ecl-codec-static-probe.md:17-19, :62` (PoR skips 0 "rather than used as a terminator"; `jz` at `0x08701`); `por-ecl-codec-candidates.md:23` (every zero in the census is trailing padding) | **DISAGREES** (behaviour on a zero). No census difference, because no zero is mid-string. | T6 |
| C5 | An inline `0x80` string is `[0x80][count][packed bytes]`, with the count the byte after the code. | `GB: decompile-ovr008-ecl-strings.md:49-55` (`inputLength` bytes) | CoAB (Greybox); PoR framing from OpenUA | `docs/por-ecl-length-xref.md:116-127` (PoR code: count at `block[q+1]`, payload at `q+2`); `por-ecl-opcode-ledger.md:87` ("the high byte is the packed byte count", which conflicts with the length-xref reading) | **AGREES** with the PoR code reading. The ledger's wording should be fixed. | none |
| C6 | Typed string memory: `0x4B00-0x4EFF` area; `0x7A00-0x7BFF` strings; `0x7C00-0x7FFF` the player's name; `0x8000-0x9DFF` the ECL block. | `GB: decompile-ovr008-ecl-strings.md:63-68` | CoAB (Greybox says it is shared across CoK/DoK/DQK) | `docs/por-ecl-getter-decode.md:29-33, :64` (the PoR getter guard is `cmp [bp+6],0xC04B`; words below it go through a helper and a far table). No OpenUA check of the four windows. | **NEW** (not checked on PoR; the PoR getter has a `0xC04B` split, so the windows may not transfer) | T11 |

Note on C1: the names come from the GoldBox decoder table, so agreement on names is not
independent. Only the string ownership is.

---

## 6. Claims: pictures

| ID | Claim | Greybox source | Title | OpenUA note | Verdict | Test |
|---|---|---|---|---|---|---|
| D1 | `SETUP_MONSTER` takes 3 operands on Pool; the 4th slot is valid at only 18/187 Pool sites. | `GB: disassemble.ts:165-171` | PoR corpus (+ DoK) | `docs/por-setup-monster-picture-rule.md:67-87` (12 instances, each 3-operand); `por-ecl-opcode-ledger.md:30` (3 fixed) | **AGREES** | none |
| D2 | `SETUP_MONSTER` params 1-3 land in "the same sprite/area/pic globals" as CoAB's. Which param is the picture is not stated. | `GB: disassemble.ts:165-167` | CoAB / DoK | `por-setup-monster-picture-rule.md:56-57` (rule R: SETUP operand 1 is the picture block; 7 of 7); `:97` ("a correlation between a number and a number") | **NEW** (Greybox has a pic global among params 1-3 but does not assign it) | T12 |
| D3 | The combat roster's `picBlockId` is 5, from `LOAD_MONSTER (#5,#1,#5)`, not 4 from the `SETUP_MONSTER (#4,#1,#4)` on the same path. | `GB: natural-route:55, :68, :90` | PoR | `por-setup-monster-picture-rule.md:44-58` (SETUP `#4` gives event block 4 for the dark events); `ledger:29` (LOAD_MONSTER 3 fixed) | **NEW** (the event picture and the combat picture have different sources, which fits rule R's reading of operand 1 as the event picture) | T13 |
| D4 | `PICTURE` (`0x0E`) and `LOAD_PIECES` (`0x37`) have handlers at `0x159C` and `0x19BA`. No semantics are given. | `GB: pool-ecl-dispatch-map.md:41, :72` | PoR | `ledger:32` (PICTURE 1 fixed); `:73` (LOAD_PIECES 3 fixed, two-byte slots only) | **NEW** (locations only) | T12 |

---

## 7. Claims: combat

| ID | Claim | Greybox source | Title | OpenUA note | Verdict | Test |
|---|---|---|---|---|---|---|
| E1 | COMBAT is opcode `0x24`, handler `0x24E1`. | `GB: pool-behavior-clusters.md:23`; `GB: pool-ecl-dispatch-map.md:55` | PoR (name from the decoder table) | `ledger:54` (name GoldBox-derived; semantics unverified); `docs/por-ecl-decoder.md:143-144` (cited COMBAT vaddrs `0xAB90` and `0xABF7` decode to `0x24` at instruction starts) | **AGREES** (number and instruction alignment at two sites; the name is not independent) | none |
| E2 | Route combat at vaddr `0xB1A0` (block `0x18A2`). Resume is `SAVE #2 -> [0x4A38]` at `0xB1A1`. Injected victory resumes there and writes `[0x4A38]=2`. | `GB: natural-route:57, :78-79, :91` | PoR (engine golden, not retail) | none; OpenUA has not decoded `0xB1A0` | **NEW** | T15 |
| E3 | The DOS route never reached the ECL combat. The cursor trace never hit `0x9AB7` or `0xB1A0`. The staged save requests member 18 in area 2. The route trace ended in a generic random encounter. | `GB: pool-runtime-ecl-cursor-trace.md:9-10, :14`; `GB: pool-runtime-ecl-host-selector.md:9-16`; `GB: pool-runtime-route-overlay-trace.md:10, :33` | PoR (DOS runtime) | none. OpenUA's live encounter runs ended "abnormal-stuck" (`docs/por-observed-text-table-a1.md:94`). | **NEW** | T20 |
| E4 | The original run ended in full-party defeat. Victory-to-exploration is a native-only gap. Native COMBAT is `0xA0B3` on the GEO2#20 path. | `GB: natural-route:101-105` | PoR (DOS runtime) | none | **NEW** | none offline (native CS:IP trace only; not run) |
| E5 | `LOAD_MONSTER` is `0x0B`, `CLEARMONSTERS` is `0x1C`. Monster id 5 is ORC LEADER (MON1CHA record, 285 bytes). | `GB: natural-route:55-56, :76, :89` | PoR | `ledger:29` (LOAD_MONSTER 3 fixed); `:46` (CLEARMONSTERS 0 fixed) | **NEW** (arity agrees; the identity is Greybox-only) | T17 |

---

## 8. Claims: item gates (context for the opcode arities)

| ID | Claim | Greybox source | Title | OpenUA note | Verdict | Test |
|---|---|---|---|---|---|---|
| F1 | `TREASURE` (`0x27`) takes 8 operands; operand 8 loads an `ITEM{area}.DAX` block. `FIND_ITEM` (`0x32`) takes one immediate item id. | `GB: pool-find-item-gates.md:7-8` | CoAB source identity-join, applied to PoR | `ledger:57` (TREASURE 8 fixed); `:68` (FIND_ITEM 1 fixed) | **AGREES** (arity) | none |
| F2 | Seven `FIND_ITEM` gates map to `ITEM1#22`, `ITEM4#38`, `ITEM8#50`, `ITEM6#57` (types 74, 75, 82, 91). The gate compares `Item.type` at `0x2E`. | `GB: pool-find-item-gates.md:11-22` | PoR (the identity join is CoAB's) | none | **NEW** | T14 |

---

## 9. Offline tests (proposals; none was run)

Every test reads retail bytes from a **copy** of the POOLRAD data, or from the committed notes.
None touches the install, and none needs an emulator. "Existing tool" means a script that is already
in `tools/` and named in an OpenUA note. A test marked "new check" needs a small script on top.

| ID | Test | Confirms or refutes | Existing tool or method | Pass / fail |
|---|---|---|---|---|
| T1 | Decode the `ON_GOTO` at block offset `0x1C2` (vaddr `0x9AC0`). The selector word must be `0x6E79`. The count `a[1]` must be at least 7. Entry 6 (`a[2+6]`) must be `0xAEDB`. | A2, A5 | `tools/por_ecl.py` decoder, `--vbase 0x98FE`, spec-menus framing (`docs/por-ecl-decoder.md`) | Pass: entry 6 = `0xAEDB`. Fail: the selector-6 reading of Greybox's route is wrong. |
| T2 | Decode the `PRINTCLEAR` operand at block offset `0x15EF` (vaddr `0xAEED`) with the PoR codec. Compare it with the text recorded for plane-2 134 at cell `(14,8)`: "A ROBED ORC IS SITTING HERE. WHAT DO YOU DO?" | A2, A10a | `tools/por_ecl_text_diagnostic.py` (`decode_payload`) | Pass: text matches (supports `134 -> case 6`). Fail: the mapping of 134 is wrong or the text came from another path. The OpenUA record is abnormal-stuck, so a pass is weak evidence. |
| T3 | List every instruction with memory operand `0xC04F` across the 29 retail ECL blocks, with its literal. Expect only `0x7F` (PoR). | A3, A4 | new check, extending the `por-ecl-var-refs` method (which covers only ECL1/18 and ECL2/20) | Pass: every literal is `0x7F`. Any `0x3F` on this byte refutes "PoR uses the CoK mask". |
| T4 | From each `AND(C04F,#7F) -> X`, follow the data flow forward to the next reader of `X`. If that reader is an `ON_GOTO`, decode its table. In ECL2/20, check that entries `128 & 0x7F = 0` and `130 & 0x7F = 2` lead to the observed texts. | A3, A5 | `tools/por_ecl.py` linear walk, plus the data-flow step (new check) | `por-ecl-var-refs.md:91-92` shows ECL2/20 ANDs at `0x6D` and `0x89` with no `ON_GOTO` in the next five instructions. A longer walk is needed. Pass: a goblin path for 130. Fail: the ON_GOTO leg does not exist in ECL2/20. |
| T5 | Trace the `mov [6AB1], al` at `0x16E92` back through `03D5:0034`, to check that it returns the destination cell's plane-2 byte. | A6, A8 | `tools/por_cell_buffer_check.py` (its verdict is already "inconclusive") | Pass: the byte returned by `03D5:0034` is the cell's plane 2. |
| T6 | Count 6-bit zeros that are not trailing, across every `0x80` payload in ECL1-8. | C4 | the `por-ecl-codec-candidates` census | Pass: count = 0. Then "terminator" and "skip" give the same strings on the census. |
| T7 | (a) The slot-1 range is vaddrs `0x9975..0x9A0D`, i.e. block `0x77..0x10F`. The `AND C04F` at `0x89` lies inside it, and the 128 text lies inside it too. Check which header slot the per-cell caller pushes (`[0x49E5]` for slot 1) on the cell-entry path. | B5, B6, A6 | `tools/por_ecl_entry_table.py` (slot ranges); the caller trace from `docs/por-ecl-entry-origin-probe.md` (new check for the caller) | Pass: the cell-entry caller pushes slot 1. Fail: the per-cell routine is a different slot, or the labels are not PoR. |
| T8 | Find the code that writes the decoded block into the VM buffer. Compare where byte 0 lands: at `X` (base `0x9900`) or at `X-2` (base `0x98FE`). Start from the loader copy at `GAME.OVR:0x78B1-0x78C6`. | B4 | `tools/por_ecl_base_probe.py`, plus the writer search its "next steps" name | Pass: byte 0 lands at `X-2`. Then B4 is established. Fail: `0x9900`, and `0x98FE` is wrong. |
| T9 | For opcodes `0x11`, `0x16-0x1A`, `0x21`, `0x25` and `0x2F`, find how the DOS dispatcher at `GAME.OVR:0x3C73` routes them: a compare chain, an inline test, or a table. Use Greybox's `build/pool-ecl-dispatch-map.json` (named in `pool-ecl-dispatch-map.md:3`; not present in this checkout). | B8 | a read-only dump of `0x3C73`, in the style of `docs/por-ecl-21-operand-helper-dump-probe.md` | Pass: every missing opcode has a route. Fail: a real gap, which would make the ledger counts depend on a path that does not exist. |
| T10 | Re-run the opcode census on ECL1-8 with `0x31` as a menu frame (dest, count, items), then as 0 operands. Compare the decoded fraction. | R3 | `tools/por_ecl_opcode_census.py` with a per-opcode override (new flag needed) | Pass: the menu frame gives about 100/161 desync on Pool, as Greybox says. |
| T11 | Decode the PoR getter at `GAME.OVR:0x82DF` (`docs/por-ecl-getter-decode.md`). Classify `0x4B00`, `0x7A00`, `0x7C00` and `0x8000` by its guard. Compare with CoAB's four windows. | C6 | `docs/por-ecl-getter-decode.md` method | Pass: the same windows. Fail: different classes. The far table for words below `0xC04B` is runtime-only, so `0x7C00` may stay open. |
| T12 | For `SETUP_MONSTER` at `GAME.OVR:0x10FA`, `PICTURE` at `0x159C` and `LOAD_PIECES` at `0x19BA`: find which DGROUP word each reads its first operand into, and which reader uses that word. | D2, D4 | a read-only dump, as in T9 | Pass: the SETUP picture word is the one the picture loader reads. |
| T13 | At the `LOAD_MONSTER` handler (`GAME.OVR:0x1196`), find which operand is stored as the roster `picBlockId`. Compare with the SETUP `#4` on the same path. | D3 | the same dump as T12 | Pass: `picBlockId` comes from `LOAD_MONSTER`, and the event picture comes from SETUP operand 1. A combat screenshot would show block 5, not 4 (runtime, not run). |
| T14 | Read `ITEM4.DAX` block 38 and check the type byte at `0x2E`. It must be 75 (`Brass Key`). Check that the `FIND_ITEM` operand at ECL4#2 `0xA23F` is 75. | F2 | a read-only DAX member read | Pass: both are 75. |
| T15 | Decode block offset `0x18A2` (vaddr `0xB1A0`). Expect opcode `0x24` (COMBAT). Decode `0x18A3` (vaddr `0xB1A1`). Expect `0x09` (SAVE) with operands `#2 -> [0x4A38]`. | E2 | `tools/por_ecl.py` at `--vbase 0x98FE` | Pass: both match. This also checks the base at a site OpenUA has not decoded. |
| T16 | List the instructions that read `0xC04D` in ECL1/18 and ECL2/20. Check whether a divide-by-2 (`0x06` with literal 2) follows the read. | A9 | `tools/por_ecl.py` linear walk | Pass: a `/2` follows. The "cardinal 0/2/4/6" part is then consistent with the bytes. |
| T17 | Read the name field of MON1CHA record 5. Expect ORC LEADER, 285 bytes. | E5 | a read-only DAX member read | Pass: name and size match. |
| T18 | Count the inbound stub calls to VROOMM group `0x74D3`. Compare with Greybox's 42. | B7 | the farcall resolver cited in `docs/por-door-caller-probe.md:27` | Pass: a count of 42 confirms the cluster, but not the label. OpenUA's position on the label stands unless the count is also a PoR fact. |
| T19 | Re-walk GEO1/18 from spawn `(9,2)` to cell `(14,8)` on the decoded map. Check the 11-step count and that the cell is the only raw `0x86`. | A10b | the GEO1 reader in `docs/por-converter.md` (`tools/por_map.py`) | Pass: 11 legal steps. |
| T20 | Re-read the 62-value sequence in `pool-runtime-ecl-cursor-trace.md:14` for `9AB7` and `B1A0`. | E3 | a text search of the committed note | **Checked here by reading: neither appears.** This confirms the note's own verdict. It does not test the route. |

E4 has no offline test. It is a DOS runtime claim, and it needs a native CS:IP trace (not run).

---

## 10. Not claimed

- No event-id-to-ECL mapping for ids 128..141. Greybox gives one route (`134 -> case 6`, unverified) and a general mechanism (masked `ON_GOTO`).
- No claim that any table, slot or compare selects a string or menu for ids 129, 130, 137 or 141.
- No claim that the DOS game runs the Greybox route. Greybox's own trace says it does not reach it.
- No accepted or playable text, no FRUA event mapping, and no change to any OpenUA verdict. `playable: false`.

## 11. Sources read

GoldBox (read only): `docs/engine/research/pool-ecl-dispatch-map.md`, `pool-natural-encounter-route.md`,
`pool-runtime-ecl-cursor-trace.md`, `pool-runtime-ecl-host-selector.md`, `pool-runtime-route-overlay-trace.md`,
`pool-find-item-gates.md`, `pool-behavior-clusters.md`, `decompile-ovr008-ecl-strings.md`,
`pool-of-radiance-to-frua-module-plan.md`, `ecl-krynn-gen1-opcodes.md` (for the CoK comparison);
`packages/engine/src/ecl/disassemble.ts` and `vm.ts` (PoR lines only).

OpenUA (read only): `docs/por-ecl-entry-table.md`, `por-ecl-event-dispatch.md`, `por-setup-monster-picture-rule.md`,
`por-ecl-opcode-ledger.md`, `por-event-id-prereg.md`, `por-ecl-var-refs.md`, `por-ecl-decoder.md`,
`por-ecl-base-probe.md`, `por-ecl-codec-static-probe.md`, `por-ecl-codec-candidates.md`,
`por-ecl-length-xref.md`, `por-ecl-getter-decode.md`, `por-ecl-head-predict.md`, `por-cell-buffer-check.md`,
`por-door-reader-branch-probe.md`, `por-ecl-21-dispatch-probe.md`, `por-converter.md`,
`por-abnormal-shot-owner.md`, `por-observed-text-table-a1.md`, `por-candidate-procs.md`.
