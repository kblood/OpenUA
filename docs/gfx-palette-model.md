# G6: PoR EGA-16 art to FRUA palette model

**Status: STUDY, 2026-11-24. Records no result. `playable: false`. Nothing is written to the engine,
the tools, or the install.** Written as task G6 of [gfx-port-plan.md](gfx-port-plan.md). No RGB value
below is guessed. Each one is copied from a cited file, and the file and line are given.

**Read-only work done for this note.** Read the cited OpenUA and Greybox files. Ran two crude byte
scans over the retail install (`G:\Games\Pool of Radiance\POOLRAD`) with `python -I`, read-only, nothing
written (section 5). No emulator, no build, no commit.

**Evidence labels**

- **VERIFIED-IN-SOURCE (cite)**: I read the cited line in this session, or the cited repo doc states a
  measured result and names the tool that produced it. Where the result is a doc's own report of a run
  whose data folder I did not re-run, the note says so.
- **CLAIM-FROM-GREYBOX**: a statement in `C:\Modding\GoldBox`. Treated as a lead, not as a fact about
  PoR.
- **HYPOTHESIS**: an inference, or a rule I propose, that no cited source settles.

---

## 0. Short answer

1. **PoR art stores palette indices, not colours.** The 8X8D tile size equation has no palette term
   (VERIFIED-IN-REPO: `docs/por-8x8d-blocks.md` 17 + count x 32 equation; `tools/por_8x8d.py:70-75`).
   For PIC/CPIC/HEAD/BODY the repo's decoder renders with a tool-side palette that it labels "NOT the
   game's palette" (`tools/por_pic_decode.py:25-27`). Whether their size rules have a palette term was
   not re-checked for each layout here (HYPOTHESIS: none). **No PoR DAX block carries colours that this repo has seen.**
2. **The PoR colour model is not established.** The only palette the repo uses is the IBM EGA default,
   and every doc that uses it says "assumed, not verified for PoR" (`docs/por-8x8d-blocks.md:163`,
   `tools/por_8x8d.py:24-26, 106-108`, `tools/por_pic_decode.py:25-27`).
   The one piece of PoR-specific evidence is the event-picture screenshot match, which decodes every
   captured colour through the IBM table and finds it on-palette (section 2, row PIC).
3. **Recommended FRUA target: one 16-entry band per art set, at `32 + i`.** This is the walls window
   that FRUA already uses (`CW_BAND 37`, bases 32/69/106). EGA index `i` becomes CLUT `32 + i`. The
   index mapping is lossless. The colour mapping is lossless only if the RGB values are PoR's real ones,
   which is HYPOTHESIS for every class except the PIC evidence.
4. **Colour 13 on walls is transparent (T2, one survey).** The CoK converter maps it to transparent
   (CLAIM-FROM-GREYBOX `cokWallPort.ts:180`). The wall-tile key of 0xD was a HYPOTHESIS for PoR
   (`docs/por-m2-first-view-analysis.md:164-175`); T2 now SUPPORTS it: 0 of 627,264 view pixels are colour 13,
   and the exact views are 64/81 with 13 transparent and 0/81 with it opaque (`docs/gfx-palette-tests.md`).
   Pictures stay opaque (no picture test was run).
5. **Do not use FRUA's own 16-colour block as the EGA palette.** The repo's standard 16-colour block
   (`tools/art_convert.py:790-796`) uses `AB` and `57` where IBM uses `AA` and `55`. It is a different
   palette.

---

## 1. Palette sources and the candidate PoR palette

### 1a. The IBM EGA default, as the repo copies it (the candidate)

Copied from `tools/por_pic_decode.py:62-67` (`EGA_STANDARD_PALETTE`, the same values as
`tools/por_view_tiles.py:83-88` `EGA_RGB_TO_INDEX` and `docs/dax-format.md` section 5):

| idx | R G B | idx | R G B |
|---|---|---|---|
| 0 | 0 0 0 | 8 | 85 85 85 |
| 1 | 0 0 170 | 9 | 85 85 255 |
| 2 | 0 170 0 | 10 | 85 255 85 |
| 3 | 0 170 170 | 11 | 85 255 255 |
| 4 | 170 0 0 | 12 | 255 85 85 |
| 5 | 170 0 170 | 13 | 255 85 255 |
| 6 | 170 85 0 | 14 | 255 255 85 |
| 7 | 170 170 170 | 15 | 255 255 255 |

Corroborating copies, same values: `packages/engine/src/render/palette.ts:10-25` (Greybox `EGA16`,
which the file says matches `tools/dax_decode.py`), and `packages/engine/src/loaders/glib.ts:398-403`
(Greybox, labelled "EGA stand-in" fallback, `glib.ts:398-402` comment). **CLAIM-FROM-GREYBOX** that
these are the Gold Box art's palette: the Greybox comment itself calls it a stand-in.

Status: **the IBM table is the default that EGA power-on produces. Whether PoR uses it is HYPOTHESIS.**
- Palette programming search, `docs/gfx-palette-disasm.md` section 0: **no palette programming found**,
  within the encodings it covers. 32 of the 71 unique OUT-to-DX sites (22 in START.EXE, 10 in GAME.OVR)
  have a DX it cannot resolve, so this is not proof of absence.
- Screen check, `docs/gfx-palette-tests.md` T1: **INCONCLUSIVE.** Every client pixel in the 356 classified
  shots is an IBM colour, but title, character sheet and dark dungeon have no captures.

### 1b. Colour-table values the repo treats as "16 colours", and why they differ

`tools/art_convert.py:790-796` (`MONO_PAL_ITEM`, the palette item for synthesised 1-bit art, VERIFIED-IN-SOURCE)
decodes to 16 RGB entries: `00 00 00`, `ff ff ff`, `00 ab 00`, `00 ab ab`, `ab 00 00`, `ab 00 ab`,
`ab 57 00`, `ab ab ab`, `57 57 57`, `57 57 ff`, `57 ff 57`, `57 ff ff`, `ff 57 57`, `ff 57 ff`,
`ff ff 57`, `ff ff ff`.

That is **not** the IBM table: `AB` for `AA`, `57` for `55`. The same `00 00 AB / 00 AB 00` start is
in Greybox's `ALWAYS.TLB` (CLAIM-FROM-GREYBOX `docs/hlib-format.md:151`, "0xAB = 171"), and
`hlib-format.md:164` gives the UAPALETT windows (ALWAYS 0-15, FRAME/GEN 16-31, walls 32-68, combat
sprites 64-95, backdrops 144-175). **Rule: never reuse `MONO_PAL_ITEM` as the PoR palette.** It is the
DOS/DQK block, not the EGA attribute palette.

### 1c. PoR-specific palette text

- **Amiga Pool of Radiance** (CLAIM-FROM-GREYBOX `C:\Modding\GoldBox\docs\pool-amiga-format.md:182-200`):
  five 16-colour tables in 12-bit Amiga RGB (x17), selected by context (dark, combat, pic, combat2, alt).
  **Not the DOS palette.** Greybox says the Amiga art is "genuinely redrawn", with "no index-bijection"
  against DOS CPIC blocks (`pool-amiga-format.md:255-260`), so it cannot be used to infer the DOS
  palette.
- **DOS PoR**: no palette table is named anywhere in Greybox, or in the OpenUA PoR notes. The
  `pool-amiga` context table does not transfer.

---

## 2. Per art class

Columns: (1) the source palette in PoR, (2) the FRUA/OpenUA target, (3) the proposed rule, (4) the
status and the smallest test. Sources are in the rows.

### 2.1 Wall tiles (8X8D banks, WALLDEF)

**(1) Source palette.**
- 4bpp indices, 64 per tile, 32 packed bytes (VERIFIED-IN-SOURCE `tools/por_8x8d.py:70-75`).
- No palette field in the size equation (VERIFIED-IN-REPO `docs/por-8x8d-blocks.md`, 44 blocks).
- Palette: IBM default, **assumed, not verified** (`tools/por_8x8d.py:24-26`, `106-108`;
  `docs/por-8x8d-blocks.md:163`).
- Index identity against the screen: **supported, doc-reported.** `docs/por-m2-first-view-analysis.md`
  (about line 214): with the 0xD wildcard, 745 comparisons give 646 exact and 99 through 0xD, 0
  failures. The screen is decoded with the IBM table (`tools/por_view_tiles.py:83-88, 238-242`), so
  "exact" means the screen colour index equals the tile index. This was not re-run here.
- Colour 0xD as a transparent key: **HYPOTHESIS** (`docs/por-m2-first-view-analysis.md:164-175`, "a
  hypothesis, consistent with the data"; `docs/por-8x8d-blocks.md:90-91`, "not promoted"). T2 now
  SUPPORTS it on walls (`docs/gfx-palette-tests.md`, one survey, explore1).

**(2) FRUA/OpenUA target.**
- Per-slot 37-entry bands at `g_cw_base = { 32, 69, 106 }` (VERIFIED-IN-SOURCE `src/engine/boot.c:12429`),
  `CW_BAND 37` (`boot.c:12418`), with the comment "the 8X8DB item-0 palette is count=37 (art 32..68)"
  (`boot.c:12418-12422`).
- Piece bytes are absolute CLUT indices, rebased per slot: `off = raw - 32`, `CLUT = base[slot] + off`
  (`boot.c:12853-12857`).
- Raw byte 255 is the global clear key (`boot.c:12853-12854`). An RGB magenta `(255,103,255)` entry is
  flagged clear (`boot.c:13077-13078`). Index 13 has no special meaning in FRUA.
- Greybox has the same window: `WALL_PALETTE_BASE = 32` (CLAIM-FROM-GREYBOX `cokWallPort.ts:99`), and
  `egaTileToVga` maps `base + i`, with 13 to 255 (`cokWallPort.ts:176-183`).
- **Shared dungeon CLUT vs per-set band**: the code uses per-set bands. `dungeon-view-wall.md` has a
  2026-06-13 "shared ~64-colour CLUT" direction (lines 606-636). That direction is superseded for colour
  by the 2026-06-14 note "colour is FIXED ... do not re-open the CLUT-band line" (`dungeon-view-wall.md:458-465`),
  but the 2026-06-19 PIECE section still says "needs the Mac's real per-level dungeon CLUT"
  (`dungeon-view-wall.md:194-199`). The repo disagrees with itself on this. The code is the
  authority here, and it uses bands.

**(3) Proposed rule (walls).**
- Store PoR index `i` (0..15) as the raw byte `32 + i`. This is inside slot 0's band, and the existing
  rebase `off = raw - 32` recovers `i` exactly.
- Item-0 palette for the set: `first = 32`, `count = 16`, RGB from 1a. Declare the count so the
  37-entry band is not padded with black (see the hazard in 2.1 risk below).
- Index 13 on walls: transparent (T2 SUPPORTED, `docs/gfx-palette-tests.md`; CLUT `32 + 13 = 45` is the key
  index). The raw key value is not settled by that note; the CoK alternative is 13 to 255. Pictures keep 13
  opaque.

**Lossless?** Index mapping: **yes** (16 distinct inputs to 16 distinct entries, no quantisation).
Colour: **only if the RGB is PoR's**, which is HYPOTHESIS for walls (1a).

**Risk, from the code (HYPOTHESIS, to be tested).** `cw_finalize` builds the depth remap by scanning all
`j < CW_BAND` (`boot.c:13160`), including entries `k >= count` that are filled with RGB `(0,0,0)`
(`boot.c:13071-13073`, `r = (k < pe) ? ... : 0`). For a 16-entry set, the 21 zero fillers can be picked as
the "nearest darker" entry for a dark colour, which would shade a PoR wall to black. Test: T4.

**(4) Status.** Index identity: supported (doc-reported). Palette RGB: HYPOTHESIS. Key 13 on walls: SUPPORTED
by T2 (one survey, `docs/gfx-palette-tests.md`). Open: T4 (remap on a 16-entry set).

### 2.2 Event pictures (PIC1-8, the picture part of 'bigpic')

**(1) Source palette.**
- Pictures are EGA index blocks. The size rules are the `LAYOUT_CANDIDATES` in `tools/por_pic_decode.py`,
  and `docs/por-event-picture-match.md:23` reports the decode of 1,094 frames (layout per file, `anim-xor`
  for PIC). That doc does not read a palette from the block. **Not re-checked here.**
- Screen identity: **supported, doc-reported.** `docs/por-event-picture-match.md:25, 83`: 58 matched
  shots, every reported MATCH has identity 1.0, "so the game palette is the block palette in these
  shots." Matched blocks include PIC4, PIC6, block 0 and block 31 (the doc's per-event table).
  The match is on 11 scored rows from one ECL walk, and the doc itself says the verdict is INCONCLUSIVE
  for the link; the palette observation is separate.
- **Off-palette check, doc-reported.** `docs/por-event-picture-match.md:22`: "Every shot decodes; none is
  off-palette." The decode raises on any non-IBM colour (`tools/por_view_tiles.py:238-242`). So the
  captured on-screen colours are all IBM values.
- Per-context palette switching (DOS): **UNKNOWN.** Greybox documents five palettes for **Amiga** only
  (`pool-amiga-format.md:184-214`). Whether DOS PoR changes attribute registers per screen is not
  established.

**(2) FRUA/OpenUA target.**
- Pictures own CLUT **32..255** through `l3f3c(32,255)` (VERIFIED-IN-SOURCE `boot.c:3811`, `96497`,
  `96622`), and the picture's palette is a type-8 block read by `jt993` (`docs/event-pictures-wall.md:43-52`).
- `jt993` derives the window from the block: explicit when `hdr[1]&1` is set, otherwise 0..256 or 0..16
  (`event-pictures-wall.md:50-52`, doc-reported).
- Any picture below index 145 sets `g_clut_clobbered`, which makes the dungeon reinstall the wall CLUT
  bands (`boot.c:5180`, VERIFIED-IN-SOURCE; `event-pictures-wall.md:53-56`). So a picture on 32..47
  evicts wall band 0, and the reinstall repairs it. That is the designed path, not a new hazard.

**(3) Proposed rule (pictures).**
- Store index `i` as CLUT `32 + i` (not as is: that would put pictures on 0..15, the ALWAYS chrome band;
  `docs/gfx-pic-convert.md`, Palette rule). This is the same rule as section 0.3 and 2.1. The PIC converter
  (`docs/gfx-pic-convert.md`) follows `32 + i`. Emit a type-8 block with `first = 32`, `count = 16`, `flags`
  declaring the window (bit 0), RGB from 1a. Same index rule as walls, so one palette serves walls and pictures.
- Alternative: give pictures their own window (e.g. 176+). That needs an engine change, which the
  repo does not support today. Not recommended for G6.

**Lossless?** Index: yes. Colour: HYPOTHESIS, with the screen evidence above as the only support.

**(4) Status.** Identity on the screen: supported (doc-reported, 58 shots). RGB: HYPOTHESIS (the
evidence supports IBM values, not that they are what the palette-switching code uses). Smallest
test: T1 extended to the title and dark-context screens (section 4).

### 2.3 CPIC (combat pictures)

**(1) Source palette.**
- Greybox claim: "A special 'combat palette' swaps colors 0 and 8 (black <-> transparent) for filenames
  like CPIC*, CHEAD*, DUNGCOM*" (CLAIM-FROM-GREYBOX `docs/amiga-format-research.md:84`, citing Gold Box
  Explorer `EgaBlock.cs`).
- `tools/por_pic_decode.py` does not apply the swap (`tools/por_pic_decode.py:25-27`; the output's `palette`
  note says "CPIC combat swap not applied", `:659`, `684-686`). The PC2 converter applies it by default
  (`SWAP_0_8_DEFAULT = True`, `docs/gfx-cpic-convert.md`).
- PoR evidence: **one picture, SUPPORTED** (`docs/gfx-cpic-convert.md`, "Colour 0/8 swap: offline test").
  Of 114 CPIC pictures tested, one matches a combat screen only under the swap, from one encounter. That
  picture appears as CPIC1, CPIC2, CPIC4 and CPIC6 block 4. The other 113 have no exact placement under either
  mapping. No CPIC block appears in the reported matches (`docs/por-event-picture-match.md`).

**(2) FRUA/OpenUA target.** Combat art in FRUA: the UAPALETT window "combat sprites 64-95"
(CLAIM-FROM-GREYBOX `hlib-format.md:164`). That range overlaps walls (32-68) and is probably a different
scene's window. **The FRUA combat palette path is not established in the repo.** `docs/gfx-picture-item-layout.md`
section 5: nothing in the CPIC path (`jt56`) commits a palette, so the combat CLUT source is not settled from
source. The DOS root `CPIC.ctl` palette window is 144..255 (same section); that is DOS-derived, not PoR
evidence. Mark the combat CLUT window UNKNOWN.

**(3) Proposed rule.** Do **not** pick a window in advance. T1 has 18 combat-family shots with 0 off-palette
pixels, but CPIC identity was not scored (`docs/gfx-palette-tests.md`). The swap is SUPPORTED on one picture,
so PC2 defaults to it (`docs/gfx-cpic-convert.md`).
If the swap is real, the rule is `i -> 32 + swap(i)` with `swap(0) = 8`, `swap(8) = 0`, and a colour-key
on the swapped 0.

**Lossless?** The swap is a permutation, so it is lossless if it is real. Unknown otherwise.

**(4) Status: PARTLY SUPPORTED.** Swap: SUPPORTED on one picture. Combat CLUT window: UNKNOWN. Opaque or
keyed: not settled (`docs/gfx-picture-item-layout.md` section 6, item 4). Per-id CPIC leaf layout: conflicts
with the engine, which needs a picture at item 0 (`docs/gfx-picture-item-layout.md` section 7, row 6).
U2 (section 4) is partly run.

### 2.4 Portraits (HEAD, BODY, CHEAD, CBODY)

**(1) Source palette.**
- DOS: **UNKNOWN.** The event-match doc says "whether the game loads those pictures from a HEAD archive
  at all is not established" (`docs/por-event-picture-match.md:14`, "The HEAD-archive events do not
  fit"). No HEAD block was matched on a screen.
- Amiga (CLAIM-FROM-GREYBOX `pool-amiga-format.md` section 4a, lines 216-241): paper dolls are drawn under the fixed
  `pic` palette (+64), "there is no user-driven or per-race palette composition on Amiga". This is
  Amiga only. It suggests the same design for DOS, which is HYPOTHESIS.

**(2) FRUA target.** Party/NPC pictures use the picture path (section 2.2).

**(3) Proposed rule.** Same as pictures (`32 + i`, one 16-entry type-8 block), **HYPOTHESIS.**

**(4) Status: UNKNOWN for DOS.** Smallest test: T1 on a character-sheet screenshot (mode 1 paper doll).

### 2.5 Sprites and icons (SPRIT, COMSPR, ICON, SQRPACI, BACPAC)

**(1) Source palette.**
- SPRI transparency: colour 0 (CLAIM-FROM-GREYBOX `amiga-format-research.md:85`: "`SPRI*` files use color 0 as transparent").
- Combat icon colour: "color choice exists only for the 8x8 combat icon, as on DOS"
  (CLAIM-FROM-GREYBOX `pool-amiga-format.md:238-240`, Amiga doc citing the DOS behaviour).
- BACPAC, SQRPACI: **UNKNOWN.** Not discussed in the repo.

**(2) FRUA target.** Frame/chrome band 16..31, combat window 64..95 (CLAIM-FROM-GREYBOX
`hlib-format.md:164`). Not checked against the engine. **UNKNOWN.**

**(3) Proposed rule.** `i -> 32 + i` for the art itself, colour 0 kept as the transparent key for SPRIT
(CLAIM only), HYPOTHESIS.

**(4) Status: UNKNOWN.** Smallest test: T1 on combat and town screenshots.

### 2.6 Title (TITLE, FINAL5)

**(1) Source palette.** **UNKNOWN.** The repo has no title-palette evidence. The Amiga FINAL
zoom-ins use the `combat2` palette (`pool-amiga-format.md`, section 4 table, Amiga only). Greybox counts "2 complete
EGA frames" for PoR (CLAIM-FROM-GREYBOX `docs/engine/research/title-intro-composition.md:67`). That
is a count, not a palette.

**(2) FRUA target.** Full-screen art uses the bigpic install path, `l3f3c(32,255)`
(VERIFIED-IN-SOURCE `boot.c:3811`).

**(3) Proposed rule.** Same as pictures, HYPOTHESIS.

**(4) Status: UNKNOWN.** Smallest test: T1 with a title-screen capture.

### 2.7 Summary matrix

| class | PoR palette source | evidence | FRUA window | proposed rule | status |
|---|---|---|---|---|---|
| Walls 8X8D | IBM default, assumed | doc-reported identity 646/646 (+99 via 0xD) | band 32 + slot base | `32 + i`, key 13 transparent (T2) | identity supported; key 13 SUPPORTED (T2); RGB HYPOTHESIS |
| Event PIC | IBM default | doc-reported identity, 58 shots, 0 off-palette | 32..255 per picture | `32 + i`, type-8 block first=32 count=16 | identity supported; RGB HYPOTHESIS |
| CPIC | swap 0/8 claim | swap-only on 1 picture, 1 encounter (`docs/gfx-cpic-convert.md`) | combat CLUT source unknown; DOS root 144..255 (not PoR) | hold the window; swap on in PC2 | swap SUPPORTED once; window UNKNOWN |
| HEAD/BODY | unknown (DOS) | none; Amiga "pic" fixed | picture path | as PIC | UNKNOWN |
| SPRIT/COMSPR/ICON | colour 0 transparent claim | none | 16..31, 64..95 claim | as PIC, 0 key | UNKNOWN |
| Title | unknown | none | bigpic path | as PIC | UNKNOWN |

---

## 3. The mapping rule, and whether it is lossless

**Rule R1 (proposed):** EGA index `i` (0..15) goes to CLUT `32 + i`. The 16-entry colour table has
`first = 32`, `count = 16`, RGB as in 1a. Index 13 is transparent on walls (T2, `docs/gfx-palette-tests.md`);
pictures keep 13 opaque. Raw byte 255 is the global clear key (section 2.1), and T2 does not show how key 13
maps onto it. Raw byte 255 is only written for pixels proven clear.

- **Index mapping: lossless.** Injective, 16 entries, no dither or quantisation.
- **Colour mapping: lossless only if RGB is PoR's.** Evidence: doc-reported screen identity with the IBM
  table (2.2). That supports IBM as what is shown on screen for picture blocks. It does not show the
  game sets this table in its attribute registers, and it does not cover walls, CPIC or the title.
  **HYPOTHESIS.**
- **Colour 13 to 255 (CoK style): lossy** by one colour if 13 is opaque in PoR. Lossless variant: keep
  `32 + 13`.
- **FRUA's own depth shading is lossy by design** (nearest-darker remap, `boot.c:13153-13170`). It is not
  a PoR-specific loss, but a 16-entry set must not pick the zero fillers (2.1 risk, T4).
- **The FRUA 16-colour block is not the EGA palette** (1b). Using it would shift 0xAA to 0xAB and 0x55 to
  0x57. That is a silent colour change, not a loss.

---

## 4. Unknowns and the smallest test for each

- **U1. Does PoR set the EGA attribute palette to the IBM default, for each screen?**
  Test T1: extend `tools/por_event_picture_match.py` (and its family list) to combat, dark-dungeon,
  title and character-sheet captures. Count off-palette pixels and identity per family. Any
  off-palette pixel means the game reprogrammed the attribute registers on that screen. The existing
  decode raises on it (`tools/por_view_tiles.py:238-242`), so the test is a run, not new code.
  **Run (T1, `docs/gfx-palette-tests.md`): INCONCLUSIVE.** Map, message, combat and menu families: 0
  off-palette pixels in 356 classified shots. Title, character sheet and dark dungeon have no captures.
- **U2. CPIC colour 0/8 swap.** Test T1 with the CPIC family and two mappings (identity, swap). The
  combat screenshot where a CPIC sprite is on screen decides it. Pass if swap agrees at 98% and
  identity does not.
- **U3. Colour 13 as a transparent key (walls and sprites).** Test T2: count screen pixels of index 13
  over every captured view. If index 13 never appears where a wall cell with 0xD pixels is drawn, the
  key reading gains support. If it does, 13 is opaque. Use `tools/por_h2_orphans.py` with 13 as opaque
  and as key. The doc already says 99 hits depend on the wildcard (`por-m2-first-view-analysis.md:214`).
  **Result (T2, `docs/gfx-palette-tests.md`): SUPPORTED on walls.** 0 of 627,264 pixels are colour 13; 64/81
  exact views with 13 transparent and 0/81 with it opaque; one survey (explore1). Sprites not tested.
- **U4. Depth remap on a 16-entry set.** Test T4 (host, synthetic, no emulator): mirror the
  `cw_finalize` nearest-darker loop (`boot.c:13153-13170`) in Python for (a) a 37-entry band and (b) a
  16-entry band with zero fillers. Count remap targets `>= 16`. Any hit is a bug to fix before a PoR
  set is used. Name: `tests/test_gfx_palette_remap.py` (not written; G4-style synthetic test).
- **U5. Does a 16-entry type-8 picture block, declared `first = 32`, install and show?** Tier B check in
  the Falcon/TT emulator. Not in scope for this note (no emulators for G6).
- **U6. Is there a DOS palette table anywhere in PoR?** Static disassembly of `START.EXE` and `GAME.OVR`
  for the EGA attribute controller (port `0x3C0`, `OUT DX,AL`) and for INT 10h palette service
  (`AH = 10h`). Section 5 shows a crude byte scan found nothing, but it was not a disassembly. A decoder-based search of
both files is in `docs/gfx-palette-disasm.md`: no palette programming found, 32 of 71 OUT sites unresolved.
U6 is not closed by it.
- **U7. HEAD/BODY and title palettes.** Test T1 on a character-sheet and a title capture. No such capture
  exists (`docs/gfx-palette-tests.md`, T1 INCONCLUSIVE).

---

## 5. What the read-only scans showed (and what they do not)

Scans of every file in `G:\Games\Pool of Radiance\POOLRAD` (read only, `python -I`, nothing written):

- The 16-byte IBM default attribute table (`00 01 02 03 04 05 14 07 38 39 3A 3B 3C 3D 3E 3F`): **0 hits**
  in any file.
- The identity table `00..0F`: 3 hits, all in `START.EXE`. Not a palette (bytes `00..0F` occur in code and
  tables). Treat as noise.
- `mov dx,3C0h` (`BA C0 03`): **0 hits**.
- INT 10h palette service pattern `mov ax,1000h` (`B8 00 10`), `mov ax,1002h` (`B8 02 10`),
  `mov ax,1012h` (`B8 12 10`): **0 hits**. `mov ax,0010h` (`B8 10 00`): 4 hits in `GAME.OVR` and 2 in
  `START.EXE`, which is video mode 10h, not a palette call.

**These scans do not settle U6.** They match exact encodings only, not register-indirect or
computed-port writes. A disassembly is the real test (U6). The result is recorded so nobody repeats it
as proof of absence.

---

## 6. Caveats

- Every PoR palette statement rests on either the IBM default being assumed (repo docs say so) or on
  screen identity for picture blocks (doc-reported, from data under the git-ignored `data/` folder, not
  re-run here).
- Greybox statements are leads. The CPIC swap, the colour-13 key and the UAPALETT windows are
  CLAIM-FROM-GREYBOX until a PoR test uses them.
- The Amiga palettes in `pool-amiga-format.md` are not DOS evidence.
- Items (ITEM1-8), dungeon/combat maps (DUNGCOM, WILDCOM, RANDCOM) and the G3/G5 class decisions are out of
  scope here.
