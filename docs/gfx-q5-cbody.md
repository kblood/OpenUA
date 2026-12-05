# G-ART wave 2, T-Q5: party-icon CBODY (static study, no DOS run)

Status: static study only. playable: false. Stops used: 0. No DOS run, no DOSBox-X start or stop, no
read or write under `data/work/frua-dos`, no install write, no commit. No drop of any CBODY entry is
decided: decision U6 stays with the user (`docs/gfx-plan-q2.md` section 5). Results live under
`data/work/gfx-q2/t-q5/` (not committed).

Labels: OBSERVED = seen on a screenshot or read from a file; MEAS = computed by
`tools/gfx_q5_cbody.py` from the install files; ASSUME = taken without proof; HYPOTHESIS = not settled.

## 1. Read path (boot.c, read only)

Caller chain for the party/body icon (the "combat row" icon):

- `jt593` (`src/engine/boot.c:35259-35268`) calls `jt56("CBODYS", rec[188], rec[189])`; the same call is
  made from `l03d2` (`boot.c:43557-43566`), with `rec`/`m` = the active member record at `-27932`.
  Sources: `boot.c:35259` and `boot.c:43557` comments (OBSERVED in source).
- `jt56` (`boot.c:35206-35240`): a name starting `CB` goes through `jt482(name, 1, jt423(name)-1)`,
  which copies `count` bytes from `src + offset - 1` (`boot.c:53959`). `CBODYS` becomes `CBODY`
  (MEAS by code reading; ASSUME that the copy is the first five letters). The non-CPIC branch then calls
  `l33ac(name, -1, 1, 0, &handle)` with the PLAIN name `CBODY`. No digit is appended on this branch
  (the `jt404(buf, "1")` result is used only in the CPIC branch). So there is no per-id probe
  (OBSERVED in source, consistent with `docs/gfx-a8-other-classes.md` section 3.3).
- `l33ac` (`boot.c:86104`, the FC library binder) hands plain names to `jt997` (`boot.c:86080-86095`,
  approximate). `jt997` appends `.TLB` when `jt1200() == 3`, else `.CTL`, then calls `jt1014`
  (OBSERVED in source; line numbers approximate to about 5 lines).
- `jt1200` (`boot.c:9727-9735`) returns 3 when `g_a5_2347 == 0`, else 0 or 1. The comment at
  `boot.c` near 9722 calls 3 the "1bpp-art mode".

Consequences:
- In the 1bpp mode the file read is `CBODY.TLB` in the root (the only file the FRUA root has; OBSERVED
  by `ls` of `G:\Games\Unlimited Adventures\DISK3\`, which lists `CBODY.TLB` and no `CBODY.CTL`).
- In any other mode the engine would open `CBODY.CTL`, which is not present (OBSERVED by that listing).
  Whether the engine ever runs in another mode when this icon is drawn is HYPOTHESIS, not settled here.
- Root-only prediction (`docs/gfx-a8-other-classes.md` section 3.3, "whole master rule") is consistent
  with the code: no design-folder lookup is made for plain names (OBSERVED in source; DOS behaviour
  itself is not tested, see section 6).
- The composer `l3b1e` (`boot.c:54932`, doc comment) copies one library item into the -27866 working
  bank; `jt56` passes `rec[188]` and `rec[189]` to it. The exact meaning of the two bytes is not settled
  here (section 4).

## 2. FRUA library: `DISK3/CBODY.TLB` (MEAS)

Source file: `G:\Games\Unlimited Adventures\DISK3\CBODY.TLB`, 63,958 bytes.

- Header: magic byte at 11 = 1 (id table present), tag `TILE` at 12. The stored count at 8 is 100, so
  the pointer list has 101 DWORDs, and the last one equals the file size (MEAS). Layout per
  `docs/hlib-format.md` section 1a-1c.
- The 100 counted slots are two tables plus **98 image slots**: `ptr[0]` = id table (394 bytes =
  2 + 4 x 98), `ptr[1]` = colour table (152 bytes), `ptr[2..99]` = 98 images (MEAS). So "100 items" in
  `docs/gfx-a8-other-classes.md` counts the two table slots; the picture count is **98**.
- Colour table: u16 cycling 1, u16 first colour 96, u16 count 48, byte 0, block type byte 0x18
  (= type 8, the palette rule of `tools/art_convert.py` `_is_colour_table`), then 48 RGB triplets, so
  the colours are indices **96-143** (MEAS). Triplet values look like 8-bit values (MEAS; the first four
  are (67,51,0), (91,91,0), (107,107,0), (127,131,0)).
- Images: all 98 are 24 x 24 (MEAS). Drawing method 21 for 88 of them (584-byte entries: 8-byte header
  plus 576 payload) and method 17 for 10 of them (1160-byte entries: an AND plane and an OR plane,
  2 x 576). The payload is Mode-X, plane-major, four planes of 6 bytes per row (art_convert
  `deplanarize`, `tools/art_convert.py:139-148`). After deplanarizing, each byte is one pixel index.
- Pixel histogram (MEAS, method 21 and the AND plane of method 17): index 255 = 35,169 px (transparency,
  matching `boot.c:7063` "255 transparency"), indices 96-143 used, index 0 used 5,858 times (its meaning
  is ASSUME: transparent or black, not settled).
- Visual check (OBSERVED): `data/work/gfx-q2/t-q5/contact_frua_cbody.png` shows 98 legible full-body
  figures in colour (fighters, archers, mages, clerics, and dark figures drawn as silhouettes).

Id table (MEAS): 98 entries, ids **0-48** (49 entries) and **128-176** (49 entries). The pointer numbers
run in order, so image k (k = 0..97, pointer k + 2) has id `k // 2` for even k and `128 + k // 2` for odd
k. The engine's own comment above `jt56` (`boot.c:35196-35205`, OBSERVED in source) describes the same
`a` / `a+128` piece pairing for the other libraries; whether the +128 half is a separate pose set for
CBODY is HYPOTHESIS.

## 3. PoR library: `POOLRAD\CBODY.DAX` (MEAS)

Source file: `G:\Games\Pool of Radiance\POOLRAD\CBODY.DAX`, 23,978 bytes, 128 blocks.

- All 128 blocks are RLE-compressed (raw != comp for every block; MEAS). They decode with the signed-byte
  RLE in `docs/dax-format.md` section 2 to exactly `raw` bytes, and every block is 305 raw bytes =
  17-byte frame header + 288 (MEAS). The frame header decodes to height 24, width_div8 3 (width 24),
  count 1 (MEAS). Pixels are 4bpp, high nibble = left pixel (`docs/dax-format.md` section 3, as used by
  `tools/por_pic_decode.py`).
- Block ids (TOC byte) are in four runs of 32: **0-31, 64-95, 128-159, 192-223** (MEAS).
- Index histogram (MEAS): 0 = 55,124 px (background), 1-15 used.
- Palette: not decoded. The contact sheet uses the EGA default palette (ASSUME, as in
  `docs/gfx-a8-other-classes.md` section 3.1).
- Visual check (OBSERVED on the EGA-default render): `data/work/gfx-q2/t-q5/contact_por_cbody.png` shows
  128 small figures; many are the same figure with a different weapon or pose (OBSERVED).

## 4. What a FRUA item index means (HYPOTHESIS)

- The id space is two halves, 0-48 and 128-176 (MEAS, section 2). The engine's `rec[188]`/`rec[189]` are
  the two bytes of the composite index; `l3b1e` copies one item. Which byte is the item id and which is
  the set or half is NOT settled (the decompile at `boot.c:54932` describes the copy, not the key).
- The comment at `boot.c:9889-9895` calls `rec[189]` the composer's third argument and says `jt573`
  forces it to 8 for the working path (OBSERVED in source; the comment also says the wrong value shows
  as a different colour base). That reads `rec[189]` as a colour base, so `rec[188]` is the likelier
  item index. HYPOTHESIS.
- No per-id probe exists for CBODY (section 1), so the mapping from PoR block id to FRUA id cannot be
  read from the code alone. It needs a DOS probe (section 6).

## 5. Proposed mapping, 128 PoR blocks to 98 FRUA images (HYPOTHESIS, U6 undecided)

Method (MEAS, `tools/gfx_q5_cbody.py`): each FRUA image (first plane for method 17) is compared with each
of the 128 PoR blocks by IoU of the opaque masks (FRUA opaque = index not 255; PoR opaque = index not 0,
ASSUME). Each FRUA image picks its best PoR block. A PoR block that no FRUA image picks is listed as a
drop candidate.

Results (MEAS):
- Best IoU per FRUA image: min 0.333, max 0.614. Most are 0.4-0.6, so the match is weak.
- PoR blocks picked by at least one FRUA image: **35**. PoR blocks no FRUA image picked: **93**. These 93
  are the proposed drop candidates under this HYPOTHESIS only.
- The picks are not one-to-one; the most picked PoR block is TOC index 123, picked 10 times.

Coverage (the acceptance rule): 128 PoR rows are all listed, each mapped or marked as a drop candidate
(`data/work/gfx-q2/t-q5/mapping.csv`, 128 rows). 100 FRUA slots are covered: 98 image slots plus 2 table
slots, listed in `report.json` under `coverage` (MEAS).

The 93 candidates are NOT a decision. Dropping any entry is decision U6. The shape match is too weak
(IoU up to 0.61) to pick a drop list; the honest state is "no mapping proven".

## 6. DOS probe recipe (outline only; NOT run in this task)

Goal: find which PoR CBODY block id the engine shows for each party member, and whether the plain name
reads the root or the design folder.

1. Back up the design folder, `SAVE`, `START.DAT` and the root `CBODY.TLB` to `data\work\frua-dos-backup-Q5`
   (the wave-2 rule in `docs/gfx-plan-q2.md` section 4).
2. Probe A (design, HYPOTHESIS: not read): put a marker `CBODY` file (a 1-item TLB with a solid colour,
   built from the FRUA library format) in the design folder only. Start `tools/por_frua_dos.py start
   --visible` (no `-I`). Open the party combat row and screenshot. A changed icon means the design
   folder is read.
3. Probe B (root, HYPOTHESIS): the same marker written into the root `CBODY.TLB` copy (restore afterward).
   Screenshot. Compare the icon with probe A.
4. Per-id: choose a member whose `rec[188]`/`rec[189]` are known (read from `SAVE`), and vary the two
   bytes with the marker set. This settles which byte is the item id (section 4).
5. Restore: `cmp` every changed file against the backup; the wave-2 hashes apply (`docs/gfx-plan-q2.md`
   section 4). The area-2 walls build is restored and cmp-verified.
Stops: 2 to 4, to be allotted by the orchestrator. Keys only at UA's own prompt (T E S T ENTER, checked
on the screen first). Message the user before each stop.

## 7. Tests and results

- Tool: `tools/gfx_q5_cbody.py`. Tests: `tests/test_gfx_q5_cbody.py` (synthetic cases plus a real-data
  case that skips when the installs are absent).
- Results: `data/work/gfx-q2/t-q5/report.json`, `mapping.csv`, `contact_frua_cbody.png`,
  `contact_por_cbody.png`.
- `tests/test_gfx_a8_strings.py` (named in the plan) was NOT run in this task, per the brief.

## 8. Open items

- Read-path colour mode: whether `CBODY.CTL` is ever needed (section 1). HYPOTHESIS.
- Item index meaning of `rec[188]`/`rec[189]` (section 4). Needs probe 4 (section 6).
- Palette of the PoR CBODY (ASSUME EGA default). Needed before any colour comparison.
- Decision U6: whether to drop PoR entries to fit FRUA's count, and which. Proposed only.
