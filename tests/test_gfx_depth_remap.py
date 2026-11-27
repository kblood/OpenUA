"""Pure-Python model of the wall depth remap in boot.c (cw_finalize).

Question (task W2e, docs/gfx-depth-remap-check.md): a wall band is CW_BAND
(37) entries wide, but a PoR-style set may carry only 16 colours. The engine
fills the missing entries with (0,0,0) and then searches ALL 37 entries when
it builds the per-depth remap. Can a zero-filled entry become the "nearest
darker" colour and turn a wall pixel black?

Every constant and every rule below is copied from the cited source lines.
The model is only as faithful as those lines; it does not run the engine.
Synthetic palettes only. The 16-entry palette is the IBM EGA table as a
stand-in, not a claim about PoR's real RGB (docs/gfx-palette-model.md 1a).
"""

import random

# --- constants from src/engine/boot.c ---------------------------------------

# boot.c:12418 `#define CW_BAND 37`
CW_BAND = 37

# boot.c:13128 `static const short fct[4] = { 256, 178, 128, 92 };`
FCT = (256, 178, 128, 92)

# boot.c:12859 `... g_cw_remap[slot][depth & 3][off]` and boot.c:12856
# `off = (short)(raw - 32);` -> tile bytes address the band as 32 + index.
BAND_BASE_RAW = 32

# boot.c:13071-13073: entries k >= pe are filled with (0,0,0).
ZERO_FILL = (0, 0, 0)

# IBM EGA default (docs/gfx-palette-model.md 1a, copied from
# tools/por_pic_decode.py:62-67). Synthetic stand-in only.
EGA16 = [
    (0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170),
    (170, 0, 0), (170, 0, 170), (170, 85, 0), (170, 170, 170),
    (85, 85, 85), (85, 85, 255), (85, 255, 85), (85, 255, 255),
    (255, 85, 85), (255, 85, 255), (255, 255, 85), (255, 255, 255),
]


# --- model of the engine's steps ---------------------------------------------

def band_from_palette(pal):
    """The 37-entry band the engine holds for one slot.

    boot.c:13068-13076: pe is the number of RGB triples in item 0 (derived
    from the block size, boot.c:13067). Entries k < pe take the palette;
    entries k >= pe are (0,0,0). Only the first CW_BAND entries are kept
    (the loop runs k < CW_BAND).
    """
    return [tuple(pal[k]) if k < len(pal) else ZERO_FILL
            for k in range(CW_BAND)]


def scaled(rgb, d):
    """boot.c:13155-13157: tr = (sr[k] * fct[d]) >> 8, per channel."""
    return tuple((c * FCT[d]) >> 8 for c in rgb)


def remap_for_depth(band, d):
    """boot.c:13152-13167, for one (slot, depth).

    For each k in 0..CW_BAND-1, scale band[k] by fct[d], then take the first
    j (lowest index) that minimises squared RGB distance over ALL CW_BAND
    entries. The initial best is k, and `dd2 < bestd` is strict, so the
    first minimum wins (boot.c:13158-13166).
    """
    out = []
    for k in range(CW_BAND):
        t = scaled(band[k], d)
        best = k
        bestd = 0x7FFFFFFF
        for j in range(CW_BAND):
            dd2 = sum((band[j][c] - t[c]) ** 2 for c in range(3))
            if dd2 < bestd:
                bestd = dd2
                best = j
        out.append(best)
    return out


def rendered_colour(band, remap, d, k):
    """The colour a tile byte 32+k shows at depth d.

    The live CLUT holds band[j] at base+j (boot.c:13141-13148), and the pixel
    is base + remap[d][k] (boot.c:12859). So the colour is band[remap[d][k]].
    The cycle-band override (boot.c:13187) is not modelled; it only touches
    colour-cycle ranges, which these tests do not use.
    """
    return band[remap[d][k]]


def reference_remap(real, d):
    """What an ideal remap over the real entries alone would do: the same
    search, but only over the palette's own entries (no zero candidates)."""
    n = len(real)
    out = []
    for k in range(n):
        t = scaled(real[k], d)
        best = k
        bestd = 0x7FFFFFFF
        for j in range(n):
            dd2 = sum((real[j][c] - t[c]) ** 2 for c in range(3))
            if dd2 < bestd:
                bestd = dd2
                best = j
        out.append(best)
    return out


def engine_colours(pal, d):
    """Rendered colour for each real tile index 0..len(pal)-1 at depth d."""
    band = band_from_palette(pal)
    remap = [None] * 4
    for dd in range(4):
        remap[dd] = remap_for_depth(band, dd)
    return [rendered_colour(band, remap, d, k) for k in range(len(pal))]


def reference_colours(pal, d):
    real = list(pal)
    rm = reference_remap(real, d)
    return [real[rm[k]] for k in range(len(real))]


def pad_repeat_last(pal, n=CW_BAND):
    """Padding rule candidate: fill entries len..n-1 with the last colour."""
    return list(pal) + [pal[-1]] * (n - len(pal))


def pad_zero(pal, n=CW_BAND):
    """What the engine does today: fill with (0,0,0)."""
    return list(pal) + [ZERO_FILL] * (n - len(pal))


def black_count(pal_in, rendered):
    """Pixels that render black although the source colour is not black.
    NOTE: this also counts legitimate nearest-colour choices of a REAL black
    entry (EGA index 0), so it is not the hazard metric on its own. Use
    zero_fill_hits for that."""
    return sum(1 for src, got in zip(pal_in, rendered)
               if got == ZERO_FILL and src != ZERO_FILL)


def zero_fill_hits(pal, d):
    """Tile indices k < len(pal) whose remap target is a zero-filled entry
    (index >= len(pal)). This is the hazard itself: the engine chose a
    padding entry instead of a palette colour."""
    band = band_from_palette(pal)
    rm = remap_for_depth(band, d)
    return sum(1 for k in range(len(pal)) if rm[k] >= len(pal))


# --- synthetic palettes -------------------------------------------------------

def full37():
    """A deterministic 37-entry band: black, a grey ramp, then hues."""
    out = [(0, 0, 0)]
    out += [(g, g, g) for g in range(16, 256, 16)]          # 15 greys
    rng = random.Random(7)
    while len(out) < CW_BAND:
        out.append((rng.randrange(256), rng.randrange(256), rng.randrange(256)))
    assert len(out) == CW_BAND
    return out


def dark16_no_black():
    """16 greys from 85 to 235: no entry near black. Synthetic worst case."""
    return [(85 + 10 * i,) * 3 for i in range(16)]


# --- tests --------------------------------------------------------------------

def test_constants_match_source():
    assert CW_BAND == 37
    assert FCT == (256, 178, 128, 92)
    assert BAND_BASE_RAW == 32


def test_full37_depth0_is_identity():
    """Depth 0 (fct 256) must render every entry in its own colour."""
    pal = full37()
    assert engine_colours(pal, 0) == pal


def test_full37_renders_only_palette_colours():
    """No zero-fill colour can appear in a full band (pe == 37, no fill)."""
    pal = full37()
    band = band_from_palette(pal)
    assert band == pal
    for d in range(4):
        for col in engine_colours(pal, d):
            assert col in pal


def test_ega16_zero_padded_matches_reference():
    """Real black at EGA index 0 is at distance |t|^2 from any target, the same
    as a zero-fill entry. Ties go to the lower index (0 < 16..36), so the
    zero fill never wins. The hazard does not fire for this palette."""
    for d in range(4):
        assert engine_colours(EGA16, d) == reference_colours(EGA16, d), d


def test_ega16_zero_fill_never_selected():
    """Real black at index 0 ties with any zero fill (same distance) and wins
    on the lower index, so no tile is ever remapped into the padding."""
    for d in range(4):
        assert zero_fill_hits(EGA16, d) == 0, d


def test_ega16_black_is_from_real_black_not_padding():
    """The black pixels EGA shows at depth 2-3 come from the real black entry
    (nearest-colour choice), and the reference palette gives the same ones."""
    for d in (2, 3):
        assert engine_colours(EGA16, d) == reference_colours(EGA16, d)
        assert black_count(EGA16, engine_colours(EGA16, d)) > 0


def test_dark16_no_black_zero_padded_turns_walls_black():
    """With no near-black entry, zero fill wins for dark shades. Depth 3:
    colour 85 scales to 30; zero-fill distance 3*30^2=2700 beats 85's own
    distance 3*55^2=9075, so the pixel renders black."""
    pal = dark16_no_black()
    got = engine_colours(pal, 3)
    assert got[0] == ZERO_FILL
    assert zero_fill_hits(pal, 3) > 0
    assert black_count(pal, got) > black_count(pal, reference_colours(pal, 3))


def test_dark16_depth0_and_depth1_are_fine():
    """Depth 0 is the identity. Depth 1 (fct 178) picks no zero fill for this
    palette, so the output matches the reference."""
    pal = dark16_no_black()
    assert engine_colours(pal, 0) == pal
    assert zero_fill_hits(pal, 1) == 0
    assert engine_colours(pal, 1) == reference_colours(pal, 1)


def test_repeat_last_padding_is_exact_for_16_entry_palettes():
    """Repeating entry 15 cannot change the result: duplicates add candidates
    of a colour already in the palette, so the minimum distance is unchanged.
    The first minimum is always an original (index <= 15), so the chosen
    colour is identical. This holds for every palette and depth."""
    rng = random.Random(12345)
    for _ in range(200):
        pal = [(rng.randrange(256), rng.randrange(256), rng.randrange(256))
               for _ in range(16)]
        for d in range(4):
            band = band_from_palette(pad_repeat_last(pal))
            remap = [remap_for_depth(band, dd) for dd in range(4)]
            got = [rendered_colour(band, remap, d, k) for k in range(16)]
            assert got == reference_colours(pal, d)


def test_zero_padding_hazard_is_present_for_random_no_black_palettes():
    """Random 16-entry palettes with no entry near black show the hazard. The
    padding rule is the fix, so this is a diagnostic, not a pass condition
    for the engine."""
    rng = random.Random(99)
    hits = 0
    for _ in range(100):
        pal = [tuple(max(60, rng.randrange(256)) for _ in range(3))
               for _ in range(16)]
        for d in (1, 2, 3):
            if zero_fill_hits(pal, d) > 0:
                hits += 1
    assert hits > 0


def test_repeat_last_never_selects_padding_index():
    """With repeat-last padding the first minimum is always an original entry
    (index < 16), so no tile is remapped into the padding range."""
    rng = random.Random(4242)
    for _ in range(100):
        pal = [(rng.randrange(256), rng.randrange(256), rng.randrange(256))
               for _ in range(16)]
        band = band_from_palette(pad_repeat_last(pal))
        for d in range(4):
            rm = remap_for_depth(band, d)
            assert all(rm[k] < 16 for k in range(16)), d


def engine_colours_zero(pal, d):
    """engine_colours but with explicit zero padding (the engine's rule)."""
    band = band_from_palette(pad_zero(pal))
    remap = [remap_for_depth(band, dd) for dd in range(4)]
    return [rendered_colour(band, remap, d, k) for k in range(16)]
