#!/usr/bin/env python3
"""G-ART D5-5: a PoR portrait (HEAD 88x40 over BODY 88x48) as one 88x88 DOS per-id PIC file.

Why: FRUA's PIC arm draws an 88x88 picture from a design-local per-id file `PIC<L>1<nnn>.TLB`
(docs/gfx-pic-convert.md, docs/gfx-p2-event-pictures.md). PoR's portrait is two blocks: HEAD<n>
(88x40, 4 bits per pixel) and BODY<n> (88x48), one frame each (17-byte header, item_count 1).
Together they are 88x88, so the existing PIC writer (tools/gfx_pic_dos.py) takes the composite as
an ordinary frame 0.

Pairing rule. The repo has no written rule. Static evidence (MEAS, docs/gfx-d5d-title-portrait-dos.md):
  * HEAD2 block 8 is the head of the PoR event 131 man, and BODY* block 8 is a man with a pen in
    every set that holds id 8 (BODY3, BODY4, BODY5, BODY7; their frames are pixel-identical).
    Text 131 reads 'HE SETS DOWN HIS PEN', so the composite is one figure.
  * HEAD2 block 25 over BODY1 block 25 is the cloaked woman of text 136 (the only BODY set with id 25).
  So the rule used here is 'same block id': HEAD<hs> block k over BODY<bs> block k. The BODY set
  defaults to the lowest set that holds the id; `pairing_report` lists every set and whether the
  frames are equal. HYPOTHESIS for the other ids; checked only by eye for 8 and 25.

Palette. A PoR block is 4-bit EGA. The DOS picture is written with the EGA palette at CLUT 32..47
(the rule of gfx_pic_dos.py, verified in DOS for the orc and five other event pictures, OBSERVED).

Usage:
    python tools/gfx_portrait_compose.py --install "G:/Games/Pool of Radiance/POOLRAD" --id 8 \
        --pic-id 233 --out data/work/gfx-d5d/portrait/id8

`--out` must be new or empty, sit under a folder named `data`, and be outside the install. The
install is read only. The output is `PICF1233.TLB` (band F) plus `meta.json`.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gfx_pic_convert as gpc  # noqa: E402
import gfx_pic_dos as gpd  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

TOOL = "tools/gfx_portrait_compose.py"
HEAD_SETS = tuple("HEAD%d" % n for n in range(1, 9))
BODY_SETS = tuple("BODY%d" % n for n in range(1, 9))
HEAD_W, HEAD_H = 88, 40
BODY_W, BODY_H = 88, 48
PIC_W, PIC_H = 88, 88
STOCK_PIC_FREE_BAND_F = (232, 233, 234)   # free in the stock masters (P2 MEAS); 233 is the test id


class Refusal(Exception):
    pass


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _frame_of_block(install: Path, set_name: str, block_id: int) -> Optional[ppd.Frame]:
    """Frame 0 of one HEAD/BODY block, or None when the set has no block with that id."""
    data, entries, base = gpc.load_dax(gpc.resolve_source(install, set_name))
    hits = [e for e in entries if e.block_id == block_id]
    if not hits:
        return None
    raw = gpc.raw_of(data, base, hits[0])
    cand = ppd.candidate_by_name("frame17-single")
    chk = cand.check(raw)
    if not chk.ok:
        raise Refusal("%s block %d is not a single 17-byte frame: %s" % (set_name, block_id, chk.note))
    frames = cand.decode(raw)
    if len(frames) != 1:
        raise Refusal("%s block %d has %d frames, expected 1" % (set_name, block_id, len(frames)))
    return frames[0]


def sets_with_id(install: Path, prefix: str, block_id: int) -> List[str]:
    """The numbered sets (HEAD1..8 or BODY1..8) that hold a block with this id, in set order."""
    names = HEAD_SETS if prefix == "HEAD" else BODY_SETS
    out = []
    for n in names:
        data, entries, base = gpc.load_dax(gpc.resolve_source(install, n))
        if any(e.block_id == block_id for e in entries):
            out.append(n)
    return out


def pairing_report(install: Path, block_id: int) -> dict:
    """Every HEAD and BODY set that holds the id, the frame hash of each, and equality within each family."""
    rep = {"block_id": block_id, "rule": "same block id", "heads": [], "bodies": [], "status": "MEAS"}
    for prefix, store in (("HEAD", rep["heads"]), ("BODY", rep["bodies"])):
        for n in sets_with_id(install, prefix, block_id):
            f = _frame_of_block(install, n, block_id)
            store.append({"set": n, "width": f.width, "height": f.height, "sha256": sha256(f.indices)})
    hashes = {r["sha256"] for r in rep["bodies"]}
    rep["bodies_identical"] = len(hashes) <= 1
    return rep


def compose(head: ppd.Frame, body: ppd.Frame) -> ppd.Frame:
    if (head.width, head.height) != (HEAD_W, HEAD_H):
        raise Refusal("head is %dx%d, expected 88x40" % (head.width, head.height))
    if (body.width, body.height) != (BODY_W, BODY_H):
        raise Refusal("body is %dx%d, expected 88x48" % (body.width, body.height))
    if len(head.indices) != HEAD_W * HEAD_H or len(body.indices) != BODY_W * BODY_H:
        raise Refusal("index length does not match the frame size")
    if max(head.indices) > 15 or max(body.indices) > 15:
        raise Refusal("a pixel is outside EGA indices 0..15")
    return ppd.Frame(PIC_W, PIC_H, head.indices + body.indices)


def build(install: Path, block_id: int, pic_id: int, head_set: Optional[str] = None,
          body_set: Optional[str] = None) -> Tuple[str, bytes, dict]:
    """-> (DOS design file name, file bytes, meta). Raises Refusal."""
    if not gpd.design_name(pic_id):
        raise Refusal("bad picture id")
    if not 1 <= pic_id <= 239:
        raise Refusal("picture id %d outside the FRUA per-id range 1..239" % pic_id)
    hs = head_set or (sets_with_id(install, "HEAD", block_id) or [None])[0]
    bs = body_set or (sets_with_id(install, "BODY", block_id) or [None])[0]
    if hs is None:
        raise Refusal("no HEAD set holds block %d" % block_id)
    if bs is None:
        raise Refusal("no BODY set holds block %d" % block_id)
    head = _frame_of_block(install, hs, block_id)
    body = _frame_of_block(install, bs, block_id)
    if head is None or body is None:
        raise Refusal("block %d missing in %s or %s" % (block_id, hs, bs))
    frame = compose(head, body)
    buf = gpd.build_dos_pic(frame)
    gpd.verify(buf, frame)
    name = gpd.design_name(pic_id)
    meta = {"tool": TOOL, "name": name, "picture_id": pic_id,
            "source": {"head": {"file": hs + ".DAX", "block": block_id},
                       "body": {"file": bs + ".DAX", "block": block_id}},
            "rule": "same block id; HEAD over BODY", "width": PIC_W, "height": PIC_H,
            "items": 2, "bytes": len(buf), "sha256": sha256(buf),
            "composite_sha256": sha256(frame.indices),
            "palette_rule": "EGA index i -> CLUT 32+i (count 16, RGB EGA)",
            "picture_method": "0x12 (DOS method 18)", "status": "MEAS (file), HYPOTHESIS (pairing)"}
    return name, buf, meta


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--install", required=True, type=Path)
    ap.add_argument("--id", required=True, type=int, help="PoR block id shared by HEAD<n> and BODY<n>")
    ap.add_argument("--pic-id", required=True, type=int, help="FRUA picture id (band F for 232..239)")
    ap.add_argument("--head-set", default=None, help="e.g. HEAD2 (default: lowest set with the id)")
    ap.add_argument("--body-set", default=None, help="e.g. BODY3 (default: lowest set with the id)")
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)
    try:
        out = gpc.validate_out_dir(args.install, args.out)
        name, buf, meta = build(args.install, args.id, args.pic_id, args.head_set, args.body_set)
        meta["pairing"] = pairing_report(args.install, args.id)
        out.mkdir(parents=True, exist_ok=True)
        (out / name).write_bytes(buf)
        (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    except (Refusal, gpc.Refusal, gpd.Refusal) as e:
        print("REFUSED: %s" % e, file=sys.stderr)
        return 2
    print("wrote %s (%d bytes, sha256 %s)" % (out / name, len(buf), meta["sha256"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
