#!/usr/bin/env python3
"""Pool of Radiance static text events (T12.25, hypothesis H-T2; playable: false).

Question: for a plane-2 value whose handler (the ECL table entry that the static cell-flow check,
tools/por_ecl_cell_flow.py, predicts for that value) prints exactly one string and does nothing
else, is that string the text the game shows on that cell? This tool (1) selects such values by a
rule written here BEFORE any scoring run, (2) scores the selection against the observed triples of
tools/por_ecl_cell_dispatch.build_triples, with negative controls, and (3) optionally adds one
hypothesis message event per cell to a COPY of a design.

THREE SUBCOMMANDS, ENFORCED IN CODE
  select  reads predictions.json (sha-checked) and the ECL blocks. It has no option that names an
          observed-text source. It writes selection.json (+ selection.sha256).
  score   reads selection.json (sha-checked, bound to the predictions hash) and the observed triples.
  design  writes a COPY of a design folder with hypothesis events. It uses the observed triples only
          to exclude values that already carry observed text.

RULE S (selection; pre-registered here, before any scoring run; name S-v1)
  S1 Source. For each block and each plane-2 value V of tools/por_ecl_cell_flow's PRIMARY variant
     (variant A) whose Stage A kind is DISPATCH, the entry is tables[on].entries[index]. An entry with
     no decoded offset is excluded (entry-not-decoded).
  S2 Walk. From the entry, every reached instruction is visited: both IF arms, every GOTO, GOSUB and
     ON_GOTO/ON_GOSUB target, and RETURN by the stack model of por_ecl_cell_flow.walk_texts. The
     state set is (pc, stack); the cap is por_ecl_cell_flow.MAX_WALK. The walk is INCOMPLETE
     (walk-incomplete) if any target is unresolved, any path reaches a frontier, or the cap is hit.
  S3 Text-only opcodes. Every reached instruction must be one of: EXIT, GOTO, GOSUB, RETURN, COMPARE,
     IF_EQ, IF_NE, IF_LT, IF_GT, IF_LE, IF_GE, PRINT, PRINTCLEAR, ON_GOTO, ON_GOSUB. Any other reached
     opcode excludes the handler. Its reason names a category from EXCLUDED_CATEGORIES (combat, menu,
     input, random, area-load, flag-write), or unverified-op for every other opcode (for example
     TREASURE, PICTURE, CALL, COMPARE_AND, PRINT_RETURN). A reason names the opcode.
  S4 Literal text. Every reached PRINT or PRINTCLEAR must take a string literal (code 0x80) with
     non-empty decoded text (print-not-literal otherwise).
  S5 Exactly one string. The distinct decoded texts reached are exactly one. Zero gives no-text;
     two or more give multiple-texts.
  A value is SELECTED when no reason applies. Its selected text is the one reached string. Selection
  reads ECL structure and the Stage A prediction only. It reads no observed text and runs no variant
  of S. Blocks whose walk disagrees with the Stage A reach are refused (the tool stops).

RULE C (scoring; pre-registered here, before any scoring run; name C-v1)
  C1 Observed triples: tools/por_ecl_cell_dispatch.build_triples on the same sources and exclusion
     list. Only a triple whose (block, value) is SELECTED is scored. Other triples are counted as
     outside the selection.
  C2 Scoreable: group primary, and the text occurs in the block's linear walk (otherwise
     unscoreable, string-not-in-block). A partial-group row is unscoreable (partial-group).
  C3 Hit: the observed text equals the selected text. Otherwise a miss.
  C4 Negative controls, on the same scoreable rows:
     index_plus_1 and index_minus_1: the table entry at index+1 or index-1 reaches the observed text
     (out of range is a miss); constant_text: the observed text equals one constant text, the most
     frequent selected text over all selected values (ties: smallest text). The constant is chosen
     from the selection alone, never from the observed text.
  C5 Verdict (thresholds fixed here):
     supported: scoreable >= 5, hits >= 90 % of scoreable, >= 5 distinct values over >= 2 blocks,
                and every control <= 30 %.
     contradicted: scoreable >= 5 and hits <= 30 %.
     inconclusive: otherwise, including zero scoreable.
  C6 Held-out: selected values with no observed triple in any group are counted, not scored.

RULE D (design events; optional, pre-registered here, name D-v1)
  D1 Only selected values with NO observed triple in any group get an event (held-out only). A value
     with observed text is never given a second text.
  D2 ECL2/20 value 128 is skipped (the slice area-entry rule, por_slice_build.SLICE_AREA_ENTRY_VALUES).
  D3 Each cell of the value in the paired GEO block (PoR (x, y); FRUA (col = y, row = x)) receives at
     most one message event, written with por_observed_events.write_cell_event, and only when the cell
     has no event hook (cell_special == 0) and is not reserved by por_newphlan_events.reserved_cells
     (area 11 only). Walls, zone and flag bits are kept. An event slot or string slot that runs out
     skips that cell.
  D4 The text is fitted by por_text_event.fit_text(allow_truncate=False). A text that does not fit
     skips the value.
  D5 Every event record is labelled hypothesis. The pairing ECL n/id with GEO n/id is a hypothesis.
     The input design folder is never written. The output is a new folder under data/.

NOT BLIND. The observed triples existed before this rule (see docs/por-static-text-events.md). The
selection does not read them, and no variant of S or C was run after scoring.

Usage:
    python tools/por_static_text_events.py select --install "PATH/TO/POOLRAD" \
        --predictions data/work/por-ecl-cell-flow/predictions.json -o data/work/por-static-text-events
    python tools/por_static_text_events.py score --install "PATH/TO/POOLRAD" --observed-dir data/work \
        --predictions data/work/por-ecl-cell-flow/predictions.json \
        --selection data/work/por-static-text-events/selection.json -o data/work/por-static-text-events
    python tools/por_static_text_events.py design --install "PATH/TO/POOLRAD" --observed-dir data/work \
        --predictions data/work/por-ecl-cell-flow/predictions.json \
        --selection data/work/por-static-text-events/selection.json \
        --design data/work/por-slice/run-corrected-sets/final/PORSLICE.DSN \
        --out data/work/por-static-text-events/design
    (or set OPENUA_POR_INSTALL; a folder that holds a POOLRAD subfolder is accepted).

Outputs (git-ignored, under data/): selection.json, selection.sha256, selection.md (select);
score.json, score.md (score); design-events.json, design-events.md and a copy of the design folder
(design). Sorted keys, no timestamps, no absolute paths. Hypotheses only: playable: false.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter, deque
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import geo as G  # noqa: E402
import por_ecl as pe  # noqa: E402
import por_ecl_cell_dispatch as cd  # noqa: E402
import por_ecl_cell_flow as pcf  # noqa: E402
import por_game_module as pgm  # noqa: E402
import por_map as pm  # noqa: E402
import por_observed_events as oe  # noqa: E402
import por_text_event as pte  # noqa: E402


TOOL = "tools/por_static_text_events.py"
SCHEMA = "openua.por-static-text-events"
VERSION = 1
RULE_S = "S-v1"
RULE_C = "C-v1"
RULE_D = "D-v1"
REPO_ROOT = pe.REPO_ROOT
DATA_DIR = pe.DATA_DIR
ENV_INSTALL = "OPENUA_POR_INSTALL"
POOLRAD_SUBFOLDER = "POOLRAD"
DEFAULT_OBSERVED = DATA_DIR / "work"
SELECTION = "selection.json"
SELECTION_SIDECAR = "selection.sha256"
SELECTION_MD = "selection.md"
SCORE_JSON = "score.json"
SCORE_MD = "score.md"
DESIGN_JSON = "design-events.json"
DESIGN_MD = "design-events.md"
SELECT_OWN = frozenset({SELECTION, SELECTION_SIDECAR, SELECTION_MD})
SCORE_OWN = frozenset({SCORE_JSON, SCORE_MD})
PRIMARY = pcf.PRIMARY
PRIMARY_GROUP = "primary"
CONTROL_NAMES = ("index_plus_1", "index_minus_1", "constant_text")
MIN_SCOREABLE = 5
MIN_VALUES = 5
MIN_BLOCKS = 2
THRESH_HIT = 0.9
THRESH_CONTROL = 0.3
THRESH_CONTRADICT = 0.3
ENTRY_AREA_BLOCK = "ECL2/20"

TEXT_ONLY_OPS = frozenset({
    pcf.OP_EXIT, pcf.OP_GOTO, pcf.OP_GOSUB, pcf.OP_RETURN, pcf.OP_COMPARE,
    pcf.OP_PRINT, pcf.OP_PRINTCLEAR, pcf.OP_ON_GOTO, pcf.OP_ON_GOSUB,
}) | pcf.IF_OPS

# Exclusion categories of rule S3 (the opcode numbers come from tools/por_ecl.py OPCODES).
EXCLUDED_CATEGORIES = (
    ("combat", frozenset({0x0B, 0x0C, 0x0D, 0x1C, 0x22, 0x23, 0x24, 0x2E})),
    ("menu", frozenset({0x15, 0x29, 0x2B, 0x2C})),
    ("input", frozenset({0x0F, 0x10})),
    ("random", frozenset({0x08})),
    ("area-load", frozenset({0x20, 0x21, 0x37})),
    ("flag-write", frozenset({0x04, 0x05, 0x06, 0x07, 0x09, 0x2F, 0x30})),
)


class ToolError(Exception):
    """A named refusal (exit 2, nothing written)."""


# --------------------------------------------------------------------------
# Rule S: the handler walk and the selection
# --------------------------------------------------------------------------

def _key_order(key: str) -> tuple:
    return (int(key[3:].split("/")[0]), int(key.split("/")[1]))


def _op_reason(op: int) -> str:
    mnem = pe.OPCODES[op][0] if op in pe.OPCODES else "UNKNOWN"
    cat = next((name for name, ops in EXCLUDED_CATEGORIES if op in ops), "unverified-op")
    return "%s:%s(0x%02X)" % (cat, mnem, op)


def _walk(prog: pcf.Prog, entry: int) -> dict:
    """Rule S2: every arm and every ON entry, RETURN by the stack model. The same traversal as
    por_ecl_cell_flow.walk_texts, plus the reached opcodes."""
    seen: set = set()
    reached: dict = {}
    texts: list = []
    frontier = 0
    bad_print = 0
    cap = False
    q = deque([(entry, ())])
    while q:
        if len(seen) >= pcf.MAX_WALK:
            cap = True
            break
        pc, st = q.popleft()
        if (pc, st) in seen:
            continue
        seen.add((pc, st))
        if pc is None or pc not in prog.dec:
            frontier += 1
            continue
        ins = prog.dec[pc]
        op = ins.op
        reached[pc] = op
        nxt = ins.nxt if ins.nxt < len(prog.block) else None
        if op in pcf.PRINT_OPS:
            t = pcf._string_text(prog, ins.ops[0]) if ins.ops else None
            if t is None:
                bad_print += 1
            elif t not in texts:
                texts.append(t)
        if op in (pcf.OP_EXIT, pcf.OP_NEWECL):
            continue
        if op == pcf.OP_RETURN:
            if st and st[-1] is not None:
                q.append((st[-1], st[:-1]))
            continue
        if op == pcf.OP_GOTO:
            t = pcf._tgt_quiet(prog, ins.ops[0])
            if t is None:
                frontier += 1
            else:
                q.append((t, st))
            continue
        if op == pcf.OP_GOSUB:
            t = pcf._tgt_quiet(prog, ins.ops[0])
            if t is None or len(st) >= pcf.MAX_STACK:
                frontier += 1
            else:
                q.append((t, st + (nxt,)))
            continue
        if op in pcf.ON_OPS:
            for e in ins.cnt:
                t = pcf._tgt_quiet(prog, e)
                if t is None:
                    frontier += 1
                elif op == pcf.OP_ON_GOSUB and len(st) >= pcf.MAX_STACK:
                    frontier += 1
                else:
                    q.append((t, st + (nxt,) if op == pcf.OP_ON_GOSUB else st))
            continue
        if op in pcf.IF_OPS:
            arms = (nxt, (nxt + prog.dec[nxt].length) if (nxt is not None and nxt in prog.dec) else None)
            for arm in arms:
                if arm is None:
                    frontier += 1
                else:
                    q.append((arm, st))
            continue
        if nxt is None:
            frontier += 1
        else:
            q.append((nxt, st))
    return {"texts": texts, "ops": Counter(reached.values()), "frontier": frontier,
            "bad_print": bad_print, "cap": cap, "states": len(seen), "instructions": len(reached)}


def classify_handler(prog: pcf.Prog, entry: int) -> dict:
    """Rule S2 to S5 for one handler entry. Returns selected, the reasons (empty when selected),
    the reached texts, and the reached opcodes."""
    w = _walk(prog, entry)
    reasons: list = []
    if w["frontier"] or w["cap"]:
        reasons.append("walk-incomplete")
    for op in sorted(w["ops"]):
        if op not in TEXT_ONLY_OPS:
            reasons.append(_op_reason(op))
    if w["bad_print"]:
        reasons.append("print-not-literal")
    n = len(w["texts"])
    if n == 0:
        reasons.append("no-text")
    elif n > 1:
        reasons.append("multiple-texts")
    return {"selected": not reasons, "reasons": reasons, "texts": list(w["texts"]), "ops": w["ops"],
            "frontier": w["frontier"], "cap": w["cap"], "states": w["states"],
            "instructions": w["instructions"]}


def _ops_json(ops: Counter) -> dict:
    return {"0x%02X" % op: n for op, n in sorted(ops.items())}


def build_selection(pred: dict, blocks: dict) -> dict:
    """Rule S over every DISPATCH value the Stage A prediction names (PRIMARY variant).
    `blocks` maps ECL keys to {"dax", "block"} (from por_ecl_cell_flow.load_ecl)."""
    pvb = pred["variants"][PRIMARY]["blocks"]
    rows: list = []
    not_dispatch: Counter = Counter()
    progs: dict = {}
    checked = 0
    for key in sorted(pvb, key=_key_order):
        vb = pvb[key]
        values = vb.get("values") or {}
        if not values:
            continue
        if key not in blocks:
            raise ToolError("predicted block %s is not in the install" % key)
        if key not in progs:
            progs[key] = pcf.Prog(blocks[key]["block"])
        prog = progs[key]
        tables = vb.get("tables") or {}
        for vs in sorted(values, key=int):
            val = values[vs]
            v = int(vs)
            if val["kind"] != "dispatch":
                not_dispatch[val["kind"]] += 1
                continue
            table = tables.get(val["on"])
            ents = table["entries"] if table else []
            idx = val["index"]
            ent = ents[idx] if 0 <= idx < len(ents) else None
            base = {"block": key, "value": v, "index": idx, "on": val["on"], "dax": blocks[key]["dax"]}
            if ent is None or ent.get("offset") is None:
                rows.append(dict(base, entry=None, selected=False, reason="entry-not-decoded",
                                 reasons=["entry-not-decoded"], texts=[], ops={}, states=0,
                                 instructions=0))
                continue
            cls = classify_handler(prog, int(ent["offset"], 16))
            checked += 1
            if set(cls["texts"]) != set(ent["texts"]):
                raise ToolError("walk disagrees with Stage A at %s value %d (entry %s); refused"
                                % (key, v, ent["offset"]))
            row = dict(base, entry=ent["offset"], selected=cls["selected"],
                       reason=(cls["reasons"][0] if cls["reasons"] else None),
                       reasons=cls["reasons"], texts=cls["texts"], ops=_ops_json(cls["ops"]),
                       states=cls["states"], instructions=cls["instructions"])
            rows.append(row)
    selected = []
    for r in rows:
        if not r["selected"]:
            continue
        selected.append({"block": r["block"], "value": r["value"], "index": r["index"], "on": r["on"],
                         "entry": r["entry"], "text": r["texts"][0], "dax": r["dax"],
                         "geo": pred["blocks"].get(r["block"], {}).get("pair_geo"),
                         "states": r["states"], "instructions": r["instructions"]})
    return {"rows": rows, "selected": selected, "not_dispatch": dict(sorted(not_dispatch.items())),
            "agree": {"checked": checked, "mismatch": 0}}


def _category(reason: str) -> str:
    return reason.split(":", 1)[0]


def selection_summary(sel: dict) -> dict:
    rows = sel["rows"]
    excluded = Counter(_category(r["reason"]) for r in rows if not r["selected"])
    per_block: dict = {}
    for r in rows:
        b = per_block.setdefault(r["block"], {"dispatch": 0, "selected": 0})
        b["dispatch"] += 1
        b["selected"] += 1 if r["selected"] else 0
    return {"dispatch_values": len(rows), "selected_values": len(sel["selected"]),
            "excluded_by_category": dict(sorted(excluded.items())),
            "not_dispatch": sel["not_dispatch"], "stage_a_agreement": sel["agree"],
            "per_block": dict(sorted(per_block.items(), key=lambda kv: _key_order(kv[0])))}


# --------------------------------------------------------------------------
# Files, install, refusals
# --------------------------------------------------------------------------

def _dump(obj) -> str:
    return json.dumps(obj, indent=2, sort_keys=True) + "\n"


def _install_arg(text: Optional[str]) -> Path:
    text = text or os.environ.get(ENV_INSTALL)
    if not text:
        raise ToolError("give --install or set %s" % ENV_INSTALL)
    p = Path(text)
    if (p / POOLRAD_SUBFOLDER).is_dir():
        p = p / POOLRAD_SUBFOLDER
    if not p.is_dir():
        raise ToolError("install folder not found")
    return p


def validate_out(install: Path, out: Path, own: frozenset) -> Path:
    """Outputs are under data/ (git-ignored), never inside the install, and a folder that already
    holds a file this tool did not write is refused."""
    dst = Path(out).resolve()
    data = DATA_DIR.resolve()
    if dst == data or not dst.is_relative_to(data):
        raise ToolError("output folder must lie under data/ (git-ignored); refused")
    inst = Path(install).resolve()
    if dst == inst or dst.is_relative_to(inst):
        raise ToolError("output folder must not be inside the install folder")
    if dst.exists():
        if not dst.is_dir():
            raise ToolError("output path exists and is not a folder")
        foreign = sorted(p.name for p in dst.iterdir() if p.name not in own)
        if foreign:
            raise ToolError("output folder holds files this tool did not write: %s" % ", ".join(foreign))
    return dst


def validate_design_out(design: Path, install: Path, out: Path) -> Path:
    """The design copy goes to a NEW folder under data/, outside the design and the install."""
    dst = Path(out).resolve()
    data = DATA_DIR.resolve()
    if dst == data or not dst.is_relative_to(data):
        raise ToolError("--out must lie under data/ (git-ignored); refused")
    d = Path(design).resolve()
    inst = Path(install).resolve()
    if dst == d or dst.is_relative_to(d) or d.is_relative_to(dst):
        raise ToolError("--out must not overlap the design folder")
    if dst == inst or dst.is_relative_to(inst):
        raise ToolError("--out must not be inside the install folder")
    if dst.exists():
        if not dst.is_dir():
            raise ToolError("--out exists and is not a folder")
        if any(dst.iterdir()):
            raise ToolError("--out is not empty; choose a new folder")
    return dst


def check_install(install: Path, pred: dict) -> dict:
    now = pcf.install_hashes(install)
    rec = pred["input_sha256"]
    for name, h in list(rec["ecl"].items()) + list(rec["geo"].items()):
        if now.get(name) != h:
            raise ToolError("install file %s changed since predict ran; refused" % name)
    return now


def _check_pred(pred: dict) -> None:
    if pred.get("playable") is not False:
        raise ToolError("predictions file does not carry playable: false")
    if PRIMARY not in pred.get("variants", {}):
        raise ToolError("predictions file has no %s variant" % PRIMARY)


def _load_selection(path: Path, expected: Optional[str], pred_sha: str) -> tuple:
    if not path.is_file():
        raise ToolError("selection file missing: %s" % path)
    raw = path.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if expected is None:
        side = path.with_name(SELECTION_SIDECAR)
        if not side.is_file():
            raise ToolError("no recorded hash: give --expected-selection-sha256 or keep %s" % SELECTION_SIDECAR)
        expected = side.read_text(encoding="utf-8").split()[0]
    if got != expected:
        raise ToolError("selection.json hash %s differs from the recorded %s; refused" % (got, expected))
    sel = json.loads(raw.decode("utf-8"))
    if sel.get("schema") != SCHEMA + ".selection":
        raise ToolError("not a static-text selection file")
    if sel.get("playable") is not False:
        raise ToolError("selection file does not carry playable: false")
    if sel.get("predictions_sha256") != pred_sha:
        raise ToolError("selection was made from other predictions; refused")
    return sel, got


def _load_predictions(path: Path, expected: Optional[str]) -> tuple:
    pred, got = pcf._load_predictions(path, expected)
    _check_pred(pred)
    return pred, got


def _write(folder: Path, name: str, text: str) -> None:
    (folder / name).write_text(text, encoding="utf-8", newline="\n")


def _sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------
# select
# --------------------------------------------------------------------------

def selection_doc(pred: dict, pred_sha: str, now: dict, sel: dict) -> dict:
    return {
        "schema": SCHEMA + ".selection", "version": VERSION, "tool": TOOL, "rule": RULE_S,
        "status": "hypothesis-static", "playable": False, "accepted": False, "runtime_verified": False,
        "predictions_sha256": pred_sha, "primary_variant": PRIMARY, "install_sha256": now,
        "summary": selection_summary(sel),
        "selected": sel["selected"],
        "rows": sel["rows"],
    }


def render_selection_md(doc: dict) -> str:
    s = doc["summary"]
    lines = [
        "# Pool of Radiance static text selection (T12.25, rule %s)" % RULE_S, "",
        "Status: hypothesis-static. `playable: false`. Selection reads ECL structure and the Stage A prediction only.",
        "",
        "- DISPATCH values examined: %d" % s["dispatch_values"],
        "- Selected (one reached string, text-only, complete walk): %d" % s["selected_values"],
        "- Excluded by category: %s" % (", ".join("%s %d" % kv for kv in s["excluded_by_category"].items()) or "none"),
        "- Not dispatch (kind counts): %s" % (", ".join("%s %d" % kv for kv in s["not_dispatch"].items()) or "none"),
        "- Stage A agreement: %d checked, %d mismatch" % (s["stage_a_agreement"]["checked"],
                                                          s["stage_a_agreement"]["mismatch"]),
        "", "| block | value | index | entry | paired GEO | text |", "| --- | ---: | ---: | --- | --- | --- |",
    ]
    for r in doc["selected"]:
        lines.append("| %s | %d | %d | %s | %s | %s |" % (
            r["block"], r["value"], r["index"], r["entry"], r["geo"] or "-", r["text"].replace("|", "\\|")))
    return "\n".join(lines) + "\n"


def run_select(install: Path, pred_path: Path, expected: Optional[str], out: Path) -> dict:
    dst = validate_out(install, out, SELECT_OWN)
    pred, pred_sha = _load_predictions(pred_path, expected)
    now = check_install(install, pred)
    blocks, _ = pcf.load_ecl(install)
    sel = build_selection(pred, blocks)
    doc = selection_doc(pred, pred_sha, now, sel)
    text = _dump(doc)
    dst.mkdir(parents=True, exist_ok=True)
    _write(dst, SELECTION, text)
    _write(dst, SELECTION_SIDECAR, "%s  %s\n" % (_sha_text(text), SELECTION))
    _write(dst, SELECTION_MD, render_selection_md(doc))
    return {"sha256": _sha_text(text), "doc": doc, "dir": dst}


# --------------------------------------------------------------------------
# score (rule C)
# --------------------------------------------------------------------------

def _entry_texts(pred: dict, block: str, on: str, index: int) -> Optional[list]:
    tables = pred["variants"][PRIMARY]["blocks"][block].get("tables") or {}
    t = tables.get(on)
    if t is None:
        return None
    entries = t["entries"]
    if 0 <= index < len(entries):
        return entries[index]["texts"]
    return None


def verdict_of_rows(rows: list) -> dict:
    sc = [r for r in rows if r["status"] == "scoreable"]
    n = len(sc)
    hits = sum(1 for r in sc if r["hit"])
    vals = {(r["block"], r["value"]) for r in sc}
    blocks = {r["block"] for r in sc}
    ctrl = {}
    for name in CONTROL_NAMES:
        h = sum(1 for r in sc if r["controls"][name])
        ctrl[name] = {"hits": h, "scoreable": n, "fraction": round(h / n, 4) if n else None}
    ctrl_ok = all(c["fraction"] is not None and c["fraction"] <= THRESH_CONTROL for c in ctrl.values())
    label = "inconclusive"
    if n >= MIN_SCOREABLE and hits / n >= THRESH_HIT and len(vals) >= MIN_VALUES \
            and len(blocks) >= MIN_BLOCKS and ctrl_ok:
        label = "supported"
    elif n >= MIN_SCOREABLE and hits / n <= THRESH_CONTRADICT:
        label = "contradicted"
    return {"verdict": label, "hits": hits, "scoreable": n,
            "fraction": round(hits / n, 4) if n else None,
            "distinct_values": len(vals), "blocks": sorted(blocks), "controls": ctrl}


def score_selection(pred: dict, sel: dict, triples: list, in_block: dict) -> dict:
    """Rule C. `triples` are rows of cell_dispatch.build_triples with an "id"; `in_block` maps the id
    to whether the text occurs in the block's linear walk."""
    sel_by_key = {(s["block"], s["value"]): s for s in sel["selected"]}
    observed_keys = {(t["block"], t["value"]) for t in triples}
    counts = Counter(s["text"] for s in sel["selected"])
    constant = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] if counts else None
    rows: list = []
    outside = 0
    for tr in triples:
        s = sel_by_key.get((tr["block"], tr["value"]))
        if s is None:
            outside += 1
            continue
        base = {"id": tr["id"], "group": tr["group"], "block": tr["block"], "value": tr["value"],
                "observed_text": tr["text"], "selected_text": s["text"], "index": s["index"], "on": s["on"]}
        if tr["group"] != PRIMARY_GROUP:
            rows.append(dict(base, status="unscoreable", reason="partial-group", hit=False, controls=None))
            continue
        if not in_block.get(tr["id"], False):
            rows.append(dict(base, status="unscoreable", reason="string-not-in-block", hit=False, controls=None))
            continue
        controls = {}
        for name, idx in (("index_plus_1", s["index"] + 1), ("index_minus_1", s["index"] - 1)):
            t = _entry_texts(pred, s["block"], s["on"], idx)
            controls[name] = bool(t is not None and tr["text"] in t)
        controls["constant_text"] = bool(constant is not None and tr["text"] == constant)
        rows.append(dict(base, status="scoreable", reason=None, hit=(tr["text"] == s["text"]), controls=controls))
    held = sorted(k for k in sel_by_key if k not in observed_keys)
    observed_selected = len(sel_by_key) - len(held)
    return {
        "rows": rows,
        "verdict": verdict_of_rows(rows),
        "constant_text_basis": "most frequent selected text (selection only)",
        "counts": {
            "selected_values": len(sel_by_key), "observed_selected_values": observed_selected,
            "held_out_values": len(held), "triples_total": len(triples), "triples_outside_selection": outside,
            "triples_on_selection": len(rows),
            "scoreable": sum(1 for r in rows if r["status"] == "scoreable"),
            "unscoreable": sum(1 for r in rows if r["status"] == "unscoreable"),
            "unscoreable_by_reason": dict(sorted(Counter(r["reason"] for r in rows if r["status"] == "unscoreable").items())),
        },
        "held_out": [{"block": b, "value": v, "entry": sel_by_key[(b, v)]["entry"],
                      "index": sel_by_key[(b, v)]["index"]} for b, v in held],
    }


def run_score(install: Path, observed_dir: Path, pred_path: Path, pred_expected: Optional[str],
              sel_path: Path, sel_expected: Optional[str], out: Path) -> dict:
    dst = validate_out(install, out, SCORE_OWN)
    pred, pred_sha = _load_predictions(pred_path, pred_expected)
    sel, sel_sha = _load_selection(sel_path, sel_expected, pred_sha)
    now = check_install(install, pred)
    if sel.get("install_sha256") != now:
        raise ToolError("install changed since select ran; refused")
    blocks, _, _, _ = cd.load_install(install)
    triples, excluded, src_hashes = cd.build_triples(observed_dir, blocks)
    in_block: dict = {}
    for i, tr in enumerate(triples, 1):
        tr["id"] = "T%03d" % i
        blk = tr["block"]
        ok = blk in blocks and (tr.get("evidence") == "piece" or tr["text"] in blocks[blk]["prog"].all_strings())
        in_block[tr["id"]] = bool(ok)
    res = score_selection(pred, sel, triples, in_block)
    doc = {
        "schema": SCHEMA + ".score", "version": VERSION, "tool": TOOL, "rule": "%s,%s" % (RULE_S, RULE_C),
        "status": "hypothesis-static", "playable": False, "accepted": False, "runtime_verified": False,
        "predictions_sha256": pred_sha, "selection_sha256": sel_sha, "observed_sha256": src_hashes,
        "verdict": res["verdict"], "counts": res["counts"],
        "constant_text_basis": res["constant_text_basis"],
        "triples": res["rows"],
        "excluded": sorted(excluded, key=lambda x: (x["block"], x["value"], x["text"] or "")),
        "held_out": res["held_out"],
        "not_established": [
            "that the selected handler text is the text the game shows on that cell (static only)",
            "the ECL n/id to GEO n/id pairing, the index base and out-of-range fall-through (as in the cell-flow check)",
            "that any cell reaches the handler at run time, or any playability",
        ],
    }
    dst.mkdir(parents=True, exist_ok=True)
    _write(dst, SCORE_JSON, _dump(doc))
    _write(dst, SCORE_MD, render_score_md(doc))
    return doc


def render_score_md(doc: dict) -> str:
    v = doc["verdict"]
    c = doc["counts"]
    lines = [
        "# Pool of Radiance static text events: score (T12.25, rule %s/%s)" % (RULE_S, RULE_C), "",
        "Status: hypothesis-static. `playable: false`. Verdict (pre-registered C5): **%s**" % v["verdict"], "",
        "| measure | value |", "| --- | ---: |",
        "| selected values | %d |" % c["selected_values"],
        "| selected values with observed text | %d |" % c["observed_selected_values"],
        "| held-out selected values | %d |" % c["held_out_values"],
        "| observed triples on the selection | %d |" % c["triples_on_selection"],
        "| scoreable | %d |" % v["scoreable"],
        "| hits | %d |" % v["hits"],
        "| misses | %d |" % (v["scoreable"] - v["hits"]),
        "| unscoreable | %d |" % c["unscoreable"],
        "| distinct values (scoreable) | %d |" % v["distinct_values"],
        "| blocks (scoreable) | %s |" % (", ".join(v["blocks"]) or "none"),
    ]
    for name in CONTROL_NAMES:
        ctrl = v["controls"][name]
        lines.append("| control %s | %d of %d |" % (name, ctrl["hits"], ctrl["scoreable"]))
    lines += ["", "Unscoreable by reason: %s" % (", ".join("%s %d" % kv for kv in c["unscoreable_by_reason"].items())
                                                 or "none"),
              "Triples outside the selection (not scored): %d" % c["triples_outside_selection"],
              "", "Constant text basis: %s." % doc["constant_text_basis"]]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# design (rule D)
# --------------------------------------------------------------------------

def _geo_name(area: int) -> str:
    return "GEO%03d.DAT" % area


def _reserved_for(area: int, base: G.Geo) -> dict:
    """Rule D3: the newphlan reservation (transitions and hooks) applies to area 11 only."""
    import por_newphlan_events as pne  # lazy: heavy import, only the design step needs it
    if area == pne.FRUA_AREA:
        return pne.reserved_cells(base)
    return {}


def design_plan(pred: dict, sel: dict, observed_keys: set) -> tuple:
    """Rule D1, D2, D4: the (area, cells, text) items, and the skipped values (with reasons)."""
    import por_slice_build as psb  # lazy: the slice's own area-entry list (rule D2)
    entry_values = set(psb.SLICE_AREA_ENTRY_VALUES)
    plan: list = []
    skipped: list = []
    for s in sel["selected"]:
        blk, v = s["block"], s["value"]
        base = {"block": blk, "value": v, "text": s["text"], "cell": None}
        if (blk, v) in observed_keys:
            skipped.append(dict(base, reason="observed text exists for this value (held-out only)"))
            continue
        if blk == ENTRY_AREA_BLOCK and v in entry_values:
            skipped.append(dict(base, reason="area-entry value (slice rule: no per-cell hook)"))
            continue
        geo_key = pred["blocks"].get(blk, {}).get("pair_geo")
        if not geo_key:
            skipped.append(dict(base, reason="no paired GEO block"))
            continue
        g, b = (int(p) for p in geo_key[3:].split("/"))
        area = next((a for gg, bb, a in pgm.MODULE_TABLE if (gg, bb) == (g, b)), None)
        if area is None:
            skipped.append(dict(base, reason="paired block has no design area"))
            continue
        cells = pred["geo"].get(geo_key, {}).get("cells", {}).get(str(v))
        if not cells:
            skipped.append(dict(base, reason="value has no cells in the paired GEO block"))
            continue
        try:
            fitted, transforms = pte.fit_text(s["text"], allow_truncate=False)
        except pte.Refusal as exc:
            skipped.append(dict(base, reason="text does not fit the FRUA string rules: %s" % exc))
            continue
        plan.append({"area": area, "block": blk, "value": v, "geo": geo_key, "text": fitted,
                     "transforms": transforms, "cells": [[int(x), int(y)] for x, y in sorted(cells)]})
    return plan, skipped


def _check(cid: str, ok: bool, detail: str) -> dict:
    return {"id": cid, "status": "pass" if ok else "fail", "detail": detail}


def _area_checks(name: str, old: bytes, new: bytes, placed: dict, used: set, events: list) -> list:
    go = G.Geo.parse(old)
    gn = G.Geo.parse(new)
    out = [_check("%s-round-trip" % name, gn.build() == new, "Geo.parse then build() reproduces the file"),
           _check("%s-header-unchanged" % name, bytes(go.hdr) == bytes(gn.hdr), "HDR is unchanged")]
    cells_ok = True
    for col in range(go.width):
        for row in range(go.height):
            a = go.cell(col, row)
            b = gn.cell(col, row)
            if (col, row) in placed:
                if a[0:4] != b[0:4] or a[5] != b[5] or a[4] != 0 or b[4] != placed[(col, row)]:
                    cells_ok = False
            elif a != b:
                cells_ok = False
    out.append(_check("%s-walls-zone-flags-kept" % name, cells_ok,
                      "only the byte-4 hook of each placed cell changed; walls, zone and flags kept"))
    old_ev_ok = all(go.event(i) == gn.event(i) for i in range(G.MAX_EVENTS) if any(go.event(i)))
    out.append(_check("%s-observed-events-unchanged" % name, old_ev_ok,
                      "every event that held bytes before holds the same bytes"))
    ev_ok = all(gn.message(e["event_index"])["lines"] == [e["string_index"] + 1] for e in events)
    out.append(_check("%s-new-events-are-messages" % name, ev_ok,
                      "each new event is a Message event with its one text id"))
    so = go.strg_read()
    sn = gn.strg_read()
    str_ok = all(so[i] == sn[i] for i in range(len(so)) if i not in used) and \
        all(sn[e["string_index"]] == e["text"] for e in events)
    out.append(_check("%s-strings-kept" % name, str_ok,
                      "untouched string slots keep their text; each placed text is in its slot"))
    return out


def apply_design(design: Path, out: Path, install: Path, plan: list, skipped: list,
                 reserved_for=_reserved_for) -> dict:
    """Writes a COPY of `design` under `out` with one hypothesis message event per placed cell."""
    design = Path(design)
    if not design.is_dir():
        raise ToolError("--design is not a folder")
    root = validate_design_out(design, install, out)
    dst = root / design.name
    if dst.exists():
        raise ToolError("design copy already exists; refused")
    skipped = list(skipped)
    events: list = []
    new_bytes: dict = {}
    checks: list = []
    for area in sorted({p["area"] for p in plan}):
        name = _geo_name(area)
        items = [p for p in plan if p["area"] == area]
        path = design / name
        if not path.is_file():
            for it in items:
                skipped.append({"block": it["block"], "value": it["value"], "text": it["text"],
                                "cell": None, "reason": "design has no %s" % name})
            continue
        raw = path.read_bytes()
        cur = raw
        base = G.Geo.parse(raw)
        reserved = reserved_for(area, base)
        placed: dict = {}
        used: set = set()
        area_events: list = []
        for it in items:
            for x, y in it["cells"]:
                col, row = y, x
                g = G.Geo.parse(cur)
                reason = None
                if (x, y) in reserved:
                    reason = "reserved: %s" % reserved[(x, y)]
                elif not (0 <= col < g.width and 0 <= row < g.height):
                    reason = "cell outside the area grid"
                elif g.cell_special(col, row):
                    reason = "cell already has an event hook (event %d)" % (g.cell_special(col, row) - 1)
                if reason:
                    skipped.append({"block": it["block"], "value": it["value"], "text": it["text"],
                                    "cell": [x, y], "reason": reason})
                    continue
                strings = g.strg_read()
                hint = next((i for i, s in enumerate(strings) if s == it["text"]), None)
                try:
                    cur, ev, s_idx = oe.write_cell_event(cur, it["text"], (x, y), hint)
                except G.GeoError as exc:
                    skipped.append({"block": it["block"], "value": it["value"], "text": it["text"],
                                    "cell": [x, y], "reason": "geo limit: %s" % exc})
                    continue
                placed[(col, row)] = ev + 1
                used.add(s_idx)
                rec = {"area": area, "geo_file": name, "event_index": ev, "string_index": s_idx,
                       "text_id": s_idx + 1, "block": it["block"], "value": it["value"],
                       "text": it["text"], "por_cell": [x, y], "frua_cell": [col, row],
                       "label": "hypothesis", "playable": False}
                area_events.append(rec)
        if placed:
            new_bytes[name] = cur
            checks += _area_checks(name, raw, cur, placed, used, area_events)
        events += area_events
    root.mkdir(parents=True, exist_ok=True)
    dst.mkdir(parents=True, exist_ok=False)
    for f in sorted(design.iterdir()):
        if not f.is_file():
            continue
        data = new_bytes.get(f.name, f.read_bytes())
        (dst / f.name).write_bytes(data)
        back = (dst / f.name).read_bytes()
        if f.name in new_bytes:
            checks.append(_check("%s-readback" % f.name, back == data, "read back from the copy equals the built bytes"))
        else:
            checks.append(_check("%s-copied-identical" % f.name, back == f.read_bytes(),
                                 "file other than a changed GEO is byte-identical to the source"))
    doc = {
        "schema": SCHEMA + ".design", "version": VERSION, "tool": TOOL, "rule": RULE_D,
        "status": "hypothesis-static", "playable": False, "label": "hypothesis",
        "verdict": "pass" if all(c["status"] == "pass" for c in checks) else "fail",
        "design": {"folder": design.name, "copy": dst.name, "changed_files": sorted(new_bytes)},
        "events": events,
        "events_by_area": dict(sorted(Counter(e["geo_file"] for e in events).items())),
        "skipped": skipped,
        "skipped_by_reason": dict(sorted(Counter(_category_design(s["reason"]) for s in skipped).items())),
        "checks": checks,
        "not_established": [
            "that the handler text is what the game shows on the cell (static; not observed)",
            "that the ECL n/id to GEO n/id pairing holds",
            "that any event fires, or any playability",
        ],
    }
    _write(root, DESIGN_JSON, _dump(doc))
    _write(root, DESIGN_MD, render_design_md(doc))
    return doc


def _category_design(reason: str) -> str:
    if reason.startswith("reserved:"):
        return "reserved"
    if reason.startswith("cell already has"):
        return "cell-already-hooked"
    return reason.split(" (")[0]


def render_design_md(doc: dict) -> str:
    lines = [
        "# Pool of Radiance static text events: design copy (T12.25, rule %s)" % RULE_D, "",
        "Status: hypothesis-static. `playable: false`. Label: hypothesis. Verdict of the copy checks: **%s**"
        % doc["verdict"], "",
        "- Events written: %d (%s)" % (len(doc["events"]), ", ".join("%s %d" % kv for kv in doc["events_by_area"].items()) or "none"),
        "- Skipped rows: %d (%s)" % (len(doc["skipped"]), ", ".join("%s %d" % kv for kv in doc["skipped_by_reason"].items()) or "none"),
        "", "| area | block | value | cell (PoR x,y) | event | text id | text |",
        "| --- | --- | ---: | --- | ---: | ---: | --- |",
    ]
    for e in doc["events"]:
        lines.append("| %s | %s | %d | %s | %d | %d | %s |" % (
            e["geo_file"], e["block"], e["value"], e["por_cell"], e["event_index"], e["text_id"],
            e["text"].replace("|", "\\|")))
    lines += ["", "Checks: " + ", ".join("%s %s" % (c["id"], c["status"]) for c in doc["checks"])]
    return "\n".join(lines) + "\n"


def run_design(install: Path, observed_dir: Path, pred_path: Path, pred_expected: Optional[str],
               sel_path: Path, sel_expected: Optional[str], design: Path, out: Path) -> dict:
    pred, pred_sha = _load_predictions(pred_path, pred_expected)
    sel, _ = _load_selection(sel_path, sel_expected, pred_sha)
    now = check_install(install, pred)
    if sel.get("install_sha256") != now:
        raise ToolError("install changed since select ran; refused")
    blocks, _, _, _ = cd.load_install(install)
    triples, _, _ = cd.build_triples(observed_dir, blocks)
    observed_keys = {(t["block"], t["value"]) for t in triples}
    plan, skipped = design_plan(pred, sel, observed_keys)
    return apply_design(design, out, install, plan, skipped)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance static text events (T12.25; playable: false)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select", help="rule S: select values from ECL structure and the Stage A prediction")
    s.add_argument("--install")
    s.add_argument("--predictions", required=True)
    s.add_argument("--expected-sha256", default=None)
    s.add_argument("-o", "--out", required=True)
    c = sub.add_parser("score", help="rule C: score the selection against the observed triples")
    c.add_argument("--install")
    c.add_argument("--observed-dir", default=str(DEFAULT_OBSERVED))
    c.add_argument("--predictions", required=True)
    c.add_argument("--expected-sha256", default=None)
    c.add_argument("--selection", required=True)
    c.add_argument("--expected-selection-sha256", default=None)
    c.add_argument("-o", "--out", required=True)
    d = sub.add_parser("design", help="rule D: a COPY of a design with hypothesis message events")
    d.add_argument("--install")
    d.add_argument("--observed-dir", default=str(DEFAULT_OBSERVED))
    d.add_argument("--predictions", required=True)
    d.add_argument("--expected-sha256", default=None)
    d.add_argument("--selection", required=True)
    d.add_argument("--expected-selection-sha256", default=None)
    d.add_argument("--design", required=True)
    d.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        install = _install_arg(args.install)
        if args.cmd == "select":
            r = run_select(install, Path(args.predictions), args.expected_sha256, Path(args.out))
            sm = r["doc"]["summary"]
            print("select: selected=%d of dispatch=%d sha256=%s playable=false" % (
                sm["selected_values"], sm["dispatch_values"], r["sha256"]))
            return 0
        if args.cmd == "score":
            res = run_score(install, Path(args.observed_dir), Path(args.predictions), args.expected_sha256,
                            Path(args.selection), args.expected_selection_sha256, Path(args.out))
            v = res["verdict"]
            print("score: verdict=%s hits=%d scoreable=%d held_out=%d playable=false" % (
                v["verdict"], v["hits"], v["scoreable"], res["counts"]["held_out_values"]))
            return 0
        doc = run_design(install, Path(args.observed_dir), Path(args.predictions), args.expected_sha256,
                         Path(args.selection), args.expected_selection_sha256, Path(args.design), Path(args.out))
        print("design: events=%d skipped=%d checks=%s playable=false" % (
            len(doc["events"]), len(doc["skipped"]), doc["verdict"]))
        return 0
    except (ToolError, pcf.ToolError, cd.ToolError, pe.EclError, pm.PorMapError,
            pte.Refusal, oe.Refusal, G.GeoError, OSError, ValueError, KeyError) as exc:
        print("por_static_text_events: error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
