# Pool of Radiance: ECL getter, non-DGROUP branch (T3.14)

Status: HYPOTHESIS, static. `playable: false`. Tool: `tools/por_ecl_getter_decode.py`. Tests: `tests/test_por_ecl_getter_decode.py` (39 pass with the install, 37 pass and 2 skip without it). Read-only; nothing run in an emulator.

---

## Question

[`por-ecl-word-reader.md`](por-ecl-word-reader.md) (T3.13) documented the getter only for ECL words `>= 0xC04B`: the guard `cmp [bp+6],0xC04B` at `0x837A` and the `jnb` to the DGROUP ladder at `0x83C1`. Two hypotheses for words below `0xC04B`:

- **H1**: they are DGROUP-relative offsets (linear = `DS*16 + w`).
- **H2**: they index a separate ECL data area.

This note decodes what the code does for them, and gives the guest location that each head word from [`por-ecl-head-predict.md`](por-ecl-head-predict.md) (`0x4A34`, `0x4A35`, `0x4AE7`, `0x6DD2`) resolves to.

## Answer

**H1 is not supported. H2 fits the decoded code in shape.** The words below `0xC04B` do not take the DGROUP path at `0x83C1`. The getter first classifies the word with a helper (`0x7BCE`), and the four head words take two table classes that read through a far pointer kept in DS. The table's segment and offset are runtime values the file does not hold, so no guest number is given here.

## Addressing

All offsets are **file offsets** into `GAME.OVR` (206,105 bytes, SHA-256 `872964a3…7928614`, the pinned value). The bytes are read as one string, as [`por-geo-descriptor-probe.md`](por-geo-descriptor-probe.md) does. The prologue `55 89 e5` sits at `0x82DF`, and the guard `81 7e 06 4b c0` sits at `0x837A`. The DGROUP read `a0 ad 6a` sits at `0x83D2`, as documented. A self-check reproduces these before any other result is reported.

## Self-check

| id | fact | file offset | result |
| --- | --- | --- | --- |
| D1 | `push bp; mov bp,sp` | `0x82DF` | ok |
| D2 | guard `cmp [bp+6],0xC04B` | `0x837A` | ok |
| D3 | `jnb` `73 40` to the DGROUP path | `0x837F` | ok |
| D4 | DGROUP path `mov ax,[bp+6]; sub ax,0xC04B` | `0x83C1` | ok |
| D5 | `mov al,[0x6AAD]` (ECL `0xC04B`) | `0x83D2` | ok |
| D6 | `mov al,[0x6AB1]` (ECL `0xC04F`) | `0x840E` | ok |
| D7 | `retf 2` (`ca 02 00`) | `0x8423` | ok |
| D8 | the decoder reads `0x837A` as `cmp [bp+6],0xc04b` | `0x837A` | ok |
| D9 | the path evaluator reads DS `0x6AAD+k` for ECL `0xC04B+k` at the D5/D6 offsets | five reads | ok |

## Decoded structure

**The getter** (`0x82DF..0x8423`, 125 instructions, every reachable one printed). It calls the class selector `0x7BCE` (`push cs; call near`, return at `0x82EC`, where `mov [bp-3],al` stores the class). Then it branches on the class:

| class | arm (file offset) | what it reads | selected for |
| --- | --- | --- | --- |
| 0 | `0x82FA`..`0x830D` | `les di,[0x49D2]`; `shl ax,1`; `add di,ax`; `mov ax,es:[di+0x6E00]` | words `0x4900..0x4CFF` |
| 1 | `0x8314`..`0x8340` | calls the helper `0x7C8F`; if its flag `[bp-4]` is 0, `les di,[0x49D6]`; `shl`; `add`; `mov ax,es:[di+0x2A00]` | `0x6B00..0x6EFF` |
| 2 | `0x8343`..`0x8356` | `les di,[0x49DA]`; `shl ax,1`; `mov ax,es:[di-0x2E00]` | `0x9700..0x98FF` |
| 3 | `0x835D`..`0x8370` | `les di,[0x49DE]`; no shift; `mov al,es:[di+0x6700]`; `xor ah,ah` | `0x9900..0xB6FF` |
| 4 | `0x8373`..`0x83BF` | the guard branch (below) | everything else |

**The class selector** `0x7BCE` (28 instructions) compares the word, unsigned, against four windows and sets AL to 0, 1, 2 or 3 inside them; the default is 4. Boundary probes run through the decoded code agree with the windows:

| word | class | word | class |
| --- | --- | --- | --- |
| `0x48FF` | 4 | `0x9700` | 2 |
| `0x4900` | 0 | `0x98FF` | 2 |
| `0x4CFF` | 0 | `0x9900` | 3 |
| `0x4D00` | 4 | `0xB6FF` | 3 |
| `0x6AFF` | 4 | `0xB700` | 4 |
| `0x6B00` | 1 | `0x6F00` | 4 |
| `0x6EFF` | 1 | `0x96FF` | 4 |

The class is a function of the word alone. The guard at `0x837A` is reached only in class 4 (the `jz 0x837a` at `0x8375`, after `cmp al,4`).

**The guard branch** (class 4, file offsets `0x837A..0x83BF`). For `w >= 0xC04B` (`jnb` at `0x837F`) it takes the DGROUP ladder at `0x83C1`, which the self-check reproduces. For `w < 0xC04B` it falls into a compare chain:

- `cmp ax,0xB1` (`0x8384`) reads the word at DS `0x6F6E`;
- `cmp ax,0xFB` (`0x8391`) reads DS `0x6F6A`;
- `cmp ax,0xFC` (`0x839E`) reads DS `0x6F6C`;
- `cmp ax,0x33D` (`0x83AB`) reads the byte at DS `0x6AAF`;
- `cmp ax,0x35F` (`0x83BA`) has an empty `jnz +0`, and it and every other word fall through to `jmp 0x841D`.

Nothing on that path computes an address from `w`. On the fall-through path the return value is `[bp-2]`, which no instruction on the path has written (an uninitialized frame slot). So for a class-4 word below `0xC04B` the getter returns either one of four fixed DS cells or garbage.

**The type-1 helper** `0x7C8F` (233 instructions) is needed for `0x6DD2`. The getter passes it `w` and the address of the flag `[bp-4]`. The helper sets the flag to 1 at entry (`0x7C98`) and sets it to 0 only in its default arm (`0x7F37`). For `0x6DD2` the helper's compare chain on `w - 0x6B00 = 0x3D2` matches no case and falls to `0x7F37`, so the flag is 0 and the getter reads its table at `0x8334`.

## Head words

The path evaluator runs the decoded instructions for each word. A value read from a DS or ES cell that the file does not hold is a named symbol. A branch on such a symbol stops the path, and none of the head paths does.

| word | class | far-pointer cells (offset, segment) | table read | target expression |
| --- | --- | --- | --- | --- |
| `0x4A34` | 0 | `DS:0x49D2`, `DS:0x49D4` | `ES:[DI]` at `0x8305`, `DI = [DS:0x49D2] + 0x268` | `DS:0x49D4 : ([DS:0x49D2] + 0x268) mod 2^16` |
| `0x4A35` | 0 | same | same, `DI = [DS:0x49D2] + 0x26A` | same, `+0x26A` |
| `0x4AE7` | 0 | same | same, `DI = [DS:0x49D2] + 0x3CE` | same, `+0x3CE` |
| `0x6DD2` | 1 | `DS:0x49D6`, `DS:0x49D8` | `ES:[DI]` at `0x8334`, `DI = [DS:0x49D6] + 0x5A4` | `DS:0x49D8 : ([DS:0x49D6] + 0x5A4) mod 2^16` |

The offset constants come from the decoded `shl ax,1` and displacement. The evaluator's table fits recover the form `cell + k*w + C (mod 2^16)` over several sample words per class:

| class | k | C | base cell | segment cell |
| --- | --- | --- | --- | --- |
| 0 | 2 | `0x6E00` | `DS:0x49D2` | `DS:0x49D4` |
| 1 | 2 | `0x2A00` | `DS:0x49D6` | `DS:0x49D8` |
| 2 | 2 | `0xD200` (`-0x2E00`) | `DS:0x49DA` | `DS:0x49DC` |
| 3 | 1 | `0x6700` | `DS:0x49DE` | `DS:0x49E0` |

Class 3 is the byte pointer `DS:0x49DE` that the earlier notes call the block buffer `[0x49DE]:[0x49E0]`, so the decoded code agrees with those notes. The class-3 read is a byte; the others are words.

**Under the live DS `0x14A0`** (linear = DS*16 + offset), the cells sit at:

| word | offset cell | segment cell | target linear | H1 would predict |
| --- | --- | --- | --- | --- |
| `0x4A34` | `0x193D2` | `0x193D4` | `((S<<4) + ((P+0x268) & 0xFFFF)) & 0xFFFFF`, with `P = word@0x193D2`, `S = word@0x193D4` | `0x19434` |
| `0x4A35` | `0x193D2` | `0x193D4` | same with `+0x26A` | `0x19435` |
| `0x4AE7` | `0x193D2` | `0x193D4` | same with `+0x3CE` | `0x194E7` |
| `0x6DD2` | `0x193D6` | `0x193D8` | same with `+0x5A4`, `P = word@0x193D6`, `S = word@0x193D8` | `0x1B7D2` |

The values `P` and `S` are not in the file. They are set at run time, so the guest location of each head word is undetermined here. The caveat is that a segment loaded from memory is unknown; the offset expressions are exact for the decoded code.

## Verdict

- **H1 (DS-relative, linear = DS*16 + w): not supported.** No decoded path forms `DS*16 + w`. Each head word takes a table class whose segment is a word loaded from a DS cell, and whose offset is that cell plus `2*w` (or `w`) plus a constant. The guard branch computes no address from `w`.
- **H2 (a separate ECL data area indexed by w): fits the decoded code in shape.** Each class reads through a far pointer that DS holds, so the words index tables that are not DS-relative. The identity and contents of those areas are not in the file, so they are undetermined.

Consequence for T3.12: the head's unmodelled word `0x4A34` is not a DS offset. It is `DS:0x49D2`-based table entry `0x268` (class 0), and its value needs the run-time far pointer at linear `0x193D2`/`0x193D4` under DS `0x14A0`.

## Cheapest next step (not run)

Capture the four bytes at linear `0x193D2` (the class-0 offset word and segment word, `0x193D2..0x193D5`) and `0x193D6..0x193D9` (class 1) from one live run at DS `0x14A0`. That gives `P` and `S`, and then the head's target is a single linear address that can be read or compared. This is a runtime observation and is not done here.

## Not claimed

- No guest value for any head word. The pointer cells are not in the file.
- No content of the class tables and no identity of the areas they point to.
- The helper `0x7C8F` is decoded because the type-1 branch depends on it; the task scoped the decode to `0x82DF` through its return, and the class selector `0x7BCE` is decoded for the same reason.
- No reachability claim beyond the path from the getter entry for the stated word. No playable claim.
- The uninitialized frame slot is named `SS:[bp-2] (uninitialized)`. The harness places the stack at an arbitrary base, so the slot's absolute offset is not meaningful and is not printed.

## Reproduce

```sh
python tools/por_ecl_getter_decode.py --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/por-ecl-getter-decode
```

Writes `por_ecl_getter_decode.json` and `por_ecl_getter_decode.md` under the output folder (a `data/` folder; the tool refuses other in-repository locations). The listings print to stdout. Exit 0 means the self-check passed.

```sh
OPENUA_POR_INSTALL='G:\Games\Pool of Radiance\POOLRAD' python -m pytest tests/test_por_ecl_getter_decode.py -q --no-header -p no:cacheprovider
```

## Related

[`por-ecl-word-reader.md`](por-ecl-word-reader.md) (T3.13, the premise this note answers), [`por-ecl-head-predict.md`](por-ecl-head-predict.md) (T3.12), [`por-geo-descriptor-probe.md`](por-geo-descriptor-probe.md) (the DGROUP ladder), [`por-ecl-var-refs.md`](por-ecl-var-refs.md) (the live DS `0x14A0`), [`por-cell-buffer-check.md`](por-cell-buffer-check.md) (the block-buffer pointer at `0x49DE`), [`por-ecl-entry-origin-probe.md`](por-ecl-entry-origin-probe.md).
