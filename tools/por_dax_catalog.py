#!/usr/bin/env python3
"""Pool of Radiance DAX catalogue: every file and every DAX block, read only.

Status: CATALOGUE-ONLY. ``playable: false``. This tool does not decode any
block's contents beyond the container RLE. It records, for each file, what
exists and whether each block's RLE body decodes to its declared size. It does
not validate block headers, and it does not claim what any block means.

Inputs (read only, never written):
  * ``--install``: the Pool of Radiance install folder, or its ``POOLRAD``
    subfolder (the GOG layout). The folder used is ``POOLRAD`` when it holds
    ``*.DAX`` files, else the folder given.

Per DAX file
  * sha256 and size of the whole file.
  * ``toc_error``: the reason the TOC cannot be parsed (the file is then
    recorded with no blocks; the run continues).
  * Per TOC entry: block id, file offset (absolute), declared decoded size
    (``raw_size``), packed size (``comp_size``).
  * Per block: ``decode_ok`` with ``decode_error`` text when it fails, the
    decoded length, whether that equals the declared size, sha256 of the
    decoded bytes, and the first 16 decoded bytes as hex. A block that fails to
    decode is recorded with its error, never skipped or guessed.

Kind (name-based GUESS, never verified)
  Each DAX file's kind comes from its name prefix alone. Every kind is labelled
  ``kind_status: "guess"``. The graphics kinds do not claim a sub-format.

Non-DAX files
  Every other regular file in the folder (ITEMS, GAME.OVR, START.EXE, POOL.CFG,
  SAVGAM*.DAT, CHRDAT*.ITM/.SAV/.SPC, ...) is listed with size and sha256 only.

Outputs (deterministic: sorted, no timestamps, no absolute paths)
  * ``catalog.json``: schema ``openua.por-dax-catalog``, version 1.
  * ``catalog.md``: summary table per prefix, one row per file, and one table
    per DAX file. Only the first 16 decoded bytes appear, as hex.
  Both files hold hashes and layout facts only, but keep them under ``data/``.

Refusals (exit 2, named message, nothing written): missing or non-folder
install, no DAX files under it, an unknown ``--file``, an output folder inside
the install folder, an output folder with no parent directory named ``data``,
or an output path that is an existing file.

Usage
  python3 tools/por_dax_catalog.py --install "G:/Games/Pool of Radiance" \\
      --out data/work/por-catalog
  python3 tools/por_dax_catalog.py --install "G:/Games/Pool of Radiance" --list
  python3 tools/por_dax_catalog.py --install "G:/Games/Pool of Radiance" \\
      --file GEO2.DAX --out data/work/por-catalog-geo2

Exit codes: 0 outputs written (or list printed); 2 named refusal.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_ecl as pe  # noqa: E402

SCHEMA = "openua.por-dax-catalog"
SCHEMA_VERSION = 1
FIRST_BYTES = 16


class Refusal(Exception):
	"""A named refusal. The CLI prints it and exits with 2."""


# --------------------------------------------------------------------------
# Kind guesses (name-based only)
# --------------------------------------------------------------------------

# (family label, fullmatch pattern on the file stem, kind guess)
KIND_RULES = [
	("8X8D", r"8X8D\d+", "tile bank"),
	("GEO", r"GEO\d+", "map"),
	("WALLDEF", r"WALLDEF\d+", "wall definitions"),
	("ECL", r"ECL\d+", "event script"),
	("MON*CHA", r"MON\d+CHA", "monster characters"),
	("MON*ITM", r"MON\d+ITM", "monster items"),
	("MON*SPC", r"MON\d+SPC", "monster specials"),
	("ITEM", r"ITEM\d+", "items"),
	("PIC", r"PIC\d+", "graphics"),
	("CPIC", r"CPIC\d+", "graphics"),
	("HEAD", r"HEAD\d+", "graphics"),
	("BODY", r"BODY\d+", "graphics"),
	("CBODY", r"CBODY", "graphics"),
	("CHEAD", r"CHEAD", "graphics"),
	("SPRIT", r"SPRIT\d+", "graphics"),
	("COMSPR", r"COMSPR", "graphics"),
	("TITLE", r"TITLE", "graphics"),
	("FINAL", r"FINAL\d*", "graphics"),
	("SQRPACI", r"SQRPACI", "graphics"),
	("BACPAC", r"BACPAC", "graphics"),
	("ICON", r"ICON", "graphics"),
	("DUNGCOM", r"DUNGCOM", "combat map?"),
	("RANDCOM", r"RANDCOM", "combat map?"),
	("WILDCOM", r"WILDCOM", "combat map?"),
]
UNMATCHED = ("unmatched", "unknown")


def classify(name: str) -> tuple[str, str]:
	"""Return (family, kind guess) for a DAX file name. Never verified."""
	stem = name.rsplit(".", 1)[0].upper()
	for family, pattern, kind in KIND_RULES:
		if re.fullmatch(pattern, stem):
			return family, kind
	return UNMATCHED


def is_dax(name: str) -> bool:
	return name.upper().endswith(".DAX")


# --------------------------------------------------------------------------
# Per-file and per-block records
# --------------------------------------------------------------------------

def sha256_hex(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def decode_block(data: bytes, data_base: int, entry: pe.TocEntry) -> dict:
	"""Decode one block's RLE body. A failure is recorded, not raised."""
	file_offset = data_base + entry.data_offset
	rec = {
		"index": entry.index,
		"block_id": entry.block_id,
		"file_offset": file_offset,
		"raw_size": entry.raw_size,
		"packed_size": entry.comp_size,
		"decode_ok": False,
		"decode_error": None,
		"decoded_length": None,
		"length_matches_raw": None,
		"decoded_sha256": None,
		"first16_hex": None,
	}
	comp = data[file_offset:file_offset + entry.comp_size]
	try:
		out = pe.rle_decode(comp, entry.raw_size)
	except pe.EclError as exc:
		rec["decode_error"] = str(exc)
		return rec
	rec["decode_ok"] = True
	rec["decoded_length"] = len(out)
	rec["length_matches_raw"] = len(out) == entry.raw_size
	rec["decoded_sha256"] = sha256_hex(out)
	rec["first16_hex"] = out[:FIRST_BYTES].hex()
	return rec


def catalogue_dax(name: str, data: bytes) -> dict:
	"""Catalogue one DAX file. A TOC that cannot be parsed is recorded as
	``toc_error`` with no blocks; the file is still listed."""
	family, kind = classify(name)
	rec = {
		"name": name,
		"is_dax": True,
		"size": len(data),
		"sha256": sha256_hex(data),
		"family": family,
		"kind": kind,
		"kind_status": "guess",
		"toc_error": None,
		"toc": [],
		"blocks": [],
		"block_count": 0,
		"ok_blocks": 0,
		"decoded_bytes_ok": 0,
	}
	try:
		entries, data_base = pe.parse_dax(data)
	except pe.EclError as exc:
		rec["toc_error"] = str(exc)
		return rec
	rec["toc"] = [
		{
			"index": e.index,
			"block_id": e.block_id,
			"file_offset": data_base + e.data_offset,
			"raw_size": e.raw_size,
			"packed_size": e.comp_size,
		}
		for e in entries
	]
	rec["blocks"] = [decode_block(data, data_base, e) for e in entries]
	rec["block_count"] = len(rec["blocks"])
	ok = [b for b in rec["blocks"] if b["decode_ok"]]
	rec["ok_blocks"] = len(ok)
	rec["decoded_bytes_ok"] = sum(b["decoded_length"] for b in ok)
	return rec


def catalogue_other(name: str, data: bytes) -> dict:
	return {
		"name": name,
		"is_dax": False,
		"size": len(data),
		"sha256": sha256_hex(data),
		"family": None,
		"kind": None,
		"kind_status": None,
	}


# --------------------------------------------------------------------------
# Folder, selection and whole-catalogue build
# --------------------------------------------------------------------------

def resolve_data_folder(install: Path) -> Path:
	"""POOLRAD when it holds DAX files, else the folder itself."""
	if not install.is_dir():
		raise Refusal("install folder not found: %s" % install)
	poolrad = install / "POOLRAD"
	for cand in (poolrad, install):
		if cand.is_dir() and any(is_dax(p.name) for p in list_files(cand)):
			return cand
	raise Refusal("no DAX files under %s (or its POOLRAD subfolder)" % install)


def list_files(folder: Path) -> list[Path]:
	"""Regular files directly in folder, sorted by upper-cased name."""
	found = []
	with os.scandir(folder) as it:
		for entry in it:
			if entry.is_file():
				found.append(Path(entry.path))
	return sorted(found, key=lambda p: p.name.upper())


def build_catalog(folder: Path, only: Optional[str] = None) -> dict:
	"""Read every file in folder (read only) and build the catalogue document."""
	paths = list_files(folder)
	if only is not None:
		paths = [p for p in paths if p.name.upper() == only.upper()]
		if not paths:
			raise Refusal("%s is not a file in %s" % (only, folder.name))
	files = []
	for p in paths:
		data = p.read_bytes()
		if is_dax(p.name):
			files.append(catalogue_dax(p.name, data))
		else:
			files.append(catalogue_other(p.name, data))
	return {
		"schema": SCHEMA,
		"version": SCHEMA_VERSION,
		"status": "CATALOGUE-ONLY",
		"playable": False,
		"kind_status": "guess",
		"source_folder": folder.name,
		"filter": only,
		"files": files,
		"summary": summarise(files),
	}


def summarise(files: list[dict]) -> list[dict]:
	"""Per-prefix (family) totals over DAX files, sorted by family label."""
	rows: dict[str, dict] = {}
	for f in files:
		if not f["is_dax"]:
			continue
		row = rows.setdefault(f["family"], {
			"family": f["family"],
			"kind": f["kind"],
			"kind_status": "guess",
			"files": 0,
			"toc_error_files": 0,
			"blocks": 0,
			"ok_blocks": 0,
			"decoded_bytes_ok": 0,
		})
		row["files"] += 1
		if f["toc_error"] is not None:
			row["toc_error_files"] += 1
		row["blocks"] += f["block_count"]
		row["ok_blocks"] += f["ok_blocks"]
		row["decoded_bytes_ok"] += f["decoded_bytes_ok"]
	return [rows[k] for k in sorted(rows)]


# --------------------------------------------------------------------------
# Output guard and writers
# --------------------------------------------------------------------------

def validate_out_dir(install: Path, out: Path) -> Path:
	"""Refuse an output folder inside the install folder, a path that is a
	file, or any folder without a parent directory named ``data``."""
	dst = Path(out).resolve()
	src = Path(install).resolve()
	if dst == src or dst.is_relative_to(src):
		raise Refusal("output folder must not be inside the install folder")
	if not any(p.name.lower() == "data" for p in dst.parents):
		raise Refusal("output folder needs a parent directory named data "
		              "(git-ignored); choose e.g. data/work/por-catalog")
	if dst.exists() and not dst.is_dir():
		raise Refusal("output path exists and is not a folder")
	return dst


def render_md(doc: dict) -> str:
	lines = []
	lines.append("# Pool of Radiance DAX catalogue")
	lines.append("")
	lines.append("Status: **CATALOGUE-ONLY**, `playable: false`. Source folder: `%s`."
	             % doc["source_folder"])
	if doc["filter"]:
		lines.append("Filter: only `%s`." % doc["filter"])
	lines.append("")
	lines.append("Every kind below is a **guess from the file name**, not verified. "
	             "Decode means the container RLE body produced exactly the declared "
	             "size; block headers are not checked.")
	lines.append("")
	lines.append("## Summary by prefix")
	lines.append("")
	lines.append("| family | kind (guess) | files | toc_error files | blocks | ok blocks | decoded bytes (ok) |")
	lines.append("|---|---|---:|---:|---:|---:|---:|")
	for r in doc["summary"]:
		lines.append("| %s | %s | %d | %d | %d | %d | %d |" % (
			r["family"], r["kind"], r["files"], r["toc_error_files"],
			r["blocks"], r["ok_blocks"], r["decoded_bytes_ok"]))
	lines.append("")
	lines.append("## Files")
	lines.append("")
	lines.append("| file | size | kind (guess) | blocks | ok | toc_error | sha256 |")
	lines.append("|---|---:|---|---:|---:|---|---|")
	for f in doc["files"]:
		if f["is_dax"]:
			lines.append("| %s | %d | %s | %d | %d | %s | `%s` |" % (
				f["name"], f["size"], f["kind"], f["block_count"], f["ok_blocks"],
				f["toc_error"] or "", f["sha256"]))
		else:
			lines.append("| %s | %d | (non-DAX, not classified) | - | - | - | `%s` |" % (
				f["name"], f["size"], f["sha256"]))
	lines.append("")
	for f in doc["files"]:
		if not f["is_dax"]:
			continue
		lines.append("## %s" % f["name"])
		lines.append("")
		lines.append("size %d, sha256 `%s`, kind %s (guess)" % (f["size"], f["sha256"], f["kind"]))
		lines.append("")
		if f["toc_error"] is not None:
			lines.append("TOC error: %s" % f["toc_error"])
			lines.append("")
			continue
		lines.append("| index | block id | file offset | raw size | packed | decode | decoded | matches raw | first 16 bytes (hex) | error |")
		lines.append("|---:|---:|---:|---:|---:|---|---:|---|---|---|")
		for b in f["blocks"]:
			lines.append("| %d | %d | %d | %d | %d | %s | %s | %s | %s | %s |" % (
				b["index"], b["block_id"], b["file_offset"], b["raw_size"], b["packed_size"],
				"ok" if b["decode_ok"] else "FAIL",
				"-" if b["decoded_length"] is None else str(b["decoded_length"]),
				"-" if b["length_matches_raw"] is None else ("yes" if b["length_matches_raw"] else "no"),
				b["first16_hex"] or "-",
				b["decode_error"] or ""))
		lines.append("")
	return "\n".join(lines) + "\n"


def write_outputs(doc: dict, out: Path) -> None:
	out.mkdir(parents=True, exist_ok=True)
	(out / "catalog.json").write_text(
		json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
	(out / "catalog.md").write_text(render_md(doc), encoding="utf-8", newline="\n")


def list_lines(doc: dict) -> str:
	rows = []
	for f in doc["files"]:
		if not f["is_dax"]:
			rows.append("%s  size=%d  (non-DAX)" % (f["name"], f["size"]))
		elif f["toc_error"] is not None:
			rows.append("%s  blocks=0  ok=0  toc_error: %s" % (f["name"], f["toc_error"]))
		else:
			rows.append("%s  blocks=%d  ok=%d" % (f["name"], f["block_count"], f["ok_blocks"]))
	return "\n".join(rows) + "\n"


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: Optional[list[str]] = None) -> int:
	ap = argparse.ArgumentParser(
		description="Pool of Radiance DAX catalogue: every file and DAX block, read only "
		            "(catalogue only; kinds are name-based guesses).")
	ap.add_argument("--install", required=True,
	                help="PoR install folder or its POOLRAD subfolder; read only")
	ap.add_argument("--out", help="output folder (must have a parent named data)")
	ap.add_argument("--file", help="catalogue only this file name (e.g. GEO2.DAX)")
	ap.add_argument("--list", action="store_true",
	                help="print one line per file (name, blocks, ok blocks) and write nothing")
	args = ap.parse_args(argv)
	try:
		install = Path(args.install)
		folder = resolve_data_folder(install)
		doc = build_catalog(folder, only=args.file)
		if args.list:
			sys.stdout.write(list_lines(doc))
			return 0
		if not args.out:
			raise Refusal("give --out OUTDIR (or use --list)")
		out = validate_out_dir(folder, Path(args.out))
		write_outputs(doc, out)
	except (Refusal, pe.EclError, OSError) as exc:
		print("por_dax_catalog: refused: %s" % exc, file=sys.stderr)
		return 2
	dax = [f for f in doc["files"] if f["is_dax"]]
	print("files %d (DAX %d), blocks %d, ok %d"
	      % (len(doc["files"]), len(dax), sum(f["block_count"] for f in dax),
	         sum(f["ok_blocks"] for f in dax)))
	print("wrote %s" % (out / "catalog.json"))
	print("wrote %s" % (out / "catalog.md"))
	return 0


if __name__ == "__main__":
	sys.exit(main())
