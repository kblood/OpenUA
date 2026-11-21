#!/usr/bin/env python3
"""Status: HYPOTHESIS CHECK (monster -> picture link). playable: false.

Tests whether a Pool of Radiance monster record carries a picture id that selects a block in
the same-numbered art archive: MON<n>CHA.DAX -> PIC<n>.DAX (large picture), CPIC<n>.DAX (combat
picture) or SPRIT<n>.DAX (sprite). Read only, stdlib only.

What it does
	* Reads the monster records named by --monsters (schema openua.por-monster-catalog, written by
	  tools/por_monster_decode.py) from --install. Each MON file is re-decoded with
	  tools/por_monster_decode.load_dax; the file sha256 (when listed) and each record's raw sha256
	  must match the JSON, or the run refuses. Nothing is corrected.
	* Reads only the TOC of PIC<n>, CPIC<n>, SPRIT<n> (tools/por_ecl.parse_dax) for the block ids
	  each archive holds. Block bytes are read again only to render a contact sheet.
	* Tests every candidate u8 field of tools/por_monster_decode.POOL_LAYOUT_CANDIDATE (raw byte at
	  its offset; fields sharing an offset are tested once) and, as an UNLABELLED exploratory scan,
	  every one of the 285 byte offsets of the record.
	* For each series it reports: the fraction of records whose value is an existing block id in
	  the same-numbered archive (any of the three), the count per family, the fraction in ANY loaded
	  archive, the uniform 0..255 baseline, and a shuffled control (values permuted across records,
	  fixed seed, 20 permutations, mean reported).
	* A series is CONSISTENT only when all three hold: same-numbered fraction >= 0.90, separation
	  (fraction minus control mean) >= 0.50, and the records span at least two archive numbers
	  (a single archive number makes the control meaningless).
	* When a series is consistent: writes the per-record table, the duplicate groups (monsters
	  sharing a picture block), and contact.png (first 24 linked pictures in record order, decoded
	  with tools/por_pic_decode.py and rendered with its PNG writer).

What it does NOT claim
	* A consistent link is a statistical association. It is not proof that the game reads that byte
	  as a picture id. GoldBox documents the combat picture id as LOAD_MONSTER.picBlockId in the ECL
	  encounter, not as a monster-record field (see NOTES in the output).
	* The contact sheet is for the orchestrator to check by eye. No labels are drawn on it; the
	  table gives the order.

Outputs (OUTDIR, which must have an ancestor folder named data and must sit outside the install)
	monster-pic-link.json   schema openua.por-monster-pic-link v1, deterministic
	monster-pic-link.md     the same results, as tables
	contact.png             only when a consistent link is found

Refusals (named message, exit 2, nothing written): a missing or unreadable monsters JSON, a wrong
schema or layout id, a missing install file, an install whose bytes differ from the JSON, a block
the JSON names but the archive lacks, an output folder with no data ancestor or inside the install.

Usage
	python tools/por_monster_pic_link.py --install DIR --monsters monsters.json --out OUTDIR

Stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, FrozenSet, List, Optional, Sequence, Tuple

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
	sys.path.insert(0, str(TOOLS_DIR))
import por_ecl as pe  # noqa: E402
import por_monster_decode as md  # noqa: E402
import por_pic_decode as pd  # noqa: E402


SCHEMA = "openua.por-monster-pic-link"
SCHEMA_VERSION = 1
STATUS = "HYPOTHESIS CHECK (monster -> picture link)"
TOOL = "tools/por_monster_pic_link.py"
MONSTER_SCHEMA = md.SCHEMA
LAYOUT_ID = md.POOL_LAYOUT_CANDIDATE["id"]
RECORD_SIZE = md.POOL_LAYOUT_CANDIDATE["record_size"]

LINK_FRACTION = 0.90        # same-numbered fraction a series must reach
CLEAR_SEPARATION = 0.50     # fraction minus control mean must reach this
MIN_ARCHIVE_NUMBERS = 2     # records must span at least this many archive numbers
CONTROL_PERMUTATIONS = 20
SHUFFLE_SEED = 0x504F52     # "POR", the seed used by the other POR tools
CONTACT_LIMIT = 24
SCAN_SHOW = 12              # raw-scan rows shown in the markdown
FAMILIES = ("CPIC", "PIC", "SPRIT")   # matching preference order: combat picture first

JSON_NAME = "monster-pic-link.json"
MD_NAME = "monster-pic-link.md"
CONTACT_NAME = "contact.png"
MON_RE = re.compile(r"^MON(\d+)CHA\.DAX$", re.IGNORECASE)

NOTES = [
	"Every series is a HYPOTHESIS. A consistent link is a statistical association between a "
	"monster byte and an existing block id in the same-numbered archive. It is not proof that the "
	"game reads that byte as a picture id.",
	"The candidate Pool layout (tools/por_monster_decode.py POOL_LAYOUT_CANDIDATE, copied from "
	"GoldBox monster.ts POOL_LAYOUT lines 346-362) has NO picture field. Its only combat-icon byte "
	"is iconSize at 108, a size code, not a block id.",
	"The only picture id GoldBox documents is LOAD_MONSTER.picBlockId in the ECL encounter "
	"(GoldBox staged packages/engine/src/ecl/vm.ts lines 43-44 and 1726-1727; "
	"docs/engine/research/asm-combat-engine-design.md line 183): a combat-picture (CPIC) block id "
	"carried by the encounter, not by the monster record.",
	"The shuffled control permutes each series' values across records (seed 0x504F52, 20 "
	"permutations). It is informative only when the records span two or more archive numbers. "
	"A value that is a block id in every archive of its own number is not reported as a link "
	"unless the control falls well below it.",
	"The raw byte scan covers all 285 offsets with no GoldBox source. It is screened by the same "
	"rule as the labelled fields; no multiple-comparison correction is applied, so a scan hit "
	"needs a visual check before it is believed.",
]


class Refusal(Exception):
	"""A named refusal: bad input, a mismatch with the install, or an unsafe output location."""


@dataclass(frozen=True)
class Rec:
	index: int
	name: str
	archive: str        # MONnCHA.DAX
	number: int
	block_id: int
	toc_index: int
	raw: bytes


@dataclass(frozen=True)
class Archive:
	name: str
	family: str
	number: int
	sha256: str
	toc_entries: int
	ids: FrozenSet[int]
	data: bytes


@dataclass(frozen=True)
class Series:
	series_id: str
	offset: int
	label: str
	source: str
	values: Tuple[int, ...]


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


def archive_name(family: str, number: int) -> str:
	return "%s%d.DAX" % (family, number)


def number_of(mon_name: str) -> int:
	m = MON_RE.match(mon_name)
	if not m:
		raise Refusal("monster archive name %r is not MON<n>CHA.DAX" % mon_name)
	return int(m.group(1))


def validate_out(install: Path, out: str) -> Path:
	dst = Path(out).resolve()
	if dst.is_file():
		raise Refusal("output path is an existing file")
	if not any(parent.name == "data" for parent in dst.parents):
		raise Refusal("output folder must have an ancestor folder named data (git-ignored)")
	inst = install.resolve()
	if dst == inst or dst.is_relative_to(inst) or inst.is_relative_to(dst):
		raise Refusal("output folder must not be inside, or contain, the install folder")
	return dst


def load_monsters(path: str) -> dict:
	p = Path(path)
	try:
		raw = json.loads(p.read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal("monsters JSON unreadable or not JSON: %s" % exc)
	if not isinstance(raw, dict) or raw.get("schema") != MONSTER_SCHEMA:
		raise Refusal("monsters JSON is not schema %s" % MONSTER_SCHEMA)
	if raw.get("schema_version") != md.SCHEMA_VERSION:
		raise Refusal("monsters JSON schema_version must be %d" % md.SCHEMA_VERSION)
	layout = raw.get("layout")
	if not isinstance(layout, dict) or layout.get("id") != LAYOUT_ID:
		raise Refusal("monsters JSON layout is not %s (the candidate table this tool reads)" % LAYOUT_ID)
	recs = raw.get("records")
	if not isinstance(recs, list) or not recs:
		raise Refusal("monsters JSON has no records")
	for i, r in enumerate(recs):
		if not isinstance(r, dict) or not all(k in r for k in ("archive", "block_id", "toc_index", "raw_sha256")):
			raise Refusal("monster record %d lacks archive, block_id, toc_index or raw_sha256" % i)
		if not isinstance(r["archive"], str) or MON_RE.match(r["archive"]) is None:
			raise Refusal("monster record %d: archive %r is not MON<n>CHA.DAX" % (i, r["archive"]))
		for k in ("block_id", "toc_index"):
			if not isinstance(r[k], int) or isinstance(r[k], bool):
				raise Refusal("monster record %d: %s must be an integer" % (i, k))
	return raw


def resolve_install(install: str, needed: Sequence[str]) -> Path:
	root = Path(install)
	if not root.is_dir():
		raise Refusal("install folder not found")
	pool = root / "POOLRAD"
	for folder in (root, pool):
		if all((folder / name).is_file() for name in needed):
			return folder
	missing = [n for n in needed if not (root / n).is_file() and not (pool / n).is_file()]
	raise Refusal("install is missing %s (looked in the folder and its POOLRAD subfolder)"
		% ", ".join(missing))


def _dax_blocks(path: Path) -> Tuple[str, List[Tuple[int, int, bytes]]]:
	try:
		return md.load_dax(path, RECORD_SIZE)
	except md.Refusal as exc:
		raise Refusal(str(exc))


def load_records(folder: Path, monsters: dict) -> List[Rec]:
	listed = {}
	for f in monsters.get("files", []) or []:
		if isinstance(f, dict) and isinstance(f.get("file"), str):
			listed[f["file"]] = f.get("sha256")
	by_file: Dict[str, Dict[int, Tuple[int, bytes]]] = {}
	for archive in sorted({r["archive"] for r in monsters["records"]}):
		sha, blocks = _dax_blocks(folder / archive)
		if listed.get(archive) and listed[archive] != sha:
			raise Refusal("%s differs from the monsters JSON (sha256 mismatch); decode the same install"
				% archive)
		by_file[archive] = {toc: (bid, raw) for toc, bid, raw in blocks}
	out: List[Rec] = []
	for i, r in enumerate(monsters["records"]):
		hit = by_file[r["archive"]].get(r["toc_index"])
		if hit is None or hit[0] != r["block_id"]:
			raise Refusal("%s: record TOC %d block %d is not in the archive"
				% (r["archive"], r["toc_index"], r["block_id"]))
		raw = hit[1]
		if hashlib.sha256(raw).hexdigest() != r["raw_sha256"]:
			raise Refusal("%s block %d: raw bytes do not match raw_sha256" % (r["archive"], r["block_id"]))
		fields = r.get("fields") if isinstance(r.get("fields"), dict) else {}
		name = fields.get("name") if isinstance(fields.get("name"), str) else "BLOCK %d" % r["block_id"]
		out.append(Rec(i, name, r["archive"], number_of(r["archive"]), r["block_id"], r["toc_index"], raw))
	return out


def _read_archive(folder: Path, family: str, number: int) -> Archive:
	name = archive_name(family, number)
	data = (folder / name).read_bytes()
	try:
		entries, _ = pe.parse_dax(data)
	except pe.EclError as exc:
		raise Refusal("%s does not parse: %s" % (name, exc))
	return Archive(name, family, number, hashlib.sha256(data).hexdigest(), len(entries),
		frozenset(e.block_id for e in entries), data)


def load_archives(folder: Path, numbers: Sequence[int]) -> Dict[int, Dict[str, Archive]]:
	return {n: {fam: _read_archive(folder, fam, n) for fam in FAMILIES} for n in numbers}


# ---------------------------------------------------------------------------
# Series and the test
# ---------------------------------------------------------------------------


def candidate_series(recs: Sequence[Rec]) -> List[Series]:
	by_offset: Dict[int, List[dict]] = {}
	for f in md.candidate_layout()["fields"]:
		if f["type"] == "u8":
			by_offset.setdefault(f["offset"], []).append(f)
	out = []
	for off in sorted(by_offset):
		fields = by_offset[off]
		names = " / ".join(f["name"] for f in fields)
		out.append(Series("field:" + names, off, "%s (raw byte %d)" % (names, off),
			"candidate field: " + fields[0]["source"],
			tuple(r.raw[off] for r in recs)))
	return out


def scan_series(recs: Sequence[Rec]) -> List[Series]:
	return [Series("byte:%03d" % off, off, "byte %d (unlabelled)" % off,
		"no GoldBox source: raw byte scan over every offset",
		tuple(r.raw[off] for r in recs)) for off in range(RECORD_SIZE)]


def control_means(values: Sequence[int], numbers: Sequence[int],
		union_by_n: Dict[int, FrozenSet[int]]) -> List[float]:
	"""Fractions for CONTROL_PERMUTATIONS shuffles of the values across records (fixed seed).

	Each record keeps its own archive number; only the values move, so a same-numbered match
	survives a shuffle only by chance.
	"""
	rng = random.Random(SHUFFLE_SEED)
	order = list(range(len(values)))
	out = []
	for _ in range(CONTROL_PERMUTATIONS):
		rng.shuffle(order)
		hits = sum(1 for i, n in enumerate(numbers) if values[order[i]] in union_by_n[n])
		out.append(hits / len(values))
	return out


def evaluate(series: Series, numbers: Sequence[int], ids_by_n: Dict[int, Dict[str, FrozenSet[int]]],
		all_ids: FrozenSet[int]) -> dict:
	union_by_n = {n: frozenset().union(*fams.values()) for n, fams in ids_by_n.items()}
	vals = series.values
	total = len(vals)
	same = 0
	anyc = 0
	fam_counts = {f: 0 for f in FAMILIES}
	base = 0.0
	for v, n in zip(vals, numbers):
		fams = ids_by_n[n]
		for f in FAMILIES:
			if v in fams[f]:
				fam_counts[f] += 1
		if v in union_by_n[n]:
			same += 1
		if v in all_ids:
			anyc += 1
		base += len(union_by_n[n]) / 256.0
	ctrl = control_means(vals, numbers, union_by_n)
	frac = same / total
	ctrl_mean = sum(ctrl) / len(ctrl)
	sep = frac - ctrl_mean
	consistent = (frac >= LINK_FRACTION and sep >= CLEAR_SEPARATION
		and len(set(numbers)) >= MIN_ARCHIVE_NUMBERS)
	return {
		"id": series.series_id,
		"offset": series.offset,
		"label": series.label,
		"source": series.source,
		"records": total,
		"distinct": len(set(vals)),
		"min": min(vals),
		"max": max(vals),
		"same_number": {"count": same, "fraction": round(frac, 4)},
		"by_family": {f: fam_counts[f] for f in FAMILIES},
		"any_archive": {"count": anyc, "fraction": round(anyc / total, 4)},
		"baseline_same_number": round(base / total, 4),
		"baseline_any_archive": round(len(all_ids) / 256.0, 4),
		"control": {"seed": SHUFFLE_SEED, "permutations": CONTROL_PERMUTATIONS,
			"mean_same_number": round(ctrl_mean, 4), "max_same_number": round(max(ctrl), 4)},
		"separation": round(sep, 4),
		"consistent": consistent,
	}


def _pick(results: List[dict]) -> Optional[int]:
	best: Optional[int] = None
	for i, r in enumerate(results):
		if not r["consistent"]:
			continue
		if best is None:
			best = i
			continue
		b = results[best]
		if (r["same_number"]["fraction"], r["separation"]) > (b["same_number"]["fraction"], b["separation"]):
			best = i
	return best


def link_rows(recs: Sequence[Rec], values: Sequence[int], ids_by_n: Dict[int, Dict[str, FrozenSet[int]]],
		archives: Dict[int, Dict[str, Archive]]) -> List[dict]:
	rows = []
	for i, rec in enumerate(recs):
		v = values[i]
		matches = [f for f in FAMILIES if v in ids_by_n[rec.number][f]]
		picture = None
		if matches:
			f = matches[0]
			picture = {"archive": archives[rec.number][f].name, "family": f, "block_id": v}
		rows.append({
			"index": i,
			"name": rec.name,
			"monster_archive": rec.archive,
			"monster_block_id": rec.block_id,
			"field_value": v,
			"picture": picture,
			"matches": [archives[rec.number][f].name for f in matches],
		})
	return rows


def duplicates(rows: Sequence[dict]) -> List[dict]:
	groups: Dict[Tuple[str, int], List[str]] = {}
	for r in rows:
		if r["picture"] is None:
			continue
		key = (r["picture"]["archive"], r["picture"]["block_id"])
		groups.setdefault(key, []).append("%s (%s block %d)" % (r["name"], r["monster_archive"],
			r["monster_block_id"]))
	return [{"archive": a, "block_id": b, "count": len(names), "records": names}
		for (a, b), names in sorted(groups.items()) if len(names) > 1]


def _block_raw(data: bytes, block_id: int) -> bytes:
	entries, base = pe.parse_dax(data)
	e = next(e for e in entries if e.block_id == block_id)
	return pe.rle_decode(data[base + e.data_offset:base + e.data_offset + e.comp_size], e.raw_size)


def render_contact(rows: Sequence[dict], arch_by_name: Dict[str, Archive]) -> Tuple[Optional[bytes], List[dict]]:
	images = []
	items: List[dict] = []
	for r in rows:
		if r["picture"] is None:
			continue
		if len(images) >= CONTACT_LIMIT:
			break
		pic = r["picture"]
		layout = pd.FAMILY_LAYOUT_HINT.get(pic["family"], "frame17-single")
		item = {"row_index": r["index"], "name": r["name"], "archive": pic["archive"],
			"block_id": pic["block_id"], "layout": layout}
		try:
			raw = _block_raw(arch_by_name[pic["archive"]].data, pic["block_id"])
			frames = pd.candidate_by_name(layout).decode(raw)
			img = pd.block_image(frames)
		except (pd._Bad, pe.EclError, ValueError, IndexError, KeyError, StopIteration, struct.error) as exc:
			item["rendered"] = False
			item["reason"] = str(exc) or type(exc).__name__
			items.append(item)
			continue
		item["rendered"] = True
		item["sheet_index"] = len(images)
		items.append(item)
		images.append(img)
	if not images:
		return None, items
	w, h, rgb = pd.contact_sheet(images)
	return pd.encode_png(w, h, rgb), items


# ---------------------------------------------------------------------------
# Run and outputs
# ---------------------------------------------------------------------------


def run(install: str, monsters_path: str, out: str) -> dict:
	dst = validate_out(Path(install), out)
	monsters = load_monsters(monsters_path)
	mon_files = sorted({r["archive"] for r in monsters["records"]})
	numbers = sorted({number_of(f) for f in mon_files})
	needed = mon_files + [archive_name(f, n) for n in numbers for f in FAMILIES]
	folder = resolve_install(install, needed)
	recs = load_records(folder, monsters)
	archives = load_archives(folder, numbers)
	ids_by_n = {n: {f: archives[n][f].ids for f in FAMILIES} for n in numbers}
	all_ids = frozenset().union(*[a.ids for n in numbers for a in archives[n].values()])
	nums = [r.number for r in recs]

	cands = candidate_series(recs)
	scan = scan_series(recs)
	results = [evaluate(s, nums, ids_by_n, all_ids) for s in cands + scan]
	n_cand = len(cands)
	best = _pick(results)
	consistent_ids = [r["id"] for r in results if r["consistent"]]

	rows: List[dict] = []
	dups: List[dict] = []
	png: Optional[bytes] = None
	contact: Optional[dict] = None
	link: Optional[dict] = None
	if best is not None:
		chosen = (cands + scan)[best]
		rows = link_rows(recs, chosen.values, ids_by_n, archives)
		dups = duplicates(rows)
		arch_by_name = {a.name: a for n in numbers for a in archives[n].values()}
		png, items = render_contact(rows, arch_by_name)
		contact = {"file": CONTACT_NAME, "images": sum(1 for i in items if i.get("rendered")),
			"items": items} if png is not None else None
		link = {"series": chosen.series_id, "label": chosen.label, "offset": chosen.offset,
			"same_number": results[best]["same_number"], "control_mean": results[best]["control"]["mean_same_number"],
			"separation": results[best]["separation"], "unlabelled": chosen.series_id.startswith("byte:")}
		verdict = "consistent link found: %s" % chosen.label
	else:
		verdict = "no consistent link found"

	rep = {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"status": STATUS,
		"tool": TOOL,
		"playable": False,
		"inputs": {
			"monsters": Path(monsters_path).name,
			"monsters_sha256": hashlib.sha256(Path(monsters_path).read_bytes()).hexdigest(),
			"monster_records": len(recs),
			"monster_files": mon_files,
			"archive_numbers": numbers,
		},
		"layout": {"id": LAYOUT_ID, "record_size": RECORD_SIZE, "source": md.POOL_LAYOUT_CANDIDATE["source"]},
		"archives": [{"name": a.name, "family": a.family, "number": a.number, "sha256": a.sha256,
			"toc_entries": a.toc_entries, "block_ids": sorted(a.ids)}
			for n in numbers for a in (archives[n][f] for f in FAMILIES)],
		"rule": {
			"same_number_fraction_min": LINK_FRACTION,
			"separation_min": CLEAR_SEPARATION,
			"archive_numbers_min": MIN_ARCHIVE_NUMBERS,
			"control": "values permuted across records, fixed seed 0x%X, %d permutations; each record keeps its own archive number"
				% (SHUFFLE_SEED, CONTROL_PERMUTATIONS),
			"baseline": "uniform 0..255: |block ids of the record's own number| / 256, averaged over records",
		},
		"candidate_fields": results[:n_cand],
		"raw_scan": results[n_cand:],
		"consistent_series": consistent_ids,
		"verdict": verdict,
		"link": link,
		"table": rows,
		"duplicates": dups,
		"contact": contact,
		"notes": NOTES,
	}
	write_outputs(rep, png, dst)
	return rep


def _pct(x: float) -> str:
	return "%.4f" % x


def _series_row(r: dict) -> str:
	sn = r["same_number"]
	bf = r["by_family"]
	return "| %s | %d | %d/%d (%s) | %d | %d | %d | %s | %s | %s | %s | %s |" % (
		r["label"], r["offset"], sn["count"], r["records"], _pct(sn["fraction"]),
		bf["CPIC"], bf["PIC"], bf["SPRIT"], _pct(r["any_archive"]["fraction"]),
		_pct(r["baseline_same_number"]), _pct(r["control"]["mean_same_number"]),
		"%+.4f" % r["separation"], "yes" if r["consistent"] else "no")


_SERIES_HEAD = [
	"| series | offset | same-number matches (fraction) | CPIC | PIC | SPRIT | any archive | baseline 0..255 | control mean | separation | consistent |",
	"|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
]


def render_md(rep: dict) -> str:
	L: List[str] = []
	L.append("# Pool of Radiance: monster record -> picture link (hypothesis check)")
	L.append("")
	L.append("Status: **%s**, `playable: false`. Schema `%s` v%d." % (STATUS, SCHEMA, SCHEMA_VERSION))
	L.append("")
	inp = rep["inputs"]
	L.append("Monster records: **%d** from %s. Archive numbers: %s. Layout: `%s` (%d bytes)."
		% (inp["monster_records"], ", ".join(inp["monster_files"]),
		   ", ".join(str(n) for n in inp["archive_numbers"]), rep["layout"]["id"], rep["layout"]["record_size"]))
	L.append("")
	L.append("Rule: a series is consistent when the same-numbered fraction is >= %.2f, the separation from "
		"the shuffled control is >= %.2f, and the records span >= %d archive numbers."
		% (LINK_FRACTION, CLEAR_SEPARATION, MIN_ARCHIVE_NUMBERS))
	L.append("")
	if rep["link"] is None:
		L.append("**Verdict: No consistent link found.** Nothing qualifies; no picture id is claimed.")
	else:
		lk = rep["link"]
		L.append("**Verdict: consistent link found** on `%s`: same-numbered fraction %s, control mean %s, "
			"separation %+.4f%s."
			% (lk["label"], _pct(lk["same_number"]["fraction"]), _pct(lk["control_mean"]), lk["separation"],
			   " (UNLABELLED byte, found by the raw scan: check it visually before trusting it)"
			   if lk["unlabelled"] else ""))
		if len(rep["consistent_series"]) > 1:
			L.append("")
			L.append("Other consistent series: %s." % ", ".join(
				s for s in rep["consistent_series"] if s != lk["series"]))
	L.append("")
	L.append("## Labelled candidate fields")
	L.append("")
	L.append("Each row is a candidate field of the Pool layout (raw byte at its offset). Sources: GoldBox "
		"monster.ts POOL_LAYOUT, full citations in the JSON (`candidate_fields[].source`).")
	L.append("")
	L.extend(_SERIES_HEAD)
	for r in rep["candidate_fields"]:
		L.append(_series_row(r))
	L.append("")
	L.append("The candidate layout has no picture-reference field. Its picture-like byte, iconSize at 108 "
		"(also read as coabSourceSize), is a size code: see the notes below.")
	L.append("")
	L.append("## Raw byte scan (unlabelled, all %d offsets; top %d shown)" % (len(rep["raw_scan"]), SCAN_SHOW))
	L.append("")
	L.extend(_SERIES_HEAD)
	top = sorted(rep["raw_scan"], key=lambda r: (-r["same_number"]["fraction"], -r["separation"], r["offset"]))
	for r in top[:SCAN_SHOW]:
		L.append(_series_row(r))
	L.append("")
	if rep["link"] is not None:
		L.append("## Linked records (%s)" % rep["link"]["label"])
		L.append("")
		L.append("| # | monster | monster archive | block | value | picture archive | block id | other matches |")
		L.append("|---:|---|---|---:|---:|---|---:|---|")
		for r in rep["table"]:
			pic = r["picture"]
			L.append("| %d | %s | %s | %d | %d | %s | %s | %s |" % (
				r["index"], r["name"], r["monster_archive"], r["monster_block_id"], r["field_value"],
				pic["archive"] if pic else "-", pic["block_id"] if pic else "-",
				", ".join(m for m in r["matches"] if not pic or m != pic["archive"]) or "-"))
		L.append("")
		L.append("## Duplicates (monsters sharing a picture block)")
		L.append("")
		if rep["duplicates"]:
			for d in rep["duplicates"]:
				L.append("- %s block %d: %s" % (d["archive"], d["block_id"], "; ".join(d["records"])))
		else:
			L.append("None: every linked picture block is used by one monster.")
		L.append("")
		L.append("## Contact sheet")
		L.append("")
		if rep["contact"]:
			L.append("`%s`: %d rendered pictures, in record order, 8 per row. Unrendered rows are listed below."
				% (CONTACT_NAME, rep["contact"]["images"]))
			bad = [i for i in rep["contact"]["items"] if not i.get("rendered")]
			for i in bad:
				L.append("- not rendered: %s (%s block %d): %s" % (i["name"], i["archive"], i["block_id"], i["reason"]))
		else:
			L.append("No picture rendered, so no contact sheet was written.")
		L.append("")
	L.append("## Notes")
	L.append("")
	for n in rep["notes"]:
		L.append("- " + n)
	L.append("")
	return "\n".join(L)


def write_outputs(rep: dict, png: Optional[bytes], out_dir: Path) -> None:
	out_dir.mkdir(parents=True, exist_ok=True)
	(out_dir / JSON_NAME).write_bytes((json.dumps(rep, indent=2, sort_keys=True) + "\n").encode("utf-8"))
	(out_dir / MD_NAME).write_bytes(render_md(rep).encode("utf-8"))
	contact = out_dir / CONTACT_NAME
	if png is not None:
		contact.write_bytes(png)
	elif contact.is_file():
		contact.unlink()


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="Hypothesis check: does a monster record point at a picture block?")
	ap.add_argument("--install", required=True, help="Pool of Radiance install folder (read only)")
	ap.add_argument("--monsters", required=True, help="monsters.json from tools/por_monster_decode.py")
	ap.add_argument("--out", required=True, help="output folder (needs an ancestor named data)")
	args = ap.parse_args(argv)
	try:
		rep = run(args.install, args.monsters, args.out)
	except Refusal as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return 2
	print(rep["verdict"])
	return 0


if __name__ == "__main__":
	sys.exit(main())
