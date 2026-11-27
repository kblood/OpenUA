#!/usr/bin/env python3
"""ecl_por_host_run.py -- run Pool of Radiance ECL blocks through upstream's ecl.c (goal G-ECL, E2/E3).

Status: SCRATCH HOST. ``playable: false``, ``runtime_verified: false``. Nothing is
run in the game and nothing is merged into the engine tree.

What it does
  1. Reads the 29 ECL blocks (ECL1-8.DAX) from the PoR install, read-only, with
     tools/por_ecl_framing_fit.py load_install. Blocks are written to
     <out>/blocks/ (git-ignored under data/; they are game data).
  2. Copies upstream's src/engine/ecl.c and ecl.h from ``git show upstream/main:``
     into <out>/upstream/. Nothing is checked out or merged.
  3. Builds tests/ecl_por_host.c against those two files with a C compiler found on
     PATH (clang, gcc, cc), $OPENUA_CC, or Visual Studio's bundled clang. If none is
     found the run stops with a clear message; nothing is faked.
  4. Runs every block from each of its five header entries (fresh VM, instruction
     budget) against a MOCK host that implements no op: each host op is recorded
     and answered ECL_HOST_UNHANDLED. The dialect is ``por``: upstream's gen1 frame
     table with ECL_CLOCK (0x34) at one operand, vbase 0x98FE, header 22, magic 0x1388.
  5. Writes <out>/ecl-por-host.json (machine-readable, includes decoded PoR text, so
     it is game text: keep it under data/) and <out>/ecl-por-host.md (summary, per
     block table, faults and budget hits, host-op inventory by opcode).

Usage
    python tools/ecl_por_host_run.py --out data/work/ecl-por
    python tools/ecl_por_host_run.py --install "G:\\Games\\Pool of Radiance\\POOLRAD" --budget 200000

The install defaults to $OPENUA_POR_INSTALL, else G:\\Games\\Pool of Radiance\\POOLRAD.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import por_ecl as P  # noqa: E402
import por_ecl_framing_fit as FIT  # noqa: E402

SCHEMA = "openua.ecl-por-host"
SCHEMA_VERSION = 1
STATUS = "scratch-host"
DEFAULT_INSTALL = r"G:\Games\Pool of Radiance\POOLRAD"
DEFAULT_OUT = ROOT / "data" / "work" / "ecl-por"
HOST_SRC = ROOT / "tests" / "ecl_por_host.c"
UPSTREAM_ECL_C = "src/engine/ecl.c"
UPSTREAM_ECL_H = "src/engine/ecl.h"
DEFAULT_BUDGET = 200000
ENTRY_NAMES = ("vmRun1", "searchLocation", "preCampCheck", "campInterrupted", "initialEntry")
GOTO_OPS = (0x01, 0x02)
ON_OPS = (0x25, 0x26)
EXE_NAME = "ecl_por_host.exe" if os.name == "nt" else "ecl_por_host"
VS_CLANG_GLOB = (
    r"C:\Program Files\Microsoft Visual Studio\*\*\VC\Tools\Llvm\bin\clang.exe",
    r"C:\Program Files (x86)\Microsoft Visual Studio\*\*\VC\Tools\Llvm\bin\clang.exe",
)


class HostError(Exception):
    pass


# ---- inputs -----------------------------------------------------------------

def resolve_install(arg: Optional[str]) -> Path:
    """The folder holding ECL1.DAX: the given path, or its POOLRAD subfolder."""
    p = Path(arg or os.environ.get("OPENUA_POR_INSTALL") or DEFAULT_INSTALL)
    if not (p / "ECL1.DAX").exists() and (p / "POOLRAD" / "ECL1.DAX").exists():
        p = p / "POOLRAD"
    return p


def load_blocks(install: Path) -> list[tuple[str, bytes]]:
    """(label, raw block) for the 29 ECL blocks, read-only from the install."""
    return [(b.label, b.raw) for b in FIT.load_install(install)]


def find_compiler() -> Optional[str]:
    env = os.environ.get("OPENUA_CC")
    if env:
        return env
    for name in ("clang", "gcc", "cc"):
        found = shutil.which(name)
        if found:
            return found
    for pattern in VS_CLANG_GLOB:
        hits = sorted(glob.glob(pattern))
        if hits:
            return hits[-1]
    return None


def fetch_upstream(out: Path) -> dict:
    """Copy upstream/main's ecl.c and ecl.h into <out>/upstream/ (no checkout)."""
    udir = out / "upstream"
    udir.mkdir(parents=True, exist_ok=True)
    rev = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "upstream/main"],
                         capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if rev.returncode != 0:
        raise HostError("no upstream/main ref in this clone (git remote 'upstream' missing?)")
    shas = {}
    for rel in (UPSTREAM_ECL_C, UPSTREAM_ECL_H):
        blob = subprocess.run(["git", "-C", str(ROOT), "show", "upstream/main:" + rel],
                              capture_output=True, stdin=subprocess.DEVNULL)
        if blob.returncode != 0:
            raise HostError("git show upstream/main:%s failed" % rel)
        name = Path(rel).name
        (udir / name).write_bytes(blob.stdout)
        shas[name] = hashlib.sha256(blob.stdout).hexdigest()
    return {"rev": rev.stdout.strip(), "files": shas}


def build_host(cc: str, out: Path) -> Path:
    exe = out / EXE_NAME
    cmd = [cc, "-std=c99", "-O1", "-Wall", "-Wextra", "-Wno-unused-function",
           "-D_CRT_SECURE_NO_WARNINGS", "-I", str(out / "upstream"),
           "-o", str(exe), str(HOST_SRC), str(out / "upstream" / "ecl.c")]
    res = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if res.returncode != 0:
        raise HostError("host build failed:\n" + res.stdout + res.stderr)
    return exe


def compiler_version(cc: str) -> str:
    res = subprocess.run([cc, "--version"], capture_output=True, text=True,
                         stdin=subprocess.DEVNULL)
    return (res.stdout or res.stderr).splitlines()[0] if (res.stdout or res.stderr) else cc


# ---- running ----------------------------------------------------------------

def run_host(exe: Path, blocks: list[tuple[str, bytes]], workdir: Path,
             budget: int = DEFAULT_BUDGET, dialect: str = "por",
             vbase: Optional[int] = None) -> Path:
    """Write the blocks and manifest under workdir, run the host, return the trace path."""
    bdir = workdir / "blocks"
    bdir.mkdir(parents=True, exist_ok=True)
    lines = []
    for i, (label, raw) in enumerate(blocks):
        safe = "b%03d.bin" % i
        (bdir / safe).write_bytes(raw)
        lines.append("%s\t%s" % (label, bdir / safe))
    manifest = workdir / "manifest.tsv"
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    trace = workdir / "trace.tsv"
    cmd = [str(exe), str(manifest), str(trace), "--budget", str(budget),
           "--dialect", dialect]
    if vbase is not None:
        cmd += ["--vbase", "%X" % vbase]
    res = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if res.returncode != 0:
        raise HostError("host run failed: " + res.stderr)
    return trace


def dump_dialect(exe: Path, dialect: str = "por") -> dict:
    res = subprocess.run([str(exe), "--dump-dialect", dialect], capture_output=True,
                         text=True, stdin=subprocess.DEVNULL)
    if res.returncode != 0:
        raise HostError("dump-dialect failed: " + res.stderr)
    info, frames = {}, {}
    for line in res.stdout.splitlines():
        parts = line.split("\t")
        if parts[0] == "D":
            for kv in parts[1:]:
                k, v = kv.split("=", 1)
                info[k] = v
        elif parts[0] == "F":
            frames[int(parts[1], 16)] = (int(parts[2]), int(parts[3]))
    return {"info": info, "frames": frames}


# ---- trace parsing ----------------------------------------------------------

def parse_trace(path: Path) -> dict:
    runs, reqs, jumps, cov, noload = [], [], [], {}, []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        kind = parts[0]
        if kind == "L":
            noload.append({"label": parts[1], "why": parts[2]})
        elif kind == "R":
            ops = {}
            if len(parts) > 8 and parts[8] not in ("-", ""):
                for item in parts[8].split(","):
                    k, v = item.split(":")
                    ops[int(k, 16)] = int(v)
            flags = parts[9] if len(parts) > 9 else ""
            runs.append({
                "label": parts[1], "entry": int(parts[2]), "status": parts[3],
                "steps": int(parts[4]), "unhandled": int(parts[5]),
                "fault_pc": None if parts[6] == "-" else int(parts[6]),
                "chain_block": None if parts[7] == "-" else int(parts[7]),
                "ops": ops, "flags": flags.split() if flags else [],
            })
        elif kind == "H":
            reqs.append({"label": parts[1], "entry": int(parts[2]),
                         "op": int(parts[3], 16), "count": int(parts[4]),
                         "first_step": int(parts[5]), "first_off": int(parts[6]),
                         "sig": parts[7] if len(parts) > 7 else ""})
        elif kind == "J":
            jumps.append({"label": parts[1], "entry": int(parts[2]),
                          "op": int(parts[3], 16), "target": int(parts[4]),
                          "inblock": bool(int(parts[5])), "count": int(parts[6])})
        elif kind == "C":
            cov[parts[1]] = parts[2] if len(parts) > 2 else ""
    return {"runs": runs, "reqs": reqs, "jumps": jumps, "cov": cov, "noload": noload}


def coverage_count(hexmap: str, length: int) -> int:
    n = 0
    for i in range(0, len(hexmap), 2):
        n += bin(int(hexmap[i:i + 2], 16)).count("1")
    return min(n, length)


def op_name(op: int) -> str:
    ent = P.OPCODES.get(op)
    return ent[0] if ent else "?"


# ---- summaries --------------------------------------------------------------

def summarize(trace: dict, blocks: list[tuple[str, bytes]], budget: int, dialect_info: dict,
              upstream: Optional[dict], compiler: Optional[str]) -> dict:
    sizes = {label: len(raw) for label, raw in blocks}
    shas = {label: hashlib.sha256(raw).hexdigest() for label, raw in blocks}
    per_block = []
    for label, raw in blocks:
        rs = [r for r in trace["runs"] if r["label"] == label]
        js = [j for j in trace["jumps"] if j["label"] == label]
        hosts = {}
        for q in trace["reqs"]:
            if q["label"] == label:
                hosts.setdefault(q["op"], 0)
                hosts[q["op"]] += q["count"]
        cross = sorted({j["target"] for j in js
                        if j["op"] in GOTO_OPS and not j["inblock"]})
        per_block.append({
            "label": label, "bytes": len(raw), "sha256": shas[label],
            "entries": [{"entry": r["entry"], "name": ENTRY_NAMES[r["entry"]],
                         "status": r["status"], "steps": r["steps"],
                         "unhandled": r["unhandled"], "fault_pc": r["fault_pc"],
                         "chain_block": r["chain_block"]} for r in rs],
            "faults": sum(1 for r in rs if r["status"] == "FAULT"),
            "budget_hits": sum(1 for r in rs if r["status"] == "BUDGET"),
            "enter_fail": sum(1 for r in rs if r["status"] == "ENTER_FAIL"),
            "steps": sum(r["steps"] for r in rs),
            "host_requests": sum(hosts.values()),
            "host_ops": {"0x%02X" % k: v for k, v in sorted(hosts.items())},
            "cross_block_gotos": cross,
            "instruction_starts": coverage_count(trace["cov"].get(label, ""), len(raw)),
            "coverage_hex": trace["cov"].get(label, ""),
        })

    inv = defaultdict(lambda: {"count": 0, "blocks": set(), "runs": set(), "sites": set(),
                               "sigs": set()})
    for q in trace["reqs"]:
        e = inv[q["op"]]
        e["count"] += q["count"]
        e["blocks"].add(q["label"])
        e["runs"].add((q["label"], q["entry"]))
        e["sites"].add((q["label"], q["first_off"]))
        e["sigs"].add(q["sig"])
    inventory = []
    for op, e in sorted(inv.items()):
        inventory.append({
            "op": "0x%02X" % op, "name": op_name(op), "requests": e["count"],
            "blocks": len(e["blocks"]), "runs": len(e["runs"]),
            "sites": len(e["sites"]), "distinct_operand_forms": len(e["sigs"]),
        })
    inventory.sort(key=lambda r: (-r["requests"], r["op"]))

    faults = [{"label": r["label"], "entry": r["entry"], "fault_pc": r["fault_pc"]}
              for r in trace["runs"] if r["status"] == "FAULT"]
    budget_hits = [{"label": r["label"], "entry": r["entry"], "steps": r["steps"]}
                   for r in trace["runs"] if r["status"] == "BUDGET"]
    exec_ops = defaultdict(int)
    for r in trace["runs"]:
        for k, v in r["ops"].items():
            exec_ops[k] += v
    statuses = defaultdict(int)
    for r in trace["runs"]:
        statuses[r["status"]] += 1

    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS,
        "playable": False, "runtime_verified": False,
        "host": "mock: every host op recorded and answered ECL_HOST_UNHANDLED",
        "dialect": dialect_info, "budget": budget,
        "upstream": upstream, "compiler": compiler,
        "source": {"blocks": len(blocks), "bytes": sum(sizes.values()),
                   "entries_per_block": 5, "runs": len(trace["runs"]),
                   "no_load": trace["noload"]},
        "totals": {"statuses": dict(statuses), "steps": sum(r["steps"] for r in trace["runs"]),
                   "host_requests": sum(q["count"] for q in trace["reqs"]),
                   "faults": len(faults), "budget_hits": len(budget_hits),
                   "executed_by_op": {"0x%02X" % k: v for k, v in sorted(exec_ops.items())}},
        "faults": faults, "budget_hits": budget_hits,
        "per_block": per_block, "host_op_inventory": inventory,
    }


# ---- markdown ---------------------------------------------------------------

def render_markdown(doc: dict) -> str:
    t = doc["totals"]
    out = [
        "# PoR ECL scratch host run (E2)",
        "",
        "Status: SCRATCH HOST, `playable: false`, `runtime_verified: false`. Upstream `ecl.c` "
        "(rev `%s`) unmodified, dialect `%s`, budget %d instructions per run. Host: %s."
        % ((doc["upstream"] or {}).get("rev", "?")[:12], doc["dialect"]["info"].get("name", "?"),
           doc["budget"], doc["host"]),
        "",
        "Text inside requests and PRINT operands is game text: this file is a summary and "
        "holds no text.",
        "",
        "## Totals",
        "",
        "| Quantity | Value |",
        "|---|---:|",
        "| blocks | %d |" % doc["source"]["blocks"],
        "| runs (block x entry) | %d |" % doc["source"]["runs"],
        "| instructions executed | %d |" % t["steps"],
        "| host requests | %d |" % t["host_requests"],
        "| faults | %d |" % t["faults"],
        "| budget hits | %d |" % t["budget_hits"],
        "| statuses | %s |" % ", ".join("%s %d" % (k, v) for k, v in sorted(t["statuses"].items())),
        "",
        "## Host-op inventory (requests across the blocks)",
        "",
        "| Opcode | Mnemonic (CoK table) | Requests | Blocks (of %d) | Runs | Sites | Operand forms |"
        % doc["source"]["blocks"],
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in doc["host_op_inventory"]:
        out.append("| %s | %s | %d | %d | %d | %d | %d |" % (
            r["op"], r["name"], r["requests"], r["blocks"], r["runs"], r["sites"],
            r["distinct_operand_forms"]))
    out += ["", "## Faults and budget hits", ""]
    if not doc["faults"] and not doc["budget_hits"]:
        out.append("None.")
    for f in doc["faults"]:
        out.append("- FAULT: %s entry %d at byte %s" % (f["label"], f["entry"], f["fault_pc"]))
    for b in doc["budget_hits"]:
        out.append("- BUDGET: %s entry %d after %d steps" % (b["label"], b["entry"], b["steps"]))
    out += ["", "## Per block", "",
            "| Block | Bytes | Instr. starts | Steps | Host requests | Faults | Budget | "
            "Cross-block GOTO targets |",
            "|---|---:|---:|---:|---:|---:|---:|---|"]
    for b in doc["per_block"]:
        cross = ", ".join("0x%04X" % c for c in b["cross_block_gotos"]) or "-"
        out.append("| %s | %d | %d | %d | %d | %d | %d | %s |" % (
            b["label"], b["bytes"], b["instruction_starts"], b["steps"], b["host_requests"],
            b["faults"], b["budget_hits"], cross))
    out += ["", "Per-entry status, steps and unhandled counts are in the JSON."]
    return "\n".join(out) + "\n"


# ---- orchestration ----------------------------------------------------------

def run_all(blocks: list[tuple[str, bytes]], out: Path, budget: int = DEFAULT_BUDGET,
            dialect: str = "por", vbase: Optional[int] = None, cc: Optional[str] = None,
            upstream: Optional[dict] = None, log=print) -> dict:
    cc = cc or find_compiler()
    if cc is None:
        raise HostError("no C compiler found: install clang/gcc or set OPENUA_CC")
    out.mkdir(parents=True, exist_ok=True)
    upstream = upstream or fetch_upstream(out)
    exe = build_host(cc, out)
    info = dump_dialect(exe, dialect)
    trace_path = run_host(exe, blocks, out, budget, dialect, vbase)
    trace = parse_trace(trace_path)
    return summarize(trace, blocks, budget, info, upstream,
                     compiler_version(cc))


def write_outputs(doc: dict, out: Path) -> None:
    (out / "ecl-por-host.json").write_text(json.dumps(doc, indent=2, sort_keys=True),
                                           encoding="utf-8")
    (out / "ecl-por-host.md").write_text(render_markdown(doc), encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--install", default=None, help="PoR install folder (read-only)")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="scratch output (under data/)")
    ap.add_argument("--budget", type=int, default=DEFAULT_BUDGET)
    ap.add_argument("--cc", default=None, help="C compiler (default: PATH, OPENUA_CC, VS clang)")
    args = ap.parse_args(argv)
    install = resolve_install(args.install)
    out = Path(args.out)
    if (ROOT / "data") not in out.resolve().parents:
        raise SystemExit("--out must be under data/ (game text and blocks are not committed)")
    if not install.is_dir():
        raise SystemExit("no PoR install at %s" % install)
    blocks = load_blocks(install)
    doc = run_all(blocks, out, args.budget, cc=args.cc)
    write_outputs(doc, out)
    t = doc["totals"]
    print("blocks %d runs %d steps %d host_requests %d faults %d budget %d"
          % (doc["source"]["blocks"], doc["source"]["runs"], t["steps"], t["host_requests"],
             t["faults"], t["budget_hits"]))
    print("wrote", out / "ecl-por-host.json", "and", out / "ecl-por-host.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
