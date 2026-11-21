#!/usr/bin/env python3
"""Pool of Radiance ECL menu dispatch: the nine off-count menus, against the rest.

Status: HYPOTHESIS. ``playable: false``, ``accepted: false``, ``runtime_verified: false``.

This is a follow-up to ``tools/por_ecl_menu_dispatch.py`` (hypothesis H). That tool finds
126 menus whose 8-instruction linear window holds an ON_GOTO or ON_GOSUB, and sorts them
into 117 with entry count == item count and 9 with entry count != item count. This tool
reuses that population (by import, ``D.analyse_block``, so the counts cannot drift) and
lists the nine exceptions with the features that could explain an off-by-one, next to the
equal-count population.

Features compared (each value is counted among the 9 and among the 117):

* the menu opcode (0x15 VERTICAL_MENU, 0x2B HORIZONTAL_MENU);
* the item count;
* the last item string: whether it contains one of the words in ``EXIT_WORDS`` (the list
  is fixed here before the run; each word found is reported, nothing is assumed);
* whether the ON_* is the instruction immediately after the menu (steps == 1);
* how many instructions sit between the menu and the ON_*, and their mnemonics;
* the instruction immediately before the menu in the linear walk.

Item strings are the candidate 6-bit decodes from ``por_ecl``; they are candidate text,
not verified game text. Nothing here follows a branch, and no menu or opcode is given a
meaning.

Inputs: ``--install DIR`` (the PoR install folder, or its POOLRAD subfolder). The sources
are opened read-only. Outputs go to ``-o OUT`` (under ``data/`` when inside the repository)
as ``por_ecl_menu_exceptions.json`` (schema ``openua.por-ecl-menu-exceptions`` v1) and
``por_ecl_menu_exceptions.md``. Output has no absolute paths and no timestamps.

Usage:
  python tools/por_ecl_menu_exceptions.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-menu-exceptions

Exit: 0 written; 2 named refusal (bad container, bad block, unsafe output, bad args).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import por_ecl as E  # noqa: E402
import por_ecl_menu_walk as W  # noqa: E402
import por_ecl_menu_dispatch as D  # noqa: E402

SCHEMA = "openua.por-ecl-menu-exceptions"
SCHEMA_VERSION = 1
STATUS = "hypothesis"
JSON_NAME = "por_ecl_menu_exceptions.json"
MD_NAME = "por_ecl_menu_exceptions.md"
ITEM_CHARS = 30
EXIT_WORDS = ("exit", "leave", "cancel", "none", "nothing", "back", "done", "quit",
              "return", "no", "nope", "escape", "never", "nevermind", "bye", "goodbye",
              "stop", "close")
EXIT_RE = re.compile(r"\b(" + "|".join(EXIT_WORDS) + r")\b", re.IGNORECASE)
NO_WORD = "(no exit-like word)"
# POST-HOC: added after the nine unequal menus were read (eight of nine are entries = items - 1
# and each of those eight has a fight-like item; the +9 plaza menu does not). Not part of the pre-listed features; it is
# reported as an exploratory feature over all items, and the population share is the check.
FIGHT_WORDS = ("attack", "fight", "combat", "kill", "battle")
FIGHT_RE = re.compile(r"\b(" + "|".join(FIGHT_WORDS) + r")\b", re.IGNORECASE)
NO_FIGHT = "(no fight-like word)"

NOT_CLAIMED = [
    "no control flow: an instruction 'between' is the next instruction of the linear walk, not a followed branch",
    "no dispatch: the ON_* after a menu is not shown to be that menu's choice branch",
    "no meaning of any menu, item, opcode, or selector value",
    "no reading of the item strings as verified game text (candidate 6-bit decodes only)",
    "no accepted or playable text, no FRUA event mapping, no module generation",
]

NOT_ESTABLISHED = [
    "why any of the nine entry counts differs from its item count",
    "that an exit-like last item marks an unlisted choice",
    "that any feature separates the nine from the 117",
    "that the fight-like feature is a real pattern: it was added after the nine were read",
    "that the spec-menus count-driven framing is the game's framing",
]

CAVEATS = [
    "Nine cases is a small sample. A feature share that differs between nine and 117 is a "
    "description of nine, not a test.",
    "The feature list was chosen before the run. A feature not on it may separate the groups; "
    "absence here is not evidence of no pattern.",
    "Item strings are candidate decodes of the 0x80 operands (por_ecl). A garbled last item "
    "can hide an exit-like word or invent one.",
    "The population and the exception list are the dispatch tool's linear windows (8 "
    "instructions). The window choice is inherited, not re-tested.",
    "'Instruction before the menu' is the previous instruction of the linear walk. It is not "
    "a predecessor in control flow.",
    "The POST_HOC fight-like feature was chosen after reading the nine. Its share among the 117 "
    "is the only check on it here, and it is a search over one list of words.",
]


def _exit_words(text: Optional[str]) -> list[str]:
    if not text:
        return []
    return sorted({m.group(1).lower() for m in EXIT_RE.finditer(text)})


def _fight_words(texts: list) -> list[str]:
    found = set()
    for t in texts:
        if t:
            found.update(m.group(1).lower() for m in FIGHT_RE.finditer(t))
    return sorted(found)


def _exit_like(text: Optional[str]) -> str:
    if text is None:
        return "unknown (no text)"
    return "yes" if _exit_words(text) else "no"


def _enrich(area: int, toc_index: int, block_id: int, view: dict, rows: list[dict]) -> list[dict]:
    """Join the dispatch tool's menu rows with item strings and the instructions around them."""
    insts = view["instructions"]
    pos_of = {i["offset"]: k for k, i in enumerate(insts)}
    menu_by = {m["offset"]: m for m in view["menus"]}
    out = []
    for r in rows:
        k = pos_of[r["offset"]]
        mv = menu_by[r["offset"]]
        texts = mv["item_texts"]
        last = texts[-1] if texts else None
        on = r["first_on_in_window"]
        if on is None:
            continue
        steps = next(j for j, w in enumerate(r["window"], 1) if w["offset"] == on["offset"])
        between = [w["mnemonic"] for w in r["window"][:steps - 1]]
        words = _exit_words(last)
        fight = _fight_words(texts)
        out.append({
            "archive": "ECL%d" % area,
            "area": area,
            "block_id": block_id,
            "toc_index": toc_index,
            "menu_offset": r["offset"],
            "menu_opcode": r["opcode_hex"],
            "menu_mnemonic": r["mnemonic"],
            "item_count": r["item_count"],
            "item_texts": [None if t is None else t[:ITEM_CHARS] for t in texts],
            "last_item_text": None if last is None else last[:ITEM_CHARS],
            "last_item_exit_like": _exit_like(last),
            "exit_like_words": words,
            "fight_like_words_any_item": fight,
            "on_offset": on["offset"],
            "on_mnemonic": on["mnemonic"],
            "entry_count": on["entry_count"],
            "entry_minus_items": on["entry_count"] - r["item_count"],
            "steps_after_menu": steps,
            "on_immediately_after": steps == 1,
            "between_mnemonics": between,
            "instruction_before_menu": insts[k - 1]["mnemonic"] if k > 0 else "(block start)",
            "equal_count": r["equal_count"],
        })
    return out


def collect(sources: list[tuple[int, str, bytes]]) -> list[dict]:
    """Every menu with an in-window ON_*, enriched. Population of the dispatch tool."""
    rows: list[dict] = []
    for area, _name, data in sources:
        entries, base = E.parse_dax(data)
        for e in entries:
            comp = data[base + e.data_offset:base + e.data_offset + e.comp_size]
            rec = D._block_record(area, e.index, e.block_id, e.raw_size)
            try:
                block = E.rle_decode(comp, e.raw_size)
            except E.EclError:
                continue
            menus = D.analyse_block(block, rec)
            if not menus:
                continue
            view = W.walk_view(block, W.PRIMARY)
            rows.extend(_enrich(area, e.index, e.block_id, view, menus))
    return rows


def _feature_values(r: dict) -> dict[str, list[str]]:
    """Each feature maps to the list of values this menu has (multi-valued for exit words)."""
    words = r["exit_like_words"] or [NO_WORD]
    return {
        "menu_opcode": [r["menu_opcode"]],
        "item_count": [str(r["item_count"])],
        "last_item_exit_like": [r["last_item_exit_like"]],
        "last_item_exit_word": words,
        "on_immediately_after_menu": ["yes" if r["on_immediately_after"] else "no"],
        "steps_after_menu": [str(r["steps_after_menu"])],
        "instruction_before_menu": [r["instruction_before_menu"]],
        "archive": [r["archive"]],
        "POST_HOC_fight_word_in_any_item": r["fight_like_words_any_item"] or [NO_FIGHT],
    }


def compare(rows: list[dict]) -> dict:
    exc = [r for r in rows if not r["equal_count"]]
    pop = [r for r in rows if r["equal_count"]]
    feats: dict[str, dict[str, dict[str, int]]] = {}
    for group, label in ((exc, "exceptions"), (pop, "population")):
        for r in group:
            for f, vals in _feature_values(r).items():
                for v in set(vals):
                    slot = feats.setdefault(f, {}).setdefault(v, {"exceptions": 0, "population": 0})
                    slot[label] += 1
    table = []
    for f in sorted(feats):
        for v in sorted(feats[f]):
            c = feats[f][v]
            table.append({
                "feature": f, "value": v,
                "exceptions": c["exceptions"],
                "exceptions_share": round(c["exceptions"] / len(exc), 4) if exc else 0.0,
                "population": c["population"],
                "population_share": round(c["population"] / len(pop), 4) if pop else 0.0,
            })
    return {"exceptions_n": len(exc), "population_n": len(pop), "features": table}


def run(sources: list[tuple[int, str, bytes]]) -> dict:
    rows = collect(sources)
    exc = [r for r in rows if not r["equal_count"]]
    pop = [r for r in rows if r["equal_count"]]
    if len(exc) + len(pop) != len(rows):
        raise E.EclError("internal: a row is neither equal nor unequal")
    cmp_ = compare(rows)
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "playable": False,
        "accepted": False,
        "runtime_verified": False,
        "question": ("what the nine menus whose in-window ON_GOTO/ON_GOSUB entry count differs "
                     "from the item count have in common, compared with the 117 equal-count menus"),
        "population_source": "tools/por_ecl_menu_dispatch.py analyse_block (same window, WINDOW=%d)"
                             % D.WINDOW,
        "exit_words": list(EXIT_WORDS),
        "fight_words_post_hoc": list(FIGHT_WORDS),
        "totals": {
            "menus_with_on_in_window": len(rows),
            "equal_count": len(pop),
            "unequal_count": len(exc),
            "unequal_entry_minus_items": dict(sorted(Counter(
                str(r["entry_minus_items"]) for r in exc).items(), key=lambda kv: int(kv[0]))),
        },
        "exceptions": sorted(exc, key=lambda r: (r["area"], r["toc_index"], r["menu_offset"])),
        "population": sorted(pop, key=lambda r: (r["area"], r["toc_index"], r["menu_offset"])),
        "comparison": cmp_,
        "caveats": CAVEATS,
        "not_claimed": NOT_CLAIMED,
        "not_established": NOT_ESTABLISHED,
    }


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------


def _md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _pct(n: int, d: int) -> str:
    return "%d of %d (%.1f%%)" % (n, d, 100.0 * n / d if d else 0.0)


def render_md(doc: dict) -> str:
    t = doc["totals"]
    cmp_ = doc["comparison"]
    L: list[str] = []
    a = L.append
    a("# Pool of Radiance ECL menu exceptions (%s)" % doc["schema"])
    a("")
    a("**Status: HYPOTHESIS. `playable: false`. `accepted: false`. `runtime_verified: false`.** "
      "The nine off-count menus of `por_ecl_menu_dispatch`, against the equal-count population. "
      "Linear windows and candidate strings only.")
    a("")
    a("Menus with an in-window ON_GOTO/ON_GOSUB: %d. Equal count: %d. Unequal: %d. "
      "Entry minus items among the unequal: %s."
      % (t["menus_with_on_in_window"], t["equal_count"], t["unequal_count"],
         ", ".join("%s: %d" % kv for kv in t["unequal_entry_minus_items"].items()) or "none"))
    a("")
    a("## The unequal menus")
    a("")
    a("| archive | block (toc) | menu @ | op | items | item texts (first %d chars) | last item exit-like | "
      "ON_* @ | entries | steps | between | before menu |" % ITEM_CHARS)
    a("| --- | --- | ---: | --- | ---: | --- | --- | --- | ---: | ---: | --- | --- |")
    for r in doc["exceptions"]:
        texts = " / ".join("-" if x is None else x for x in r["item_texts"])
        a("| %s | %d (%d) | %d | %s %s | %d | %s | %s | @%d %s | %d | %d | %s | %s |" % (
            r["archive"], r["block_id"], r["toc_index"], r["menu_offset"], r["menu_opcode"],
            r["menu_mnemonic"], r["item_count"], _md(texts), _md(r["last_item_exit_like"]),
            r["on_offset"], r["on_mnemonic"], r["entry_count"], r["steps_after_menu"],
            _md(", ".join(r["between_mnemonics"]) or "none"), _md(r["instruction_before_menu"])))
    a("")
    a("## Features: exceptions against population")
    a("")
    a("Shares are of the group (%d unequal, %d equal). A menu with several exit-like words counts "
      "once under each word it has." % (cmp_["exceptions_n"], cmp_["population_n"]))
    a("")
    a("| feature | value | among the %d unequal | among the %d equal |"
      % (cmp_["exceptions_n"], cmp_["population_n"]))
    a("| --- | --- | ---: | ---: |")
    for row in cmp_["features"]:
        a("| %s | %s | %s | %s |" % (
            row["feature"], _md(row["value"]),
            _pct(row["exceptions"], cmp_["exceptions_n"]),
            _pct(row["population"], cmp_["population_n"])))
    a("")
    a("## Caveats")
    a("")
    for x in doc["caveats"]:
        a("- " + x)
    a("")
    a("## Not claimed")
    a("")
    for x in doc["not_claimed"]:
        a("- " + x)
    a("")
    a("## Not established")
    a("")
    for x in doc["not_established"]:
        a("- " + x)
    a("")
    return "\n".join(L) + "\n"


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Pool of Radiance ECL menu exceptions (hypothesis, playable: false).")
    ap.add_argument("--install", required=True,
                    help="PoR install folder (ECL<n>.DAX here or in POOLRAD/)")
    ap.add_argument("--ecl", type=int, action="append", default=[],
                    help="ECL archive number (repeatable; default 1..8)")
    ap.add_argument("-o", "--out", required=True,
                    help="output folder (under data/ inside the repo)")
    args = ap.parse_args(argv)
    areas = args.ecl or list(D.ALL_AREAS)
    try:
        if any(not (1 <= n <= 8) for n in areas):
            raise E.EclError("--ecl must be in 1..8")
        sources = []
        out = None
        for n in areas:
            src = E.resolve_source(None, args.install, n)
            out = E.validate_output_dir(src.parent, Path(args.out))
            sources.append((n, src.name, src.read_bytes()))
        if out is None:
            raise E.EclError("no ECL sources")
        doc = run(sources)
    except E.EclError as exc:
        print("por_ecl_menu_exceptions: error: %s" % exc, file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")
    t = doc["totals"]
    print("wrote %s and %s (%s, playable=false); ON in window %d, equal %d, unequal %d"
          % (JSON_NAME, MD_NAME, STATUS, t["menus_with_on_in_window"], t["equal_count"],
             t["unequal_count"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
