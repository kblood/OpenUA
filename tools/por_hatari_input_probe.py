#!/usr/bin/env python3
"""Hatari key-input plan generator and validator for headless OpenUA runs.

What this does
  Turns a small JSON list of key presses into the exact Hatari control-channel
  lines that would send them (`hatari-event keypress|keydown|keyup <key>`), plus
  a schedule that records the delay before each line. It can also validate an
  artifact it wrote earlier, and probe a Hatari binary for the help strings that
  define this control route.

What this does NOT do
  It never starts, stops, or signals Hatari. It never opens, writes, or reads a
  FIFO or socket, never calls xdotool or any X11 tool, and never spawns a
  subprocess. A generated artifact is "generated-not-executed". Nothing this tool
  writes is evidence that a key reached the emulated keyboard, that a menu
  advanced, or that any runtime check passed. Execution is a separate step that
  a driver (not this tool) would perform, with its own bounded writes.

Why this route (see docs/por-hatari-input-probe.md for the full evidence)
  Hatari 2.3.1's own command help (found in the binary) lists
  `hatari-event keypress <key>`, `keydown <key>`, `keyup <key>` for the
  --cmd-fifo / --control-socket channel, and states that <key> is a single ASCII
  character or an ST scancode. Unlike xdotool/XTEST input, it does not depend on
  the Hatari window holding X focus. docs/play-loop-wall.md records that XTEST
  Return did not reach SDL on the real display, while the FIFO form did.

Usage
  python tools/por_hatari_input_probe.py keys
  python tools/por_hatari_input_probe.py probe-binary --binary <path-to-hatari>
  python tools/por_hatari_input_probe.py generate --spec <spec.json> --out data/work/<NEW-DIR>
  python tools/por_hatari_input_probe.py validate --dir data/work/<DIR>

Spec format (JSON)
  {"name": "menu-walk-example",
   "steps": [
     {"key": "P", "note": "Play"},
     {"key": "return", "mode": "press", "wait_s": 2.0},
     {"key": "down", "mode": "down_up", "hold_s": 0.1, "wait_s": 1.0}
   ]}
  key     : a single letter or digit (sent as the ASCII character), a named key
            from `keys` (sent as its ST scancode), or an integer scancode 10..127.
  mode    : "press" (default: keypress) or "down_up" (keydown, hold, keyup).
  wait_s  : driver delay AFTER this step, 0..60 s (default 1.0).
  hold_s  : down_up only, delay between keydown and keyup, 0..2 s (default 0.1).
  note    : free text, at most 200 characters, not interpreted.

Output (only under data/)
  hatari_input_plan.json  the schema, normalized steps, command list, schedule,
                          claims (all false), driver requirements, FIFO hash.
  hatari_cmd_fifo.txt     one Hatari control line per row, in send order.
  Both files are created exclusively (never overwritten). --out must be a NEW
  directory strictly inside the repo's data/ folder.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DATA_ROOT = (REPO / "data").resolve()

PLAN_NAME = "hatari_input_plan.json"
FIFO_NAME = "hatari_cmd_fifo.txt"
SCHEMA = "openua-hatari-input-plan/1"
STATUS = "generated-not-executed"
MAX_STEPS = 500
MAX_WAIT_S = 60.0
MAX_HOLD_S = 2.0
MAX_NOTE = 200
MODES = ("press", "down_up")
DEFAULT_WAIT_S = 1.0
DEFAULT_HOLD_S = 0.1
SPEC_KEYS = {"key", "mode", "wait_s", "hold_s", "note"}
SPEC_TOP_KEYS = {"name", "steps"}

# Atari ST / STE / Falcon IKBD make codes for named keys. Values match the
# scancode table in Hatari's shipped hconsole example (example-commands).
NAMED_SCANCODES = {
    "escape": 1,
    "backspace": 14,
    "tab": 15,
    "return": 28,
    "control": 29,
    "ctrl": 29,
    "lshift": 42,
    "rshift": 54,
    "capslock": 53,
    "alt": 56,
    "space": 57,
    "f1": 59, "f2": 60, "f3": 61, "f4": 62, "f5": 63,
    "f6": 64, "f7": 65, "f8": 66, "f9": 67, "f10": 68,
    "home": 71,
    "up": 72,
    "left": 75,
    "right": 77,
    "down": 80,
    "insert": 82,
    "delete": 83,
    "undo": 97,
    "help": 98,
    "enter": 114,
}

# Strings that must appear in a Hatari binary for this route to be the one
# the binary documents. Each was found by grepping the 2.3.1 .deb binary.
REQUIRED_BINARY_STRINGS = (
    b"- hatari-event <event to simulate>",
    b"- keypress <key>",
    b"- keydown <key>",
    b"- keyup <key>",
    b"<key> can be either a single ASCII character or an ST scancode",
    b"--cmd-fifo",
    b"--control-socket",
    b"- hatari-shortcut <shortcut name>",
)

DRIVER_REQUIREMENTS = [
    "Hatari must be running with --cmd-fifo <path>; this tool does not start it.",
    "A write to a FIFO blocks until Hatari opens it for reading. Write each line with a hard timeout (for example `timeout 5 sh -c 'printf ... > fifo'`), never a bare redirect.",
    "Refuse to write when no hatari process is running, so a dead emulator cannot hang the driver.",
    "Honour each step's delay_before_s from the schedule; Hatari does not wait for the key to be processed.",
    "Record what happened (screenshot, log marker) separately. The FIFO write succeeding proves only that Hatari read the line.",
]

LIMITS = [
    "Generates and validates text only. Nothing here was executed against Hatari.",
    "Hatari 2.3.1 binary help text is evidence the commands exist in that build. It is not evidence that they reach the emulated IKBD or change any OpenUA screen.",
    "Repo docs cite Hatari 2.6.1 for other work; the 2.6.1 command set is not checked here.",
    "Single-digit ST scancodes (escape = 1) are refused: as a bare number Hatari could read them as an ASCII character.",
    "Letters and digits are sent as ASCII characters. Upper case is used; lower case is not tested.",
    "Timing is the driver's job. delay_before_s is a schedule, not a measured or guaranteed interval.",
]

_ALNUM = re.compile(r"^[A-Za-z0-9]$")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def resolve_key(key):
    """Return (wire, label, kind) for one key spec, or raise ValueError."""
    if isinstance(key, bool):
        raise ValueError("key must be a name, a character, or an integer scancode, not a boolean")
    if isinstance(key, int):
        if not 10 <= key <= 127:
            raise ValueError(
                f"scancode {key} is outside 10..127 (1-9 are refused as ambiguous; "
                "above 127 is a break code)")
        return str(key), f"scancode {key}", "scancode"
    if not isinstance(key, str) or not key:
        raise ValueError("key must be a non-empty string or an integer")
    if _ALNUM.match(key):
        ch = key.upper()
        return ch, ch, "char"
    name = key.lower()
    if name in NAMED_SCANCODES:
        sc = NAMED_SCANCODES[name]
        if sc < 10:
            raise ValueError(
                f"key {key!r} has scancode {sc}, a single digit that Hatari may read as an ASCII character")
        return str(sc), name, "scancode"
    raise ValueError(f"unknown key {key!r}; run `keys` for the accepted names")


def normalize_steps(raw_steps):
    """Validate the spec's step list and fill defaults. Raises ValueError."""
    if not isinstance(raw_steps, list):
        raise ValueError("steps must be a list")
    if not 1 <= len(raw_steps) <= MAX_STEPS:
        raise ValueError(f"steps must hold 1..{MAX_STEPS} entries, got {len(raw_steps)}")
    out = []
    for i, st in enumerate(raw_steps):
        where = f"step {i}"
        if not isinstance(st, dict):
            raise ValueError(f"{where}: must be an object")
        unknown = set(st) - SPEC_KEYS
        if unknown:
            raise ValueError(f"{where}: unknown field(s) {sorted(unknown)}")
        if "key" not in st:
            raise ValueError(f"{where}: missing 'key'")
        mode = st.get("mode", "press")
        if mode not in MODES:
            raise ValueError(f"{where}: mode must be one of {MODES}, got {mode!r}")
        wait_s = st.get("wait_s", DEFAULT_WAIT_S)
        if isinstance(wait_s, bool) or not isinstance(wait_s, (int, float)) or not 0 <= wait_s <= MAX_WAIT_S:
            raise ValueError(f"{where}: wait_s must be a number in 0..{MAX_WAIT_S}")
        hold_s = st.get("hold_s", DEFAULT_HOLD_S)
        if "hold_s" in st and mode != "down_up":
            raise ValueError(f"{where}: hold_s applies only to mode 'down_up'")
        if isinstance(hold_s, bool) or not isinstance(hold_s, (int, float)) or not 0 <= hold_s <= MAX_HOLD_S:
            raise ValueError(f"{where}: hold_s must be a number in 0..{MAX_HOLD_S}")
        note = st.get("note", "")
        if not isinstance(note, str) or len(note) > MAX_NOTE:
            raise ValueError(f"{where}: note must be a string of at most {MAX_NOTE} characters")
        wire, label, kind = resolve_key(st["key"])
        out.append({
            "index": i,
            "key": st["key"],
            "label": label,
            "kind": kind,
            "wire": wire,
            "mode": mode,
            "wait_s": float(wait_s),
            "hold_s": float(hold_s) if mode == "down_up" else None,
            "note": note,
        })
    return out


def build_commands(steps):
    """Return the ordered command list, each with its pre-send delay."""
    cmds = []
    pending_delay = 0.0
    for st in steps:
        verbs = ["keypress"] if st["mode"] == "press" else ["keydown", "keyup"]
        for j, verb in enumerate(verbs):
            if j == 0:
                delay = pending_delay
            else:
                delay = st["hold_s"]
            cmds.append({
                "seq": len(cmds),
                "step": st["index"],
                "line": f"hatari-event {verb} {st['wire']}",
                "delay_before_s": round(delay, 3),
            })
        pending_delay = st["wait_s"]
    return cmds


def fifo_text(cmds):
    return "".join(c["line"] + "\n" for c in cmds)


def load_spec(path):
    obj = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("spec must be a JSON object")
    unknown = set(obj) - SPEC_TOP_KEYS
    if unknown:
        raise ValueError(f"spec: unknown field(s) {sorted(unknown)}")
    name = obj.get("name", "")
    if not isinstance(name, str) or len(name) > MAX_NOTE:
        raise ValueError("spec: name must be a string of at most 200 characters")
    return name, normalize_steps(obj.get("steps"))


def build_plan(name, steps):
    cmds = build_commands(steps)
    text = fifo_text(cmds)
    return {
        "schema": SCHEMA,
        "name": name,
        "status": STATUS,
        "claims": {
            "executed": False,
            "keys_reached_emulator": False,
            "runtime_success": False,
        },
        "route": {
            "mechanism": "Hatari control channel: --cmd-fifo (or --control-socket) lines `hatari-event keypress|keydown|keyup <key>`",
            "hatari_version_seen_in_binary": "2.3.1 (help strings only)",
            "evidence_doc": "docs/por-hatari-input-probe.md",
        },
        "driver_requirements": DRIVER_REQUIREMENTS,
        "limits": LIMITS,
        "steps": steps,
        "commands": cmds,
        "command_count": len(cmds),
        "scheduled_min_duration_s": round(sum(c["delay_before_s"] for c in cmds), 3),
        "fifo_file": FIFO_NAME,
        "fifo_lines_sha256": sha256_bytes(text.encode("utf-8")),
    }, text


def resolve_out_dir(out):
    """Resolve --out and require a NEW directory strictly inside DATA_ROOT."""
    p = Path(out)
    if not p.is_absolute():
        p = REPO / p
    p = p.resolve()
    if p == DATA_ROOT or DATA_ROOT not in p.parents:
        raise ValueError(f"--out must be a new directory inside {DATA_ROOT}, got {p}")
    if p.exists() and (not p.is_dir() or any(p.iterdir())):
        raise ValueError(f"refusing to write: {p} exists and is not an empty directory")
    return p


def generate(spec_path, out):
    name, steps = load_spec(spec_path)
    plan, text = build_plan(name, steps)
    out_dir = resolve_out_dir(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    fifo_path = out_dir / FIFO_NAME
    plan_path = out_dir / PLAN_NAME
    with open(fifo_path, "x", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    with open(plan_path, "x", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(plan, indent=2, sort_keys=True) + "\n")
    try:
        shown = out_dir.relative_to(REPO).as_posix()
    except ValueError:
        shown = str(out_dir)
    return {
        "status": STATUS,
        "executed": False,
        "dir": shown,
        "files": [PLAN_NAME, FIFO_NAME],
        "command_count": plan["command_count"],
        "scheduled_min_duration_s": plan["scheduled_min_duration_s"],
        "fifo_lines_sha256": plan["fifo_lines_sha256"],
    }


def validate(dir_path):
    """Re-derive everything from the plan's own steps and compare. Read-only."""
    d = Path(dir_path)
    checks = []

    def check(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        return ok

    plan_path = d / PLAN_NAME
    fifo_path = d / FIFO_NAME
    if not check("plan-present", plan_path.is_file(), PLAN_NAME):
        return {"valid": False, "checks": checks}
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as e:
        check("plan-parses", False, str(e))
        return {"valid": False, "checks": checks}
    check("plan-parses", True)
    check("schema", plan.get("schema") == SCHEMA, str(plan.get("schema")))
    check("status-not-executed", plan.get("status") == STATUS, str(plan.get("status")))
    claims = plan.get("claims", {})
    check("claims-all-false", claims == {"executed": False, "keys_reached_emulator": False, "runtime_success": False}, json.dumps(claims, sort_keys=True))

    stored_steps = plan.get("steps", [])
    try:
        raw = [{"key": s["key"], "mode": s["mode"], "wait_s": s["wait_s"],
                **({"hold_s": s["hold_s"]} if s["mode"] == "down_up" else {}),
                "note": s["note"]} for s in stored_steps]
        renorm = normalize_steps(raw)
        check("steps-revalidate", renorm == stored_steps, "steps re-derived from keys/modes")
    except (ValueError, KeyError, TypeError) as e:
        renorm = None
        check("steps-revalidate", False, str(e))

    if renorm is not None:
        cmds = build_commands(renorm)
        check("commands-match-steps", cmds == plan.get("commands"), f"{len(cmds)} commands")
        text = fifo_text(cmds)
        check("command-count", plan.get("command_count") == len(cmds), str(plan.get("command_count")))
        check("fifo-hash-matches-steps", plan.get("fifo_lines_sha256") == sha256_bytes(text.encode("utf-8")))
        if check("fifo-file-present", fifo_path.is_file(), FIFO_NAME):
            on_disk = fifo_path.read_bytes()
            check("fifo-file-matches-steps", on_disk == text.encode("utf-8"), f"{len(on_disk)} bytes")
    ok = all(c["ok"] for c in checks)
    return {"valid": ok, "status": STATUS, "executed": False, "dir": str(d), "checks": checks}


def probe_binary(path):
    """Read a Hatari binary and report which control-route strings it contains."""
    p = Path(path)
    if not p.is_file():
        raise ValueError("--binary must be a regular file")
    data = p.read_bytes()
    banner = re.search(rb"Hatari v(\d+(?:\.\d+)+)", data)
    capabilities = {s.decode("ascii", "replace"): (s in data) for s in REQUIRED_BINARY_STRINGS}
    return {
        "binary_name": p.name,
        "bytes": len(data),
        "sha256": sha256_bytes(data),
        "version_banner": banner.group(1).decode("ascii") if banner else None,
        "capabilities": capabilities,
        "route_strings_present": all(capabilities.values()),
        "note": "static string check only; the binary was not run",
    }


def keys_table():
    return {"alnum": "single ASCII letter or digit (sent upper-case as the character)",
            "named": dict(sorted(NAMED_SCANCODES.items(), key=lambda kv: kv[1])),
            "int_range": "10..127"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("keys", help="list accepted key names and scancodes")
    pb = sub.add_parser("probe-binary", help="static check of a Hatari binary's control strings")
    pb.add_argument("--binary", required=True)
    g = sub.add_parser("generate", help="write the plan and FIFO lines under data/ (nothing is sent)")
    g.add_argument("--spec", required=True)
    g.add_argument("--out", required=True, help="NEW directory inside data/")
    v = sub.add_parser("validate", help="re-check a generated artifact directory (read-only)")
    v.add_argument("--dir", required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "keys":
            result = keys_table()
        elif args.cmd == "probe-binary":
            result = probe_binary(args.binary)
        elif args.cmd == "generate":
            result = generate(args.spec, args.out)
        else:
            result = validate(args.dir)
    except (ValueError, OSError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, indent=2), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    if args.cmd == "validate" and not result["valid"]:
        return 1
    if args.cmd == "probe-binary" and not result["route_strings_present"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
