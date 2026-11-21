#!/usr/bin/env python3
"""Status: HYPOTHESIS CHECK at Tier B (visual), observation-only. Binds no wall slot; playable: false.

Asks whether the PoR wall labels (edge slots N, E, S, W and the facing codes N0 E2 S4 W6) are the
right way round for the captured first-person views. It is the Tier B counterpart of the
orientation argument in docs/por-frua-orientation.md (T4.8), run on the render that
tools/por_render_view.py already reproduces.

Method (one survey = one render report: explore folder, area and WALLDEF sets)
  Each captured view is rendered by tools/por_render_view.py's own functions in five ways:
    identity    the labels and poses as recorded
    mirror_x    x -> 15-x, E and W edges swapped, facing E<->W (the map flipped left-right)
    mirror_y    y -> 15-y, N and S edges swapped, facing N<->S
    rotate_180  x -> 15-x and y -> 15-y, all four edges opposite, facing +4
    transpose   x and y swapped, N<->W and E<->S edges, facing N<->W and E<->S
    rotate_90   diagnostic only: a proper 90-degree rotation, to show the walk's rotation invariance
  A render is exact when all 88x88 pixels equal the capture. Two background variants are scored:
    learned     the background is learned for each transform, as tools/por_render_view.run does
    fixed       the identity's learned rows are used for every transform (it cannot adapt)
  A view is DISCRIMINATING for a transform when the transform changes the predicted wall-id grid
  of that view (tools/por_view_predict.predict_ids). For a non-discriminating view the transform
  draws what the identity draws, so it cannot separate the two.

Only reflections (determinant -1: mirror_x, mirror_y, transpose) can discriminate. A rotation
(rotate_180) is a proper motion of world and observer, and the walk is invariant under it, so it
is reported but never compared (see kind_of). Verdict rule, applied to the totals over all surveys:
  contradicted  a reflection matches more views exactly than the identity does
  confirmed     the identity matches every view AND no reflection matches more than CONFIRM_SHARE
                (25 %) of its discriminating views, under either background variant
  ambiguous     anything else, including any rotation that does discriminate (renderer not invariant)

What this does NOT show: the test is the labels given the walk. The walk's left/right choice
(tools/por_view_predict.left_of) and the piece tables are shared by both sides, so a label mirror
is indistinguishable from a matching error in the walk's handedness. A symmetric map area or a
symmetric view cannot separate a reflection from the identity. Reported per survey.

Usage
  python tools/por_label_mirror_check.py --install INSTALL --render-report R.json [R.json ...] \\
      [--survey-root DIR] [--out DIR]

  --render-report  a JSON report written by tools/por_render_view.py (its inputs give the area,
                   WALLDEF sets and spill flag; its survey name locates the explore folder)
  --survey-root    folder holding the survey folders (default: the folder of each report)
  --out            writes por-label-mirror-check.json and .md here (refused inside the install)

Exit codes: 0 ok; 2 refused (bad report, missing survey, inconsistent transform, output inside the
install folder).
Output is deterministic: sorted keys, no timestamps, no absolute paths.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

import por_render_view as prv
import por_view_geo_correlate as pvg
import por_view_predict as pp

SCHEMA = "openua.por-label-mirror-check"
SCHEMA_VERSION = 1
STATUS = "hypothesis-tier-b-check"
TOOL = "tools/por_label_mirror_check.py"
TIER = "B"
JSON_NAME = "por-label-mirror-check.json"
MD_NAME = "por-label-mirror-check.md"
RENDER_SCHEMA = "openua.por-render-view"
GRID = pp.GEO_W                       # 16
LAST = GRID - 1
EDGES = ("N", "E", "S", "W")
VEC = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}    # y grows south
OFFMAP = prv.OFFMAP
PIECE9 = prv.PIECE9
CONFIRM_SHARE = 0.25
IDENTITY = "identity"
VERDICTS = ("confirmed", "ambiguous", "contradicted")
STATEMENT = ("Hypothesis check at Tier B: the recorded wall labels and facing codes, against the captured "
             "views, through tools/por_render_view.py's renderer. A pixel match on a survey is evidence on that "
             "survey only. Binds no wall slot; playable: false.")


class Refusal(pvg.Refusal):
    """A named refusal (exit 2)."""


class Transform(NamedTuple):
    name: str
    description: str
    lin: Tuple[Tuple[int, int], Tuple[int, int]]     # linear part acting on (dx, dy)
    pos: Callable[[int, int], Tuple[int, int]]       # cell position on the 16x16 map
    face: Callable[[int], int]                       # facing code (0,2,4,6 are cardinal)
    src: Dict[str, str]                              # new edge name -> old edge whose wall it takes


TRANSFORMS: Tuple[Transform, ...] = (
    Transform(IDENTITY, "labels and poses as recorded",
              ((1, 0), (0, 1)), lambda x, y: (x, y), lambda f: f,
              {"N": "N", "E": "E", "S": "S", "W": "W"}),
    Transform("mirror_x", "x -> 15-x; E and W edges swapped; facing E<->W",
              ((-1, 0), (0, 1)), lambda x, y: (LAST - x, y), lambda f: (-f) % 8,
              {"N": "N", "E": "W", "S": "S", "W": "E"}),
    Transform("mirror_y", "y -> 15-y; N and S edges swapped; facing N<->S",
              ((1, 0), (0, -1)), lambda x, y: (x, LAST - y), lambda f: (4 - f) % 8,
              {"N": "S", "E": "E", "S": "N", "W": "W"}),
    Transform("rotate_180", "x -> 15-x and y -> 15-y; N<->S and E<->W edges; facing +4",
              ((-1, 0), (0, -1)), lambda x, y: (LAST - x, LAST - y), lambda f: (f + 4) % 8,
              {"N": "S", "E": "W", "S": "N", "W": "E"}),
    Transform("transpose", "x and y swapped; N<->W and E<->S edges; facing N<->W and E<->S",
              ((0, 1), (1, 0)), lambda x, y: (y, x), lambda f: (6 - f) % 8,
              {"N": "W", "E": "S", "S": "E", "W": "N"}),
    # Diagnostic, not one of the five asked for: a proper 90-degree rotation. It explains why the three
    # reflections above discriminate the same views: each is a reflection composed with rotations.
    Transform("rotate_90", "diagnostic: 90 degrees counter-clockwise; facing +2",
              ((0, -1), (1, 0)), lambda x, y: (LAST - y, x), lambda f: (f + 2) % 8,
              {"N": "W", "E": "N", "S": "E", "W": "S"}),
)
TRANSFORM_NAMES = tuple(t.name for t in TRANSFORMS)


def _lin(m: Tuple[Tuple[int, int], Tuple[int, int]], v: Tuple[int, int]) -> Tuple[int, int]:
    return (m[0][0] * v[0] + m[0][1] * v[1], m[1][0] * v[0] + m[1][1] * v[1])


def kind_of(t: Transform) -> str:
    """'reflection' (determinant -1) or 'rotation' (determinant +1, a proper motion of world and observer).

    A rotation of the whole world together with the observer leaves the observer's first-person
    view unchanged, so a rotation cannot discriminate; only reflections can."""
    if t.lin == ((1, 0), (0, 1)):
        return "identity"
    (a, b), (c, d) = t.lin
    det = a * d - b * c
    return "reflection" if det < 0 else "rotation"


def transform_problems(t: Transform) -> List[str]:
    """Self-consistency of one transform with the walk's own compass (pp.XD/YD) and the edge names.

    Returns the list of problems (empty when consistent): the facing vectors and the edge
    directions must both be carried by the transform's linear part, and a step to a neighbour
    must map to a step in the transformed position."""
    problems: List[str] = []
    for f in pp.FACINGS:
        got = (pp.XD[t.face(f)], pp.YD[t.face(f)])
        want = _lin(t.lin, (pp.XD[f], pp.YD[f]))
        if got != want:
            problems.append(f"facing {f} -> {t.face(f)}: vector {got} != linear image {want}")
    for ne in EDGES:
        if VEC[ne] != _lin(t.lin, VEC[t.src[ne]]):
            problems.append(f"edge {ne} takes {t.src[ne]}: direction {VEC[ne]} is not the image")
    for x in range(GRID):
        for y in range(GRID):
            px, py = t.pos(x, y)
            for e in EDGES:
                dx, dy = VEC[e]
                if 0 <= x + dx < GRID and 0 <= y + dy < GRID:
                    qx, qy = t.pos(x + dx, y + dy)
                    if (qx - px, qy - py) != _lin(t.lin, (dx, dy)):
                        problems.append(f"neighbour step {e} at ({x},{y}) not carried")
                        return problems
    return problems


def transform_geo(geo: Dict[Tuple[int, int], Dict[str, int]], t: Transform) -> Dict[Tuple[int, int], Dict[str, int]]:
    """The map under the transform: the cell at pos(x, y) takes the walls of (x, y) via t.src."""
    out: Dict[Tuple[int, int], Dict[str, int]] = {}
    for (x, y), edges in geo.items():
        out[t.pos(x, y)] = {ne: edges[t.src[ne]] for ne in EDGES}
    return out


def transform_view(v: Dict[str, Any], t: Transform) -> Dict[str, Any]:
    """A copy of one captured view's pose under the transform. The captured bytes are unchanged."""
    nx, ny = t.pos(v["x"], v["y"])
    return dict(v, x=nx, y=ny, facing=t.face(v["facing"]))


def _hflip(raw: bytes) -> bytes:
    """The 88x88 view mirrored left-right, row by row."""
    w = prv.VIEW
    return b"".join(raw[r * w:(r + 1) * w][::-1] for r in range(w))


def _require_full_grid(geo: Dict[Tuple[int, int], Dict[str, int]]) -> None:
    want = {(x, y) for x in range(GRID) for y in range(GRID)}
    if set(geo) != want:
        raise Refusal(f"the transforms need a full {GRID}x{GRID} area; this GEO block has {len(geo)} cells")


def _predict(geo, v: Dict[str, Any], tables) -> List[List[int]]:
    return pp.predict_ids(geo, v["x"], v["y"], v["facing"], OFFMAP, wd=tables, piece9_start=PIECE9)


def check_survey(explore_dir: Path, install: Path, area: int, wd_sets: Dict[int, Optional[int]],
                 spill: bool = False, transforms: Sequence[Transform] = TRANSFORMS) -> Dict[str, Any]:
    """Score every captured view of one survey under each transform. Returns one survey record."""
    inp = prv.load_inputs(explore_dir, install, area, wd_sets, spill)
    views, geo, tables, banks = inp["views"], inp["geo"], inp["tables"], inp["banks"]
    _require_full_grid(geo)
    fixed_bg = [r["pixels"] for r in prv.learn_background(views, geo, tables)]
    ident_ids = {v["seq"]: _predict(geo, v, tables) for v in views}
    survey: Dict[str, Any] = {
        "survey": explore_dir.name,
        "geo_block": inp["block"],
        "area": area,
        "views": len(views),
        "captured_asymmetric_views": sum(1 for v in views if v["raw"] != _hflip(v["raw"])),
        "transforms": {},
    }
    for t in transforms:
        problems = transform_problems(t)
        if problems:
            raise Refusal(f"transform {t.name} is inconsistent: {problems[0]}")
        g_t = transform_geo(geo, t)
        v_t = [transform_view(v, t) for v in views]
        bg_t = [r["pixels"] for r in prv.learn_background(v_t, g_t, tables)]
        learned = [prv.score_view(v, g_t, tables, banks, bg_t) for v in v_t]
        fixed = [prv.score_view(v, g_t, tables, banks, fixed_bg) for v in v_t]
        disc = [_predict(g_t, v, tables) != ident_ids[v["seq"]] for v in v_t]
        n = len(views)
        survey["transforms"][t.name] = {
            "description": t.description,
            "geo_cells_changed": sum(1 for k in geo if g_t[k] != geo[k]),
            "exact_views": sum(1 for p in learned if p["exact"]),
            "pixels_ok": sum(p["pixels_ok"] for p in learned),
            "pixels_total": prv.VIEW * prv.VIEW * n,
            "fixed_exact_views": sum(1 for p in fixed if p["exact"]),
            "discriminating_views": sum(1 for d in disc if d),
            "exact_on_discriminating": sum(1 for p, d in zip(learned, disc) if d and p["exact"]),
            "fixed_exact_on_discriminating": sum(1 for p, d in zip(fixed, disc) if d and p["exact"]),
            "walk_flip_equal_views": _flip_equal(views, ident_ids, geo, tables, t, v_t),
        }
    return survey


def _flip_equal(views, ident_ids, geo, tables, t: Transform, v_t) -> Optional[int]:
    """Views whose transformed walk equals the left-right flip of the identity walk (mirror_x only).

    A renderer that is left-right equivariant gives this for every view; a count below the view
    total says the walk itself is not mirror-symmetric (its piece tables or left/right choice)."""
    if t.name != "mirror_x":
        return None
    count = 0
    g_t = transform_geo(geo, t)
    for v, vt in zip(views, v_t):
        flipped = [list(reversed(row)) for row in ident_ids[v["seq"]]]
        if _predict(g_t, vt, tables) == flipped:
            count += 1
    return count


_SUM_KEYS = ("exact_views", "pixels_ok", "pixels_total", "fixed_exact_views", "discriminating_views",
             "exact_on_discriminating", "fixed_exact_on_discriminating", "geo_cells_changed")


def aggregate(surveys: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    agg: Dict[str, Dict[str, Any]] = {}
    for name in TRANSFORM_NAMES:
        rows = [s["transforms"][name] for s in surveys if name in s["transforms"]]
        agg[name] = {k: sum(r[k] for r in rows) for k in _SUM_KEYS}
        agg[name]["views"] = sum(s["views"] for s in surveys)
    return agg


def verdict(agg: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """The verdict rule in the module docstring, applied to the totals.

    Only reflections are compared with the identity. A rotation is an invariance of the first-person
    view: if one ever discriminates, the renderer is not rotation-invariant and the verdict is
    ambiguous (the rule's premise fails), whatever its exact count."""
    kinds = {t.name: kind_of(t) for t in TRANSFORMS}
    ident = agg[IDENTITY]
    refl = {k: v for k, v in agg.items() if k != IDENTITY and kinds[k] == "reflection"}
    rot = {k: v for k, v in agg.items() if k != IDENTITY and kinds[k] == "rotation"}
    best_name = max(refl, key=lambda k: refl[k]["exact_views"])
    best = refl[best_name]
    shares = []
    for name, v in refl.items():
        if v["discriminating_views"]:
            shares.append(("learned", name, v["exact_on_discriminating"] / v["discriminating_views"]))
            shares.append(("fixed", name, v["fixed_exact_on_discriminating"] / v["discriminating_views"]))
    worst = max(shares, key=lambda s: s[2]) if shares else None
    rot_discriminates = sorted(k for k, v in rot.items() if v["discriminating_views"])
    if rot_discriminates:
        label = "ambiguous"
        why = (f"rotation(s) {', '.join(rot_discriminates)} changed the predicted walk, so the renderer is not "
               f"rotation-invariant and the reflection test's premise fails")
    elif best["exact_views"] > ident["exact_views"]:
        label = "contradicted"
        why = "a reflection matches more views exactly than the identity does"
    elif ident["exact_views"] == ident["views"] and (worst is None or worst[2] <= CONFIRM_SHARE):
        label = "confirmed"
        why = (f"the identity matches all {ident['views']} views; the highest share of discriminating views "
               f"matched by a reflection is {worst[2]:.4f} ({worst[1]}, {worst[0]} background), "
               f"at or below {CONFIRM_SHARE}" if worst is not None else
               f"the identity matches all {ident['views']} views and no reflection discriminates any view")
    else:
        label = "ambiguous"
        why = (f"the identity matches {ident['exact_views']} of {ident['views']} views; the highest share "
               f"of discriminating views matched by a reflection is "
               f"{'n/a' if worst is None else format(worst[2], '.4f')}")
    return {"label": label, "why": why, "identity_exact_views": ident["exact_views"],
            "views": ident["views"], "best_reflection": best_name,
            "best_reflection_exact_views": best["exact_views"],
            "rotations": {k: kinds[k] for k in rot}, "rotation_discriminating_views":
                {k: v["discriminating_views"] for k, v in rot.items()},
            "confirm_share": CONFIRM_SHARE}


def _pct(n: int, d: int) -> Optional[float]:
    return round(100.0 * n / d, 4) if d else None


def build_report(surveys: List[Dict[str, Any]]) -> Dict[str, Any]:
    surveys = sorted(surveys, key=lambda s: s["survey"])
    agg = aggregate(surveys)
    total_views = sum(s["views"] for s in surveys)
    for name, a in agg.items():
        a["exact_pct"] = _pct(a["exact_views"], total_views)
        a["pixel_pct"] = _pct(a["pixels_ok"], a["pixels_total"])
        a["discriminating_share"] = _pct(a["exact_on_discriminating"], a["discriminating_views"])
        a["fixed_discriminating_share"] = _pct(a["fixed_exact_on_discriminating"], a["discriminating_views"])
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "tier": TIER,
        "hypothesis": True,
        "playable": False,
        "binds_wall_slot": False,
        "statement": STATEMENT,
        "renderer": prv.TOOL,
        "transforms": {t.name: {"description": t.description, "kind": kind_of(t),
                                "linear": [list(r) for r in t.lin], "edge_source": dict(t.src)}
                       for t in TRANSFORMS},
        "surveys": surveys,
        "totals": {"surveys": len(surveys), "views": total_views,
                   "captured_asymmetric_views": sum(s["captured_asymmetric_views"] for s in surveys),
                   "by_transform": agg},
        "verdict": verdict(agg),
        "notes": [
            "Background learned per transform is in-sample (the same views it is scored on), as in "
            "tools/por_render_view.py; the fixed column reuses the identity's learned rows.",
            "discriminating: the transform changes the predicted wall-id grid of the view. A view that is not "
            "discriminating for a transform cannot tell it from the identity.",
            "walk_flip_equal_views (mirror_x): views whose mirrored walk equals the left-right flip of the identity "
            "walk. A low count means the piece tables are not mirror-symmetric, so a mirrored map does not render "
            "as a flipped picture; the mirror test is then not a test of the captured image's symmetry.",
            "rotate_180 and rotate_90 are proper rotations: the walk gives the identical id grid for every view "
            "(0 discriminating views), so their exact counts are invariances, not evidence about the labels.",
            "Because the walk is invariant under rotation, mirror_y equals rot180 composed with mirror_x and "
            "transpose equals a 90-degree rotation composed with mirror_x: the three reflections are one "
            "chirality test. Identical discriminating sets across them are expected, not a coincidence. The test "
            "says the labels are not mirrored as a whole; it cannot say which axis a label error would lie on.",
            "Renderer, walk, piece tables and 8X8D art are shared by both sides; the test checks the labels "
            "given that walk, not the walk itself.",
            "Symmetric map areas and symmetric views cannot separate a transform from the identity (see "
            "geo_cells_changed and the discriminating counts).",
        ],
    }


def _fmt(v: Optional[float]) -> str:
    return "n/a" if v is None else f"{v:.2f} %"


def render_markdown(rep: Dict[str, Any]) -> str:
    t = rep["totals"]
    v = rep["verdict"]
    agg = t["by_transform"]
    out = [
        "# PoR wall-label mirror check (Tier B)",
        "",
        f"**Status: HYPOTHESIS CHECK, Tier B (visual), observation-only. `playable: false`. "
        f"Binds no wall slot.** Written by `{TOOL}` (T4.12). Verdict: **{v['label']}**.",
        "",
        rep["statement"],
        "",
        "## Verdict",
        "",
        f"- **{v['label']}**: {v['why']}.",
        f"- Identity exact: {v['identity_exact_views']} of {v['views']} views. Best reflection: "
        f"`{v['best_reflection']}` with {v['best_reflection_exact_views']} exact views.",
        f"- Rule: only reflections are compared. Contradicted if a reflection matches more views than the "
        f"identity; confirmed if the identity matches every view and no reflection matches more than "
        f"{int(CONFIRM_SHARE * 100)} % of its discriminating views (learned or fixed background); otherwise "
        f"ambiguous. Rotations are invariant: a rotation that discriminates would make the verdict ambiguous.",
        f"- Rotations (discriminating views, by name): {v['rotation_discriminating_views']}. A proper rotation "
        f"of the world with the observer does not change the first-person view, so their exact counts are not evidence.",
        "",
        "## Totals by transform (all surveys)",
        "",
        "| transform | kind | exact views | exact % | pixel % | discriminating views | exact on discriminating | share | fixed-bg share | geo cells changed |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name in TRANSFORM_NAMES:
        a = agg[name]
        out.append(f"| {name} | {rep['transforms'][name]['kind']} | {a['exact_views']} / {a['views']} | "
                   f"{_fmt(a['exact_pct'])} | {_fmt(a['pixel_pct'])} | "
                   f"{a['discriminating_views']} | {a['exact_on_discriminating']} | "
                   f"{_fmt(a['discriminating_share'])} | {_fmt(a['fixed_discriminating_share'])} | "
                   f"{a['geo_cells_changed']} |")
    out += ["", "## Per survey", "",
            "| survey | views | captured asymmetric | " + " | ".join(f"{n} exact" for n in TRANSFORM_NAMES) + " |",
            "|---|---|---|" + "---|" * len(TRANSFORM_NAMES)]
    for s in rep["surveys"]:
        cells = [f"{s['transforms'][n]['exact_views']}" for n in TRANSFORM_NAMES]
        out.append(f"| {s['survey']} | {s['views']} | {s['captured_asymmetric_views']} | " + " | ".join(cells) + " |")
    out += ["", "### Discriminating views and map changes per survey", "",
            "| survey | transform | discriminating | exact on discriminating | fixed-bg exact on disc. | geo cells changed | walk flip-equal |",
            "|---|---|---|---|---|---|---|"]
    for s in rep["surveys"]:
        for n in TRANSFORM_NAMES:
            r = s["transforms"][n]
            fe = "" if r["walk_flip_equal_views"] is None else str(r["walk_flip_equal_views"])
            out.append(f"| {s['survey']} | {n} | {r['discriminating_views']} | {r['exact_on_discriminating']} | "
                       f"{r['fixed_exact_on_discriminating']} | {r['geo_cells_changed']} | {fe} |")
    out += ["", "## Notes", ""] + [f"- {n}" for n in rep["notes"]] + [""]
    return "\n".join(out)


def load_spec(path: Path, survey_root: Optional[Path]) -> Dict[str, Any]:
    """The survey name, area, WALLDEF sets and folder from one tools/por_render_view.py report."""
    try:
        rep = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise Refusal(f"cannot read render report {path.name}: {exc}")
    except ValueError as exc:
        raise Refusal(f"render report {path.name} is not JSON: {exc}")
    if not isinstance(rep, dict) or rep.get("schema") != RENDER_SCHEMA:
        raise Refusal(f"{path.name} is not a {RENDER_SCHEMA} report")
    inputs = rep.get("inputs") or {}
    name = rep.get("survey")
    if not isinstance(name, str) or not name or "/" in name or "\\" in name:
        raise Refusal(f"{path.name} has no plain survey name")
    wallsets = inputs.get("wallsets") or {}
    try:
        wd = {s: (wallsets[str(s)]["block"]) for s in (1, 2, 3)}
        area = int(inputs["area"])
    except (KeyError, TypeError, ValueError) as exc:
        raise Refusal(f"{path.name} lacks the area or WALLDEF sets: {exc}")
    folder = survey_root if survey_root is not None else path.parent
    return {"survey": name, "explore_dir": folder / name, "area": area, "wd_sets": wd,
            "spill": bool(inputs.get("wd_spill", False))}


def run(install: Path, specs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    surveys = [check_survey(s["explore_dir"], install, s["area"], s["wd_sets"], s["spill"]) for s in specs]
    return build_report(surveys)


def write_outputs(rep: Dict[str, Any], out_dir: Path) -> List[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / JSON_NAME).write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out_dir / MD_NAME).write_text(render_markdown(rep) + "\n", encoding="utf-8")
    return [JSON_NAME, MD_NAME]


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance install folder; read-only")
    ap.add_argument("--render-report", type=Path, action="append", required=True,
                    help="a tools/por_render_view.py JSON report; repeat for each survey")
    ap.add_argument("--survey-root", type=Path, default=None,
                    help="folder holding the survey folders named in the reports (default: each report's folder)")
    ap.add_argument("--out", type=Path, default=None,
                    help="folder for por-label-mirror-check.json and .md (git-ignored data/ folder)")
    args = ap.parse_args(argv)
    try:
        if args.out is not None and prv._is_within(args.out, args.install):
            raise Refusal("refusing to write reports inside the install folder")
        specs = [load_spec(p, args.survey_root) for p in args.render_report]
        seen = [s["survey"] for s in specs]
        if len(set(seen)) != len(seen):
            raise Refusal("the same survey is named twice")
        rep = run(args.install, specs)
        written = write_outputs(rep, args.out) if args.out is not None else []
    except (pvg.Refusal, OSError, ValueError) as exc:
        print(f"por_label_mirror_check: refused: {exc}", file=sys.stderr)
        return 2
    t, v = rep["totals"], rep["verdict"]
    print(f"por_label_mirror_check: {t['surveys']} surveys, {t['views']} views; verdict {v['label']}; "
          f"identity exact {v['identity_exact_views']}/{v['views']}; best reflection {v['best_reflection']} "
          f"{v['best_reflection_exact_views']}; hypothesis, Tier B, observation only, playable: false")
    for name in written:
        print(f"por_label_mirror_check: wrote {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
