# POR live dump identity validator
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: offline, memory-dump identity only. `playable: false`.** The tool
`tools/por_live_dump_identity.py` reads a raw linear RAM dump and a user-supplied
`START.EXE`, both read-only. It never connects to GameLink, never drives DOSBox, and
never writes into the install. Its only output is one JSON report under `data/work/`.

## What it checks

Every relation is derived from the inputs. The only constant is the retail `START.EXE` pin
(size 65,231, SHA-256 `d825df2b…6b07bd`), which is the same build pinned by
`tools/por_int3f_live_probe.py`; a test keeps the two pins equal.

1. **Pin.** `START.EXE` must match size and SHA-256 exactly. There is no override flag.
2. **MZ header.** Signature, page count against file size, and entry in range. The entry
   file offset is `header_paragraphs*16 + CS*16 + IP`, read from the header.
3. **Single-hit window.** The 16 bytes at that entry offset must occur **exactly once** in
   the dump. Zero hits is a refusal (absent); more than one is a refusal (ambiguous).
   The hit at linear `E` gives the copy's entry as `D:IP`, with `D = (E - IP) / 16`. If
   `E - IP` is not paragraph aligned, the check is a mismatch.
4. **PSP and load-segment word.** The caller names a PSP segment `P` (`--psp`). The PSP
   must begin `CD 20`. The caller also names an offset `--link-off` inside the copy segment
   `D`. The word there must equal `P + 10h`, the DOS convention that an EXE image loads at
   PSP+10h. The tool does not know where that word lives; `--link-off` is the caller's
   choice, and it is required so that `ok` always means this relation held.
5. **Self-relocation (PoR-proven entry code).** The entry window is read from the
   pinned `START.EXE` file, not the dump. It is the sequence

   ```
   mov ax,es ; add ax,0010h ; push cs ; pop ds ; mov [0004],ax ; add ax,[000C] ; mov es,ax
   ```

   Each opcode span is byte-checked against the expected bytes (file offsets `0xF932`
   to `0xF941`). The add at entry+`0xA` (file `0xF93C`) is also checked as the exact four
   bytes `03 06 0C 00` (opcode `03 06`, then disp16 `0C 00` = `000C`), so a change to the
   offset alone fails its own row. Operands are decoded from the same bytes: the add
   immediate must be `10h`, the store disp16 must equal `--link-off`, and the add disp16 must
   be `000C` (the copy offset stored at `DS:000C`). Then the memory equation is checked in the
   dump, with `D` the single-hit copy segment and `L = P + 10h`:

   - `word[D:0004] == L` (the load segment the code stored);
   - `D == (L + word[D:000C]) mod 10000h` (the copy segment is `L` plus the copy-offset word).

   This assumes `DS = D` when the add runs (`push cs; pop ds` with `CS = D`). That is not
   established; it is listed under `not_established`. The check is a memory-content relation.
6. **Candidate words (optional).** `--word SEG:OFF` reports a raw word at a caller-named
   location. Every such row carries the label `candidate, not register observation`.

Exit codes: `0` every check holds; `1` a check does not hold (reported in the JSON);
`2` named refusal (unpinned, absent or ambiguous window, bad dump base, output outside
`data/work`, START.EXE changed during the run, and so on).

## What it does NOT establish

The report lists these under `not_established`:

- the live CPU DS register value, at any instant;
- the contents of DS:0x4422, or of any location, at the fixup routine;
- the execution point at which the dump was taken;
- that bytes beyond the 16-byte entry window equal `START.EXE` (only the window is compared);
- that the copy segment is the segment the running program executes from;
- that the self-relocation code ran with `CS = DS = D` at any instant. The equation is a
  memory-content relation, nothing more.

So the strongest claim it makes is: a relocated image copy's entry window is unique in the
dump, a caller-named PSP and a caller-named offset satisfy the DOS load-segment relation,
and the copy's own self-relocation equation holds in memory. Nothing about the CPU's DS,
or about `DS:0x4422`, follows from that.

## Usage

```sh
python tools/por_live_dump_identity.py \
    --start path/to/START.EXE \
    --dump data/work/por-live-memory-pid34644/ram-000000-100000.bin \
    --psp 1856 --link-off 4 \
    [--word 2925:0004] [--dump-base 0] [-o data/work/por-live-dump-identity]
```

The dump base comes from a `ram-LO-HI.bin` file name (and must match the size), or from
`--dump-base`. If both are given they must agree. An unnamed dump needs `--dump-base`.

`-o` must be a folder under `data/work/`; the tool refuses anything else.

## Live dump result (2026-11-17, revalidated offline)

The guarded GameLink client reported PID 34644, program `START`, protocol 4, frame sequence 102.
It read a 1 MiB RAM dump without sending input:

```sh
python tools/por_gamelink.py --pid 34644 dump-memory \
    data/work/por-live-memory-pid34644/ram-000000-100000.bin \
    --start 0 --length 0x100000
```

The dump is non-atomic (as the client documents) and has SHA-256
`f8191750ea6c672ecf649eac86d6dc3efa15766bb50f73ad6f2f68f27dea4895`.
The offline validator ran against that dump and
`data/work/por-geo-run/POOLRAD/START.EXE` (pinned):

- MZ: header 0x200, CS `0F72`, IP `0012`, entry file offset `0xF932`, relocations 0.
- The 16-byte window occurs once, at linear `0x29262`, so the copy's entry is `2925:0012`.
- PSP `1856` begins `CD 20` (linear `0x18560`).
- Word at `2925:0004` (linear `0x29254`) is `1866`, equal to `1856 + 10h`: match.
- START.EXE hash before and after: unchanged. Status `ok`, exit `0`.
- Optional candidate reads: `2925:4422 = 0000` and `1866:4422 = 081C`. Both are labelled
  `candidate, not register observation`; neither says which segment was in DS or whether the
  `0x1F42C` routine had executed. They do not resolve the fixup delta.

Self-relocation check (same dump, same run, `--word 2925:4422 --word 1866:4422`):

- Opcode evidence from the pinned file: all seven spans match at `F932` `8C C0`,
  `F934` `05`, `F937` `0E`, `F938` `1F`, `F939` `A3`, `F93C` `03 06`, `F940` `8E C0`.
  The exact add span `F93C` `03 06 0C 00` also matches. Decoded fields: add immediate
  `0010`, store disp `0004`, add disp `000C`.
- Memory equation at the copy segment `2925`, with `L = P + 10h = 1866`: the stored word at
  `2925:0004` is `1866` (equals `L`), the word at `2925:000C` is `10BF`, and
  `D = L + word = 1866 + 10BF = 2925`. Match.
- Candidate reads (labelled `candidate, not register observation`): `2925:4422 = 0000`
  and `1866:4422 = 081C`. Neither identifies the value of DS, or of `DS:4422`, at the fixup.
  They do not resolve the fixup delta.

Status `ok`, exit `0`, START.EXE unchanged. The report is under
`data/work/por-live-dump-identity/por_live_dump_identity.json` (ignored).

This confirms a unique copied entry window, the caller-named PSP/load-segment relation, and the
copy's self-relocation memory equation for this dump. It does not confirm that the copy was
executing when the dump was taken, that `CS = DS = 2925` at the add, the live DS register, or
`DS:0x4422` at the fixup routine; those remain open.

## Tests

`tests/test_por_live_dump_identity.py` is synthetic: generated MZ images, generated dumps,
and the pin passed in as a parameter. It covers the ok path, the refusals (unpinned,
absent and ambiguous windows, bad base, page-count mismatch, output outside `data/work`,
missing `--link-off` and `--psp`), the mismatch paths (PSP without `CD 20`, wrong link
word, unaligned entry), candidate-word labelling, and the exit codes. The self-relocation
checks are falsified by a wrong add opcode (`SUB` for `ADD`), a wrong add offset (`D:000E`),
a wrong store offset (`D:0006`), a wrong add immediate, a mismatched computed segment
(`2926` for `2925`), a wrong stored load segment, and a zero copy-offset word. It does not touch
`data/`.

The self-relocation additions are falsified as follows: a change to the add's disp16 alone
(`0C 00` to `0D 00`, opcode `03 06` intact) fails the exact-span row while the opcode row stays
ok; a stored word that is not `L`, with `D = L + word[D:000C]` still holding, fails the store
clause (`D` itself is computed from `L`, not from the stored word); a copy word one paragraph
off fails the equation on its own; and a wrap-around case (`L = 1866`, word `E79A`, `D = 0000`)
checks the `mod 10000h`. Current totals: 38 tests in `tests/test_por_live_dump_identity.py`,
all passing.
