#!/usr/bin/env python3
"""Fit the DOS first-person wall views to the GEO edge bytes (PoR -> FRUA, area 10/11).

Question: the converted design PORSLICE.DSN shows 3D wall views that match the GEO
wall bytes at the symmetric cell (4,4) but fail at many other cells. Which
display -> cell mapping, which byte -> direction assignment, and which
left/right convention reproduce the observed panels?

PRE-REGISTERED SCORING RULE (fixed before the observation table was scored):

  Panel model. An observed panel gives three sides: F (the facing direction),
  L and R (facing-relative left and right). Each side is 'O' (no face drawn)
  or 'W' (a stone face drawn). A side that could not be read is absent and
  is scored as nothing; it is never scored as a match.

  Byte classes. A GEO edge byte b is `high = b >> 4` (passability / wall type)
  and `slot = b & 0x0F` (texture slot). Two rules are pre-registered:

    VIS (PRIMARY): a face is drawn iff slot != 0. Justification: GEOGRIDS.TXT
      lines 14-17 ("Wall Slot 0 = Blank Wall"); docs/geo-format.md:452-453 and
      :476-479 ("0 draws nothing"; the faces a player sees carry a non-zero
      low nibble). The observation is a drawn face, so this is the rule the
      observation measures. It ignores the high nibble, so a blocking edge with
      a blank texture (for example 0xE0) is 'O', and an open type with a
      texture (for example 0x05) is 'W'.

    BLK (SENSITIVITY): an edge is a wall iff high != 0. Justification:
      GEOGRIDS.TXT wall types: 0 = Open, and everything else (Secret 16, Locked
      32, Blocked 224, False door 240) is a closed or disguised edge. The
      literal {1..E} in an earlier draft of this rule left out 0xF (False door,
      GEOGRIDS 240), so this rule includes 0xF.

  Display -> cell. The display shows (a, b). Base map H0: a = GEO row,
  b = GEO col, i.e. cell(col=b, row=a). Justified by the readouts: from (4,4)
  facing N the display changes b (4,4 -> 4,3); facing W it changes a
  (4,3 -> 3,3). The eight symmetries of the 16x16 grid are applied on top of H0.

  Byte -> direction. Bytes 0..3 of a cell are assigned to the display
  directions by one of the 24 permutations (bytes 0..3 are N,E,S,W in
  GEOGRIDS.TXT; the permutation tests whether that holds).

  Left/right. Standard (L = facing turned left) and mirrored (swapped).

  Variants. 'own': a side's face is the cell's own edge in that direction.
  'nb': a side's face is the OR of the cell's own edge and the neighbour's
  facing edge (the neighbour in the same display direction, its edge
  pointing back). A neighbour outside the area contributes nothing.

  Family: 8 symmetries x 24 permutations x 2 left/right x 2 variants = 768
  members per rule. Each member's score is the number of observed sides it
  predicts correctly. The best member is compared against its own score
  under permutation of the observed labels (item level: the wall labels are
  shuffled among the observed sides, keeping the wall count), and the p-value is
  taken over the whole family's maximum (a max-statistic test that corrects
  for the ~768 hypotheses). A second null shuffles whole panels among
  panels. Only the VIS rule is primary; BLK is a sensitivity run.

  Verdict thresholds: a rule 'fits' only if its best score is the maximum
  possible for the observed sides AND the family-max p-value is < 0.01 under
  the item-level null. A perfect score with p >= 0.01 is reported as 'no
  consistent rule' (too few sides to tell it from chance).

Observations are read from screenshots (data/work/frua-dos/*.png; see
docs/por-dos-orientation-fit.md for the per-panel evidence). Nothing here
runs the emulator or the game.

Usage (repo root):
  python -I tools/por_dos_orientation_fit.py \
      --geo-dir data/work/frua-dos/game/PORSLICE.DSN \
      --out data/work/por-orientation-fit --perms 10000 --seed 1
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo  # noqa: E402  (stdlib-only GEO reader in tools/)

DIRS = ("N", "E", "S", "W")
OPP = {"N": "S", "S": "N", "E": "W", "W": "E"}
# display step for one move: a = GEO row (E-W axis), b = GEO col (N-S axis)
STEP = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
LEFT = {"N": "W", "W": "S", "S": "E", "E": "N"}
RIGHT = {v: k for k, v in LEFT.items()}


def _sym_table(n):
    # the 8 elements of the dihedral group acting on display (a, b)
    m = n - 1
    return {
        "id": lambda a, b: (a, b),
        "flipA": lambda a, b: (m - a, b),
        "flipB": lambda a, b: (a, m - b),
        "rot180": lambda a, b: (m - a, m - b),
        "T": lambda a, b: (b, a),
        "T.flipA": lambda a, b: (m - b, a),
        "T.flipB": lambda a, b: (b, m - a),
        "T.rot180": lambda a, b: (m - b, m - a),
    }


SYM_NAMES = ("id", "flipA", "flipB", "rot180", "T", "T.flipA", "T.flipB", "T.rot180")
PERMS = tuple(itertools.permutations(DIRS))  # perm[i] = display direction of byte i
LRS = ("std", "mirror")
VARIANTS = ("own", "nb")


def vis(byte, rule):
    if rule == "vis":
        return (byte & 0x0F) != 0
    if rule == "blk":
        return (byte >> 4) != 0
    raise ValueError("unknown rule %r" % rule)


class Hyp:
    __slots__ = ("sym", "perm", "lr", "variant")

    def __init__(self, sym, perm, lr, variant):
        self.sym, self.perm, self.lr, self.variant = sym, perm, lr, variant

    @property
    def name(self):
        return "%s|%s|%s|%s" % (self.sym, "".join(self.perm), self.lr, self.variant)


def family():
    return [Hyp(s, p, lr, v) for s in SYM_NAMES for p in PERMS for lr in LRS for v in VARIANTS]


class Grid:
    """One area's GEO cells, addressed by display (a, b) under a symmetry."""

    def __init__(self, g):
        if g.width != g.height:
            raise ValueError("symmetry family assumes a square area (got %dx%d)" % (g.width, g.height))
        self.g, self.n = g, g.width
        self._syms = _sym_table(self.n)

    def edges(self, a, b, sym):
        n = self.n
        if not (0 <= a < n and 0 <= b < n):
            return None
        A, B = self._syms[sym](a, b)
        c = self.g.cell(B, A)          # H0: col = B, row = A  (cell(col=b, row=a) for 'id')
        return tuple(c[:4])


def direction_value(grid, a, b, d, h, rule):
    e = grid.edges(a, b, h.sym)
    if e is None:
        return None
    v = vis(e[h.perm.index(d)], rule)
    if h.variant == "nb":
        da, db = STEP[d]
        ne = grid.edges(a + da, b + db, h.sym)
        if ne is not None:
            v = v or vis(ne[h.perm.index(OPP[d])], rule)
    return int(v)


def predict(grid, obs, h, rule):
    """Predicted {side: 0|1} for one observed panel under hypothesis h."""
    f = obs["facing"]
    left = LEFT[f] if h.lr == "std" else RIGHT[f]
    right = RIGHT[f] if h.lr == "std" else LEFT[f]
    dirs = {"F": f, "L": left, "R": right}
    # all three sides are always predicted; `score_family` picks the readable ones
    return {side: direction_value(grid, obs["a"], obs["b"], dirs[side], h, rule)
            for side in ("F", "L", "R")}


def observed_items(panels):
    """Flat list of (panel_index, side, 0|1) for every readable side."""
    items = []
    for i, p in enumerate(panels):
        for side in ("F", "L", "R"):
            v = p.get(side)
            if v is not None:
                items.append((i, side, 1 if v == "W" else 0))
    return items


def score_family(grids, panels, hyps, rule):
    """Return {name: (matches, n_items, pred_bits)} for every hypothesis."""
    items = observed_items(panels)
    out = {}
    for h in hyps:
        pred = []
        for (i, side, _) in items:
            p = panels[i]
            pv = predict(grids[p["area"]], p, h, rule)[side]
            pred.append(pv)
        bits = 0
        for k, v in enumerate(pred):
            if v:
                bits |= 1 << k
        obs_bits = 0
        for k, (_, _, o) in enumerate(items):
            if o:
                obs_bits |= 1 << k
        matches = len(items) - bin(bits ^ obs_bits).count("1")
        out[h.name] = (matches, len(items), bits)
    return out


def permutation_pvalues(panels, grids, hyps, rule, perms, seed):
    """Item-level null: shuffle observed wall labels among the readable sides."""
    items = observed_items(panels)
    m = len(items)
    obs_vals = [o for (_, _, o) in items]
    scored = score_family(grids, panels, hyps, rule)
    # group members by identical predicted pattern (ties); the max-stat is over groups
    groups = {}
    for name, (matches, _, bits) in scored.items():
        groups.setdefault(bits, []).append(name)
    best = max(v[0] for v in scored.values())
    rng = random.Random(seed)
    null_max = []
    group_bits = list(groups.keys())
    vals = list(obs_vals)
    count_ge = {b: 0 for b in group_bits}
    per_group_obs = {}
    for b in group_bits:
        per_group_obs[b] = m - bin(b ^ sum(1 << k for k, o in enumerate(obs_vals) if o)).count("1")
    for _ in range(perms):
        rng.shuffle(vals)
        ob = 0
        for k, o in enumerate(vals):
            if o:
                ob |= 1 << k
        mx = -1
        for b in group_bits:
            s = m - bin(b ^ ob).count("1")
            if s > mx:
                mx = s
            if s >= per_group_obs[b]:
                count_ge[b] += 1
        null_max.append(mx)
    p_family = (1 + sum(1 for x in null_max if x >= best)) / (perms + 1)
    per_member_p = {}
    for b in group_bits:
        per_member_p[b] = (1 + count_ge[b]) / (perms + 1)
    return {
        "best": best,
        "n_items": m,
        "p_family_max": p_family,
        "null_max_mean": sum(null_max) / len(null_max),
        "groups": groups,
        "per_group_p": per_member_p,
        "per_group_obs": per_group_obs,
    }


def panel_block_pvalue(panels, grids, hyps, rule, perms, seed):
    """Sensitivity null: shuffle whole observed panels (their readable sides) among panels."""
    rng = random.Random(seed)
    base = score_family(grids, panels, hyps, rule)
    best = max(v[0] for v in base.values())
    # per-panel predicted patterns for each hypothesis, and each panel's observed sides
    per = []
    for h in hyps:
        per.append([predict(grids[p["area"]], p, h, rule) for p in panels])
    obs_sides = [{s: (1 if p[s] == "W" else 0) for s in ("F", "L", "R") if p.get(s) is not None}
                 for p in panels]
    idx = list(range(len(panels)))
    hits = 0
    for _ in range(perms):
        rng.shuffle(idx)
        mx = -1
        for hi in range(len(hyps)):
            s = 0
            pp = per[hi]
            for i in range(len(panels)):
                o = obs_sides[idx[i]]
                pr = pp[i]
                for side, ov in o.items():
                    if side in pr and pr[side] == ov:
                        s += 1
            if s > mx:
                mx = s
        if mx >= best:
            hits += 1
    return (1 + hits) / (perms + 1)


# ---------------------------------------------------------------------------
# The observations (PORSLICE.DSN; display a,b; facing; F/L/R 'O' open or 'W' wall;
# a missing side is None). Every row was read from the named screenshot in
# data/work/frua-dos/ (the 3D view, with the readout and compass checked).
# Repeats are listed once.
# ---------------------------------------------------------------------------
OBSERVATIONS = [
    # area 11 (GEO011)
    dict(area=11, a=4, b=4, facing="N", F="W", L="W", R="W", src="t5-01-4,4-N.png"),
    dict(area=11, a=4, b=4, facing="W", F="W", L="O", R="W", src="t5-02-4,4-W.png"),
    dict(area=11, a=4, b=4, facing="S", F="O", L="W", R="W", src="t5-03-4,4-S.png"),
    dict(area=11, a=4, b=4, facing="E", F="W", L="W", R="O", src="t5-04-4,4-E.png (repeat t4-23)"),
    dict(area=11, a=4, b=3, facing="N", F="O", L="O", R="O", src="t5-06-cell4,3-W.png (compass N)"),
    dict(area=11, a=4, b=3, facing="W", F="O", L="W", R="O", src="t5-07-cell4,3-W.png"),
    dict(area=11, a=4, b=3, facing="S", F="W", L="O", R="O", src="t5-08-cell4,3-S.png"),
    dict(area=11, a=4, b=3, facing="E", F="O", L="O", R="W", src="t5-09-cell4,3-E.png"),
    dict(area=11, a=2, b=4, facing="S", F="O", L="O", R="O", src="t5-11-at-2,4S.png"),
    dict(area=11, a=0, b=4, facing="E", F="O", L="O", R="O", src="t4-17-up-E-gateway.png (repeat t4-18)"),
    dict(area=11, a=1, b=4, facing="E", F="O", L="O", R="O", src="t4-19-a11-up1.png"),
    dict(area=11, a=2, b=4, facing="E", F="O", L="O", R="O", src="t4-20-a11-up2.png"),
    dict(area=11, a=3, b=4, facing="E", F="W", L="O", R="O", src="t4-21-a11-up3.png (repeat t4-22)"),
    # area 10 (GEO010)
    dict(area=10, a=15, b=4, facing="S", F="O", L="W", R="O", src="t5-14-a10-15,4-S.png"),
    dict(area=10, a=15, b=4, facing="E", F="W", L="O", R="O", src="t5-15-a10-15,4-E.png"),
    dict(area=10, a=15, b=4, facing="N", F="O", L="O", R="W", src="t5-16-a10-15,4-N.png"),
    dict(area=10, a=15, b=4, facing="W", F="O", L="O", R="O", src="t5-13-a10-start.png (repeat t5-12)"),
    dict(area=10, a=14, b=4, facing="W", F="O", L="O", R="O", src="t5-17-a10-14,4-W.png"),
    dict(area=10, a=14, b=4, facing="E", F="O", L="O", R="O", src="t4-16-turnback.png"),
    dict(area=10, a=14, b=5, facing="S", F="O", L="O", R="W", src="t4-03-up.png"),
    dict(area=10, a=14, b=7, facing="S", F="O", L="O", R="W", src="t4-05-up.png (repeat t4-06)"),
]
# Excluded on purpose (see the note): t4-07 (readout 14,4 S after 'right' from 14,7:
# unexplained position change, the T13.9 'M3' anomaly); t4-14 and t4-15 (no readable
# readout); t5-10 (3,3) W (depth-2 face only, sides not read).


def slotclass_members():
    """EXPLORATORY (post hoc, not pre-registered): visibility learned per texture slot.

    Added after the pre-registered VIS run. A side is 'W' iff its own edge's slot
    class is drawn; the class of each slot value (0..15) is fitted to the same
    observations, so each member's score is sum over slot values of
    max(#W, #O) among the sides on that slot. Only the 'own' variant is evaluated
    here (the neighbour OR is not defined per slot). Members: 8 x 24 x 2."""
    return [h for h in family() if h.variant == "own"]


def slotclass_items_raw(grids, panels, h):
    """(edge byte, observed 0|1) per readable side, own edge only."""
    items = []
    for p in panels:
        f = p["facing"]
        left = LEFT[f] if h.lr == "std" else RIGHT[f]
        right = RIGHT[f] if h.lr == "std" else LEFT[f]
        dirs = {"F": f, "L": left, "R": right}
        for side in ("F", "L", "R"):
            o = p.get(side)
            if o is None:
                continue
            e = grids[p["area"]].edges(p["a"], p["b"], h.sym)
            items.append((e[h.perm.index(dirs[side])], 1 if o == "W" else 0))
    return items


def slotclass_score(slot_items):
    cnt = {}
    for slot, o in slot_items:
        c = cnt.setdefault(slot, [0, 0])
        c[o] += 1
    return sum(max(a, b) for a, b in cnt.values())


def wall_group(byte):
    """Engine wall-set group of an edge: 'none' for slot 0, else (slot-1)//5
    (boot.c:13600-13613, 'slots 1-5 Wall1, 6-10 Wall2, 11-15 Wall3')."""
    w = byte & 0x0F
    return "none" if w == 0 else (w - 1) // 5


def slotclass_run(grids, panels, perms, seed, key=lambda b: b & 0x0F, label="slot"):
    members = slotclass_members()
    base = {h.name: [(key(b), o) for (b, o) in slotclass_items_raw(grids, panels, h)]
            for h in members}
    scores = {k: slotclass_score(v) for k, v in base.items()}
    best = max(scores.values())
    m = len(next(iter(base.values())))
    rng = random.Random(seed)
    obs = [o for (_, o) in next(iter(base.values()))]
    # the per-member slot lists are fixed; only the labels are shuffled
    slots = {k: [s for (s, _) in v] for k, v in base.items()}
    null_max, hits = [], 0
    for _ in range(perms):
        lab = list(obs)
        rng.shuffle(lab)
        mx = -1
        for k, sl in slots.items():
            cnt = {}
            for s, o in zip(sl, lab):
                c = cnt.setdefault(s, [0, 0])
                c[o] += 1
            sc = sum(max(a, b) for a, b in cnt.values())
            if sc > mx:
                mx = sc
        null_max.append(mx)
        if mx >= best:
            hits += 1
    p = (1 + hits) / (perms + 1)
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "members": len(members),
        "items": m,
        "best": best,
        "p_family_max": p,
        "label": label,
        "top": [{"name": k, "score": s, "classes": len({x for x in slots[k]})}
                for k, s in ranked[:10]],
        "h0_identity": scores.get("id|NESW|std|own"),
        "null_max_mean": sum(null_max) / len(null_max),
    }


def load_grids(geo_dir):
    grids = {}
    for area in sorted({o["area"] for o in OBSERVATIONS}):
        # PORSLICE names its GEO files GEO010.DAT / GEO011.DAT (area number, 3 digits)
        path = os.path.join(geo_dir, "GEO%03d.DAT" % area)
        with open(path, "rb") as fh:
            grids[area] = Grid(geo.Geo.parse(fh.read()))
    return grids


def run(geo_dir, perms, seed, rule="vis"):
    grids = load_grids(geo_dir)
    hyps = family()
    res = permutation_pvalues(OBSERVATIONS, grids, hyps, rule, perms, seed)
    scored = score_family(grids, OBSERVATIONS, hyps, rule)
    ranked = sorted(scored.items(), key=lambda kv: (-kv[1][0], kv[0]))
    top = []
    for name, (matches, n, bits) in ranked[:40]:
        top.append({
            "name": name, "matches": matches, "items": n,
            "ties": len(res["groups"][bits]),
            "p_member_uncorrected": res["per_group_p"][bits],
        })
    # the H0 identity check (display H0 + identity perm + standard LR + own)
    h0_name = Hyp("id", DIRS, "std", "own").name
    # sensitivity null: whole panels shuffled among panels (fewer perms: 768 x panels per draw)
    p_panel = panel_block_pvalue(OBSERVATIONS, grids, hyps, rule, max(200, perms // 5), seed + 1)
    perfect = res["best"] == res["n_items"]
    if perfect and res["p_family_max"] < 0.01:
        verdict = "fit"
    else:
        verdict = "no consistent rule (best %d/%d, family p=%.4f)" % (
            res["best"], res["n_items"], res["p_family_max"])
    return {
        "rule": rule,
        "verdict": verdict,
        "n_members": len(hyps),
        "n_items": res["n_items"],
        "n_panels": len(OBSERVATIONS),
        "best_matches": res["best"],
        "p_family_max": res["p_family_max"],
        "p_family_max_panel_null": p_panel,
        "null_max_mean": res["null_max_mean"],
        "distinct_predictions": len(res["groups"]),
        "h0_identity": {"name": h0_name, "matches": scored[h0_name][0], "items": scored[h0_name][1]},
        "top": top,
        "all_open_baseline": sum(1 for (_, _, o) in observed_items(OBSERVATIONS) if o == 0),
        "all_wall_baseline": sum(1 for (_, _, o) in observed_items(OBSERVATIONS) if o == 1),
        "exploratory_slotclass": (slotclass_run(grids, OBSERVATIONS, min(perms, 2000), seed + 2)
                                  if rule == "vis" else None),
        "exploratory_groupclass": (slotclass_run(grids, OBSERVATIONS, min(perms, 2000), seed + 3,
                                                 key=lambda b: wall_group(b), label="group")
                                   if rule == "vis" else None),
        "perms": perms,
        "seed": seed,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--geo-dir", default="data/work/frua-dos/game/PORSLICE.DSN")
    ap.add_argument("--out", default="data/work/por-orientation-fit")
    ap.add_argument("--perms", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--rule", choices=("vis", "blk"), default="vis")
    args = ap.parse_args(argv)
    result = run(args.geo_dir, args.perms, args.seed, args.rule)
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "fit_%s.json" % args.rule)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)
    print("wrote", path)
    print("rule %s: best %d/%d over %d members (%d distinct); family p = %.4f; H0 identity %d/%d"
          % (args.rule, result["best_matches"], result["n_items"], result["n_members"],
             result["distinct_predictions"], result["p_family_max"],
             result["h0_identity"]["matches"], result["h0_identity"]["items"]))
    for row in result["top"][:12]:
        print("  %-34s %2d/%d  ties=%d  p_member=%.4f" % (row["name"], row["matches"], row["items"],
                                                       row["ties"], row["p_member_uncorrected"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
