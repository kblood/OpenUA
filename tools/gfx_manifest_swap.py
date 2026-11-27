#!/usr/bin/env python3
"""gfx_manifest_swap.py -- G-ART A2d: carry a wall-set position swap (gfx_wallset_build --swap A:B) into the manifests.

The builder's --swap exchanges the ART of PoR slots A and B inside one FRUA wall set, so the TLB position P holds the
art of source slot perm[P] (gfx_wallset_build.source_map). Every manifest that binds PoR slots to FRUA nibbles must
then be re-mapped, or it draws different art. The rule, which keeps every PoR slot on the art it drew before:

    new[s] = perm[old[s]]     if the set that nibble old[s] points at is one whose positions were swapped
    new[s] = old[s]          otherwise

where old[s] is the manifest's nibble for PoR slot s (the identity when s is not bound), and the set that nibble
points at is art_sets[(nibble - 1) // 5] (group g = (nibble-1)//5, zero-based index). Only manifests whose art_sets
hold a swapped set (for A2d: set 16, group 3) change. wall_bindings and door_bindings are both re-mapped the same way.

Labels: the mapping is MEAS for the arithmetic (tests) and HYPOTHESIS for the claim that the re-mapped manifest keeps
the same art per PoR slot in the engine (checked only by a DOS view). Output folder must have 'data' in its path.
Exit codes: 0 ok; 2 refused."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

import gfx_wallset_build as gwb  # noqa: E402

SCHEMA = "openua.gfx-manifest-swap"
SCHEMA_VERSION = 1
TOOL = "tools/gfx_manifest_swap.py"
SLOTS = gwb.SLOTS
GROUP_SIZE = 5


class Refusal(Exception):
    """A named refusal (exit 2)."""


def _set_of_nibble(art_sets: Sequence[int], nibble: int) -> int:
    """The wall-set id a FRUA nibble points at in a manifest (group (n-1)//5, zero-based)."""
    g = (nibble - 1) // GROUP_SIZE
    if not 0 <= g < len(art_sets):
        raise Refusal("nibble %d has no art set (art_sets has %d)" % (nibble, len(art_sets)))
    return art_sets[g]


def swapped_sets(swaps: Sequence[Tuple[int, int]]) -> Tuple[Dict[int, int], Dict[int, int]]:
    """({set id: group 1..3 of the swapped slots}, position -> source map). A swap of slots a and b lies in
    group (a-1)//5 + 1, whose wall-set id is gwb.GROUP_IDS[group-1] (16 for group 3)."""
    perm = gwb.source_map(swaps)
    touched: Dict[int, int] = {}
    for a, b in swaps:
        for s in (a, b):
            g = (s - 1) // GROUP_SIZE + 1
            touched[gwb.GROUP_IDS[g - 1]] = g
    return touched, perm


def remap_nibble(nibble: int, art_sets: Sequence[int], perm: Dict[int, int], touched_ids: Sequence[int]) -> int:
    if _set_of_nibble(art_sets, nibble) in touched_ids:
        return perm[nibble]
    return nibble


def remap_manifest(man: Dict[str, Any], swaps: Sequence[Tuple[int, int]]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """(new manifest, change report). Keys 1..15 of wall_bindings are written in full (identity fill)."""
    art_sets = list(man["art_sets"])
    touched, perm = swapped_sets(swaps)
    touched_ids = sorted(touched)
    old_walls = {int(k): int(v) for k, v in man.get("wall_bindings", {}).items()}
    new_walls: Dict[str, int] = {}
    changes: List[Dict[str, int]] = []
    for s in range(1, SLOTS + 1):
        old = old_walls.get(s, s)
        new = remap_nibble(old, art_sets, perm, touched_ids)
        new_walls[str(s)] = new
        if new != old:
            changes.append({"slot": s, "old": old, "new": new, "filled": s not in old_walls})
    out = dict(man)
    out["wall_bindings"] = new_walls
    doors = {}
    for k, v in man.get("door_bindings", {}).items():
        doors[k] = remap_nibble(int(v), art_sets, perm, touched_ids)
    if doors:
        out["door_bindings"] = doors
    report = {"art_sets": art_sets, "touched_sets": touched_ids, "changed": bool(changes or any(
        doors.get(k) != int(v) for k, v in man.get("door_bindings", {}).items())), "wall_changes": changes}
    # No provenance key in the manifest: por_slice_build refuses unknown keys (only wall_bindings, door_bindings,
    # art_sets). The swap is recorded in manifest_swap.json instead.
    return out, report


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--manifests", required=True, type=Path, help="folder of area-N.json (read only)")
    ap.add_argument("--swap", action="append", default=[], metavar="A:B", required=True)
    ap.add_argument("--out", required=True, type=Path, help="new folder under a folder named data")
    args = ap.parse_args(argv)
    try:
        if "data" not in [p.lower() for p in args.out.resolve().parts]:
            raise Refusal("--out must be under a folder named data: %s" % args.out)
        swaps = [gwb.parse_swap(s) for s in args.swap]
        args.out.mkdir(parents=True, exist_ok=True)
        report: Dict[str, Any] = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL,
                                  "swaps": [[a, b] for a, b in swaps], "areas": {}}
        for src in sorted(args.manifests.glob("area-*.json")):
            man = json.loads(src.read_text(encoding="utf-8"))
            new, rep = remap_manifest(man, swaps)
            (args.out / src.name).write_text(json.dumps(new, indent=1) + "\n", encoding="utf-8", newline="\n")
            report["areas"][src.stem] = rep
        (args.out / "manifest_swap.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n",
                                                     encoding="utf-8", newline="\n")
    except (Refusal, gwb.Refusal, OSError, ValueError, KeyError) as exc:
        print("REFUSED: %s" % exc, file=sys.stderr)
        return 2
    for name, rep in report["areas"].items():
        print("%s: art_sets %s touched %s changed %s" % (name, rep["art_sets"], rep["touched_sets"], rep["changed"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
