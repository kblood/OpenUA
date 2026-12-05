#!/usr/bin/env python3
"""gfx_q13_fullsize.py -- thin driver for G-ART round Q, T-Q13: full-size wall masters for areas 1 and 4.

Areas 1 and 4 ship cropped (T15.12, `tools/gfx_build_module.json` mode "cropped"). This driver:

  1. writes a COPY of the shipped config with mode "full" for areas 1 and 4 (the shipped file is only read;
     its sha256 is checked before and after);
  2. runs `tools/gfx_build_module.py` (unedited, called as a function) with `--steps walls --areas 1,4` into
     `data/work/gfx-q2/t-q13/build/`;
  3. validates both masters with `tools/gfx_walls_validate.py` (unedited);
  4. runs `tools/gfx_q3_hang_compare.py` (unedited) on the two full masters, the two cropped masters, the
     area-3 and area-2 full-size masters and the two P11 designs, into `data/work/gfx-q2/t-q13/compare/`.

It also prints the Q-D5 facts (design block, start cell, WALLDEF blocks, survey dir) read from the config, so the
brief in `docs/gfx-q13-fullsize-1-4.md` can be checked against the config.

Read only on both installs. Writes only under `data/work/gfx-q2/t-q13/`. It never touches `data/work/frua-dos`.

Usage:
    python tools/gfx_q13_fullsize.py --install "G:/Games/Pool of Radiance" --frua "G:/Games/Unlimited Adventures"
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import gfx_build_module as bm  # noqa: E402
import gfx_walls_validate as wv  # noqa: E402
import gfx_q3_hang_compare as hc  # noqa: E402

RESULTS = REPO / "data" / "work" / "gfx-q2" / "t-q13"
SHIPPED_CONFIG = REPO / "tools" / "gfx_build_module.json"
COPY_CONFIG = RESULTS / "config" / "gfx_build_module.t-q13.json"
BUILD_OUT = RESULTS / "build"
VALIDATE_OUT = RESULTS / "validate"
COMPARE_OUT = RESULTS / "compare"
FULL_AREAS = (1, 4)
AREA_ARG = "1,4"

# Reference masters and designs (all read only; paths repo-relative, data/ is git-ignored).
REF_MASTERS = {
    "full3": REPO / "data/work/gfx-a3h/area3/full-r0/8X8DC.TLB",
    "full2": REPO / "data/work/gfx-a3h/area2/full-r0/8X8DC.TLB",
    "cropped1": REPO / "data/work/gfx-a3h/area1/cropped-r0/8X8DC.TLB",
    "cropped4": REPO / "data/work/gfx-a3h/area4/cropped-r0/8X8DC.TLB",
}
REF_DESIGNS = {
    "p11-area1": REPO / "data/work/gfx-p11/1/POR1B18.DSN",
    "p11-area4": REPO / "data/work/gfx-p11/4/POR4B21.DSN",
    "p11-area2": REPO / "data/work/gfx-p11/2/POR2B20.DSN",
}


def sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def sha12(p: Path) -> str:
    return sha256(p)[:12]


def make_config_copy(shipped: Path = SHIPPED_CONFIG, dst: Path = COPY_CONFIG) -> dict:
    """Write the full-size copy of the config. Returns the before/after hashes and the changed areas."""
    before = sha256(shipped)
    cfg = json.loads(Path(shipped).read_text(encoding="utf-8"))
    new = copy.deepcopy(cfg)
    changed = {}
    for a in FULL_AREAS:
        node = new["areas"][str(a)]
        if node["mode"] != "full":
            changed[a] = {"from": node["mode"], "to": "full"}
            node["mode"] = "full"
            node["note"] = (node.get("note", "") + " T-Q13 copy: mode full for a full-size master "
                            "(copy only; shipped config unchanged).").strip()
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(new, indent=2) + "\n", encoding="utf-8")
    after = sha256(shipped)
    return {"shipped_sha256_before": before, "shipped_sha256_after": after,
            "shipped_unchanged": before == after, "changed": changed, "copy": str(dst)}


def master_paths(out: Path = BUILD_OUT) -> Dict[int, Path]:
    return {a: Path(out) / "walls" / ("area%d" % a) / "8X8DC.TLB" for a in FULL_AREAS}


def build(install: Path, frua: Path, out: Path = BUILD_OUT, config: Path = COPY_CONFIG) -> int:
    """Run the walls step for areas 1 and 4 from the config copy. Exit code of gfx_build_module.main."""
    argv = ["--install", str(install), "--frua", str(frua), "--out", str(out), "--areas", AREA_ARG,
            "--steps", "walls", "--config", str(config)]
    return bm.main(argv)


def validate(paths: Sequence[Path], stock: Path, out: Path = VALIDATE_OUT) -> int:
    argv = [str(p) for p in paths] + ["--stock", str(stock), "--out", str(out)]
    return wv.main(argv)


def compare(install_masters: Dict[str, Path], designs: Dict[str, Path], stock: Path, db: Path,
            out: Path = COMPARE_OUT) -> int:
    argv = ["--stock", str(stock), "--db", str(db), "--ref", "full3", "--out", str(out)]
    for lab, p in install_masters.items():
        argv += ["--master", "%s=%s" % (lab, p)]
    for lab, p in designs.items():
        argv += ["--design", "%s=%s" % (lab, p)]
    return hc.main(argv)


def qd5_facts(cfg: dict) -> Dict[int, dict]:
    """Per full-size area: design block, start cell and facing, WALLDEF blocks and survey folder (from config)."""
    facts = {}
    for a in FULL_AREAS:
        node = cfg["areas"][str(a)]
        d = node["design"]
        x, y, f = d["start"]
        facts[a] = {
            "area": a,
            "design_block": d["block"],
            "design_name": "POR%dB%d.DSN" % (a, d["block"]),
            "start_cell": "%d,%d" % (x, y),
            "start_facing": f,
            "start_arg": "%d,%d,%d" % (x, y, f),
            "wd_sets": ",".join(str(v) for v in node["group_blocks"]),
            "survey_dir": "data/work/por-survey/synth-area%d-GEO%d_%d" % (a, a, d["block"]),
        }
    return facts


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--install", type=Path, required=True, help="PoR install folder (read only)")
    ap.add_argument("--frua", type=Path, required=True, help="Unlimited Adventures folder (read only)")
    ap.add_argument("--stages", default="config,build,validate,compare",
                    help="comma list of config,build,validate,compare")
    args = ap.parse_args(argv)
    stages = [s.strip() for s in args.stages.split(",") if s.strip()]
    stock = args.frua / "DISK2" / "8X8DC.TLB"
    db = args.frua / "DISK2" / "8X8DB.TLB"
    summary: dict = {}
    if "config" in stages:
        summary["config"] = make_config_copy()
        print("config copy: %s" % summary["config"])
    if "build" in stages:
        rc = build(args.install, args.frua)
        summary["build_rc"] = rc
        print("build rc %s" % rc)
        if rc != 0:
            return rc
    if "validate" in stages:
        paths = list(master_paths().values())
        rc = validate(paths, stock)
        summary["validate_rc"] = rc
    if "compare" in stages:
        masters = dict(REF_MASTERS)
        for a, p in master_paths().items():
            masters["q13-area%d-full" % a] = p
        designs = dict(REF_DESIGNS)
        rc = compare(masters, designs, stock, db)
        summary["compare_rc"] = rc
    cfg = json.loads(SHIPPED_CONFIG.read_text(encoding="utf-8"))
    summary["qd5_facts"] = qd5_facts(json.loads(COPY_CONFIG.read_text(encoding="utf-8"))) \
        if COPY_CONFIG.is_file() else qd5_facts(cfg)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "gfx_q13_fullsize_run.json").write_text(json.dumps(summary, indent=1, sort_keys=True, default=str),
                                                      encoding="utf-8")
    print(json.dumps(summary.get("qd5_facts", {}), indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
