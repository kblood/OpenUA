#!/usr/bin/env python3
"""Census of the ENCR event records in FRUA design folders (read only).

    python tools/por_frua_event_census.py DESIGN_DIR [DESIGN_DIR ...]
        [--install DIR] [--dump PATH]

For every GEO<NNN>.DAT in each design folder this parses the area with
tools/geo.py and reports:

1. the event census: count by type, and the decoded fields of every Combat,
   Passage/transfer and Message event (stdout shows text ids only; the STRG
   text goes to the dump file);
2. the round-trip check: each event is decoded with the geo.py getters, written
   back with the matching setter into a fresh copy of its area, and compared
   byte-for-byte with the original 20 bytes. A mismatch is a geo.py bug or a
   field the setter does not write. Nothing here repairs geo.py;
3. per-byte field coverage. Over the real events, a bit counts as READ when
   flipping it changes the decoded result (getter + event_info), REPRODUCED
   when the setter writes it back unchanged, and UNKNOWN when it is set in the
   data but no getter reads it;
4. how events hook to cells: a MAP cell's byte +4 is the event index + 1
   (0 = none). Reports dangling references, unhooked events, and which index
   base the chain byte (ev[3]) points at;
5. the monster id of every combat group, resolved to a name: the design's own
   MONSTnnn.DAT first, then the install's root DISK2/MONST.GLB (an HLIB 'DATA'
   bank whose item 0 is an [id, index] directory). A name is the C-string at +96
   of the 450-byte record (PackBits-expanded in the root bank), see monster_name.

Nothing under a design folder or the install is written. The dump file
(default data/work/por-frua-census/<design>.txt, git-ignored) holds the full
per-event decode and the text; it is refused if it would land in an input.
"""
import argparse
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

from geo import Geo, GeoError, EVENT_SIZE, MAX_EVENTS, EVENT_TYPES  # noqa: E402

GEO_RE = re.compile(r"^GEO(\d{3})\.DAT$", re.I)
MONST_RE = re.compile(r"^MONST(\d{3})\.DAT$", re.I)
# A monster record, expanded, is 450 bytes (boot.c L6028: a file of 450 bytes is
# used raw; a shorter one is a PackBits stream behind a big-endian u16 length).
MONST_LEN = 450
# The name is a NUL-terminated C-string at +96 (boot.c load_monsters, which copies
# at most 22 bytes: `c < 22`; the four design samples; all 127 root records). The
# longest root name is 15 characters and every root name ends by +111.
NAME_OFF = 96
NAME_MAX = 22
ENV_INSTALL = "OPENUA_FRUA_DOS"
ROOT_MONST_REL = os.path.join("DISK2", "MONST.GLB")
DEFAULT_DUMP_DIR = os.path.join(REPO, "data", "work", "por-frua-census")

# Event type -> the geo.py getter that decodes its body.
DECODERS = {
    1: "combat", 33: "combat",
    2: "message", 14: "message",
    5: "passage", 11: "passage", 34: "passage",
    3: "treasure", 25: "treasure",
    8: "shop", 9: "temple", 16: "variable", 35: "var_branch", 36: "question",
}
FOCUS_TYPES = (1, 33, 11, 5, 34, 2, 14)     # combat, passage/transfer, message
RT_STATUSES = ("exact", "same-decode", "type-variant", "decode-changed",
               "no-setter", "error")


class NoSetter(Exception):
    """geo.py cannot re-emit this event (no setter, or a shape it refuses)."""


# ---- re-encoders: body (from the getter) -> setter call ---------------------

def _hdr(info):
    """Common header from event_info (itself decoded from the raw bytes)."""
    return dict(cond_type=info["cond_type"], cond_param=info["cond_param"],
                chain=info["chain"], once_only=info["once_only"])


def _enc_combat(g, idx, info, b):
    g.set_combat(idx, b["groups"], text_id=b["text_id"], picture=b["picture"],
                 random=b["random"], **_hdr(info))


def _enc_passage(g, idx, info, b):
    if "marker" in b:
        raise NoSetter("marker landing (ev[12] bit0); set_passage has no marker")
    if b["dest_area"] == 0:
        raise NoSetter("dest_area 0 (within-area passage); set_passage needs 1..255")
    g.set_passage(idx, b["dest_area"], x=b["x"], y=b["y"], facing=b["facing"],
                  **_hdr(info))


def _enc_message(g, idx, info, b):
    g.set_message(idx, text_ids=b["lines"], picture=b["picture"],
                  sound=b["sound"], confirm_mask=b["confirm_mask"], **_hdr(info))


def _enc_treasure(g, idx, info, b):
    g.set_treasure(idx, platinum=b["platinum"], gems=b["gems"],
                   jewelry=b["jewelry"], items=b["items"],
                   take=(b["type"] == 25), **_hdr(info))


def _enc_shop(g, idx, info, b):
    g.set_shop(idx, shop_type=b["shop_type"], picture=b["picture"],
               stock=b["stock"], **_hdr(info))


def _enc_temple(g, idx, info, b):
    g.set_temple(idx, intro_text=b["intro_text"], wish_text=b["wish_text"],
                 picture=b["picture"], healing=b["healing"], **_hdr(info))


def _enc_variable(g, idx, info, b):
    g.set_variable(idx, op=b["op"], target=b["target"], value=b["value"],
                   reduce=b["reduce"], sources=b["sources"], dest=b["dest"],
                   reload=b["reload"], **_hdr(info))


def _enc_question(g, idx, info, b):
    g.set_question(idx, b["question"], yes_chain=b["yes_chain"],
                   no_chain=b["no_chain"], yes_text=b["yes_text"],
                   no_text=b["no_text"], picture=b["picture"],
                   flags=b["flags"], **_hdr(info))


ENCODERS = {
    1: _enc_combat, 33: _enc_combat,
    5: _enc_passage, 11: _enc_passage, 34: _enc_passage,
    2: _enc_message, 14: _enc_message,
    3: _enc_treasure, 25: _enc_treasure,
    8: _enc_shop, 9: _enc_temple, 16: _enc_variable, 36: _enc_question,
}


# ---- decode / round-trip / bit sensitivity ---------------------------------

def decode_body(g, idx):
    name = DECODERS.get(g.event_type(idx))
    if name is None:
        return None
    try:
        return getattr(g, name)(idx)
    except GeoError:
        return None


def _full(g, idx):
    """What the getters decode for one event. event_info() also hands back the
    raw byte 7 as "flags" with no meaning attached; it is left out, so a bit
    counts as READ only when a named field depends on it."""
    info = dict(g.event_info(idx))
    info.pop("flags", None)
    return {"info": info, "body": decode_body(g, idx)}


def _sem(full):
    """The decoded meaning of an event, minus the type name. Type 14 vs 2 (or
    34 vs 11) is a setter that cannot emit the sibling type, so the type is
    compared separately."""
    info = {k: v for k, v in full["info"].items() if k not in ("type", "name")}
    body = (None if full["body"] is None
            else {k: v for k, v in full["body"].items() if k != "type"})
    return {"info": info, "body": body}


def _changed_keys(a, b):
    keys = []
    for part in ("info", "body"):
        da, db = a[part] or {}, b[part] or {}
        for k in sorted(set(da) | set(db)):
            if da.get(k) != db.get(k):
                keys.append("%s.%s" % (part, k))
    return keys


def roundtrip(raw, idx):
    """Decode one event, re-encode it into a fresh copy of its area, compare.

    Returns (status, detail, new_bytes). Status:
      exact         the 20 bytes come back unchanged
      same-decode   bytes differ, but every getter returns the same meaning
                    (the difference is an unread bit, or slots re-packed)
      type-variant  same meaning, but the setter writes a sibling type byte
      decode-changed a decoded field comes back different: geo.py has a gap
                    (a field its setter cannot write) or a real asymmetry.
                    detail = {"keys": [...changed fields...], "bytes": [...]}
      no-setter     geo.py cannot re-emit this type or shape (detail = reason)
      error         the getter or setter raised (detail = reason)"""
    g = Geo.parse(raw)
    ev = bytes(g.event(idx))
    t = ev[0]
    if t not in ENCODERS:
        return "no-setter", "geo.py has no setter for type %d" % t, None
    before = _full(g, idx)
    body = before["body"]
    if body is None:
        return "error", "getter refused type %d" % t, None
    try:
        ENCODERS[t](g, idx, before["info"], body)
    except NoSetter as e:
        return "no-setter", str(e), None
    except (GeoError, ValueError, IndexError, KeyError) as e:
        return "error", "%s: %s" % (type(e).__name__, e), None
    new = bytes(g.event(idx))
    if new == ev:
        return "exact", {}, new
    g2 = Geo.parse(raw)
    o = idx * EVENT_SIZE
    g2.encr[o:o + EVENT_SIZE] = new
    a, b = _sem(before), _sem(_full(g2, idx))
    diffs = [(i, ev[i], new[i]) for i in range(EVENT_SIZE) if ev[i] != new[i]]
    if a == b:
        return ("type-variant" if ev[0] != new[0] else "same-decode"), {}, new
    return "decode-changed", {"keys": _changed_keys(a, b), "bytes": diffs}, new


def read_bits(g, idx):
    """Per byte, a mask of the bits whose flip changes the decoded result.
    Byte 0 (the type) is excluded: it selects the decoder itself."""
    o = idx * EVENT_SIZE
    orig = bytes(g.encr[o:o + EVENT_SIZE])
    base = _full(g, idx)
    reads = [0] * EVENT_SIZE
    reads[0] = 0xFF
    for b in range(1, EVENT_SIZE):
        for k in range(8):
            mod = bytearray(orig)
            mod[b] ^= 1 << k
            g.encr[o:o + EVENT_SIZE] = mod
            try:
                cur = _full(g, idx)
            except GeoError:
                cur = None
            if cur != base:
                reads[b] |= 1 << k
    g.encr[o:o + EVENT_SIZE] = orig
    return reads


# ---- root and design monster libraries --------------------------------------

def unpack_bits(src, n):
    """Mac PackBits, the way jt1171 (_UnpackBits) runs it: x < 128 copies the next
    x+1 bytes, x > 128 repeats the next byte 257-x times, x == 128 is a no-op.
    Returns the first n bytes. ValueError if src runs out first."""
    out = bytearray()
    i = 0
    while len(out) < n:
        if i >= len(src):
            raise ValueError("PackBits stream ends at %d of %d bytes" % (len(out), n))
        x = src[i]
        i += 1
        if x < 128:
            if i + x + 1 > len(src):
                raise ValueError("PackBits literal run runs past the stream")
            out += src[i:i + x + 1]
            i += x + 1
        elif x > 128:
            if i >= len(src):
                raise ValueError("PackBits repeat run has no value byte")
            out += bytes([src[i]]) * (257 - x)
            i += 1
    return bytes(out[:n])


def monster_record(rec):
    """The 450-byte record L6028 leaves in the design slot. A file of exactly 450
    bytes is used raw (MONSTnnn.DAT in a design). Any other file is a PackBits
    stream behind a big-endian u16 that must say 450 (every root bank item is
    this form, at 83..125 bytes). ValueError for anything else."""
    if len(rec) == MONST_LEN:
        return bytes(rec)
    if len(rec) < 2:
        raise ValueError("record too short (%d bytes)" % len(rec))
    n = (rec[0] << 8) | rec[1]
    if n != MONST_LEN:
        raise ValueError("packed length %d, not %d" % (n, MONST_LEN))
    return unpack_bits(rec[2:], n)


def monster_name(rec):
    """The name at +96 of the expanded record: the bytes up to the first NUL, read
    at most NAME_MAX bytes as boot.c does. None if the record does not expand, the
    name is empty, has no NUL within NAME_MAX, or holds a non-printable byte."""
    try:
        body = monster_record(rec)
    except ValueError:
        return None
    field = body[NAME_OFF:NAME_OFF + NAME_MAX]
    z = field.find(0)
    if z <= 0:
        return None
    raw = field[:z]
    if not all(32 <= b < 127 for b in raw):
        return None
    return raw.decode("ascii")


def load_root_monsters(path):
    """id -> {index, name, candidates, length} from an HLIB or GLIB 'DATA' bank.

    Item 0 is the [id, index] directory (its first u16 is the entry count and
    2 + 4n must equal its length). HLIB is little-endian on disk; GLIB is the
    big-endian form tools/glb2glib.py writes. name is read from the record's
    structured name field (see monster_name); candidates is [name] or [] and is
    kept only so the key shape is unchanged. length is the stored item length."""
    with open(path, "rb") as f:
        d = f.read()
    tag = d[0:4]
    if tag == b"HLIB":
        e = "<"
    elif tag == b"GLIB":
        e = ">"
    else:
        raise ValueError("%s: not an HLIB/GLIB bank (%r)" % (path, tag))
    if d[12:16] != b"DATA":
        raise ValueError("%s: bank tag %r is not DATA" % (path, d[12:16]))
    count = struct.unpack_from(e + "H", d, 8)[0]
    offs = struct.unpack_from(e + "%dI" % (count + 1), d, 16)
    dir_off, dir_len = offs[0], offs[1] - offs[0]
    n = struct.unpack_from(e + "H", d, dir_off)[0]
    if 2 + 4 * n != dir_len:
        raise ValueError("%s: item 0 is not an [id,index] directory" % path)
    out = {}
    for i in range(n):
        mid, index = struct.unpack_from(e + "HH", d, dir_off + 2 + 4 * i)
        if not 1 <= index < count:
            continue
        rec = d[offs[index]:offs[index + 1]]
        name = monster_name(rec)
        out[mid] = {"index": index, "name": name,
                    "candidates": [name] if name else [], "length": len(rec)}
    return out


def load_design_monsters(design_dir):
    """MONSTnnn.DAT in the design folder: id -> {file, name, candidates, length}.
    Same name field as the root bank (monster_name); a design file is raw 450 bytes."""
    out = {}
    for fn in sorted(os.listdir(design_dir)):
        m = MONST_RE.match(fn)
        if not m:
            continue
        with open(os.path.join(design_dir, fn), "rb") as f:
            rec = f.read()
        name = monster_name(rec)
        out[int(m.group(1))] = {"file": fn, "name": name,
                                "candidates": [name] if name else [], "length": len(rec)}
    return out


def resolve_monster(mid, design_mon, root_mon):
    """(source, name). The design's own file overrides the root library by id,
    the same design-first, root-fallback order ADR-0011 uses for art."""
    if mid in design_mon:
        return "design %s" % design_mon[mid]["file"], design_mon[mid]["name"]
    if root_mon is None:
        return "UNRESOLVED (no root MONST.GLB)", None
    if mid in root_mon:
        return "root MONST.GLB item %d" % root_mon[mid]["index"], root_mon[mid]["name"]
    return "UNRESOLVED (not in design or root)", None


def find_install(design_dir, arg):
    """The install folder (holds DISK2/MONST.GLB): --install, then the env var,
    then the design's parent folder. None if none of them has it."""
    for cand in (arg, os.environ.get(ENV_INSTALL),
                 os.path.dirname(os.path.abspath(design_dir))):
        if cand and os.path.isfile(os.path.join(cand, ROOT_MONST_REL)):
            return cand
    return None


# ---- the census -------------------------------------------------------------

def census_design(design_dir, root_mon=None):
    """Parse every GEO in `design_dir` and build the full report (dict)."""
    areas = {}          # num -> (raw bytes, Geo, strings)
    parse_errors = []
    for fn in sorted(os.listdir(design_dir)):
        m = GEO_RE.match(fn)
        if not m:
            continue
        num = int(m.group(1))
        with open(os.path.join(design_dir, fn), "rb") as f:
            raw = f.read()
        try:
            g = Geo.parse(raw)
        except GeoError as e:
            parse_errors.append((num, str(e)))
            continue
        areas[num] = (raw, g, g.strg_read())

    design_mon = load_design_monsters(design_dir)

    events = []         # one dict per non-empty event
    hooks = []          # one dict per hooked cell
    entry = {}
    for num, (raw, g, strings) in sorted(areas.items()):
        entry[num] = (g.width, g.height, g.entry_point(0))
        for col in range(g.width):
            for row in range(g.height):
                sp = g.cell_special(col, row)
                if sp:
                    idx = sp - 1
                    hooks.append({"area": num, "col": col, "row": row,
                                  "special": sp, "idx": idx})
        for idx in range(MAX_EVENTS):
            if not any(g.event(idx)):
                continue
            info = g.event_info(idx)
            ev_t = g.event_type(idx)
            reads = read_bits(Geo.parse(raw), idx)
            status, detail, new = roundtrip(raw, idx)
            events.append({
                "area": num, "idx": idx, "type": ev_t,
                "name": EVENT_TYPES.get(ev_t, "(unmapped %d)" % ev_t),
                "raw": bytes(g.event(idx)), "info": info,
                "body": decode_body(g, idx),
                "rt": status, "rt_detail": detail, "new": new,
                "reads": reads, "strings": strings,
            })

    # Hook resolution and dangling references.
    by_key = {(e["area"], e["idx"]): e for e in events}
    hooked_keys = set()
    dangling = []
    for h in hooks:
        key = (h["area"], h["idx"])
        if h["idx"] >= MAX_EVENTS or key not in by_key:
            dangling.append(h)
        else:
            hooked_keys.add(key)
    unhooked = [e for e in events if (e["area"], e["idx"]) not in hooked_keys]

    # Chain byte (ev[3]): which index base lands on a non-empty event?
    chain_stats = {"chained": 0, "0-based_nonempty": 0, "1-based_nonempty": 0}
    chain_reached = set()     # (area, idx) reached by a 1-based chain link
    for e in events:
        c = e["raw"][3]
        if not c:
            continue
        chain_stats["chained"] += 1
        g_area = areas[e["area"]][1]
        if c < MAX_EVENTS and any(g_area.event(c)):
            chain_stats["0-based_nonempty"] += 1
        if 0 < c <= MAX_EVENTS and any(g_area.event(c - 1)):
            chain_stats["1-based_nonempty"] += 1
            chain_reached.add((e["area"], c - 1))
    chain_stats["unhooked_reached_1based"] = sum(
        1 for e in unhooked if (e["area"], e["idx"]) in chain_reached)

    # Passage landing: is ev[8] the column (< width) and ev[9] the row (< height)?
    # dest_area 0 is a within-area move: the landing is checked in its own area.
    landing = {"direct": 0, "marker": 0, "within_area": 0, "dest_missing": 0,
               "checked": 0, "labelled_fits": 0, "swapped_fits": 0}
    for e in events:
        b = e["body"]
        if e["type"] not in (5, 11, 34) or not b:
            continue
        if "marker" in b:
            landing["marker"] += 1
            continue
        landing["direct"] += 1
        dest = b["dest_area"] or e["area"]
        if b["dest_area"] == 0:
            landing["within_area"] += 1
        if dest not in areas:
            landing["dest_missing"] += 1
            continue
        dw, dh = areas[dest][1].width, areas[dest][1].height
        col, row = b["y"], b["x"]            # geo.py: y = ev[8], x = ev[9]
        landing["checked"] += 1
        if col < dw and row < dh:
            landing["labelled_fits"] += 1
        if row < dw and col < dh:
            landing["swapped_fits"] += 1

    # Which event types hook cells (hook -> event type).
    hook_types = {}
    for h in hooks:
        ev_t = by_key[(h["area"], h["idx"])]["type"] if (h["area"], h["idx"]) in by_key else None
        name = EVENT_TYPES.get(ev_t, "(none)") if ev_t is not None else "(dangling)"
        hook_types[name] = hook_types.get(name, 0) + 1

    # Monsters in combat groups.
    monsters = {}
    for e in events:
        if e["type"] not in (1, 33) or not e["body"]:
            continue
        for mid, count in e["body"]["groups"]:
            m = monsters.setdefault(mid, {"events": 0, "units": 0,
                                          "areas": set()})
            m["events"] += 1
            m["units"] += count
            m["areas"].add(e["area"])
    mon_rows = []
    for mid in sorted(monsters):
        src, name = resolve_monster(mid, design_mon, root_mon)
        mon_rows.append({"id": mid, "source": src, "name": name,
                         "events": monsters[mid]["events"],
                         "units": monsters[mid]["units"],
                         "areas": sorted(monsters[mid]["areas"])})

    # Per-type summary and per-byte coverage.
    by_type = {}
    for e in events:
        by_type.setdefault(e["type"], []).append(e)
    type_rows = {}
    for t, recs in sorted(by_type.items()):
        row = {"name": EVENT_TYPES.get(t, "(unmapped %d)" % t), "n": len(recs),
               "bytes": []}
        for s in RT_STATUSES:
            row[s] = 0
        for e in recs:
            row[e["rt"]] += 1
        seen = [0] * EVENT_SIZE
        read = [0] * EVENT_SIZE
        lost_read = [0] * EVENT_SIZE     # differs where a getter reads: bug candidate
        lost_unread = [0] * EVENT_SIZE   # differs only where nothing reads
        for e in recs:
            for i in range(EVENT_SIZE):
                seen[i] |= e["raw"][i]
                read[i] |= e["reads"][i]
                if e["new"] is not None:
                    d = e["raw"][i] ^ e["new"][i]
                    lost_read[i] |= d & e["reads"][i]
                    lost_unread[i] |= d & ~e["reads"][i] & 0xFF
        for i in range(EVENT_SIZE):
            if seen[i] or read[i]:
                row["bytes"].append({
                    "off": i, "seen": seen[i], "read": read[i],
                    "lost_read": lost_read[i], "lost_unread": lost_unread[i],
                    "unknown": seen[i] & ~read[i] & 0xFF})
        type_rows[t] = row

    return {
        "design": design_dir, "areas": sorted(areas), "parse_errors": parse_errors,
        "entry": entry, "events": events, "hooks": hooks, "dangling": dangling,
        "unhooked": unhooked, "chain": chain_stats, "landing": landing,
        "hook_types": hook_types,
        "monsters": mon_rows, "design_monsters": design_mon,
        "types": type_rows,
    }


# ---- formatting ---------------------------------------------------------------

def _fmt_event(e):
    b, info = e["body"], e["info"]
    head = "area %03d ev[%2d] %-22s cond=%s%s chain=%d" % (
        e["area"], e["idx"], e["name"], info["cond_name"].split(" (")[0],
        " once" if info["once_only"] else "", info["chain"])
    if e["type"] in (1, 33):
        groups = ["%dx %s" % (c, mid) for mid, c in b["groups"]]
        body = "groups=[%s] text=%d pic=%d random=%s raw7=0x%02x" % (
            ", ".join(groups), b["text_id"], b["picture"], b["random"], e["raw"][7])
    elif e["type"] in (5, 11, 34):
        if "marker" in b:
            land = "marker=%d" % b["marker"]
        else:
            land = "x(row)=%d y(col)=%d facing=%d" % (b["x"], b["y"], b["facing"])
        body = "dest=%d %s confirm=%s raw4=0x%02x raw7=0x%02x raw12=0x%02x" % (
            b["dest_area"], land, b["confirm"], e["raw"][4], e["raw"][7], e["raw"][12])
    elif e["type"] in (2, 14):
        texts = []
        for tid in b["lines"]:
            s = e["strings"][tid - 1] if 1 <= tid <= len(e["strings"]) else "?"
            texts.append("%d:%r" % (tid, s))
        body = "lines=[%s] pic=%d sound=%d confirm=0x%02x raw7=0x%02x" % (
            ", ".join(texts), b["picture"], b["sound"], b["confirm_mask"], e["raw"][7])
    else:
        body = repr(b)[:160] if b else "(no getter)"
    return "%s  %s  rt=%s" % (head, body, e["rt"])


def format_report(rep, full):
    lines = []
    out = lines.append
    out("DESIGN %s" % rep["design"])
    out("areas parsed: %d (%s)" % (len(rep["areas"]),
        ", ".join("GEO%03d" % a for a in rep["areas"])))
    for num, err in rep["parse_errors"]:
        out("PARSE ERROR GEO%03d: %s" % (num, err))
    out("entry points (width, height, (row,col,facing) of entry 0):")
    for num, (w, h, ep) in sorted(rep["entry"].items()):
        out("  GEO%03d  %dx%d  entry0=%s" % (num, w, h, ep))
    out("")
    out("EVENT CENSUS (%d non-empty events)" % len(rep["events"]))
    out("  round-trip per type: " + " / ".join(RT_STATUSES))
    for t, row in rep["types"].items():
        out("  type %2d %-26s n=%3d  %s"
            % (t, row["name"], row["n"],
               " / ".join(str(row[s]) for s in RT_STATUSES)))
    out("")
    out("HOOKS: %d hooked cells, %d dangling, %d events with no hook"
        % (len(rep["hooks"]), len(rep["dangling"]), len(rep["unhooked"])))
    out("  hooked event types: %r" % rep["hook_types"])
    out("CHAIN (ev[3]): %r" % rep["chain"])
    out("PASSAGE LANDING: %r" % rep["landing"])
    out("")
    out("COMBAT MONSTERS (id -> name, source)")
    for m in rep["monsters"]:
        out("  id %3d  %-40s %-30s events=%d units=%d areas=%s"
            % (m["id"], m["name"] or "?", m["source"], m["events"], m["units"],
               ",".join("%03d" % a for a in m["areas"])))
    out("")
    out("PER-BYTE COVERAGE (over all events of the type)")
    out("  seen = OR of raw bytes; read = bits a getter reads (per event, OR'd);")
    out("  lost-read = re-encode differs where read (bug candidate);")
    out("  lost-unread = re-encode differs where nothing reads (unknown/residue);")
    out("  unknown = seen & ~read (set in the data, read by nothing)")
    for t, row in rep["types"].items():
        if t not in FOCUS_TYPES and not full:
            continue
        out("  type %d %s" % (t, row["name"]))
        for c in row["bytes"]:
            out("    ev[%2d] seen=%02x read=%02x lost-read=%02x "
                "lost-unread=%02x unknown=%02x"
                % (c["off"], c["seen"], c["read"], c["lost_read"],
                   c["lost_unread"], c["unknown"]))
    if full:
        out("")
        out("EVENTS")
        for e in rep["events"]:
            out("  " + _fmt_event(e))
            if e["rt"] == "decode-changed":
                out("      decode-changed keys=%s bytes(off,old,new)=%s" % (
                    e["rt_detail"]["keys"], ", ".join(
                        "%d:%02x->%02x" % d for d in e["rt_detail"]["bytes"])))
            elif e["rt"] in ("no-setter", "error"):
                out("      %s: %s" % (e["rt"], e["rt_detail"]))
        out("")
        out("HOOKS")
        for h in rep["hooks"]:
            out("  GEO%03d cell(col=%d,row=%d) special=%d -> ev[%d]"
                % (h["area"], h["col"], h["row"], h["special"], h["idx"]))
        out("")
        out("DESIGN MONSTERS")
        for mid, m in sorted(rep["design_monsters"].items()):
            out("  %s id=%d name=%r candidates=%r" % (m["file"], mid, m["name"],
                                                    m["candidates"]))
    return "\n".join(lines) + "\n"


def _refuse_inside(path, folders):
    p = os.path.abspath(path)
    for f in folders:
        if not f:
            continue
        fa = os.path.abspath(f)
        try:
            inside = os.path.commonpath([p, fa]) == fa
        except ValueError:          # different drive: cannot be inside
            inside = False
        if inside:
            raise SystemExit("refusing to write dump inside input folder %s" % f)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("designs", nargs="+", help="design folders (e.g. HEIRS.DSN)")
    ap.add_argument("--install", help="install folder holding DISK2/MONST.GLB "
                    "(default: $%s, then the design's parent)" % ENV_INSTALL)
    ap.add_argument("--dump", help="full-report path (default under data/work/)")
    args = ap.parse_args(argv)

    root_path = None
    install = None
    for design in args.designs:
        install = find_install(design, args.install)
        if install:
            root_path = os.path.join(install, ROOT_MONST_REL)
            break
    root_mon = load_root_monsters(root_path) if root_path else None
    if root_path:
        print("root monsters: %s (%d ids)" % (root_path, len(root_mon)))
    else:
        print("root monsters: NOT FOUND (set %s or --install)" % ENV_INSTALL)

    for design in args.designs:
        rep = census_design(design, root_mon)
        base = os.path.basename(os.path.normpath(design))
        dump = args.dump or os.path.join(DEFAULT_DUMP_DIR, base + ".txt")
        _refuse_inside(dump, [design, install])
        os.makedirs(os.path.dirname(os.path.abspath(dump)), exist_ok=True)
        text = format_report(rep, full=True)
        with open(dump, "w", encoding="utf-8") as f:
            f.write(text)
        print(format_report(rep, full=False))
        print("full dump: %s" % dump)
        print("")
    return 0


if __name__ == "__main__":
    sys.exit(main())
