# W2e: does the wall depth remap turn 16-entry sets black?

**Status: STUDY, 2026-11-24. Records no engine result. `playable: false`.** Task W2e of
[gfx-port-plan.md](gfx-port-plan.md), checking the hazard raised in
[gfx-palette-model.md](gfx-palette-model.md) section 2.1 ("Risk, from the code").
Read-only on `src/` and `docs/dungeon-view-wall.md`. Nothing was built, run, or committed.
The model is `tests/test_gfx_depth_remap.py` (pure Python, synthetic palettes).

## 0. Verdict

- **The hazard is real in the code, but narrower than the palette note says.** The remap search does
  scan the zero-filled entries (boot.c:13160), and those entries are (0,0,0). A zero fill can win
  only when it is strictly closer to the shaded target than every real palette entry.
- **If the 16 real colours include a near-black entry, the hazard does not fire.** Real black ties
  with the zero fill, and ties go to the lower index. EGA index 0 is black, so the IBM stand-in gives
  zero fill hits = 0 at all four depths. Its output matches an ideal remap over its 16 entries.
- **If no real entry is near black, the darkest shades go black at depth 2-3.** On a synthetic 16-grey
  set (85..235, no near-black entry), depth 2 gives 1 zero-fill hit and depth 3 gives 4. Those walls
  render black where the ideal remap shows the darkest real grey (85). Depths 0 and 1 are correct.
- **Padding rule (safe): emit 37 RGB triples in item 0, with entries 16..36 (for an n-colour set,
  n..36) as a copy of the last real colour.** Repeating the last colour gives output identical to the
  ideal 16-entry remap at every depth. Tested over 200 random 16-entry palettes.

## 1. What the remap does, step by step

The per-slot band is 37 entries wide (boot.c:12418 `#define CW_BAND 37`). The band bases are
`{ 32, 69, 106 }` (boot.c:12429).

1. **Palette block size sets the colour count.** `pe = (p1 - p0 - 8) / 3` (boot.c:13069), where `p0` is
   item 0 and `p1` is the next item. The colour count comes from the block size, not from the
   header count field.
2. **Band fill.** For `k` in `0..36` (boot.c:13070): if `k < pe` the band takes the palette RGB,
   otherwise `r = g = b = 0` (boot.c:13071-13073). The magenta key flag is set on
   `(255,103,255)` (boot.c:13077-13078). **A 16-colour set has 21 zero entries at `k = 16..36`.**
3. **Live CLUT install.** `pal[base + k]` gets the band colour for all `k < 37` (boot.c:13141-13147),
   then `port_clut_install(pal, 0, 256)` (boot.c:13150). So the zero entries are written **black into the
   live CLUT** at `base + 16 .. base + 36`. They are only reached through the remap.
4. **Depth scale.** `fct[4] = { 256, 178, 128, 92 }` (boot.c:13128). The target for entry `k` at depth
   `d` is `t = (band[k] * fct[d]) >> 8`, per channel (boot.c:13155-13157).
5. **Nearest-colour search over all 37 entries.** For each `(d, k)` (boot.c:13152-13154), the code takes
   `best` as the first `j` with the smallest squared RGB distance `|band[j] - t|^2`, scanning
   `j = 0..36` (boot.c:13158-13166). `best` starts at `k`, and the test `dd2 < bestd` is strict, so the
   lowest index wins a tie. **The scan includes `j >= 16`, the zero entries.** Result stored at
   boot.c:13167: `g_cw_remap[slot][d][k] = best`.
6. **Pixel lookup.** A wall byte `raw` gives `off = raw - 32` (boot.c:12855), and the pixel is
   `g_cw_base[slot] + g_cw_remap[slot][depth & 3][off]` (boot.c:12859). Tiles only reference `off` in
   `0..15` for a 16-colour set, so the remap output for those `k` is what gets drawn.
7. **Card B.2 override.** Colour-cycle ranges are set back to identity after the remap (the loop
   after boot.c:13167). It affects only cycle ranges and is not modelled here.

**Predicate for the hazard.** Zero fill `j >= n` wins for tile `k` at depth `d` exactly when
`|t|^2 < min over real j of |c_j - t|^2`, where `t = c_k * fct[d] / 256` and `n` is the real count.
A real black entry gives `|c_0 - t|^2 = |t|^2`, a tie, so the zero fill loses. Only a palette
with no colour nearer to black than `t` lets the zero fill win.

## 2. The model and its results

`tests/test_gfx_depth_remap.py` copies steps 1-6 with the cited constants. Results from
`python -m pytest tests/test_gfx_depth_remap.py -q --no-header -p no:cacheprovider`: **11 passed**.

Zero-fill hits (tile indices whose remap target is `>= n`):

| palette (synthetic) | padding | d=0 | d=1 | d=2 | d=3 |
|---|---|---|---|---|---|
| IBM EGA-16 (stand-in, real black at index 0) | zero (engine today) | 0 | 0 | 0 | 0 |
| 16 greys 85..235 (no near-black) | zero (engine today) | 0 | 0 | 1 | 4 |
| 16 greys 85..235 | repeat last colour | 0 | 0 | 0 | 0 |

For the 16-grey set at depth 3 the engine maps the four darkest entries to black. The ideal remap maps
all sixteen to 85. The 16-grey repeat-last output equals the ideal output at all depths.

Other checks in the test file:

- A full 37-entry band has no zero fill, and depth 0 is the identity.
- Random 16-entry palettes (100 with no entry below 60): zero fill is hit in at least one case.
- Repeat-last padding (200 random palettes, all depths): output equals the 16-entry ideal, and no tile
  maps into the padding range.

**A separate effect, not the hazard.** The EGA stand-in shows black at depths 2-3 for colours such as
dark blue `(0,0,170)`, because its nearest scaled colour is the real black entry. That is the engine's
nearest-darker design, and the ideal remap does the same. The model's `black_count` counts it, so the
test uses `zero_fill_hits` for the hazard instead.

## 3. Padding rule for the converter

To make a set with `n < 37` colours safe:

1. Emit **37 RGB triples** in item 0, so the block size gives `pe = 37` (boot.c:13069). Entries
   `0..n-1` are the real colours. Entries `n..36` are a **copy of entry `n-1`**.
2. Set the **header colour count (bytes 4-5) to 37** whenever the set has colour-cycle records.
   The engine reads the records at `p0 + 8 + npal*3` (boot.c:13089-13094), so a header count of 16
   with 37 triples would read the cycle records from the wrong bytes. Note that `npal` is read from the
   header, while `pe` comes from the block size.
3. Tiles reference only `0..n-1`, so the padding is never drawn. It affects only the remap search and
   the unused CLUT entries.

Why repeat-last is exact: the duplicates add candidates with a colour already in the palette. The
minimum distance does not change, and the first minimum is always an original index (`<= n-1`, which
comes before the duplicates). So the chosen colour is the same as the ideal remap's.

## 4. What I could not determine without running the engine

1. **Whether any shipped or design set has fewer than 37 entries.** I read the item-0 rule
   (boot.c:13069, 13071) but did not measure any real block or the design `.CTL` files. The FRUA sets are
   described as 37-entry (boot.c:12418-12422), and that was not checked.
2. **Whether PoR's real RGB has a near-black entry.** The EGA stand-in is the candidate palette, not
   a fact (gfx-palette-model.md 1a). If PoR's wall colours have no entry near black, the hazard
   applies to its walls.
3. **What the screen shows.** No engine run, screenshot, or CLUT dump, so the black-wall effect is
   a model result. It is not seen on screen.
4. **Caller depth mapping.** I read only the pixel lookup (boot.c:12855-12859) and did not trace which
   caller sets `depth`. The model assumes `depth & 3` indexes `fct` directly.
5. **Colour-cycle interaction.** The Card B.2 identity override and the cycle installs (boot.c:13170-13200)
   are not modelled. A cycled range near black could behave differently.
6. **Other readers of the header count.** I grepped `npal` and `hp[4]` in `boot.c` and found it only in
   this function (boot.c:13086-13094). Other loaders or tools were not checked.
7. **Docs disagree on the CLUT model.** `docs/dungeon-view-wall.md` has a per-level shared CLUT direction
   (around lines 194-199 and 606-636) and a later "colour is FIXED" note (lines 458-465). This is only
   a read-only note here, and it does not change the arithmetic above.
8. **Whether nearest-darker shading looks right.** The EGA model shows dark blue going black at depth
   2-3 with a real black entry. That is the engine's design, but whether it matches the Mac is a
   visual question for a run.
