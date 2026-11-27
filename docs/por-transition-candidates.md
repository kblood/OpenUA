# Pool of Radiance area-transition candidates from ECL (T12.6a, global ids and probes T12.6c)

**Status: CANDIDATE CENSUS, STATIC, PLUS THE TWO OBSERVED GATEWAY STEPS (one run, both directions). `playable: false`, `accepted: false`, `runtime_verified: false`.**
The only runtime evidence is the two exact transitions in [por-transition-live.md](por-transition-live.md). No ECL
instruction is shown to be the one that ran. No trigger cell and no plane-2 value is shown to cause a transition. The
probes below are for the orchestrator to run; nothing was run here (no DOSBox-X, no emulator).

Tool: `tools/por_transition_candidates.py`. Tests: `tests/test_por_transition_candidates.py` (40 synthetic pass; 2
real-install checks skipped without `OPENUA_POR_INSTALL`, and with it set all 42 pass). Output (git-ignored):
`data/work/por-transitions-global/por_transition_candidates.{json,md}`.

```sh
python tools/por_transition_candidates.py --install "PATH/TO/POOLRAD" -o data/work/por-transitions-global
```

---

## Question and answer

Which ECL instructions could change the area, what do their neighbours say about the destination and the party
position, and what should be walked next from the saved start?

**Answer (T12.6c).** Block ids resolve across the archives: every ECL id (29 distinct, 0..29) and every GEO id (29
distinct, 0..32) occurs in exactly one archive, which the tool checks on the install. So NEWECL and LOAD_FILES targets
now resolve globally, and a duplicated id is refused. Block 0 is a real block (ECL3/0), not a sentinel. Following the
cross-archive edges gives a static reach of 25 ECL blocks from ECL2/20, 24 of them through a hypothesis edge. The
one instruction that fits the observed E step is ECL2/20 `NEWECL 0` at 0x005F, but it is a hypothesis. Its only
party-word evidence is a facing compare, and the instruction is not shown to run. **From the arrival cell (0,4) in
GEO3/0, the unconditional passability rule gives no walk-out exit except the observed gateway.** The arrival
region has 223 cells. The probes are therefore walks onto event cells and bump tests of the separating edges, which
test the rule.

## Established and not established

**Established (static, from the install and the bytes):**

- Each ECL id present (29 distinct ids, 0..29) is in exactly one of `ECL1..8.DAX`; each GEO id present (29 distinct
  ids, 0..32) is in exactly one of `GEO1..8.DAX`. `static_id_check.static_fact_holds` is true; the check reads every TOC entry.
- ECL2/20 holds `NEWECL 0` at 0x005F and `NEWECL 29` at 0x006A. Both are gated on a `COMPARE` of 0xC04D (facing,
  hypothesis mapping) with literal 1, then an `IF_EQ` (0x005F) or `IF_NE` (0x006A).
- ECL3/0 holds `NEWECL 20` at 0x0064, after no party compare. That is the only static path back to ECL2/20 found.
- GEO2/20 (15,4) has an east door-1 edge (slot 11). GEO3/0 (0,4) has a west door-1 edge (slot 1). Both are passable
  under the rule and both are the observed gateway.
- Under the rule, the region reached from GEO3/0 (0,4) facing E has 223 cells. Its only boundary exit is the west
  gateway. It has no door-2 or door-3 edge inside it. It has 91 cells with a non-zero plane-2 value (excluding the
  arrival cell) and 89 blocked edges that separate it from the rest of the map.

**Observed live (exact pairs only; `docs/por-transition-live.md`, one run, both directions):**

- GEO2/20 (15,4) facing E, step forward -> GEO3/0 (0,4) facing E (facing kept). Party at 0,4 E; the gateway text printed.
- GEO3/0 (0,4) facing W, step forward -> GEO2/20 (15,4) facing W (facing kept).

These two pairs are the only observed-live labels. No instruction is observed-live. In particular ECL2/20 0x005F is
not shown to be the instruction that ran.

**Not established:**

- Which instruction produced either observed step. ECL2/20 0x005F (to ECL3/0) and ECL3/0 0x0064 (to ECL2/20) are the
  natural hypotheses. They are not shown to run.
- That a NEWECL crosses archives. The cross-archive reading is a hypothesis; it is followed in the graph, labelled.
- Which GEO block is loaded for the observed steps. The pairing of ECL n/b with GEO n/b is a hypothesis, which the
  notes confirm only for 2/20.
- The meaning of the facing literal in the compare at 0x0051 (byte code E=2 or index code E=1). See "Party-word
  ties".
- Whether any plane-2 event or any blocked edge changes the map or the party. Both are the probes below.
- Whether door-0 walls (slot not 0) are solid. The rule assumes it (`MAP_RULES`); no observation shows it.
- The trigger for any candidate, and the cell any candidate is bound to.

## Method

- **Global ids.** `static_id_check` verifies the static fact over every TOC entry. `resolve_id` resolves a target
  first in the source archive (as before), then in the other archives. It returns `exists-cross-archive` when exactly
  one other archive holds the id (a hypothesis), `refused-duplicate` when more than one archive holds it (not
  resolved, not followed), `sentinel` for literal 255 (the filler operand; it is never looked up, and no block 255 is
  in the install), `absent`, or `not-literal`. Block 0 is an ordinary id.
- **Load targets.** A LOAD_FILES (opcode 0x21) with the block-load pattern (operands `[block, 2, 255]`) resolves its
  GEO block the same way. The target area is the archive that holds it. The script is the ECL block with the same id in
  that area (pairing hypothesis).
- **Graph.** Nodes are ECL blocks. Same-archive NEWECL costs 0. Cross-archive NEWECL costs 1 and is a hypothesis
  edge. A load to a block with a script costs 1 (a hypothesis if the GEO is in another area). Every reached node
  records its best path and whether that path uses a hypothesis edge. Edges not followed are in `frontier` with the
  reason.
- **Party-word ties** (`static-candidate`). For each NEWECL or LOAD_FILES, the COMPARE / COMPARE_AND instructions in
  a window of 12 instructions that read 0xC04B (x), 0xC04C (y) and 0xC04D (facing) give literals. A facing tie needs
  the **governing compare** (the nearest compare before the instruction) to read 0xC04D, and the **immediate IF_\***
  to say the instruction runs on EQUAL. Only then is a (cell, facing) edge given, shown under the byte reading
  (N0 E2 S4 W6) and the index reading (N0 E1 S2 W3). A not-equal branch gives no edge. The compare and branch offsets
  are listed for each tie.
- **Routes inside one map** (`route_search`). Keys are `left` (turn left: W->S->E->N->W) and `up` (forward).
  Passability is the unconditional rule of `por_map._passable_unconditionally` (slot 0 or door 1). Breadth-first, so
  the key sequence to each cell or edge is the shortest under the rule. Door-1 edges crossed are listed.

## Results

| Item | Count |
|---|---:|
| Static id check (ECL / GEO ids, each in exactly one archive) | 29 / 29, holds |
| Candidates (all types) | 282 |
| load-geo (0x21) / new-ecl (0x20) / position-set writes | 42 / 68 / 172 |
| load-geo with an existing GEO destination (same or other area; block id differs or area differs) | 8 |
| new-ecl with an existing target (same archive 29, cross-archive 32 = hypothesis) | 61 |
| new-ecl refused (id in several archives) | 0 |
| new-ecl to block 0 (followed, not a sentinel) | 7 |
| Ties that bind a (cell, facing) edge | 0 |
| Ties with a facing under equal sense (ECL2/20 0x005F, index reading E; no x or y bound) | 1 |
| ECL blocks reached from ECL2/20 by the static graph | 25 (24 through a hypothesis edge) |
| Map-edge exits reachable from the start, GEO2/20 | 1 (the east door-1 edge at (15,4)) |
| Passable exits from GEO3/0 (0,4) facing E besides the gateway | 0 |
| Walk coverage: blocks ending in the walk, conservative / spec-menus | 0 / 1 of 29 |
| Mean share of each block body walked, conservative / spec-menus | 0.113 / 0.642 |

Walk coverage is unchanged from T12.6a. Candidates in the unwalked part of each body are not in the census.

## Static graph from ECL2/20

The start is ECL2/20. Its own edges, followed or not:

| Offset | Instruction | Target | Status | Followed | Tie (compare offsets) |
|---|---|---|---|---|---|
| 0x005F | NEWECL 0 | ECL3/0 | exists-cross-archive | yes, HYPOTHESIS | facing-only, equal sense, index reading E; compare 0x0051 (facing=1); branch IF_EQ 0x005E |
| 0x006A | NEWECL 29 | ECL8/29 | exists-cross-archive | yes, HYPOTHESIS | not-equal-facing (not E on the index reading); branch IF_NE 0x0069 |
| 0x018D | LOAD_FILES 20, 2, 255 | GEO2/20 | exists (self-load) | no (same block) | unbound |

The 0x005F tie is the only one in the census that carries a facing under equal sense. Its x and y are not bound by any
compare in the window, so it is not a cell. The facing reading under the byte code is not available, because literal 1
is not a facing code (N0 E2 S4 W6).

Two cautions on 0x006A. It runs on a facing that is not E, which would include the observed W step at (15,4) (the
notes record it moving to 14,4 with no transition). So either ECL2/20 is not run on every step, or the branch is not the
one that runs. Both readings are untested.

The reached blocks, with the cost, the route from ECL2/20 (hypothesis edges marked), and each NEWECL or LOAD_FILES edge
with its static target. A "followed" edge is one the graph uses; "not followed" edges are either the same block or a
case in `frontier`. Operands in brackets are the instruction's literal values; values above 255 are memory references
shown as the address (for example 0x6E82).

| Block | Cost | Route from ECL2/20 (HYP = hypothesis edge) | Edge: offset, instruction [operands] → target (status; followed / HYP) · nearby party compares (field=literal@offset) · branches in window · tie |
|---|---:|---|---|
| ECL2/20 | 0 | start | 0x005F NEWECL [0] → ECL3/0 (exists-cross-archive; HYP) · compares: facing=1@0x0051 · branches: 0x003C, 0x0057, 0x005E, 0x0062, 0x0069 · tie: facing-only; sense equal; facing byte - / index E<br>0x006A NEWECL [29] → ECL8/29 (exists-cross-archive; HYP) · compares: facing=1@0x0051 · branches: 0x0057, 0x005E, 0x0062, 0x0069 · tie: not-equal-facing; sense not-equal<br>0x018D LOAD_FILES [20, 2, 255] → GEO2/20 (exists; not followed) · compares: none · branches: 0x0166, 0x0179, 0x01A1, 0x01B1, 0x01B9 · tie: unbound |
| ECL3/0 | 1 | ECL2/20 → ECL3/0 (HYP) | 0x0057 LOAD_FILES [255, 255, 127] → none (sentinel; not followed) · compares: none · branches: 0x0028, 0x0042, 0x0076, 0x007E, 0x008B · tie: unbound<br>0x0064 NEWECL [20] → ECL2/20 (exists-cross-archive; HYP) · compares: none · branches: 0x0028, 0x0042, 0x0076, 0x007E, 0x008B, 0x009B · tie: unbound<br>0x020C LOAD_FILES [0, 0, 0] → GEO3/0 (exists; not followed) · compares: none · branches: 0x0220, 0x022B, 0x0248 · tie: unbound<br>0x02DE LOAD_FILES [255, 255, 127] → none (sentinel; not followed) · compares: none · branches: 0x02AE, 0x02B6, 0x02EB, 0x02F2, 0x02FC, 0x0301 · tie: unbound<br>0x02F3 NEWECL [21] → ECL4/21 (exists-cross-archive; HYP) · compares: none · branches: 0x02B6, 0x02EB, 0x02F2, 0x02FC, 0x0301 · tie: unbound; sense equal<br>0x0318 NEWECL [26] → ECL7/26 (exists-cross-archive; HYP) · compares: facing=0@0x0345 · branches: 0x02EB, 0x02F2, 0x02FC, 0x0301, 0x034B · tie: unbound<br>0x032D NEWECL [26] → ECL7/26 (exists-cross-archive; HYP) · compares: facing=0@0x0345 · branches: 0x02FC, 0x0301, 0x034B, 0x0353 · tie: unbound<br>0x0342 NEWECL [27] → ECL8/27 (exists-cross-archive; HYP) · compares: facing=0@0x0345 · branches: 0x034B, 0x0353, 0x0364 · tie: unbound |
| ECL8/29 | 1 | ECL2/20 → ECL8/29 (HYP) | 0x0049 NEWECL [0x6E82] → none (not-literal) (not-literal; not followed) · compares: facing=0@0x0076 · branches: 0x0020, 0x005C, 0x0071, 0x0081 · tie: unbound<br>0x035D LOAD_FILES [29, 2, 255] → GEO8/29 (exists; not followed) · compares: none · branches: 0x0333, 0x0358, 0x03A3 · tie: unbound<br>0x036C LOAD_FILES [32, 2, 255] → GEO8/32 (exists; not followed) · compares: none · branches: 0x0358, 0x03A3, 0x03B8 · tie: unbound<br>0x068E LOAD_FILES [29, 2, 255] → GEO8/29 (exists; not followed) · compares: none · branches: 0x06A6 · tie: unbound<br>0x096C LOAD_FILES [29, 255, 255] → GEO8/29 (exists; not followed) · compares: none · branches: 0x099F · tie: unbound<br>0x15B1 LOAD_FILES [32, 2, 255] → GEO8/32 (exists; not followed) · compares: none · branches: 0x1541, 0x15CF, 0x1608 · tie: unbound |
| ECL4/21 | 2 | ECL2/20 → ECL3/0 → ECL4/21 (HYP) | 0x0091 NEWECL [0] → ECL3/0 (exists-cross-archive; HYP) · compares: none · branches: 0x005D, 0x00CE · tie: unbound<br>0x017E LOAD_FILES [21, 2, 255] → GEO4/21 (exists; not followed) · compares: none · branches: 0x0192 · tie: unbound<br>0x02D2 LOAD_FILES [255, 16, 255] → none (sentinel; not followed) · compares: none · branches: 0x01EA, 0x01F5, 0x028D · tie: unbound<br>0x0303 LOAD_FILES [255, 2, 255] → none (sentinel; not followed) · compares: none · branches: 0x028D · tie: unbound |
| ECL7/17 | 2 | ECL2/20 → ECL3/0 → ECL7/26 → ECL7/17 (HYP) | none in the walked part |
| ECL7/22 | 2 | ECL2/20 → ECL3/0 → ECL7/26 → ECL7/22 (HYP) | none in the walked part |
| ECL7/26 | 2 | ECL2/20 → ECL3/0 → ECL7/26 (HYP) | 0x00B6 NEWECL [27] → ECL8/27 (exists-cross-archive; HYP) · compares: none · branches: 0x005C, 0x00EE · tie: unbound<br>0x00E4 NEWECL [25] → ECL6/25 (exists-cross-archive; HYP) · compares: none · branches: 0x00EE, 0x0100 · tie: unbound<br>0x035B NEWECL [17] → ECL7/17 (exists; followed) · compares: none · branches: 0x02F4 · tie: unbound<br>0x03FC NEWECL [14] → ECL3/14 (exists-cross-archive; HYP) · compares: none · branches: none · tie: unbound<br>0x041C NEWECL [10] → ECL4/10 (exists-cross-archive; HYP) · compares: none · branches: none · tie: unbound<br>0x04FC NEWECL [14] → ECL3/14 (exists-cross-archive; HYP) · compares: none · branches: none · tie: unbound<br>0x051C NEWECL [24] → ECL1/24 (exists-cross-archive; HYP) · compares: none · branches: none · tie: unbound<br>0x053C NEWECL [0] → ECL3/0 (exists-cross-archive; HYP) · compares: none · branches: none · tie: unbound<br>0x0600 NEWECL [18] → ECL1/18 (exists-cross-archive; HYP) · compares: none · branches: none · tie: unbound<br>0x0620 NEWECL [2] → ECL4/2 (exists-cross-archive; HYP) · compares: none · branches: none · tie: unbound<br>0x071C NEWECL [22] → ECL7/22 (exists; followed) · compares: none · branches: none · tie: unbound<br>0x07D4 LOAD_FILES [127, 127, 127] → none (absent; not followed) · compares: none · branches: 0x07E7, 0x07FB, 0x080F · tie: unbound<br>0x0C71 LOAD_FILES [26, 2, 255] → GEO7/26 (exists; not followed) · compares: none · branches: 0x0CEA · tie: unbound<br>0x0C91 NEWECL [26] → ECL7/26 (exists; followed) · compares: none · branches: 0x0CEA · tie: unbound<br>0x11EF LOAD_FILES [5, 5, 0] → GEO5/5 (exists-cross-archive; HYP) · compares: none · branches: 0x118A, 0x1191, 0x1228 · tie: unbound<br>0x1200 NEWECL [26] → ECL7/26 (exists; followed) · compares: none · branches: 0x118A, 0x1191, 0x1228 · tie: unbound |
| ECL8/13 | 2 | ECL2/20 → ECL3/0 → ECL8/27 → ECL8/13 (HYP) | 0x001D LOAD_FILES [13, 2, 255] → GEO8/13 (exists; not followed) · compares: facing=0@0x0031, facing=3@0x004C · branches: 0x003C, 0x0044, 0x0057 · tie: unbound<br>0x0122 NEWECL [27] → ECL8/27 (exists; followed) · compares: none · branches: 0x00EB, 0x0109, 0x011D, 0x012B, 0x0136 · tie: unbound<br>0x019F NEWECL [27] → ECL8/27 (exists; followed) · compares: none · branches: 0x012B, 0x0136, 0x01A8, 0x01B4 · tie: unbound |
| ECL8/16 | 2 | ECL2/20 → ECL3/0 → ECL8/27 → ECL8/16 (HYP) | 0x02AB NEWECL [?] → none (not-literal) (not-literal; not followed) · compares: none · branches: 0x02A4, 0x02A5, 0x02A6 · tie: unbound<br>0x0316 LOAD_FILES [16, 2, 255] → GEO8/16 (exists; not followed) · compares: none · branches: 0x0302, 0x03C5 · tie: unbound<br>0x03D7 NEWECL [27] → ECL8/27 (exists; followed) · compares: none · branches: 0x03C5, 0x03D0, 0x03E0, 0x03EB, 0x0447 · tie: unbound<br>0x0467 LOAD_FILES [30, 2, 255] → GEO8/30 (exists; not followed) · compares: none · branches: 0x03EB, 0x0447, 0x04A2 · tie: unbound |
| ECL8/27 | 2 | ECL2/20 → ECL3/0 → ECL8/27 (HYP) | 0x00D0 NEWECL [26] → ECL7/26 (exists-cross-archive; HYP) · compares: none · branches: 0x009B, 0x00DA · tie: unbound<br>0x030A NEWECL [16] → ECL8/16 (exists; followed) · compares: none · branches: 0x0314, 0x031C · tie: unbound<br>0x04DD NEWECL [13] → ECL8/13 (exists; followed) · compares: none · branches: none · tie: unbound<br>0x056F NEWECL [0] → ECL3/0 (exists-cross-archive; HYP) · compares: none · branches: none · tie: unbound<br>0x05A1 LOAD_FILES [127, 127, 127] → none (absent; not followed) · compares: none · branches: 0x05BB, 0x05CF · tie: unbound<br>0x09DB LOAD_FILES [27, 2, 255] → GEO8/27 (exists; not followed) · compares: none · branches: none · tie: unbound<br>0x09FB NEWECL [27] → ECL8/27 (exists; followed) · compares: none · branches: 0x0A7E · tie: unbound<br>0x0F4C NEWECL [27] → ECL8/27 (exists; followed) · compares: none · branches: 0x0EEE, 0x0F7A · tie: unbound |
| ECL1/18 | 3 | ECL2/20 → ECL3/0 → ECL7/26 → ECL1/18 (HYP) | 0x0073 LOAD_FILES [18, 2, 255] → GEO1/18 (exists; not followed) · compares: none · branches: 0x0040, 0x004D, 0x008D, 0x0095 · tie: unbound<br>0x00EE NEWECL [9] → ECL2/9 (exists-cross-archive; HYP) · compares: none · branches: 0x00AD, 0x00C1 · tie: unbound<br>0x00F8 NEWECL [29] → ECL8/29 (exists-cross-archive; HYP) · compares: none · branches: 0x00C1, 0x0122 · tie: unbound<br>0x0102 NEWECL [2] → ECL4/2 (exists-cross-archive; HYP) · compares: none · branches: 0x0122, 0x0129 · tie: unbound<br>0x0118 NEWECL [26] → ECL7/26 (exists-cross-archive; HYP) · compares: none · branches: 0x0122, 0x0129, 0x0136 · tie: unbound |
| ECL1/24 | 3 | ECL2/20 → ECL3/0 → ECL7/26 → ECL1/24 (HYP) | 0x007D LOAD_FILES [0x6E79, 2, 255] → none (variable-block-id; not followed) · compares: none · branches: 0x0045, 0x0069, 0x0076, 0x008B, 0x0096 · tie: unbound<br>0x00A5 NEWECL [0x6E7D] → none (not-literal) (not-literal; not followed) · compares: none · branches: 0x0076, 0x008B, 0x0096 · tie: unbound |
| ECL3/14 | 3 | ECL2/20 → ECL3/0 → ECL7/26 → ECL3/14 (HYP) | 0x0062 NEWECL [26] → ECL7/26 (exists-cross-archive; HYP) · compares: none · branches: 0x0022, 0x003C · tie: unbound<br>0x0078 NEWECL [26] → ECL7/26 (exists-cross-archive; HYP) · compares: none · branches: 0x003C, 0x00F1 · tie: unbound<br>0x0085 NEWECL [24] → ECL1/24 (exists-cross-archive; HYP) · compares: none · branches: 0x00F1, 0x00FC · tie: unbound<br>0x1C9B LOAD_FILES [14, 2, 255] → GEO3/14 (exists; not followed) · compares: none · branches: 0x1C86 · tie: unbound |
| ECL4/2 | 3 | ECL2/20 → ECL3/0 → ECL7/26 → ECL4/2 (HYP) | 0x0022 LOAD_FILES [2, 2, 255] → GEO4/2 (exists; not followed) · compares: none · branches: 0x0036, 0x0051 · tie: unbound<br>0x0087 NEWECL [18] → ECL1/18 (exists-cross-archive; HYP) · compares: none · branches: 0x0051, 0x0063 · tie: unbound<br>0x0091 NEWECL [15] → ECL2/15 (exists-cross-archive; HYP) · compares: none · branches: 0x0063 · tie: unbound<br>0x00A7 NEWECL [26] → ECL7/26 (exists-cross-archive; HYP) · compares: none · branches: 0x0116, 0x012A · tie: unbound |
| ECL4/10 | 3 | ECL2/20 → ECL3/0 → ECL7/26 → ECL4/10 (HYP) | 0x0046 NEWECL [26] → ECL7/26 (exists-cross-archive; HYP) · compares: facing=0@0x0081 · branches: 0x0028, 0x0073, 0x007F, 0x008C · tie: unbound<br>0x0180 LOAD_FILES [10, 2, 255] → GEO4/10 (exists; not followed) · compares: none · branches: 0x014B, 0x019A, 0x01B8 · tie: unbound |
| ECL5/5 | 3 | ECL2/20 → ECL3/0 → ECL7/26 → ECL5/5 (HYP) | 0x01DA LOAD_FILES [0x6E82, 2, 255] → none (variable-block-id; not followed) · compares: none · branches: 0x019C, 0x01AD, 0x01BE, 0x01CF · tie: unbound |
| ECL6/1 | 3 | ECL2/20 → ECL3/0 → ECL7/26 → ECL6/25 → ECL6/1 (HYP) | 0x0045 NEWECL [25] → ECL6/25 (exists; followed) · compares: none · branches: 0x0022, 0x0036, 0x003E, 0x004F, 0x005A, 0x0065 · tie: unbound<br>0x0F70 NEWECL [25] → ECL6/25 (exists; followed) · compares: none · branches: 0x1023, 0x102E · tie: unbound<br>0x1DD0 LOAD_FILES [1, 2, 255] → GEO6/1 (exists; not followed) · compares: none · branches: 0x1DA8, 0x1DE3 · tie: unbound |
| ECL6/19 | 3 | ECL2/20 → ECL3/0 → ECL7/26 → ECL6/25 → ECL6/19 (HYP) | 0x0070 NEWECL [25] → ECL6/25 (exists; followed) · compares: none · branches: 0x0029, 0x007D, 0x0091, 0x0099 · tie: unbound<br>0x0C67 NEWECL [25] → ECL6/25 (exists; followed) · compares: none · branches: none · tie: unbound |
| ECL6/25 | 3 | ECL2/20 → ECL3/0 → ECL7/26 → ECL6/25 (HYP) | 0x00B2 NEWECL [26] → ECL7/26 (exists-cross-archive; HYP) · compares: none · branches: 0x003A, 0x00BC · tie: unbound<br>0x03BB NEWECL [19] → ECL6/19 (exists; followed) · compares: none · branches: 0x02BC, 0x03C5 · tie: unbound<br>0x051A NEWECL [1] → ECL6/1 (exists; followed) · compares: none · branches: 0x048F, 0x049A, 0x0524, 0x0554, 0x055F · tie: unbound<br>0x06A1 NEWECL [28] → ECL6/28 (exists; followed) · compares: none · branches: 0x0572, 0x06AB · tie: unbound<br>0x07AD LOAD_FILES [127, 127, 127] → none (absent; not followed) · compares: none · branches: 0x07C7, 0x07DB · tie: unbound<br>0x0BF6 LOAD_FILES [25, 2, 255] → GEO6/25 (exists; not followed) · compares: none · branches: 0x0C5E · tie: unbound<br>0x0C16 NEWECL [25] → ECL6/25 (exists; followed) · compares: none · branches: 0x0C5E · tie: unbound<br>0x122C LOAD_FILES [4, 4, 0] → GEO5/4 (exists-cross-archive; HYP) · compares: none · branches: 0x11C0 · tie: unbound<br>0x123D NEWECL [25] → ECL6/25 (exists; followed) · compares: none · branches: 0x11C0, 0x126A · tie: unbound |
| ECL6/28 | 3 | ECL2/20 → ECL3/0 → ECL7/26 → ECL6/25 → ECL6/28 (HYP) | 0x004A NEWECL [25] → ECL6/25 (exists; followed) · compares: none · branches: 0x0022, 0x003C · tie: unbound<br>0x085D NEWECL [25] → ECL6/25 (exists; followed) · compares: none · branches: 0x0761, 0x0888 · tie: unbound<br>0x0AB0 NEWECL [25] → ECL6/25 (exists; followed) · compares: none · branches: 0x0A93, 0x0B08, 0x0B13 · tie: unbound<br>0x1CFF NEWECL [25] → ECL6/25 (exists; followed) · compares: none · branches: 0x1D2D, 0x1D38 · tie: unbound<br>0x1DA2 LOAD_FILES [28, 2, 255] → GEO6/28 (exists; not followed) · compares: none · branches: 0x1D86, 0x1DAF, 0x1DCF · tie: unbound |
| ECL2/9 | 4 | ECL2/20 → ECL3/0 → ECL7/26 → ECL1/18 → ECL2/9 (HYP) | 0x03A2 NEWECL [0x6E79] → none (not-literal) (not-literal; not followed) · compares: y=0@0x0381 · branches: 0x0370, 0x0387, 0x03DA, 0x03EE · tie: partial<br>0x07BB LOAD_FILES [9, 2, 255] → GEO2/9 (exists; not followed) · compares: none · branches: 0x0795, 0x07B9, 0x080F, 0x0820 · tie: unbound<br>0x0CA2 NEWECL [6] → ECL5/6 (exists-cross-archive; HYP) · compares: none · branches: 0x0CD6 · tie: unbound |
| ECL2/15 | 4 | ECL2/20 → ECL3/0 → ECL7/26 → ECL4/2 → ECL2/15 (HYP) | 0x0205 NEWECL [0x6E7F] → none (not-literal) (not-literal; not followed) · compares: none · branches: 0x01D9 · tie: unbound<br>0x02A2 LOAD_FILES [15, 2, 255] → GEO2/15 (exists; not followed) · compares: none · branches: 0x029A, 0x02B7, 0x0310 · tie: unbound |
| ECL5/3 | 4 | ECL2/20 → ECL3/0 → ECL7/26 → ECL6/25 → ECL5/4 → ECL5/3 (HYP) | 0x01A4 NEWECL [0x6E79] → none (not-literal) (not-literal; not followed) · compares: facing=1@0x01B9, facing=3@0x01C9, facing=0@0x01D9 · branches: 0x0173, 0x0191, 0x01C4, 0x01D4, 0x01E4 · tie: unbound<br>0x0316 LOAD_FILES [0x6E82, 2, 255] → none (variable-block-id; not followed) · compares: none · branches: 0x030A · tie: unbound |
| ECL5/4 | 4 | ECL2/20 → ECL3/0 → ECL7/26 → ECL6/25 → ECL5/4 (HYP) | 0x01B4 NEWECL [3] → ECL5/3 (exists; followed) · compares: none · branches: 0x0198, 0x01A8, 0x01BB, 0x01C9, 0x01DA, 0x01EA · tie: unbound<br>0x0277 LOAD_FILES [4, 2, 255] → GEO5/4 (exists; not followed) · compares: none · branches: 0x0251, 0x0275, 0x028B, 0x02A0 · tie: unbound<br>0x0B59 LOAD_FILES [255, 16, 255] → none (sentinel; not followed) · compares: none · branches: none · tie: unbound<br>0x0B96 LOAD_FILES [255, 2, 255] → none (sentinel; not followed) · compares: none · branches: none · tie: unbound |
| ECL5/6 | 5 | ECL2/20 → ECL3/0 → ECL7/26 → ECL1/18 → ECL2/9 → ECL5/6 (HYP) | 0x0297 NEWECL [0x6E79] → none (not-literal) (not-literal; not followed) · compares: facing=2@0x026A · branches: 0x0262, 0x0270, 0x029F, 0x02AD, 0x02BE, 0x02CE · tie: partial<br>0x0368 LOAD_FILES [6, 2, 255] → GEO5/6 (exists; not followed) · compares: none · branches: 0x035A, 0x0380 · tie: unbound |

The full per-edge record, with the nearby compares and branches and their offsets, is in the JSON
(`reached_blocks[].edges[]`) and in the Markdown report. Frontier edges (not followed) are listed in
`static_graph.frontier`: 13 in total, 7 NEWECL targets that are not literal (variables), 3 LOAD_FILES block ids that are
not literal, and 3 GEO blocks with no ECL script in the target area. Six LOAD_FILES with filler operands (255 or 127,
shown as `none (sentinel)` or `none (absent)` in the table) are not followed and are not in `frontier`.

The static shortlist of block-change loads is now 4 entries, all behind a hypothesis edge or not reached:
ECL8/29 0x036C and 0x15B1 (`[32,2,255]` to GEO8/32, cost 1, hypothesis; the script of GEO8/32 is absent), ECL8/16
0x0467 (`[30,2,255]` to GEO8/30, cost 2, hypothesis; script absent), and ECL5/7 0x01C4 (`[3,2,255]` to GEO5/3, not
reached). None has a trigger cell. None is probed from the shortlist.

## Next live probes (at most 8; the orchestrator runs them)

The save is `GEO2/20 (15,4) facing W`. The observed gateway is `left, left, up` (observed-live for that exact pair). From
(0,4) facing E in GEO3/0, the keys below are the shortest under the unconditional rule. Each key list starts with the observed prefix `left, left, up`, and ends with the key that tests the cell or
edge (for a bump, the `up` that presses the blocked edge).

Ordering: exits first (none exist), then the nearest walks onto non-zero plane-2 cells (up to four), then bump tests of
the separating edges, map edges first. No probe has a predicted destination.

| # | Kind | Keys from the save (prefix + in-map keys) | Cell path (arrival first) | Exit / cell | Predicted destination |
|---:|---|---|---|---|---|
| 1 | event | left, left, up, up, left, up | (0,4) E > (1,4) E > (1,4) N > (1,3) N | (1,3) N, event cell: plane-2 135 (no exit) | none |
| 2 | event | left, left, up, up, up, up | (0,4) E > (1,4) E > (2,4) E > (3,4) E | (3,4) E, event cell: plane-2 26 (no exit) | none |
| 3 | event | left, left, up, up, left, up, up | (0,4) E > (1,4) E > (1,4) N > (1,3) N > (1,2) N | (1,2) N, event cell: plane-2 128 (no exit) | none |
| 4 | event | left, left, up, up, up, up, up | (0,4) E > (1,4) E > (2,4) E > (3,4) E > (4,4) E | (4,4) E, event cell: plane-2 155 (no exit) | none |
| 5 | bump | left, left, up, left, up, left, up | (0,4) E > (0,4) N > (0,3) N > (0,3) W | (0,3) W, blocked: slot 4 door 0 (map edge) | none |
| 6 | bump | left, left, up, left, up, up, left, up | (0,4) E > (0,4) N > (0,3) N > (0,2) N > (0,2) W | (0,2) W, blocked: slot 2 door 0 (map edge) | none |
| 7 | bump | left, left, up, left, up, up, up, up, up | (0,4) E > (0,4) N > (0,3) N > (0,2) N > (0,1) N > (0,0) N | (0,0) N, blocked: slot 15 door 0 (map edge) | none |
| 8 | bump | left, left, up, left, up, up, up, left, up | (0,4) E > (0,4) N > (0,3) N > (0,2) N > (0,1) N > (0,1) W | (0,1) W, blocked: slot 4 door 0 (map edge) | none |

What each kind tests:

- **event**: walks onto a reached cell whose plane-2 value is not 0. The notes read plane 2 as an event id, which is
  hypothesis D (not established). The observed gateway cell (0,4) had 25, and its text printed on arrival. Walking onto
  a cell with a value is the test of whether such an event changes the map or the party. Predicted destination: none.
- **bump**: presses forward at a blocked edge that separates the reached region. The rule says the edge is blocked
  (slot not 0, door 0: a solid wall, an assumption in `MAP_RULES`). A move, a transition or a menu would falsify the
  rule for that edge. Predicted destination: none.

Assumptions for every probe: the observed gateway step puts the party at (0,4) facing E in GEO3/0 (observed for that
step only); GEO3/0 is the map that step loads (observed for that step only); plane-2 events on walked cells may print
text and wait for a key (the observed gateway did; keys still worked while the text was up).

Expected outcomes and what they would mean (no outcome is predicted):

- An event walk that changes the map would be the first transition not at the gateway. The record would be the cell,
  the plane-2 value, the text, and the party bytes.
- A bump that moves the party or changes the map would falsify the "door-0 wall is solid" rule, and the reach would
  need recomputing.
- No change on any probe would leave the static graph with one observed edge. The static route from ECL3/0 back to
  ECL2/20 (0x0064) would stay a candidate with no trigger.

## Party-word ties (T12.6c)

The mapping 0xC04B x, 0xC04C y, 0xC04D facing is a hypothesis from `docs/por-ecl-var-refs.md`. The tie rule requires
the facing compare to govern the instruction and the branch to say equal. In the retail install this gives one
facing-only tie (ECL2/20 0x005F) and one not-equal tie (0x006A). No tie binds a cell. A tie does not establish that
the compare ran or that its literal is a facing. Two values are not explained: the literal 1 is a facing only on the
index reading, and the compare operands (`[party word, literal]`) and the branch senses are read from the GoldBox
opcode table (`por_ecl.OPCODES`), not verified.

## Not claimed

- No candidate is shown to change the area, except the two observed-live pairs.
- No trigger cell and no plane-2 value is shown to cause a transition.
- No FRUA module, event, passage or GEO assignment is written.
- Opcode names are the decoder's GoldBox-derived labels and assign no semantics.
- The instruction that ran for the observed gateway is not shown. ECL2/20 0x005F is a hypothesis.
- No emulator or GUI run was made in this step.

## Found wrong or limited, not fixed

- **The "onward" route the brief asked for does not exist under the rule.** The GEO3/0 arrival region has no passable
  exit besides the gateway, so the probes are event walks and bump tests. This is a finding about the rule, not a tool
  bug. It would be wrong to read a bump as a transition, or to read a missing transition as a rule.
- **The graph follows block-change loads without the block-load pattern.** `dest_ok` does not check operands 2 and 3, so
  loads such as ECL7/26 0x11EF `[5,5,0]` to GEO5/5 and ECL6/25 0x122C `[4,4,0]` to GEO5/4 are followed as hypothesis
  edges. Only the shortlist checks the pattern. This is how the T12.6a graph already behaved for same-archive loads; it
  was not changed.
- **Memory references are shown as address words in decimal in some fields** (for example 28290 for 0x6E82 in the report
  tables). The JSON `operands` keep the raw word. Not fixed.
- **The gateway text is not located.** "YOU ARE BY THE GATEWAY TO THE UNSETTLED AREAS" is in the observed-text list, but
  ECL3/0's spec walk stops at 0x074C and its PRINT list does not contain it. Its script is not found. Walk coverage is
  the cause. The text is kept for reference and cannot label any candidate observed-live.
- **The 0xC04E word is not mapped.** It appears in a COMPARE_AND pair (for example ECL3/0 0x0080) and is not in
  `PARTY_WORDS`, so it is ignored in ties.
- **Pairing is still a hypothesis.** The script for a GEO block is the ECL block with the same id in the GEO's area. Only
  ECL2/20 with GEO2/20 is observed to pair.
- **The shortlist no longer carries per-candidate probes.** The T12.6a assignment of probes to cost-0 candidates was
  removed, because no candidate is cost 0 now; the probes are in `next_live_probes`.
