# Pool of Radiance: GEO plane-2 descriptor consumer probe
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: static evidence only. `playable: false`. `mappings: []`. `consumer_established: false`.**

Tool: `tools/por_geo_descriptor_probe.py`. Tests: `tests/test_por_geo_descriptor_probe.py`
(17 tests: 16 synthetic, 1 retail anchor gated on `OPENUA_POR_INSTALL`).

## Question and answer

> Does PoR's own code establish how a GEO cell's plane-2 byte (the per-cell descriptor,
> kept raw by `tools/por_map.py`) is consumed or translated?

**Not established.** The retail bytes establish a path from a PoR-owned code root to the
descriptor-sized DGROUP byte `0x6AB1`, and they establish that the ECL memory getter
reads it. They do not establish that the value written to `0x6AB1` is the GEO plane-2
byte of the current cell. The value comes from a far call whose target the overlay
fixup table keeps out of reach of the stub resolver, so that callee is unidentified.

## Retail run (2026-11-17)

```sh
python tools/por_geo_descriptor_probe.py --install "G:/Games/Pool of Radiance/POOLRAD" \
    -o data/work/por-geo-descriptor-probe/retail
```

Exit 0. Pins match for `GAME.OVR` (206,105 bytes, `872964a3…7928614`), `START.EXE`
(65,231 bytes, `d825df2b…60b6a07bd`) and all eight GEO archives. The install is unchanged
across the run (hashed before and after).

## Evidence by label

### Retail bytes (decoded, pinned)

**Getter (PoR root at `GAME.OVR:0x82DF`).** The guard is `cmp [bp+6],0xC04B` at `0x837A`
(`jnb` to the DGROUP path). Under it, `sub 0xC04B` and a compare ladder select one byte:

| ECL address | DGROUP | Read at file offset | Bytes | Case compare |
| --- | --- | --- | --- | --- |
| `0xC04B` | `0x6AAD` | `0x83D2` | `a0 ad 6a` | `cmp 0` |
| `0xC04C` | `0x6AAE` | `0x83E0` | `a0 ae 6a` | `cmp 1` |
| `0xC04D` | `0x6AAF` | `0x83EE` | `a0 af 6a` | `cmp 2` |
| `0xC04E` | `0x6AB0` | `0x83FF` | `a0 b0 6a` | `cmp 3` |
| `0xC04F` | `0x6AB1` | **`0x840E`** | **`a0 b1 6a`** | `cmp 4` |

Getter returns with `retf 2`. It also has `cmp [bp+6],0xC04B` at `0x837A` as the guard.

**Writers of `0x6AB1`.** The sweep of prologue-led walks finds seven direct references
to `0x6AB1`: five stores (`a2 b1 6a`), the getter read, and one compare (`80 3e b1 6a 7f`).
The five stores are in five procedures:

| Store (file offset) | Procedure | Far call before it | Args (DGROUP bytes pushed) | Post-store compare |
| --- | --- | --- | --- | --- |
| `0x3A51` | `0x3A15` | `0x3A4C` | `0x6AAD`, `0x6AAE` | none |
| `0x3F0D` | `0x3EFA` | `0x3F08` | `0x6AAD`, `0x6AAE` | none |
| `0x8F1F` | `0x8EAE` | `0x8F1A` | `0x6AAD`, `0x6AAE` | none |
| `0x16E92` | `0x16E06` | `0x16E8D` | `0x6AAD`, `0x6AAE` | none |
| `0x2DD27` | `0x2DCF4` | `0x2DD22` | `0x6AAD`, `0x6AAE` | `cmp [0x6AB1],0x7F` at `0x2DD2A`, then `jbe` |

Every far call is the same literal, `9A 34 00 D5 03` (seg `0x03D5`, off `0x0034`). Each
store writes `AL`, the callee's return. The X and Y arguments are the bytes at `0x6AAD`
and `0x6AAE`, the same ECL addresses `0xC04B` and `0xC04C`.

**Dispatcher.** `GAME.OVR:0x3C73` loads its key from `[0x6F7F]` (`mov al,[0x6f7f]`), and
its compare chain has 60 cases. Case 45 (decimal; `0x2D`) is `cmp al,0x2D`, `jne`,
`push cs`, `call near`, and calls `0x3A15` from `0x3E1B`. That agrees with the GoldBox
dispatch map, which lists `0x2d -> 0x3a15`.

**Near-call candidates (byte-led, each checked for a decoded boundary):**

| Target | Caller | In procedure |
| --- | --- | --- |
| getter `0x82DF` | `0x7661` | `0x7609` (ECL parser overlay group) |
| `0x3A15` | `0x3E20` | `0x3C73` (dispatcher) |
| `0x3EFA` | `0x4161`, `0x41A9`, `0x4238` | `0x403E` |
| `0x16E06` | `0x176F9` | `0x17438` |
| `0x8EAE`, `0x2DCF4` | none | none |

These are candidates for a call path. They are not reachability, because no runtime
entry or dispatch input has been recorded.

**The callee.** The five literals resolve as follows (`tools/por_farcall_resolve`):

- Image offset `0x3F84` in `START.EXE` is `not-a-stub` (its bytes are `b0 00 50 b0 00 50 9a 2a`).
- The segment word `0x03D5` is listed in the overlay fixup table of the group that holds each
  call (overlay file offsets `0xD46`, `0x74D3`, `0x166CB`), so it is patched at load time.
- The fifth call, at `0x2DD22`, lies outside every stub-carrying overlay.

Hypothesis tested and not supported: an intra-overlay callee at `overlay_base + 0x34`
(`0xD7A`, `0x7507`, `0x166FF`) has no prologue at the candidate offset.

### Greybox (GoldBox, PoR-specific pages only), checked against the retail bytes

| Id | Source (GoldBox) | Claim | Retail check |
| --- | --- | --- | --- |
| G1 | `docs/engine/research/pool-natural-encounter-route.md` | GEO1#18 has exactly one descriptor with low seven bits 6, at (14,8), raw `0x86` | **consistent**: the only such cell is (14,8) = `0x86` |
| G2 | same | GEO2#20 descriptor at (13,10) is `0x83` | **consistent** |
| G3 | `docs/engine/research/pool-ecl-dispatch-map.md` | ECL `0xC04F` is DGROUP `0x6AB1` (role: current GEO cell descriptor) | **consistent** on the address; the role label is not checked |
| G4 | same | opcode `0x2d` handler is `0x3a15` | **consistent** |
| G5 | `pool-natural-encounter-route.md` | ECL1#18 at `9AB7` reads `[C04F]` with `AND #7F` | not checked here (ECL bytes; see `tools/por_ecl.py`) |

The GoldBox material is PoR-specific, labelled Greybox, and is not used as a rule. The CoK
plane-2 theories in `docs/engine/research/geo-map-format-cok.md` (backdrop/zone, south-wall)
are not imported.

### Retail-recorded (OpenUA, earlier run)

GEO2#20 `(1,5)` = `0x8e`; GEO8#29 `(7,8)&0x7f` = 2 and `(7,7)&0x7f` = 1
(`docs/por-converter.md`). **Consistent.**

### Plane-2 census (retail, 29 blocks, descriptive only)

Plane 2 is `raw[514:770]` of each decoded 1026-byte block. Examples: GEO1#18 has 179 nonzero
bytes, 120 with bit 7 set, 13 distinct raw values, and 12 distinct low-7 values. The census
records per-block counts and a plane-2 SHA-256 in the JSON; it applies no transform.

## Consumer chain

| Link | Status | Falsifier |
| --- | --- | --- |
| GEO plane-2 byte → callee return value | **not established** | a decoded callee that reads buffer offset `514 + y*16 + x` and returns that byte; or a runtime capture where `0x6AB1` differs from plane 2 at the party's cell |
| callee return → DGROUP `0x6AB1` | established by retail bytes | a store into `0x6AB1` not preceded by a far call, or an `AL` from another source |
| DGROUP `0x6AB1` → ECL `0xC04F` (getter) | established by retail bytes | the case-4 read at `0x840E` reading another byte |
| dispatcher opcode `0x2D` → writer `0x3A15` | established by retail bytes | a dispatcher key other than `[0x6F7F]` |
| callee identity (`0x03D5:0x0034`) | **unknown** | a run-time segment for the callee's group, then decode the group's code at offset `0x34` |

## What remains unknown

- **The plane-2 link.** Nothing decoded reads GEO plane 2 and writes it to `0x6AB1`.
  The five writers take `AL` from the far callee.
- **The callee.** Its segment word is fixup-patched, and the stub resolver finds no stub for
  it. Its group, and so its code, is not identified.
- **Transform.** Whether the callee returns the raw byte or a transform (the ECL side
  masks with `0x7F`) is not decoded. The `cmp [0x6AB1],0x7F; jbe` after the `0x2DD27`
  store is recorded, not interpreted.
- **Which GEO block** the callee reads for the current area (already open in
  `docs/por-area-evidence.md`).
- **What ECL opcode `0x2D` does.** The dispatcher route is established; the semantics are not.

## What would settle it

1. Decode the callee once its runtime segment is known (a run capture of the segment
   for the group holding offset `0x34`), then check that it indexes plane 2 at
   `514 + y*16 + x` of the current block.
2. Or a runtime capture at the `0x3A51`-family store: the call's arguments (X, Y) and the
   returned `AL`, paired with the plane-2 byte of the party's current cell, for several
   cells. A single mismatch falsifies "raw plane 2".
3. Or a capture of the callee's buffer pointer, to name the GEO block it reads.

These need a runtime observation. The probe is built to report such a result with its
offsets and hashes; it does not run one.

## Not claimed

- No plane-2 consumer, no transform, and no descriptor-to-event mapping.
- The inventory counts are sweeps of prologue-led walks, not reachability.
- Near-call candidates are byte-led (the `E8` form), boundary-checked only against
  prologue-led walks; no reachability from entry is claimed.
- Greybox claims are GoldBox material, checked against these bytes only.
- The area and start-entry questions stay with `docs/por-area-evidence.md`.

## Tests

```sh
OPENUA_POR_INSTALL='G:\Games\Pool of Radiance\POOLRAD' python -m pytest tests/test_por_geo_descriptor_probe.py -q
```

Result on this run: **17 passed** (16 synthetic, 1 retail anchor). Without the variable: 16 passed,
1 skipped. Synthetic tests build real-mode code (getter, writer), a DAX container and a
synthetic install; the end-to-end test replaces the pins with the synthetic hashes through
`monkeypatch`. The retail anchor checks the pins, the 29-block census, the four consistent
Greybox claims, the `0x840E` read, the five writer sites and their shared literal, the
dispatcher case, and that the consumer stays not established.

## Not touched

- No existing file changed. `tools/por_ecl_fixup_probe.py`, `tests/test_por_ecl_fixup_probe.py`,
  `docs/por-ecl-fixup-probe.md` and `tools/por_ecl_target_probe.py` were not read or written.
- `tools/README.md` and the other uncommitted `por_*` files are left as found.
- No runtime action, no DOSBox/GameLink/codewheel, no writes to the install, no
  `data/work/por-geo-run`, no commit, no push.
