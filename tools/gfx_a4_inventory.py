#!/usr/bin/env python3
"""G-ART A4a: static inventory of graphics classes in the converted PoR module.

Status: INVENTORY, read only. playable: false. tier_c: not-run. Nothing is run in DOS
or an emulator, and nothing is written outside --out.

What it reads (all read-only, stdlib only):
  * the Pool of Radiance install: every DAX file, with its TOC block count, the raw and
    compressed byte totals, and whether the container chain is contiguous (MEAS);
  * the FRUA install: the root art libraries (*.TLB, *.GLB, *.DAT, *.FON and the ART
    folder), with sizes and the role each file plays (MEAS for presence and size; the
    role is a name-based reading, labelled ASSUME);
  * a design folder (default: the PORSLICE.DSN from the M4 slice): which art files, if
    any, the design carries itself (MEAS);
  * optional event JSON from the slice (encounter-events.json, transition-events.json):
    the picture ids and monster ids the converted events reference (MEAS).

What it writes (under --out only): inventory.json and inventory.md.

Labels used in the output: MEAS (read from a file in this run), ASSUME (a stated
reading the run does not check), UNKNOWN (not established; the next step says how).

Usage:
  python tools/gfx_a4_inventory.py --out data/work/gfx-a4/inventory
  python tools/gfx_a4_inventory.py --install "G:/Games/Pool of Radiance" \
      --frua "G:/Games/Unlimited Adventures" --design data/work/por-slice/run-por-art-v2/final/PORSLICE.DSN \
      --events data/work/por-slice/run-corrected/encounters/encounter-events.json \
      --transitions data/work/por-slice/run-corrected/transitions/transition-events.json \
      --out data/work/gfx-a4/inventory

Exit codes: 0 written; 1 usage or environment error; 2 refused (output inside an install,
or output not under a folder named data).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SCHEMA = "openua.gfx-a4-inventory"
SCHEMA_VERSION = 1
DAX_TOC_ENTRY = 9
DEFAULT_POR = "G:/Games/Pool of Radiance"
DEFAULT_FRUA = "G:/Games/Unlimited Adventures"
DEFAULT_DESIGN = "data/work/por-slice/run-por-art-v2/final/PORSLICE.DSN"

# Block counts the existing notes report (docs/gfx-picture-decode-check.md). MEAS is the
# live count; a mismatch here means the parser or the install differs from the note.
DOC_BLOCK_COUNTS = {
    "PIC": 92, "CPIC": 218, "HEAD": 63, "CHEAD": 56, "BODY": 46, "CBODY": 128,
    "SPRIT": 88, "COMSPR": 26, "ICON": 6, "TITLE": 2, "FINAL5": 8, "BACPAC": 1,
    "SQRPACI": 2, "ITEM": 46,
}

# PoR DAX stem -> class key. Full-match on the upper-case stem.
PATTERNS = [
    ("8X8D", r"8X8D[1-8]"),
    ("WALLDEF", r"WALLDEF[1-8]"),
    ("PIC", r"PIC[1-8]"),
    ("CPIC", r"CPIC[1-8]"),
    ("HEAD", r"HEAD[1-8]"),
    ("CHEAD", r"CHEAD"),
    ("BODY", r"BODY[1-8]"),
    ("CBODY", r"CBODY"),
    ("SPRIT", r"SPRIT[1-8]"),
    ("COMSPR", r"COMSPR"),
    ("ICON", r"ICON"),
    ("SQRPACI", r"SQRPACI"),
    ("BACPAC", r"BACPAC"),
    ("ITEM", r"ITEM[1-8]"),
    ("MON", r"MON[1-8](CHA|ITM|SPC)"),
    ("TITLE", r"TITLE"),
    ("FINAL5", r"FINAL5"),
    ("DUNGCOM", r"DUNGCOM"),
    ("WILDCOM", r"WILDCOM"),
    ("RANDCOM", r"RANDCOM"),
]

# FRUA root files -> (role, name-based reading label).
FRUA_ROLES = {
    "8X8DB.TLB": "3-D wall sets 1-9",
    "8X8DC.TLB": "3-D wall sets 10-16",
    "BACK.TLB": "3-D view backdrop (sky/floor picture)",
    "BIGPIC.TLB": "big picture (event/backdrop)",
    "BIGPIX.TLB": "big picture pixels (role not traced)",
    "PICA.TLB": "event pictures, id band A",
    "PICB.TLB": "event pictures, id band B",
    "PICC.TLB": "event pictures, id band C",
    "PICD.TLB": "event pictures, id band D",
    "PICE.TLB": "event pictures, id band E",
    "PICF.TLB": "event pictures, id band F",
    "CPIC.TLB": "combat pictures (battlefield monsters)",
    "COMSPR.TLB": "combat sprites and spell effects",
    "SPRIT.TLB": "sprites (multi-frame)",
    "CBODY.TLB": "body icons (monster bodies, party bodies)",
    "DUNGCOM.TLB": "dungeon combat backdrop",
    "WILDCOM.TLB": "wilderness combat backdrop",
    "TOPVIEW.TLB": "top-view map table (not a picture)",
    "MONST.GLB": "monster records (stats; not pictures)",
    "FRAME.TLB": "play-screen chrome (frame plates, compass rose)",
    "ALWAYS.TLB": "UI buttons",
    "MENU.TLB": "menu art",
    "GEN.TLB": "general chrome",
    "TITLE.TLB": "title screen",
    "GAME.FON": "game font bitmap",
    "ITEM.DAT": "item records (text and stats; not pictures)",
    "ITEMS.DAT": "item records (second copy; not pictures)",
}

# Design-folder art stems this tool recognises (ADR-0011 design-first candidates). A design
# carries the same stem as the root library, as .CTL (GLIB) or .TLB (HLIB, converted on touch).
DESIGN_ART_STEMS = {
    os.path.splitext(k)[0] for k in FRUA_ROLES
    if k.endswith(".TLB") and k not in ("TOPVIEW.TLB",)
}

# Row catalogue. Each row is one graphics class as the player meets it. Free text here is
# the reading; counts and file facts are filled in from the install at run time.
ROWS = [
    {
        "id": "R01", "class": "3-D view backdrop (BACK)",
        "player_sees": "every step: the sky and floor picture behind the walls in the 3-D view",
        "frua_today": "DISK2/BACK.TLB, the stock backdrop; the work copy has picture 8 recoloured (tools/gfx_dos_backdrop.py)",
        "por_classes": ["BACPAC"],
        "converter": "none for BACK; tools/por_pic_decode.py frame17-tileset (candidate); 1 block",
        "converter_status": "BACPAC block decoded; 'plausible backdrop art, tile joins not checked' (docs/gfx-picture-decode-check.md)",
        "palette": "UNKNOWN: EGA default assumed; the sky colour in the DOS work copy is a recolour, not a PoR value",
        "frame_limit": "one picture (frame 0 of one block)",
        "design_replace": "ASSUME yes for the OpenUA engine (ua_open_art, design-first); UNKNOWN for DOS",
        "dos_note": "the game caches the loaded backdrop, so a change needs a fresh start (docs/gfx-a2-dos-check.md:62)",
        "module_shows": "MEAS: the module carries no backdrop; the 3-D view uses the FRUA root BACK.TLB",
        "rank": 1,
        "next_step": "identify which PoR block (BACPAC, or a PIC/CPIC block) draws the PoR sky and floor; check the BACPAC pixels against a PoR 3-D shot with tools/por_view_tiles.py",
        "verification": "DOS 3-D view at a fixed cell (14,4 facing S, as in A2) against the PoR shot with tools/gfx_a2b_view_diff.py",
    },
    {
        "id": "R02", "class": "3-D walls: remaining areas, doors, full-size gaps",
        "player_sees": "every step: the wall faces of the 3-D view",
        "frua_today": "DISK2/8X8DB.TLB and 8X8DC.TLB (stock); the work copy holds PoR-derived sets for areas 1,2,3,4,6,8",
        "por_classes": ["8X8D", "WALLDEF"],
        "converter": "tools/gfx_wall_set.py, tools/gfx_wallset_build.py (--fullsize); tools/por_8x8d.py (format check)",
        "converter_status": "DOS-measured 96-100% at 3 cells in six areas (docs/por-conversion-plan.md T14.22); areas 5 and 7 have no wall source; area-2 full-size hangs",
        "palette": "32+slot band; colour 13 transparent SUPPORTED (docs/gfx-palette-model.md 2.1); RGB HYPOTHESIS",
        "frame_limit": "not a frame class (walls are sets of pieces)",
        "design_replace": "ASSUME yes (design-local 8X8DB.CTL/8X8DC.CTL, ADR-0011); the DOS runs used the root files, not a design file",
        "dos_note": "the DOS test replaced the root DISK2 files in the work copy (docs/gfx-a2-dos-check.md:61)",
        "module_shows": "MEAS: the design folder carries no 8X8D file, so every wall is FRUA stock except in the root test copy",
        "rank": 2,
        "next_step": "find which WALLDEF/8X8D tiles serve areas 5 and 7 (the wall census); measure one of those areas in DOS",
        "verification": "DOS 3-D view at a measured cell, compared with the PoR shot, as in gfx_a3e_cell_map",
    },
    {
        "id": "R03", "class": "Combat monsters: battlefield pictures, monster bodies, combat sprites",
        "player_sees": "every fight: monster figures on the battlefield and the monster icons",
        "frua_today": "DISK2/CPIC.TLB, COMSPR.TLB, SPRIT.TLB; DISK3/CBODY.TLB; monster records in DISK2/MONST.GLB",
        "por_classes": ["CPIC", "SPRIT", "COMSPR", "CBODY"],
        "converter": "tools/gfx_cpic_convert.py (PC2, CPIC, frame 0 only, both colour outputs); tools/por_pic_decode.py frame17-single; SPRIT not converted",
        "converter_status": "PC2: 218 blocks converted; 0/8 swap SUPPORTED on one picture from one encounter; CLUT window UNKNOWN; COMSPR and SPRIT not converted",
        "palette": "CPIC: swap 0<->8 SUPPORTED (one picture); window 32..47 vs DOS root 144..255 UNKNOWN; SPRIT/COMSPR UNKNOWN",
        "frame_limit": "frame 0 only for CPIC; SPRIT frames after 0 are not written",
        "design_replace": "ASSUME yes for .CTL design files (ADR-0011); the monster stats come from a design MONSTnnn.DAT (docs/por-frua-target-mapping.md)",
        "dos_note": "the encounters use MONST.GLB item 1 (KOBOLD) and item 3 (ORC); the sprites are FRUA's",
        "module_shows": "MEAS: the encounter JSON has no picture field; its sibling report says 'picture = 0' (no monster picture bound). Monsters are FRUA MONST.GLB records",
        "rank": 3,
        "next_step": "decide the CPIC window and opaque/keyed flag with one combat frame in DOS (layout note section 8 item 3); then convert COMSPR and frame 0 of SPRIT",
        "verification": "DOS combat screen against data/work/por-text ev-t228p shot abnormal-01-after-e3.png, sprite at (56,56)",
    },
    {
        "id": "R04", "class": "Event pictures (picture pane of event screens; town events)",
        "player_sees": "per event: the picture in the left pane of a town, dungeon or encounter event",
        "frua_today": "DISK2/PICA..PICF.TLB (by id band); BIGPIC.TLB; BIGPIX.TLB",
        "por_classes": ["PIC"],
        "converter": "tools/gfx_pic_convert.py (PC1); tools/por_pic_decode.py anim-xor (family choice, not size)",
        "converter_status": "PC1: 88x88 frame 0 for all 92 blocks, 37 tests; 58 shots show identity palette 32+i; frames after 0 INCONCLUSIVE; event-to-block link NOT established",
        "palette": "32+i identity SUPPORTED on screen (58 shots); RGB HYPOTHESIS (IBM EGA default)",
        "frame_limit": "frame 0 only; frame order and XOR unverified (docs/gfx-pic-frame-check.md)",
        "design_replace": "ASSUME yes (design-local PICA..F .CTL per id, ADR-0011); UNKNOWN for DOS",
        "dos_note": "no DOS run has loaded a PoR PIC yet",
        "module_shows": "MEAS: the converted event JSON has no picture field; the reports (encounter-events.md, transition-events.md) say picture 0, so the slice binds no PoR event picture",
        "rank": 4,
        "next_step": "bind one event to one PIC block (the SETUP_MONSTER or PICTURE operand, docs/por-event-picture-match.md), then set that picture id in one converted event and view it in DOS",
        "verification": "DOS event screen for that event, compared with its PoR after-shot",
    },
    {
        "id": "R05", "class": "Party and NPC portraits (HEAD, CHEAD, BODY)",
        "player_sees": "character sheets, the party screen and character portraits",
        "frua_today": "no HEAD, CHEAD or BODY library in the FRUA root; DISK3/CBODY.TLB is the only body library. Which file the paper doll reads is UNKNOWN",
        "por_classes": ["HEAD", "CHEAD", "BODY"],
        "converter": "none; tools/por_pic_decode.py frame17-single (viewed on HEAD3 and BODY1 only)",
        "converter_status": "visual check only: HEAD3 faces recognisable; no PoR character-sheet capture for T1",
        "palette": "UNKNOWN for DOS (gfx-palette-model 2.4); T1 needs a character-sheet screenshot",
        "frame_limit": "one picture per block (not animated)",
        "design_replace": "UNKNOWN: the FRUA library for portraits is not identified (docs/gfx-frua-portrait-targets.md, CHEAD branch unresolved)",
        "dos_note": "none",
        "module_shows": "MEAS: the module carries no portrait data (party records are GAME/CHRDAT, not converted)",
        "rank": 5,
        "next_step": "find where FRUA draws the paper doll and which library it reads (boot.c CHEAD branch); take one PoR character-sheet shot for the palette test",
        "verification": "DOS character sheet against a PoR character sheet shot (not yet captured)",
    },
    {
        "id": "R06", "class": "Item icons",
        "player_sees": "inventory and shop screens, item lists",
        "frua_today": "DISK1/ITEM.DAT and ITEMS.DAT (records); no ICON library in the FRUA root",
        "por_classes": ["ITEM", "ICON"],
        "converter": "none. ITEM1-8 are item-name text records, not pictures (docs/gfx-picture-decode-check.md)",
        "converter_status": "ITEM1-8: 0 of 46 blocks decode as images (correctly so). ICON: 6 small figure sprites, too small to judge",
        "palette": "UNKNOWN",
        "frame_limit": "n/a",
        "design_replace": "UNKNOWN: FRUA's item-icon source is not identified",
        "dos_note": "items are not converted by the module converter (docs/por-wall-art-delivery.md, not-converted list)",
        "module_shows": "MEAS: item records are not in the module output",
        "rank": 6,
        "next_step": "find where FRUA draws item icons (inventory screen) before any PoR icon conversion; ICON (6 blocks) is the first candidate",
        "verification": "DOS inventory screen after a change, against a PoR inventory shot (not yet captured)",
    },
    {
        "id": "R07", "class": "Title and ending picture",
        "player_sees": "once: the title screen and the ending",
        "frua_today": "DISK1/TITLE.TLB (title); no ending library found in the root",
        "por_classes": ["TITLE", "FINAL5"],
        "converter": "none; tools/por_pic_decode.py frame17-single",
        "converter_status": "TITLE 2 of 2 blocks visually legible; FINAL5 5 of 8 blocks match, 3 undecoded",
        "palette": "UNKNOWN (no title-palette evidence, gfx-palette-model 2.6)",
        "frame_limit": "one picture",
        "design_replace": "ASSUME yes (ua_open_art, design-first); UNKNOWN for DOS",
        "dos_note": "none",
        "module_shows": "MEAS: the module does not carry a title",
        "rank": 7,
        "next_step": "capture the PoR title screen for the palette test (T1); decode the 3 unmatched FINAL5 blocks",
        "verification": "DOS title screen against the PoR title shot (not yet captured)",
    },
    {
        "id": "R08", "class": "Dungeon and wilderness combat backdrops (DUNGCOM, WILDCOM, RANDCOM)",
        "player_sees": "the backdrop behind a combat in a dungeon or the wilderness",
        "frua_today": "DISK2/DUNGCOM.TLB, WILDCOM.TLB; no RANDCOM in the root",
        "por_classes": ["DUNGCOM", "WILDCOM", "RANDCOM"],
        "converter": "none; por_pic_decode frame17-tileset candidate (size only)",
        "converter_status": "framing only; tile size and count not checked against PoR bytes (docs/gfx-extraction-inventory.md section 1)",
        "palette": "UNKNOWN",
        "frame_limit": "tileset, not frames",
        "design_replace": "ASSUME yes (design-local DUNGCOM1 per id, ADR-0011); UNKNOWN for DOS",
        "dos_note": "none",
        "module_shows": "MEAS: the slice's encounters name no combat backdrop",
        "rank": 8,
        "next_step": "check the PoR DUNGCOM tile size against the 24x24 Greybox figure and the 17-byte header",
        "verification": "DOS combat screen in a dungeon, against a PoR combat shot",
    },
    {
        "id": "R09", "class": "Monster records (MON*CHA, MON*ITM, MON*SPC): stats, not pictures",
        "player_sees": "monster names and stats in combat",
        "frua_today": "DISK2/MONST.GLB (FRUA stats and names); design MONSTnnn.DAT is the design-local route",
        "por_classes": ["MON"],
        "converter": "tools/por_monster_decode.py (records); tools/por_monster_pic_link.py (hypothesis check)",
        "converter_status": "records decoded; the MON-to-picture link is a HYPOTHESIS check",
        "palette": "n/a",
        "frame_limit": "n/a",
        "design_replace": "ASSUME yes for stats (design-local MONSTnnn.DAT, docs/por-frua-target-mapping.md)",
        "dos_note": "PoR stats are not compared with the FRUA fight (docs/por-conversion-plan.md, encounters)",
        "module_shows": "MEAS: monsters are FRUA MONST.GLB items 1 and 3 (ORC, KOBOLD); PoR monster stats are not used",
        "rank": 9,
        "next_step": "decide whether PoR monster stats replace MONST.GLB records in a design (a stats change, not a picture change)",
        "verification": "DOS fight: monster HP and attacks against the PoR record",
    },
    {
        "id": "R10", "class": "Font, play-screen frame, compass, UI buttons and menus",
        "player_sees": "every screen: the text font, the frame around the 3-D view, the compass rose, the buttons",
        "frua_today": "DISK1/GAME.FON (font), ALWAYS.TLB, DISK3/FRAME.TLB, MENU.TLB, GEN.TLB",
        "por_classes": [],
        "converter": "none. PoR's font is 8X8D block 201 (177 glyphs, Greybox reads it; OpenUA rejects the block, docs/gfx-extraction-inventory.md)",
        "converter_status": "not a module content class",
        "palette": "n/a",
        "frame_limit": "n/a",
        "design_replace": "UNKNOWN: engine chrome. A design-local FRAME/ALWAYS would be design-first in OpenUA (ASSUME); the DOS route is UNKNOWN",
        "dos_note": "the text and chrome are FRUA's strings and screens (STRG.GLB, STRG001.DAT)",
        "module_shows": "MEAS: the module carries no font or chrome; text is FRUA's",
        "rank": 10,
        "next_step": "none for the module. Treat as FRUA's engine and UI art, per the G-ART rule",
        "verification": "n/a",
    },
]


def resolve_install(path: str, sub: str) -> Path:
    """Accept the game root (containing the sub folder) or the sub folder itself."""
    p = Path(path)
    if (p / sub).is_dir():
        return p / sub
    return p


def parse_dax_toc(data: bytes) -> dict:
    """Validate the DAX container chain. Returns a summary; never raises on bad input."""
    out = {"ok": False, "blocks": 0, "raw_bytes": 0, "comp_bytes": 0, "ids": [], "error": None}
    if len(data) < 2:
        out["error"] = "too short for a TOC size word"
        return out
    toc_bytes = int.from_bytes(data[0:2], "little")
    if toc_bytes == 0 or toc_bytes % DAX_TOC_ENTRY != 0:
        out["error"] = "TOC size %d is not a positive multiple of 9" % toc_bytes
        return out
    data_base = 2 + toc_bytes
    if data_base > len(data):
        out["error"] = "TOC runs past end of file"
        return out
    count = toc_bytes // DAX_TOC_ENTRY
    expected = 0
    for i in range(count):
        base = 2 + DAX_TOC_ENTRY * i
        block_id = data[base]
        offset = int.from_bytes(data[base + 1:base + 5], "little")
        raw = int.from_bytes(data[base + 5:base + 7], "little")
        comp = int.from_bytes(data[base + 7:base + 9], "little")
        if offset != expected:
            out["error"] = "data chain not contiguous at TOC index %d" % i
            return out
        if data_base + offset + comp > len(data):
            out["error"] = "block %d runs past end of file" % block_id
            return out
        out["ids"].append(block_id)
        out["raw_bytes"] += raw
        out["comp_bytes"] += comp
        expected += comp
    if data_base + expected != len(data):
        out["error"] = "data section does not end at end of file"
        return out
    out["ok"] = True
    out["blocks"] = count
    return out


def class_of_stem(stem: str) -> str | None:
    up = stem.upper()
    for key, pat in PATTERNS:
        if re.fullmatch(pat, up):
            return key
    return None


def scan_por(install: Path) -> dict:
    files = []
    per_class: dict[str, dict] = {}
    for p in sorted(install.iterdir(), key=lambda x: x.name.upper()):
        if not p.is_file() or p.suffix.upper() != ".DAX":
            continue
        key = class_of_stem(p.stem)
        data = p.read_bytes()
        toc = parse_dax_toc(data)
        rec = {"file": p.name, "class": key, "bytes": len(data), **{k: toc[k] for k in ("ok", "blocks", "raw_bytes", "comp_bytes", "error")}}
        files.append(rec)
        if key is None:
            continue
        agg = per_class.setdefault(key, {"files": 0, "blocks": 0, "raw_bytes": 0, "bad_files": 0})
        agg["files"] += 1
        agg["blocks"] += toc["blocks"]
        agg["raw_bytes"] += toc["raw_bytes"]
        if not toc["ok"]:
            agg["bad_files"] += 1
    return {"files": files, "per_class": per_class}


def scan_frua(frua: Path) -> list[dict]:
    rows = []
    seen = set()
    candidates = [p for p in frua.iterdir() if p.is_file()]
    for sub in ("DISK1", "DISK2", "DISK3", "ART"):
        d = frua / sub
        if d.is_dir():
            candidates += [p for p in d.iterdir() if p.is_file()]
    for p in sorted(candidates, key=lambda x: (x.parent.name, x.name.upper())):
        name = p.name.upper()
        if name in seen:
            continue
        seen.add(name)
        role = FRUA_ROLES.get(name)
        if role is None and p.parent.name.upper() == "ART":
            role = "stock screen image (use not traced)"
        if role is None:
            continue
        rows.append({"file": p.name, "folder": p.parent.name, "bytes": p.stat().st_size, "role": role})
    return rows


def scan_design(design: Path | None) -> dict:
    if design is None or not design.is_dir():
        return {"present": False, "files": [], "art_files": []}
    names = sorted(p.name for p in design.iterdir() if p.is_file())
    art = [n for n in names
           if os.path.splitext(n)[0].upper() in DESIGN_ART_STEMS
           and os.path.splitext(n)[1].upper() in (".CTL", ".TLB")]
    return {"present": True, "files": names, "art_files": art, "geo_files": [n for n in names if n.upper().startswith("GEO")]}


def find_key(obj, key, out):
    """Collect every value stored under `key` anywhere in a JSON tree."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                out.append(v)
            find_key(v, key, out)
    elif isinstance(obj, list):
        for v in obj:
            find_key(v, key, out)


def sibling_picture_lines(json_path: Path) -> list[str]:
    """Lines of the report written next to a JSON file that mention a picture (MEAS of that .md)."""
    md = json_path.with_suffix(".md")
    if not md.is_file():
        return []
    rx = re.compile(r"[Pp]icture(?: \(ev\[\d+\]\))?\s*(?:=|:)?\s*\d+")
    return [ln.strip() for ln in md.read_text(encoding="utf-8").splitlines() if rx.search(ln)][:4]


def scan_events(encounters: Path | None, transitions: Path | None) -> dict:
    result = {"encounters_json": None, "transitions_json": None}
    if encounters is not None and encounters.is_file():
        d = json.loads(encounters.read_text(encoding="utf-8"))
        pics: list = []
        find_key(d, "picture", pics)
        mons = []
        for enc in d.get("encounters", []):
            for m in enc.get("monsters", []):
                mons.append({"id": m.get("id"), "name": m.get("name"), "count": m.get("count")})
        result["encounters_json"] = {
            "file": encounters.name,
            "encounters": len(d.get("encounters", [])),
            "picture_field_in_json": bool(pics),
            "picture_values": sorted({str(p) for p in pics}),
            "report_picture_lines": sibling_picture_lines(encounters),
            "monsters": mons,
        }
    if transitions is not None and transitions.is_file():
        d = json.loads(transitions.read_text(encoding="utf-8"))
        pics: list = []
        find_key(d, "picture", pics)
        result["transitions_json"] = {
            "file": transitions.name,
            "transitions": len(d.get("transitions", [])),
            "picture_field_in_json": bool(pics),
            "picture_values": sorted({str(p) for p in pics}),
            "report_picture_lines": sibling_picture_lines(transitions),
        }
    return result


def class_counts(por: dict, keys: list[str]) -> dict:
    files = blocks = bad = 0
    for k in keys:
        agg = por["per_class"].get(k)
        if agg:
            files += agg["files"]
            blocks += agg["blocks"]
            bad += agg["bad_files"]
    return {"files": files, "blocks": blocks, "bad_files": bad}


def build_rows(por: dict) -> list[dict]:
    out = []
    for r in ROWS:
        row = dict(r)
        keys = r["por_classes"]
        counts = class_counts(por, keys)
        row["por_files"] = counts["files"]
        row["por_blocks"] = counts["blocks"]
        row["por_bad_files"] = counts["bad_files"]
        out.append(row)
    return out


def doc_check(por: dict) -> list[dict]:
    res = []
    for key, expect in DOC_BLOCK_COUNTS.items():
        got = por["per_class"].get(key, {}).get("blocks", 0)
        res.append({"class": key, "doc_blocks": expect, "meas_blocks": got, "agree": got == expect})
    return res


def out_is_allowed(out: Path, forbidden: list[Path]) -> str | None:
    resolved = out.resolve()
    if "data" not in [p.lower() for p in resolved.parts]:
        return "output must sit under a folder named data"
    for f in forbidden:
        if f and f.exists():
            try:
                resolved.relative_to(f.resolve())
                return "output may not sit inside an install folder (%s)" % f
            except ValueError:
                pass
    return None


def render_md(report: dict) -> str:
    L = []
    L.append("# G-ART A4a: graphics inventory of the converted PoR module\n")
    L.append("Status: STATIC INVENTORY, read only. `playable: false`. `tier_c: not-run`. Nothing was run in DOS or an emulator.\n")
    L.append("Labels: MEAS = read from a file in this run; ASSUME = a stated reading this run does not check; UNKNOWN = not established.\n")
    L.append("## 1. PoR DAX files by class (MEAS)\n")
    L.append("| class | DAX files | TOC blocks | blocks in note | agree | bad files |")
    L.append("|---|---:|---:|---:|---|---:|")
    dc = {d["class"]: d for d in report["doc_check"]}
    for key in ["8X8D", "WALLDEF", "PIC", "CPIC", "HEAD", "CHEAD", "BODY", "CBODY", "SPRIT", "COMSPR", "ICON",
                "SQRPACI", "BACPAC", "ITEM", "MON", "TITLE", "FINAL5", "DUNGCOM", "WILDCOM", "RANDCOM"]:
        agg = report["por"]["per_class"].get(key, {"files": 0, "blocks": 0, "bad_files": 0})
        note = dc.get(key)
        note_s = str(note["doc_blocks"]) if note else "-"
        agree = ("yes" if note["agree"] else "NO") if note else "-"
        L.append("| %s | %d | %d | %s | %s | %d |" % (key, agg["files"], agg["blocks"], note_s, agree, agg["bad_files"]))
    L.append("")
    L.append("## 2. FRUA root art (MEAS presence and size; role ASSUME, from the file name and the notes)\n")
    L.append("| folder | file | bytes | role |")
    L.append("|---|---|---:|---|")
    for r in report["frua_root"]:
        L.append("| %s | %s | %d | %s |" % (r["folder"], r["file"], r["bytes"], r["role"]))
    L.append("")
    L.append("## 3. Design folder (MEAS)\n")
    d = report["design"]
    if not d["present"]:
        L.append("Design folder not present; nothing to list.\n")
    else:
        L.append("Files: %d. Art files it carries: %s. GEO files: %d.\n" % (
            len(d["files"]), ", ".join(d["art_files"]) if d["art_files"] else "none",
            len(d.get("geo_files", []))))
    L.append("## 4. Converted events (MEAS)\n")
    ev = report["events"]
    if ev["encounters_json"]:
        e = ev["encounters_json"]
        L.append("Encounter events: %d. Picture field in JSON: %s. Monsters: %s.\n" % (
            e["encounters"], "yes" if e["picture_field_in_json"] else "no",
            ", ".join("%s x%s (id %s)" % (m["name"], m["count"], m["id"]) for m in e["monsters"]) or "none"))
        for ln in e["report_picture_lines"]:
            L.append("- report line: `%s`" % ln)
        L.append("")
    if ev["transitions_json"]:
        t = ev["transitions_json"]
        L.append("Transition events: %d. Picture field in JSON: %s." % (
            t["transitions"], "yes" if t["picture_field_in_json"] else "no"))
        for ln in t["report_picture_lines"]:
            L.append("- report line: `%s`" % ln)
        L.append("")
    if not ev["encounters_json"] and not ev["transitions_json"]:
        L.append("No event JSON given (pass --events / --transitions).\n")
    L.append("## 5. Classes the player sees, by priority\n")
    L.append("| rank | id | class | player sees | FRUA supplies today | PoR DAX blocks | converter status | DOS design-local | next step |")
    L.append("|---:|---|---|---|---|---:|---|---|---|")
    for r in sorted(report["rows"], key=lambda x: x["rank"]):
        L.append("| %d | %s | %s | %s | %s | %d | %s | %s | %s |" % (
            r["rank"], r["id"], r["class"], r["player_sees"], r["frua_today"], r["por_blocks"],
            r["converter_status"], r["design_replace"], r["next_step"]))
    L.append("")
    L.append("## 6. Row detail\n")
    for r in sorted(report["rows"], key=lambda x: x["rank"]):
        L.append("### %s %s (rank %d)\n" % (r["id"], r["class"], r["rank"]))
        for k, label in [("player_sees", "Player sees"), ("frua_today", "FRUA supplies today"),
                         ("converter", "Converter"), ("converter_status", "Converter status"),
                         ("palette", "Palette (EGA to FRUA CLUT)"), ("frame_limit", "Frame limit"),
                         ("design_replace", "Design can replace"), ("dos_note", "DOS note"),
                         ("module_shows", "Module shows"), ("next_step", "Next step"),
                         ("verification", "Verification")]:
            L.append("- **%s:** %s" % (label, r[k]))
        L.append("- **PoR files / blocks (MEAS):** %d / %d (bad files %d)\n" % (r["por_files"], r["por_blocks"], r["por_bad_files"]))
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--install", default=os.environ.get("OPENUA_POR_INSTALL", DEFAULT_POR))
    ap.add_argument("--frua", default=os.environ.get("OPENUA_FRUA_DOS", DEFAULT_FRUA))
    ap.add_argument("--design", default=DEFAULT_DESIGN)
    ap.add_argument("--events", default=None)
    ap.add_argument("--transitions", default=None)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    por_dir = resolve_install(args.install, "POOLRAD")
    frua_dir = Path(args.frua)
    if not por_dir.is_dir():
        print("PoR install not found: %s" % args.install, file=sys.stderr)
        return 1
    if not frua_dir.is_dir():
        print("FRUA install not found: %s" % args.frua, file=sys.stderr)
        return 1

    out = Path(args.out)
    refusal = out_is_allowed(out, [por_dir, por_dir.parent, frua_dir])
    if refusal:
        print("refused: %s" % refusal, file=sys.stderr)
        return 2

    por = scan_por(por_dir)
    frua_root = scan_frua(frua_dir)
    design_path = Path(args.design) if args.design else None
    design = scan_design(design_path)
    events = scan_events(Path(args.events) if args.events else None,
                         Path(args.transitions) if args.transitions else None)
    rows = build_rows(por)
    report = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": "static inventory, read only",
        "playable": False,
        "tier_c": "not-run",
        "labels": {"MEAS": "read in this run", "ASSUME": "stated reading, not checked here", "UNKNOWN": "not established"},
        "inputs": {"install": por_dir.name, "frua": frua_dir.name, "design": str(design_path) if design_path else None},
        "por": por,
        "doc_check": doc_check(por),
        "frua_root": frua_root,
        "design": design,
        "events": events,
        "rows": rows,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "inventory.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "inventory.md").write_text(render_md(report), encoding="utf-8")
    print("wrote %s and %s" % (out / "inventory.json", out / "inventory.md"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
