# W2c: does Pool of Radiance program the EGA palette? (static search)

**Status: STUDY, 2026-11-24. Read-only.** Inputs: `G:\Games\Pool of Radiance\POOLRAD\START.EXE` and `GAME.OVR`, the only EXE/OVR files in the install. Nothing in the install was written; no emulator, no build, no commit. Throwaway scripts and raw output are in `data/work/gfx-palette-disasm/`. This is the search for open item U6 in [gfx-palette-model.md](gfx-palette-model.md) section 4, and it is the W2c task of [gfx-port-plan.md](gfx-port-plan.md).

## 0. Conclusion

**No palette programming found**, within the encodings covered in section 6. Specifically:

- No INT 10h call with AH=10h (the palette services) in either file. Every `CD 10` byte pair in both files was examined: 4 are real INT 10h instructions in START.EXE, 2 in GAME.OVR are not (they are the tail of `mov di,10CDh`). None of the 4 is AH=10h, and none of the 16 near calls to the one INT 10h wrapper sets AH=10h.
- No write to the EGA attribute controller (port 3C0h) through a constant DX, and no write to the VGA DAC ports (3C8h, 3C9h), and no read of the input status port (3DAh), in either file.
- The palette-range port writes that do exist are EGA sequencer (3C4h, 3C5h) and graphics-controller (3CEh, 3CFh) register writes: 37 sites, all in START.EXE (sections 4.3 and 4.4). They are planar drawing setup, not palette.

**What this means for the IBM EGA default assumption.** The search does not contradict it and does not establish it. No code found changes the attribute palette, so the on-screen palette is whatever the video BIOS left at the last mode set. Two mode sets exist in START.EXE (section 4.2). Background knowledge, not verified in this session: on an EGA or VGA BIOS a mode set reloads the default attribute palette, and that default is the IBM table the repo assumes.

**Limit that keeps this from being a proof of absence.** 32 of the 71 unique OUT-to-DX sites (22 in START.EXE, 10 in GAME.OVR) have a DX that this search cannot resolve (section 4.4). An attribute write (3C0h) hidden behind one of them is not ruled out. The search covers constant ports and constant AH values; it does not cover computed ports.

## 1. Question

Does Pool of Radiance program the EGA palette, by INT 10h AH=10h, by writes to ports 3C0h (attribute), 3C8h/3C9h (DAC), or by the sequencer and graphics-controller ports 3C4h/3C5h/3CEh/3CFh, and if so where and with what values? The point is to check the "IBM EGA default palette" assumption in `docs/gfx-palette-model.md`.

## 2. Method

### 2.1 Files and overlay layout

- **START.EXE**: MZ, 65,231 bytes, header 512 bytes, load module 64,719 bytes, entry CS:IP = 0000:0012. It holds the resident code and the Borland overlay stubs (`CD 3F` INT 3Fh call stubs).
- **GAME.OVR**: 206,105 bytes. It begins `46 42 4F 56` ("FBOV"), then a 32-bit size field 0x00032511 = 206,097 = file length minus 8 (my reading of the header).
- **Overlay descriptors.** `C:\Modding\GoldBox\tools\borland_overlay.py` (read only, not modified) assumes a 32-byte header at a paragraph-aligned address and stubs at +32. This START.EXE does not match that layout: the descriptors sit at arbitrary byte offsets, the stub table starts at header+22, and the "previous" link in the one chain I followed does not point at another header. So I did not use its chain walk. Instead I located each descriptor by its `CD 3F 00 00` signature followed by a file offset from the GoldBox runtime map (`C:\Modding\GoldBox\docs\engine\research\pool-runtime-overlay-map.md`, 35 rows) and checked its code size against that row. All 35 matched exactly once. Their code and relocation extents cover 206,097 of the 206,105 bytes of GAME.OVR; the only bytes outside are the 8-byte file header.
- **Stub tables.** 23 of the 35 descriptors have a stub table in which every entry is `CD 3F` with an offset inside the code. One stub (in the descriptor whose header is at load-module offset 0x3B00) has 0x27 in its fifth byte; the GoldBox reader would reject that stub and I did not.
- **Overlay coverage.** Every extent was swept linearly; the 23 validated descriptors were also swept procedure by procedure; the START.EXE resident image was swept from its entry point and from offset 0. The byte-level scans cover every byte of both files, so an overlay boundary cannot hide a byte pattern.

### 2.2 Decoder

capstone is not installed and `python3` is not on the PATH. I used Python 3.13 at `C:\Python313\python` with `-I`. I wrote `dec16.py`: a minimal 8086/186 decoder for the one-byte opcode map and ModRM lengths, plus a register-write tracker for AX, AL, AH and DX. It has no 0F escape and no 286 or 386 forms.

Checks on the decoder: the 4 real INT 10h sites and the 36 decoded `mov dx,port` sites decode at the same offsets in a second linear sweep from file offset 0 of the START.EXE load module. Known weakness: a linear sweep desynchronises inside data. Two DX resolutions were wrong because of that (see 4.4, the 0x70D1 row), which is why each OUT row also carries a byte-level DX check.

### 2.3 Searches

1. **Byte level, every offset, both files, no alignment assumed.** `CD 10` (INT 10h); `B8 xx 10` (mov ax,10xxh, which is every AH=10h form); `B4 10` (mov ah,10h); `BA xx 03` (mov dx,03xxh), with the ports 3C0h, 3C4h, 3C5h, 3C8h, 3C9h, 3CEh, 3CFh, 3DAh listed separately.
2. **Decoded.** INT 10h, OUT dx,al/ax, OUT imm8, IN dx, REP OUTS. Each hit gets a backward search inside its own sweep for the nearest AH/AL/AX writer (INT) or DX writer (OUT). Each OUT also gets a byte-level check: the last `BA lo hi` (mov dx,imm16) within 12 bytes before it.
3. **Callers.** The one INT 10h wrapper in START.EXE (entry file offset 0xA704) was checked against every near `E8` call to it, and AX was taken from the instructions before each call.
4. **Far calls.** `9A` with the wrapper's offset, in both files: none.
5. **Palette-table candidates.** The exact IBM EGA attribute default (00 01 02 03 04 05 14 07 38..3F); IBM RGB triples (8-bit and 6-bit); every 16-byte window of 16 distinct values all at or below 3Fh, grouped into runs.

### 2.4 How to read the tables

START.EXE and GAME.OVR offsets in the tables are file offsets (the START.EXE MZ header of 512 bytes is included). Each hit row shows 12 bytes: 4 before the hit, then the hit bytes in **bold**, then the rest. "Reading" gives the likely function and how sure I am. *Certain* means it follows from the encoding alone (the port value, or the AH immediate). *Likely* means pattern-based and not checked against a source. *Unknown* means not resolved.

## 3. Counts

| encoding | START.EXE | GAME.OVR | palette? |
|---|---|---|---|
| `CD 10` (INT 10h) | 4 real (4.2) | 2, not real: inside `BF CD 10` (mov di,10CDh) | none |
| `B8 xx 10` / `B4 10` (AH=10h) | 0 | 0 | none |
| `BA C0 03` (mov dx,3C0h, attribute) | 0 | 0 | **no** |
| `BA C8 03` / `BA C9 03` (DAC, VGA) | 0 | 0 | no |
| `BA DA 03` (mov dx,3DAh) | 0 | 0 | no |
| `BA C4/C5/CE/CF 03` (sequencer, graphics) | 37 | 0 | not palette |
| other `BA xx 03` (03xxh) | 2 (0300h, 03E8h) | 4 (030Ch) | not VGA palette |
| OUT dx,al/ax, unique sites | 59: 37 port-resolved, 22 unresolved | 12: 2 port C600h, 10 unresolved | section 4.4 |
| OUT imm8, unique sites | 36 | 5 | none (port below 100h) |
| IN dx, unique sites | 218 in both files together | | none resolved to 3DAh |
| 16-entry palette candidates | 0 exact IBM | 0 exact IBM | section 5 |

## 4. Hits

### 4.1 Byte-level scan (every hit)

The "mov dx,03xxh" rows overlap the specific rows; the table keeps the first pattern that matches each offset.

| # | file offset | file | pattern | 12 bytes around the hit (hit in **bold**) | reading |
|---|---|---|---|---|---|
| 1 | 009BE1 | START.EXE | INT 10h | 75 3f b4 0f **cd** **10** b4 00 cd 10 b3 07 | real INT 10h (decoded, see table 2) |
| 2 | 009BE5 | START.EXE | INT 10h | cd 10 b4 00 **cd** **10** b3 07 b4 7f b9 21 | real INT 10h (decoded, see table 2) |
| 3 | 009C16 | START.EXE | INT 10h | c5 bd dd 01 **cd** **10** b4 4c b0 ff cd 21 | real INT 10h (decoded, see table 2) |
| 4 | 00A708 | START.EXE | INT 10h | 56 57 55 06 **cd** **10** 07 5d 5f 5e c3 f6 | real INT 10h (decoded, see table 2) |
| 5 | 001EDE | GAME.OVR | INT 10h | 0b f8 0a bf **cd** **10** 0e 57 9a 98 0b f8 | NOT an INT: bytes BF CD 10 = mov di,10CDh; decode has no instruction here |
| 6 | 001F2E | GAME.OVR | INT 10h | 0b f8 0a bf **cd** **10** 0e 57 9a 98 0b f8 | NOT an INT: bytes BF CD 10 = mov di,10CDh; decode has no instruction here |
| 7 | 0060A4 | START.EXE | mov dx,3C4h | 46 f6 b0 02 **ba** **c4** **03** ee 8b 46 f4 89 | mov dx,03C4h (sequencer index); see table 3 for whether an OUT follows |
| 8 | 00624C | START.EXE | mov dx,3C4h | e7 01 b0 02 **ba** **c4** **03** ee 31 c0 89 46 | mov dx,03C4h (sequencer index); see table 3 for whether an OUT follows |
| 9 | 00712E | START.EXE | mov dx,3C4h | 03 ee b0 02 **ba** **c4** **03** ee b0 0f ba c5 | mov dx,03C4h (sequencer index); see table 3 for whether an OUT follows |
| 10 | 007473 | START.EXE | mov dx,3C4h | 46 fc b0 02 **ba** **c4** **03** ee c6 46 f1 00 | mov dx,03C4h (sequencer index); see table 3 for whether an OUT follows |
| 11 | 0060EB | START.EXE | mov dx,3C5h | 8a 85 f6 25 **ba** **c5** **03** ee 8b 46 f0 c4 | mov dx,03C5h (sequencer data); see table 3 for whether an OUT follows |
| 12 | 006139 | START.EXE | mov dx,3C5h | 75 87 b0 0f **ba** **c5** **03** ee e9 85 00 3c | mov dx,03C5h (sequencer data); see table 3 for whether an OUT follows |
| 13 | 006285 | START.EXE | mov dx,3C5h | f8 a0 f6 25 **ba** **c5** **03** ee 8b 7e fe d1 | mov dx,03C5h (sequencer data); see table 3 for whether an OUT follows |
| 14 | 0062CB | START.EXE | mov dx,3C5h | d3 a0 f7 25 **ba** **c5** **03** ee 8b 7e fe d1 | mov dx,03C5h (sequencer data); see table 3 for whether an OUT follows |
| 15 | 006312 | START.EXE | mov dx,3C5h | d3 a0 f8 25 **ba** **c5** **03** ee 8b 7e fe d1 | mov dx,03C5h (sequencer data); see table 3 for whether an OUT follows |
| 16 | 00635A | START.EXE | mov dx,3C5h | d3 a0 f9 25 **ba** **c5** **03** ee 8b 7e fe d1 | mov dx,03C5h (sequencer data); see table 3 for whether an OUT follows |
| 17 | 0063AC | START.EXE | mov dx,3C5h | ad fe b0 0f **ba** **c5** **03** ee a1 60 50 40 | mov dx,03C5h (sequencer data); see table 3 for whether an OUT follows |
| 18 | 007134 | START.EXE | mov dx,3C5h | 03 ee b0 0f **ba** **c5** **03** ee 5d cb 55 89 | mov dx,03C5h (sequencer data); see table 3 for whether an OUT follows |
| 19 | 00749B | START.EXE | mov dx,3C5h | 8a 85 c9 25 **ba** **c5** **03** ee 8a 46 f4 30 | mov dx,03C5h (sequencer data); see table 3 for whether an OUT follows |
| 20 | 007536 | START.EXE | mov dx,3C5h | 49 ff b0 0f **ba** **c5** **03** ee e9 63 01 3c | mov dx,03C5h (sequencer data); see table 3 for whether an OUT follows |
| 21 | 0063B9 | START.EXE | mov dx,3CEh | 46 fa b0 05 **ba** **ce** **03** ee b0 01 ba cf | mov dx,03CEh (graphics controller index); see table 3 for whether an OUT follows |
| 22 | 0070CE | START.EXE | mov dx,3CEh | 89 e5 b0 00 **ba** **ce** **03** ee b0 00 ba cf | mov dx,03CEh (graphics controller index); see table 3 for whether an OUT follows |
| 23 | 0070DA | START.EXE | mov dx,3CEh | 03 ee b0 01 **ba** **ce** **03** ee b0 00 ba cf | mov dx,03CEh (graphics controller index); see table 3 for whether an OUT follows |
| 24 | 0070E6 | START.EXE | mov dx,3CEh | 03 ee b0 02 **ba** **ce** **03** ee b0 00 ba cf | mov dx,03CEh (graphics controller index); see table 3 for whether an OUT follows |
| 25 | 0070F2 | START.EXE | mov dx,3CEh | 03 ee b0 03 **ba** **ce** **03** ee b0 00 ba cf | mov dx,03CEh (graphics controller index); see table 3 for whether an OUT follows |
| 26 | 0070FE | START.EXE | mov dx,3CEh | 03 ee b0 04 **ba** **ce** **03** ee b0 00 ba cf | mov dx,03CEh (graphics controller index); see table 3 for whether an OUT follows |
| 27 | 00710A | START.EXE | mov dx,3CEh | 03 ee b0 05 **ba** **ce** **03** ee b0 00 ba cf | mov dx,03CEh (graphics controller index); see table 3 for whether an OUT follows |
| 28 | 007116 | START.EXE | mov dx,3CEh | 03 ee b0 07 **ba** **ce** **03** ee b0 0f ba cf | mov dx,03CEh (graphics controller index); see table 3 for whether an OUT follows |
| 29 | 007122 | START.EXE | mov dx,3CEh | 03 ee b0 08 **ba** **ce** **03** ee b0 ff ba cf | mov dx,03CEh (graphics controller index); see table 3 for whether an OUT follows |
| 30 | 0071CE | START.EXE | mov dx,3CEh | fd fe b0 05 **ba** **ce** **03** ee b0 02 ba cf | mov dx,03CEh (graphics controller index); see table 3 for whether an OUT follows |
| 31 | 00721C | START.EXE | mov dx,3CEh | 75 d0 b0 05 **ba** **ce** **03** ee b0 00 ba cf | mov dx,03CEh (graphics controller index); see table 3 for whether an OUT follows |
| 32 | 0063BF | START.EXE | mov dx,3CFh | 03 ee b0 01 **ba** **cf** **03** ee 31 c0 89 46 | mov dx,03CFh (graphics controller data); see table 3 for whether an OUT follows |
| 33 | 00642B | START.EXE | mov dx,3CFh | 75 a1 b0 00 **ba** **cf** **03** ee eb 6d 3c 02 | mov dx,03CFh (graphics controller data); see table 3 for whether an OUT follows |
| 34 | 0070D4 | START.EXE | mov dx,3CFh | 03 ee b0 00 **ba** **cf** **03** ee b0 01 ba ce | mov dx,03CFh (graphics controller data); see table 3 for whether an OUT follows |
| 35 | 0070E0 | START.EXE | mov dx,3CFh | 03 ee b0 00 **ba** **cf** **03** ee b0 02 ba ce | mov dx,03CFh (graphics controller data); see table 3 for whether an OUT follows |
| 36 | 0070EC | START.EXE | mov dx,3CFh | 03 ee b0 00 **ba** **cf** **03** ee b0 03 ba ce | mov dx,03CFh (graphics controller data); see table 3 for whether an OUT follows |
| 37 | 0070F8 | START.EXE | mov dx,3CFh | 03 ee b0 00 **ba** **cf** **03** ee b0 04 ba ce | mov dx,03CFh (graphics controller data); see table 3 for whether an OUT follows |
| 38 | 007104 | START.EXE | mov dx,3CFh | 03 ee b0 00 **ba** **cf** **03** ee b0 05 ba ce | mov dx,03CFh (graphics controller data); see table 3 for whether an OUT follows |
| 39 | 007110 | START.EXE | mov dx,3CFh | 03 ee b0 00 **ba** **cf** **03** ee b0 07 ba ce | mov dx,03CFh (graphics controller data); see table 3 for whether an OUT follows |
| 40 | 00711C | START.EXE | mov dx,3CFh | 03 ee b0 0f **ba** **cf** **03** ee b0 08 ba ce | mov dx,03CFh (graphics controller data); see table 3 for whether an OUT follows |
| 41 | 007128 | START.EXE | mov dx,3CFh | 03 ee b0 ff **ba** **cf** **03** ee b0 02 ba c4 | mov dx,03CFh (graphics controller data); see table 3 for whether an OUT follows |
| 42 | 0071D4 | START.EXE | mov dx,3CFh | 03 ee b0 02 **ba** **cf** **03** ee 8b 46 fb 89 | mov dx,03CFh (graphics controller data); see table 3 for whether an OUT follows |
| 43 | 007222 | START.EXE | mov dx,3CFh | 03 ee b0 00 **ba** **cf** **03** ee 8a 46 ff a2 | mov dx,03CFh (graphics controller data); see table 3 for whether an OUT follows |
| 44 | 00088B | START.EXE | mov dx,imm16 (any 03xxh) | 01 00 ac 10 **ba** **00** **03** 00 68 8f 00 b2 | mov dx,0300h (not a VGA/EGA port); see table 3 for whether an OUT follows |
| 45 | 0020C4 | START.EXE | mov dx,imm16 (any 03xxh) | e4 2d 16 00 **ba** **e8** **03** f7 e2 05 d0 07 | mov dx,03E8h (not a VGA/EGA port); see table 3 for whether an OUT follows |
| 46 | 02F62E | GAME.OVR | mov dx,imm16 (any 03xxh) | 00 74 16 a1 **ba** **0c** **03** 46 ee 50 a0 ce | mov dx,030Ch (not a VGA/EGA port); see table 3 for whether an OUT follows |
| 47 | 02F7E9 | GAME.OVR | mov dx,imm16 (any 03xxh) | 03 46 f3 48 **ba** **0c** **03** f7 e2 c4 3e 58 | mov dx,030Ch (not a VGA/EGA port); see table 3 for whether an OUT follows |
| 48 | 02F8B1 | GAME.OVR | mov dx,imm16 (any 03xxh) | 03 46 f3 48 **ba** **0c** **03** f7 e2 c4 3e 58 | mov dx,030Ch (not a VGA/EGA port); see table 3 for whether an OUT follows |
| 49 | 02F8E9 | GAME.OVR | mov dx,imm16 (any 03xxh) | 03 46 f3 48 **ba** **0c** **03** f7 e2 c4 3e 58 | mov dx,030Ch (not a VGA/EGA port); see table 3 for whether an OUT follows |

### 4.2 INT 10h

The four decoded INT 10h instructions in START.EXE, and the 16 calls to the wrapper. Function numbers are *certain* (they are the AH or AX immediates). Their meanings are *likely*, from the standard BIOS function list, not checked against a source in this session.

Direct sites (resident code):

| site | file offset | caller/context | AX at the INT | AH meaning | palette (AH=10h)? |
|---|---|---|---|---|---|
| direct INT | 009BE1 | direct, resident code: b4 0f cd 10 (mov ah,0Fh) | AH=0Fh | get current video mode (returns AL=mode) | no |
| direct INT | 009BE5 | direct, resident code: b4 00 cd 10 after the AH=0Fh call; AL untouched, so it is AL = mode just returned: a mode reset to the same mode | AH=00h | set video mode (AL = mode) | no |
| direct INT | 009C16 | direct, resident code: mov ah,13h; mov al,01h; mov cx,0021h; xor dx,dx; mov bp,08AEh; mov es,bp; mov bp,01DDh; cd 10: write string, 33 chars at row 0 col 0, ES:BP = 08AE:01DD | AH=13h | write string (AL=01h: update cursor), BP = string offset | no |
| direct INT | 00A708 | the wrapper body (push si/di/bp/es; int 10h; pop es/bp/di/si; ret), entry 0xA704: AX comes from the caller; see wrapper table below | see wrapper table | generic wrapper; AH from caller | no |
| wrapper call | 00A129 | call rel16 to 0xA704 (resident) | AH=0Fh (AL not set here) | get video mode | no |
| wrapper call | 00A141 | call rel16 to 0xA704 (resident) | AH=08h | read char/attr | no |
| wrapper call | 00A1A8 | call rel16 to 0xA704 (resident) | AH=00h, AL = mode (forced to 03h when 4 or more; kept when below 4) | set video mode | no |
| wrapper call | 00A1B5 | call rel16 to 0xA704 (resident) | AX=1112h | AH=11h AL=12h: character generator function (font load) | no |
| wrapper call | 00A1BF | call rel16 to 0xA704 (resident) | AX=1130h | AH=11h AL=30h: get font information | no |
| wrapper call | 00A1D3 | call rel16 to 0xA704 (resident) | AX=0100h, CX=0600h | AH=01h: set cursor shape | no |
| wrapper call | 00A1DA | call rel16 to 0xA704 (resident) | AH=12h, BL=20h | AH=12h alternate select (not AH=10h) | no |
| wrapper call | 00A1E0 | call rel16 to 0xA704 (resident) | AH=0Fh | get video mode | no |
| wrapper call | 00A1EB | call rel16 to 0xA704 (resident) | AX=1130h | AH=11h AL=30h: get font information | no |
| wrapper call | 00A2C8 | call rel16 to 0xA704 (resident) | AX=0600h | AH=06h: scroll window up | no |
| wrapper call | 00A2E3 | call rel16 to 0xA704 (resident) | AX=0600h | AH=06h: scroll window up | no |
| wrapper call | 00A308 | call rel16 to 0xA704 (resident) | AX=0600h (AH restored from push/pop of 0601h, AL cleared) | AH=06h: scroll window up | no |
| wrapper call | 00A59C | call rel16 to 0xA704 (resident) | AH=09h | write character and attribute | no |
| wrapper call | 00A5B0 | call rel16 to 0xA704 (resident) | AH=0Eh | teletype output | no |
| wrapper call | 00A5EB | call rel16 to 0xA704 (resident) | AX=0601h | AH=06h: scroll window up (1 line) | no |
| wrapper call | 00A63E | call rel16 to 0xA704 (resident) | AX=0E07h | AH=0Eh teletype output of BEL (07h) | no |

The two mode sets are at 0x9BE5 and at the wrapper call at 0xA1A8. At 0x9BE5 the bytes are `B4 0F CD 10 B4 00 CD 10`: AH=0Fh returns the mode in AL, and AL is not written before AH=00h, so the program sets the mode it just read. At 0xA1A8 (`cmp al,4 / jb / mov al,3`) AL is kept when it is below 4 and forced to 03h when it is 4 or more, so a graphics mode is replaced by text mode 3 (the `je` just before the compare may skip the test; not resolved). Neither site writes a graphics mode number in the code. Certain for the function; the forced mode is read from the bytes.

The wrapper body is at file 0xA704 (`push si; push di; push bp; push es; int 10h; pop es; pop bp; pop di; pop si; ret`). It sets no registers, so the AX at each call is the function. Every AX is shown in the table, and none has AH=10h.

### 4.3 Decoded `mov dx,port` sites (palette-range ports)

Only ports 3C4h, 3C5h, 3CEh and 3CFh occur, all in START.EXE. The AL values that follow them are consistent with planar setup: 3C4h index 02h (map mask), with data mostly 0Fh (all four planes) at 3C5h; 3CEh indices 01h to 08h (the values seen; these are the graphics-controller indices for enable, compare, rotate, read map, mode, don't-care and bit mask) each with its data at 3CFh. Function: *likely* planar drawing setup. Not palette: *certain*, since no 3C0h write is involved.

The 37th byte-level site (0x70CE, `mov dx,3CEh`) is not in the decoded set because its sweep desynchronised; it is in the table below.

| file offset | file | bytes (12, hit in bold) | instruction | port | meaning of the port | AL before the next OUT |
|---|---|---|---|---|---|---|
| 0060A4 | START.EXE | 46 f6 b0 02 **ba** **c4** **03** ee 8b 46 f4 89 | mov dx,03C4h | 3C4h | sequencer index | (see table 4) |
| 0060EB | START.EXE | 8a 85 f6 25 **ba** **c5** **03** ee 8b 46 f0 c4 | mov dx,03C5h | 3C5h | sequencer data | (see table 4) |
| 006139 | START.EXE | 75 87 b0 0f **ba** **c5** **03** ee e9 85 00 3c | mov dx,03C5h | 3C5h | sequencer data | (see table 4) |
| 00624C | START.EXE | e7 01 b0 02 **ba** **c4** **03** ee 31 c0 89 46 | mov dx,03C4h | 3C4h | sequencer index | (see table 4) |
| 006285 | START.EXE | f8 a0 f6 25 **ba** **c5** **03** ee 8b 7e fe d1 | mov dx,03C5h | 3C5h | sequencer data | (see table 4) |
| 0062CB | START.EXE | d3 a0 f7 25 **ba** **c5** **03** ee 8b 7e fe d1 | mov dx,03C5h | 3C5h | sequencer data | (see table 4) |
| 006312 | START.EXE | d3 a0 f8 25 **ba** **c5** **03** ee 8b 7e fe d1 | mov dx,03C5h | 3C5h | sequencer data | (see table 4) |
| 00635A | START.EXE | d3 a0 f9 25 **ba** **c5** **03** ee 8b 7e fe d1 | mov dx,03C5h | 3C5h | sequencer data | (see table 4) |
| 0063AC | START.EXE | ad fe b0 0f **ba** **c5** **03** ee a1 60 50 40 | mov dx,03C5h | 3C5h | sequencer data | (see table 4) |
| 0063B9 | START.EXE | 46 fa b0 05 **ba** **ce** **03** ee b0 01 ba cf | mov dx,03CEh | 3CEh | graphics controller index | (see table 4) |
| 0063BF | START.EXE | 03 ee b0 01 **ba** **cf** **03** ee 31 c0 89 46 | mov dx,03CFh | 3CFh | graphics controller data | (see table 4) |
| 00642B | START.EXE | 75 a1 b0 00 **ba** **cf** **03** ee eb 6d 3c 02 | mov dx,03CFh | 3CFh | graphics controller data | (see table 4) |
| 0070D4 | START.EXE | 03 ee b0 00 **ba** **cf** **03** ee b0 01 ba ce | mov dx,03CFh | 3CFh | graphics controller data | (see table 4) |
| 0070DA | START.EXE | 03 ee b0 01 **ba** **ce** **03** ee b0 00 ba cf | mov dx,03CEh | 3CEh | graphics controller index | (see table 4) |
| 0070E0 | START.EXE | 03 ee b0 00 **ba** **cf** **03** ee b0 02 ba ce | mov dx,03CFh | 3CFh | graphics controller data | (see table 4) |
| 0070E6 | START.EXE | 03 ee b0 02 **ba** **ce** **03** ee b0 00 ba cf | mov dx,03CEh | 3CEh | graphics controller index | (see table 4) |
| 0070EC | START.EXE | 03 ee b0 00 **ba** **cf** **03** ee b0 03 ba ce | mov dx,03CFh | 3CFh | graphics controller data | (see table 4) |
| 0070F2 | START.EXE | 03 ee b0 03 **ba** **ce** **03** ee b0 00 ba cf | mov dx,03CEh | 3CEh | graphics controller index | (see table 4) |
| 0070F8 | START.EXE | 03 ee b0 00 **ba** **cf** **03** ee b0 04 ba ce | mov dx,03CFh | 3CFh | graphics controller data | (see table 4) |
| 0070FE | START.EXE | 03 ee b0 04 **ba** **ce** **03** ee b0 00 ba cf | mov dx,03CEh | 3CEh | graphics controller index | (see table 4) |
| 007104 | START.EXE | 03 ee b0 00 **ba** **cf** **03** ee b0 05 ba ce | mov dx,03CFh | 3CFh | graphics controller data | (see table 4) |
| 00710A | START.EXE | 03 ee b0 05 **ba** **ce** **03** ee b0 00 ba cf | mov dx,03CEh | 3CEh | graphics controller index | (see table 4) |
| 007110 | START.EXE | 03 ee b0 00 **ba** **cf** **03** ee b0 07 ba ce | mov dx,03CFh | 3CFh | graphics controller data | (see table 4) |
| 007116 | START.EXE | 03 ee b0 07 **ba** **ce** **03** ee b0 0f ba cf | mov dx,03CEh | 3CEh | graphics controller index | (see table 4) |
| 00711C | START.EXE | 03 ee b0 0f **ba** **cf** **03** ee b0 08 ba ce | mov dx,03CFh | 3CFh | graphics controller data | (see table 4) |
| 007122 | START.EXE | 03 ee b0 08 **ba** **ce** **03** ee b0 ff ba cf | mov dx,03CEh | 3CEh | graphics controller index | (see table 4) |
| 007128 | START.EXE | 03 ee b0 ff **ba** **cf** **03** ee b0 02 ba c4 | mov dx,03CFh | 3CFh | graphics controller data | (see table 4) |
| 00712E | START.EXE | 03 ee b0 02 **ba** **c4** **03** ee b0 0f ba c5 | mov dx,03C4h | 3C4h | sequencer index | (see table 4) |
| 007134 | START.EXE | 03 ee b0 0f **ba** **c5** **03** ee 5d cb 55 89 | mov dx,03C5h | 3C5h | sequencer data | (see table 4) |
| 0071CE | START.EXE | fd fe b0 05 **ba** **ce** **03** ee b0 02 ba cf | mov dx,03CEh | 3CEh | graphics controller index | (see table 4) |
| 0071D4 | START.EXE | 03 ee b0 02 **ba** **cf** **03** ee 8b 46 fb 89 | mov dx,03CFh | 3CFh | graphics controller data | (see table 4) |
| 00721C | START.EXE | 75 d0 b0 05 **ba** **ce** **03** ee b0 00 ba cf | mov dx,03CEh | 3CEh | graphics controller index | (see table 4) |
| 007222 | START.EXE | 03 ee b0 00 **ba** **cf** **03** ee 8a 46 ff a2 | mov dx,03CFh | 3CFh | graphics controller data | (see table 4) |
| 007473 | START.EXE | 46 fc b0 02 **ba** **c4** **03** ee c6 46 f1 00 | mov dx,03C4h | 3C4h | sequencer index | (see table 4) |
| 00749B | START.EXE | 8a 85 c9 25 **ba** **c5** **03** ee 8a 46 f4 30 | mov dx,03C5h | 3C5h | sequencer data | (see table 4) |
| 007536 | START.EXE | 49 ff b0 0f **ba** **c5** **03** ee e9 63 01 3c | mov dx,03C5h | 3C5h | sequencer data | (see table 4) |

### 4.4 OUT dx sites

"Decoder DX resolution" comes from the backward sweep. "Byte-level DX" is the last `BA lo hi` within 12 bytes before the OUT. A row marked *byte-level port* was unresolved by the decoder and is resolved by the byte check; the decoder was desynchronised there.

Resolved to a palette-range port: 37 sites in START.EXE (3C4h/3C5h/3CEh/3CFh, all sequencer or graphics), and 2 in GAME.OVR at 0x28F10 and 0x28F16. The GAME.OVR pair writes with `mov dx,C600h`; C600h is not an EGA or VGA port (*certain*), so these are not palette. Their function is unexplained.

Unresolved: 32 sites (22 START.EXE, 10 GAME.OVR). Three classes, with the reading in the table:

- DX set by a call (a far call or a near call). Borland returns long values in DX:AX, so DX may be the high word of a callee's return value. Callees not checked. These need a disassembly of the callee before they can be called not palette.
- DX set by arithmetic or a computed value (div, cwd, add, or, xchg).
- At 0xA687 to 0xA699 the DX base is loaded from DS:0063 and the index is 0Eh or 0Fh (`mov al,0Eh; out`, `mov al,0Fh; out`, with `inc dx`/`dec dx`). This is CRTC cursor-position writing (*likely*, index 0Eh/0Fh = cursor high/low). It is not a palette.

| file offset | file | bytes (12, hit in bold) | decoder DX resolution | byte-level DX (BA lo hi before) | port used | reading |
|---|---|---|---|---|---|---|
| 013EFC | GAME.OVR | ae 08 c6 46 **ef** 01 ff 76 12 ff 76 10 | clob | - | - | DX not set by a constant in this sweep (clob: call far). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 01895C | GAME.OVR | 16 57 8a 46 **ef** 50 9a 37 10 ba 00 9a | clob | - | - | DX not set by a constant in this sweep (clob: call). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 021691 | GAME.OVR | 46 fb 50 9a **ef** 08 ba 00 b0 01 50 8a | clob | - | - | DX not set by a constant in this sweep (clob: call far). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 0288E8 | GAME.OVR | 0a 0e e8 f2 **ef** b0 4e 50 ff 76 fa ff | clob | - | - | DX not set by a constant in this sweep (clob: call far). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 0289D5 | GAME.OVR | 0a 0e e8 05 **ef** 89 ec 5d cb 00 55 89 | clob | - | - | DX not set by a constant in this sweep (clob: call far). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 028A03 | GAME.OVR | 0a 0e e8 d7 **ee** b0 17 50 ff 36 97 6c | clob | - | - | DX not set by a constant in this sweep (clob: call far). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 028A56 | GAME.OVR | 0a 0e e8 84 **ee** 89 ec 5d cb 0b 4b 6e | clob | - | - | DX not set by a constant in this sweep (clob: call far). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 028A8F | GAME.OVR | 0a 0e e8 4b **ee** 89 ec 5d cb 0d 69 73 | clob | - | - | DX not set by a constant in this sweep (clob: call far). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 028AD3 | GAME.OVR | 0a 0e e8 07 **ee** 89 ec 5d cb 0b 69 73 | clob | - | - | DX not set by a constant in this sweep (clob: call far). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 028F10 | GAME.OVR | ba 00 c6 46 **ef** 01 eb 03 fe 46 ef 8a | port | 028F0C: C600h | C600h | port C600h, not an EGA/VGA palette port. Unexplained, check bytes. |
| 028F16 | GAME.OVR | eb 03 fe 46 **ef** 8a 46 ef 30 e4 8b f8 | port | 028F0C: C600h | C600h | port C600h, not an EGA/VGA palette port. Unexplained, check bytes. |
| 02E36D | GAME.OVR | 64 04 8a 46 **ee** 30 e4 b1 03 d3 e0 c4 | clob | - | - | DX not set by a constant in this sweep (clob: call far). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 000240 | START.EXE | 03 9a 20 00 **ee** 03 9a 00 00 ed 03 9a | clob | - | - | DX not set by a constant in this sweep (clob: call far). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 00331C | START.EXE | 0a 0e e8 da **ef** 8a 46 ff 89 ec 5d ca | clob | - | - | DX not set by a constant in this sweep (clob: call far). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 0060A7 | START.EXE | 02 ba c4 03 **ee** 8b 46 f4 89 46 e9 8b | port | 0060A4: 03C4h | 3C4h | EGA sequencer/graphics register write (port 3C4h; sequencer index). Not 3C0. |
| 0060EE | START.EXE | 25 ba c5 03 **ee** 8b 46 f0 c4 7e 06 03 | port | 0060EB: 03C5h | 3C5h | EGA sequencer/graphics register write (port 3C5h; sequencer data). Not 3C0. |
| 00613C | START.EXE | 0f ba c5 03 **ee** e9 85 00 3c 02 74 03 | port | 006139: 03C5h | 3C5h | EGA sequencer/graphics register write (port 3C5h; sequencer data). Not 3C0. |
| 00624F | START.EXE | 02 ba c4 03 **ee** 31 c0 89 46 fe eb 03 | port | 00624C: 03C4h | 3C4h | EGA sequencer/graphics register write (port 3C4h; sequencer index). Not 3C0. |
| 006288 | START.EXE | 25 ba c5 03 **ee** 8b 7e fe d1 e7 8b 85 | port | 006285: 03C5h | 3C5h | EGA sequencer/graphics register write (port 3C5h; sequencer data). Not 3C0. |
| 0062CE | START.EXE | 25 ba c5 03 **ee** 8b 7e fe d1 e7 8b 85 | port | 0062CB: 03C5h | 3C5h | EGA sequencer/graphics register write (port 3C5h; sequencer data). Not 3C0. |
| 006315 | START.EXE | 25 ba c5 03 **ee** 8b 7e fe d1 e7 8b 85 | port | 006312: 03C5h | 3C5h | EGA sequencer/graphics register write (port 3C5h; sequencer data). Not 3C0. |
| 00635D | START.EXE | 25 ba c5 03 **ee** 8b 7e fe d1 e7 8b 85 | port | 00635A: 03C5h | 3C5h | EGA sequencer/graphics register write (port 3C5h; sequencer data). Not 3C0. |
| 0063AF | START.EXE | 0f ba c5 03 **ee** a1 60 50 40 89 46 fa | port | 0063AC: 03C5h | 3C5h | EGA sequencer/graphics register write (port 3C5h; sequencer data). Not 3C0. |
| 0063BC | START.EXE | 05 ba ce 03 **ee** b0 01 ba cf 03 ee 31 | port | 0063B9: 03CEh | 3CEh | EGA sequencer/graphics register write (port 3CEh; graphics controller index). Not 3C0. |
| 0063C2 | START.EXE | 01 ba cf 03 **ee** 31 c0 89 46 fe eb 03 | port | 0063BF: 03CFh | 3CFh | EGA sequencer/graphics register write (port 3CFh; graphics controller data). Not 3C0. |
| 00642E | START.EXE | 00 ba cf 03 **ee** eb 6d 3c 02 75 69 31 | port | 00642B: 03CFh | 3CFh | EGA sequencer/graphics register write (port 3CFh; graphics controller data). Not 3C0. |
| 0070D1 | START.EXE | 00 ba ce 03 **ee** b0 00 ba cf 03 ee b0 | byte-level port | 0070CE: 03CEh | 3CEh | EGA sequencer/graphics register write (port 3CEh; graphics controller index). Not 3C0. |
| 0070D7 | START.EXE | 00 ba cf 03 **ee** b0 01 ba ce 03 ee b0 | port | 0070D4: 03CFh | 3CFh | EGA sequencer/graphics register write (port 3CFh; graphics controller data). Not 3C0. |
| 0070DD | START.EXE | 01 ba ce 03 **ee** b0 00 ba cf 03 ee b0 | port | 0070DA: 03CEh | 3CEh | EGA sequencer/graphics register write (port 3CEh; graphics controller index). Not 3C0. |
| 0070E3 | START.EXE | 00 ba cf 03 **ee** b0 02 ba ce 03 ee b0 | port | 0070E0: 03CFh | 3CFh | EGA sequencer/graphics register write (port 3CFh; graphics controller data). Not 3C0. |
| 0070E9 | START.EXE | 02 ba ce 03 **ee** b0 00 ba cf 03 ee b0 | port | 0070E6: 03CEh | 3CEh | EGA sequencer/graphics register write (port 3CEh; graphics controller index). Not 3C0. |
| 0070EF | START.EXE | 00 ba cf 03 **ee** b0 03 ba ce 03 ee b0 | port | 0070EC: 03CFh | 3CFh | EGA sequencer/graphics register write (port 3CFh; graphics controller data). Not 3C0. |
| 0070F5 | START.EXE | 03 ba ce 03 **ee** b0 00 ba cf 03 ee b0 | port | 0070F2: 03CEh | 3CEh | EGA sequencer/graphics register write (port 3CEh; graphics controller index). Not 3C0. |
| 0070FB | START.EXE | 00 ba cf 03 **ee** b0 04 ba ce 03 ee b0 | port | 0070F8: 03CFh | 3CFh | EGA sequencer/graphics register write (port 3CFh; graphics controller data). Not 3C0. |
| 007101 | START.EXE | 04 ba ce 03 **ee** b0 00 ba cf 03 ee b0 | port | 0070FE: 03CEh | 3CEh | EGA sequencer/graphics register write (port 3CEh; graphics controller index). Not 3C0. |
| 007107 | START.EXE | 00 ba cf 03 **ee** b0 05 ba ce 03 ee b0 | port | 007104: 03CFh | 3CFh | EGA sequencer/graphics register write (port 3CFh; graphics controller data). Not 3C0. |
| 00710D | START.EXE | 05 ba ce 03 **ee** b0 00 ba cf 03 ee b0 | port | 00710A: 03CEh | 3CEh | EGA sequencer/graphics register write (port 3CEh; graphics controller index). Not 3C0. |
| 007113 | START.EXE | 00 ba cf 03 **ee** b0 07 ba ce 03 ee b0 | port | 007110: 03CFh | 3CFh | EGA sequencer/graphics register write (port 3CFh; graphics controller data). Not 3C0. |
| 007119 | START.EXE | 07 ba ce 03 **ee** b0 0f ba cf 03 ee b0 | port | 007116: 03CEh | 3CEh | EGA sequencer/graphics register write (port 3CEh; graphics controller index). Not 3C0. |
| 00711F | START.EXE | 0f ba cf 03 **ee** b0 08 ba ce 03 ee b0 | port | 00711C: 03CFh | 3CFh | EGA sequencer/graphics register write (port 3CFh; graphics controller data). Not 3C0. |
| 007125 | START.EXE | 08 ba ce 03 **ee** b0 ff ba cf 03 ee b0 | port | 007122: 03CEh | 3CEh | EGA sequencer/graphics register write (port 3CEh; graphics controller index). Not 3C0. |
| 00712B | START.EXE | ff ba cf 03 **ee** b0 02 ba c4 03 ee b0 | port | 007128: 03CFh | 3CFh | EGA sequencer/graphics register write (port 3CFh; graphics controller data). Not 3C0. |
| 007131 | START.EXE | 02 ba c4 03 **ee** b0 0f ba c5 03 ee 5d | port | 00712E: 03C4h | 3C4h | EGA sequencer/graphics register write (port 3C4h; sequencer index). Not 3C0. |
| 007137 | START.EXE | 0f ba c5 03 **ee** 5d cb 55 89 e5 c6 06 | port | 007134: 03C5h | 3C5h | EGA sequencer/graphics register write (port 3C5h; sequencer data). Not 3C0. |
| 0071D1 | START.EXE | 05 ba ce 03 **ee** b0 02 ba cf 03 ee 8b | port | 0071CE: 03CEh | 3CEh | EGA sequencer/graphics register write (port 3CEh; graphics controller index). Not 3C0. |
| 0071D7 | START.EXE | 02 ba cf 03 **ee** 8b 46 fb 89 46 f7 31 | port | 0071D4: 03CFh | 3CFh | EGA sequencer/graphics register write (port 3CFh; graphics controller data). Not 3C0. |
| 00721F | START.EXE | 05 ba ce 03 **ee** b0 00 ba cf 03 ee 8a | port | 00721C: 03CEh | 3CEh | EGA sequencer/graphics register write (port 3CEh; graphics controller index). Not 3C0. |
| 007225 | START.EXE | 00 ba cf 03 **ee** 8a 46 ff a2 1a 4a a0 | port | 007222: 03CFh | 3CFh | EGA sequencer/graphics register write (port 3CFh; graphics controller data). Not 3C0. |
| 007476 | START.EXE | 02 ba c4 03 **ee** c6 46 f1 00 eb 03 fe | port | 007473: 03C4h | 3C4h | EGA sequencer/graphics register write (port 3C4h; sequencer index). Not 3C0. |
| 00749E | START.EXE | 25 ba c5 03 **ee** 8a 46 f4 30 e4 8b d0 | port | 00749B: 03C5h | 3C5h | EGA sequencer/graphics register write (port 3C5h; sequencer data). Not 3C0. |
| 007539 | START.EXE | 0f ba c5 03 **ee** e9 63 01 3c 02 74 03 | port | 007536: 03C5h | 3C5h | EGA sequencer/graphics register write (port 3C5h; sequencer data). Not 3C0. |
| 008AF0 | START.EXE | 89 e5 5d cb **ee** 00 b2 00 0f 00 b0 55 | clob | - | - | DX not set by a constant in this sweep (clob: call rel16). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 008CD6 | START.EXE | 00 00 d2 f5 **ee** ad f4 e9 ed e5 a0 a0 | clob | - | - | DX not set by a constant in this sweep (clob: call rel16). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 008CE1 | START.EXE | a0 c5 f2 f2 **ef** f2 a0 b2 b0 b9 a0 e1 | clob | - | - | DX not set by a constant in this sweep (clob: call rel16). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 008F2D | START.EXE | fa f7 f4 f1 **ee** eb e8 e5 e2 df dc d9 | other | - | - | DX not set by a constant in this sweep (other: div). No palette port resolved. |
| 008FF1 | START.EXE | 32 20 9a 50 **ee** 40 78 36 fd 12 49 32 | clob | - | - | DX not set by a constant in this sweep (clob: call far). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |
| 009037 | START.EXE | dc 8e 66 83 **ef** 57 49 61 ff 69 8f 61 | other | - | - | DX not set by a constant in this sweep (other: cwd). No palette port resolved. |
| 00A687 | START.EXE | 63 00 b0 0e **ee** eb 00 8a c5 42 ee eb | other | - | - | DX not set by a constant in this sweep (other: mov reg,rm). No palette port resolved. Pattern mov al,0Eh/0Fh with inc dx/dec dx: looks like CRTC cursor index/data, DX base loaded from DS:0063. Not palette. |
| 00A68D | START.EXE | 00 8a c5 42 **ee** eb 00 4a b0 0f ee eb | other | - | - | DX not set by a constant in this sweep (other: mov reg,rm). No palette port resolved. Pattern mov al,0Eh/0Fh with inc dx/dec dx: looks like CRTC cursor index/data, DX base loaded from DS:0063. Not palette. |
| 00A693 | START.EXE | 00 4a b0 0f **ee** eb 00 8a c1 42 ee 1f | other | - | - | DX not set by a constant in this sweep (other: mov reg,rm). No palette port resolved. Pattern mov al,0Eh/0Fh with inc dx/dec dx: looks like CRTC cursor index/data, DX base loaded from DS:0063. Not palette. |
| 00A699 | START.EXE | 00 8a c1 42 **ee** 1f c3 3b f7 74 63 51 | other | - | - | DX not set by a constant in this sweep (other: mov reg,rm). No palette port resolved. Pattern mov al,0Eh/0Fh with inc dx/dec dx: looks like CRTC cursor index/data, DX base loaded from DS:0063. Not palette. |
| 00CC29 | START.EXE | 03 00 00 00 **ef** 00 a7 00 40 00 01 00 | clob | - | - | DX not set by a constant in this sweep (clob: popa). No palette port resolved. |
| 00CEE2 | START.EXE | aa bb cc dd **ee** ff 02 70 00 8c 20 2e | other | - | - | DX not set by a constant in this sweep (other: cwd). No palette port resolved. |
| 00EF42 | START.EXE | 04 12 d3 d4 **ef** d5 d6 d7 79 7a 95 02 | clob | - | - | DX not set by a constant in this sweep (clob: int/into/iret). No palette port resolved. |
| 00EF9B | START.EXE | 04 14 18 15 **ee** db dc 79 7a 79 91 95 | clob | - | - | DX not set by a constant in this sweep (clob: int/into/iret). No palette port resolved. |
| 00F56D | START.EXE | c2 01 58 02 **ee** 02 28 00 64 00 af 00 | other | - | - | DX not set by a constant in this sweep (other: add rm,reg). No palette port resolved. |
| 00FB69 | START.EXE | 38 25 76 25 **ee** 25 00 26 4d 26 58 26 | other | - | - | DX not set by a constant in this sweep (other: or reg,rm). No palette port resolved. |
| 00FBC5 | START.EXE | 27 2f e2 2f **ee** 2f 03 30 11 30 9d 30 | other | - | - | DX not set by a constant in this sweep (other: or reg,rm). No palette port resolved. |
| 00FBDB | START.EXE | cc 31 53 32 **ef** 32 f4 32 15 33 1a 33 | other | - | - | DX not set by a constant in this sweep (other: or reg,rm). No palette port resolved. |
| 00FC15 | START.EXE | d7 35 e1 35 **ef** 35 ff 35 17 36 21 36 | other | - | - | DX not set by a constant in this sweep (other: xchg ax,dx). No palette port resolved. |
| 00FCB7 | START.EXE | c0 44 e7 44 **ee** 44 00 45 05 45 1d 45 | clob | - | - | DX not set by a constant in this sweep (clob: call rel16). No palette port resolved. DX may be a call return value (Borland returns long values in DX:AX); callee not checked. |

### 4.5 OUT imm8 sites

Port values below 100h. No EGA or VGA palette port is below 3C0h, so none of these can be palette (*certain*). The table is for completeness.

| file offset | file | bytes (12, hit in bold) | instruction | port | reading |
|---|---|---|---|---|---|
| 0006BB | START.EXE | 16 00 cd 3f **e6** **16** 00 cd 3f 0b 17 00 | out 16h,al | 16h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 000792 | START.EXE | 2a 00 cd 3f **e6** **2a** 00 cd 3f 20 2b 00 | out 2Ah,al | 2Ah | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 000901 | START.EXE | cd 3f 00 00 **e6** **df** 01 00 e5 23 d2 02 | out DFh,al | DFh | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 000C19 | START.EXE | 02 00 cd 3f **e7** **0a** 00 cd 3f 4f 0c 00 | out 0Ah,ax | 0Ah | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 003EBD | START.EXE | 0a 00 cd 3f **e7** **0b** 00 cd 3f 0f 0c 00 | out 0Bh,ax | 0Bh | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 00875D | GAME.OVR | 0b f8 0a e9 **e6** **fe** 80 7e fa 04 75 63 | out FEh,al | FEh | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 008E69 | START.EXE | bf 11 cf 0e **e7** **0e** 2f 0f bf 11 07 0f | out 0Eh,ax | 0Eh | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009047 | START.EXE | 9c 16 72 72 **e6** **1d** f0 84 4f 4a 77 02 | out 1Dh,al | 1Dh | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 00918B | START.EXE | 5b 68 13 0b **e6** **fc** f5 ca be 7d 9f 89 | out FCh,al | FCh | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009B80 | START.EXE | 21 1f b0 b6 **e6** **43** b8 b1 13 e6 40 8a | out 43h,al | 43h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009B85 | START.EXE | 43 b8 b1 13 **e6** **40** 8a c4 e6 40 07 1f | out 40h,al | 40h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009B89 | START.EXE | e6 40 8a c4 **e6** **40** 07 1f cb 1e b8 ae | out 40h,al | 40h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009BA9 | START.EXE | 1f b8 ff ff **e6** **40** 8a c4 e6 40 e4 61 | out 40h,al | 40h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009BAD | START.EXE | e6 40 8a c4 **e6** **40** e4 61 24 fc e6 61 | out 40h,al | 40h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009BB3 | START.EXE | e4 61 24 fc **e6** **61** b0 9f e6 c0 b0 bf | out 61h,al | 61h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009BB7 | START.EXE | e6 61 b0 9f **e6** **c0** b0 bf e6 c0 b0 df | out C0h,al | C0h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009BBB | START.EXE | e6 c0 b0 bf **e6** **c0** b0 df e6 c0 b0 ff | out C0h,al | C0h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009BBF | START.EXE | e6 c0 b0 df **e6** **c0** b0 ff e6 c0 1f cb | out C0h,al | C0h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009BC3 | START.EXE | e6 c0 b0 ff **e6** **c0** 1f cb fb 50 53 52 | out C0h,al | C0h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009BDC | GAME.OVR | 2b ba 00 e9 **e7** **01** 3c 41 75 21 ff 76 | out 01h,ax | 01h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009C4C | START.EXE | 78 13 b0 20 **e6** **20** 5e 1f 5a 5b 58 cf | out 20h,al | 20h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009CB4 | START.EXE | f3 8b 44 08 **e6** **42** 8a c4 e6 42 8b 5c | out 42h,al | 42h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009CB8 | START.EXE | e6 42 8a c4 **e6** **42** 8b 5c 0a 80 e3 03 | out 42h,al | 42h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009CC6 | START.EXE | 24 fc 0a c3 **e6** **61** c3 8b 1e ff 01 83 | out 61h,al | 61h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009D18 | START.EXE | d0 e8 32 c2 **e6** **c0** 80 fa e0 74 04 8a | out C0h,al | C0h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009D21 | START.EXE | 74 04 8a c4 **e6** **c0** b8 ff ff 2b 44 0a | out C0h,al | C0h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009D37 | START.EXE | 32 c2 04 10 **e6** **c0** 80 c2 20 83 c6 30 | out C0h,al | C0h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009D48 | START.EXE | c2 c3 b0 9f **e6** **c0** b0 bf e6 c0 b0 df | out C0h,al | C0h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009D4C | START.EXE | e6 c0 b0 bf **e6** **c0** b0 df e6 c0 b0 ff | out C0h,al | C0h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009D50 | START.EXE | e6 c0 b0 df **e6** **c0** b0 ff e6 c0 c3 51 | out C0h,al | C0h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 009D54 | START.EXE | e6 c0 b0 ff **e6** **c0** c3 51 57 8b 44 0c | out C0h,al | C0h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 00A3DE | START.EXE | 75 08 0c 03 **e6** **61** b0 b6 e6 43 8a c3 | out 61h,al | 61h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 00A3E2 | START.EXE | e6 61 b0 b6 **e6** **43** 8a c3 e6 42 8a c7 | out 43h,al | 43h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 00A3E6 | START.EXE | e6 43 8a c3 **e6** **42** 8a c7 e6 42 ca 02 | out 42h,al | 42h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 00A3EA | START.EXE | e6 42 8a c7 **e6** **42** ca 02 00 e4 61 24 | out 42h,al | 42h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 00A3F3 | START.EXE | e4 61 24 fc **e6** **61** cb 80 3e 01 85 00 | out 61h,al | 61h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 00EFCA | START.EXE | 8a 91 79 dd **e7** **e6** e5 7d 88 89 79 7a | out E6h,ax | E6h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 00FCB5 | START.EXE | b9 44 c0 44 **e7** **44** ee 44 00 45 05 45 | out 44h,ax | 44h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 01B60F | GAME.OVR | 46 e0 8a 46 **e7** **3c** 00 75 53 ff 76 fe | out 3Ch,ax | 3Ch | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 01C907 | GAME.OVR | 85 00 88 46 **e7** **80** 7e e7 00 77 06 80 | out 80h,ax | 80h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |
| 02929D | GAME.OVR | 0a 0e e8 3d **e6** **89** ec 5d cb 55 89 e5 | out 89h,al | 89h | port < 100h: no EGA/VGA palette port is in this range (3C0h is the lowest), so not palette |

### 4.6 IN dx sites

218 unique sites in both files. The table summarises them by resolution; the full list is in `data/work/gfx-palette-disasm/decoded_hits.json` and `dx_resolution.json`. None resolves to 3DAh. Most look like decoder runs through data. The 8900h port (73 sites) is one such run; I did not check it byte by byte.

| file | DX resolution | port or writer | count |
|---|---|---|---|
| GAME.OVR | clob | call far | 115 |
| GAME.OVR | port | 8900h | 40 |
| GAME.OVR | clob | popa | 26 |
| GAME.OVR | other | mov reg,rm | 5 |
| START.EXE | clob | call far | 5 |
| START.EXE | clob | int 3Fh | 4 |
| START.EXE | clob | popa | 3 |
| START.EXE | clob | call rel16 | 3 |
| GAME.OVR | other | cwd | 2 |
| GAME.OVR | clob | call rel16 | 2 |
| GAME.OVR | other | adc reg,rm | 2 |
| GAME.OVR | clob | call | 2 |
| START.EXE | other | add rm,imm | 2 |
| GAME.OVR | port | C600h | 1 |
| GAME.OVR | other | xchg ax,dx | 1 |
| GAME.OVR | port | 3100h | 1 |
| START.EXE | other | mov reg,rm | 1 |
| START.EXE | other | add reg,rm | 1 |
| START.EXE | none | start of sweep | 1 |
| START.EXE | other | xchg ax,dx | 1 |

### 4.7 Routine-entry OUT check

One OUT is the first instruction of a routine after a RET: START.EXE 0x8AF0. Its neighbours are data (the word table `00 b2 00 0f 00 b0`) and the Borland prologue starts at 0x8AF5, so it is data and not a raw port helper. No other unresolved OUT is a routine entry. No near caller of a raw port helper sets DX to a palette port.

| file offset | file | bytes | first instruction of a routine? | near callers in the same file | reading |
|---|---|---|---|---|---|
| 008AF0 | START.EXE | ee | yes | none | the byte before (0x8AEF) is RETF and the bytes that follow are the word table 00 b2 00 0f 00 b0 and then a Borland prologue at 0x8AF5 (push bp; mov bp,sp). The OUT is data, not a helper. |

## 5. 16-entry palette candidates

No exact match to the IBM EGA attribute default, and no IBM RGB triple sequence (8-bit or 6-bit), in either file. The windows of 16 distinct values at or below 3Fh are listed by run. The most IBM-like is 0xAE64, with one position equal to the default.

| candidate | file | file offset of first window | windows (run length) | bytes of the first 16 | equal to IBM attr default (positions) | reading |
|---|---|---|---|---|---|---|
| exact IBM EGA attribute default | - | none | 0 | - | - | not found in either file |
| step-3 ramp of 6-bit values | START.EXE | 008EAA | 8 | 11 00 03 06 09 0c 0f 12 15 18 1b 1e 21 24 27 2a | 0 of 16 | not an EGA palette by itself; no palette write found that uses it |
| distinct values <= 3Fh, not an EGA default | START.EXE | 008F12 | 7 | 3e 3b 39 36 33 30 2d 2a 27 24 21 1e 1b 18 15 12 | 0 of 16 | not an EGA palette by itself; no palette write found that uses it |
| distinct values <= 3Fh, not an EGA default | START.EXE | 00AE64 | 3 | 00 02 1b 21 23 24 34 35 36 37 38 39 3a 3b 3c 3d | 1 of 16 | not an EGA palette by itself; no palette write found that uses it |
| sequence 00..0Fh (identity-like index table) | START.EXE | 00CBC4 | 1 | 00 01 02 03 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f | 7 of 16 | sequential index table; a colour-index-to-attribute map would look like this, but no program writes that map |
| sequence 00..0Fh (identity-like index table) | START.EXE | 00CE3A | 14 | 00 01 02 03 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f | 7 of 16 | sequential index table; a colour-index-to-attribute map would look like this, but no program writes that map |
| sequence 00..0Fh (identity-like index table) | START.EXE | 00CEA0 | 14 | 00 01 02 03 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f | 7 of 16 | sequential index table; a colour-index-to-attribute map would look like this, but no program writes that map |

The 0..15 identity sequences (three locations) are index tables. A colour-index-to-attribute map would look like that, but no code found writes it to a port, so they are not evidence of a palette. The step-3 ramps are 6-bit shading or fade data. I did not find code that uses any of these windows as a palette.

## 6. Limits of the search

1. **Computed DX.** The 32 unresolved OUT sites (section 4.4) are the gap. A 3C0h write through a computed port is not excluded. Most are probably data or a call return, but I did not check each one by disassembly.
2. **The only path to the EGA palette on a real EGA is the attribute controller** (3C0h, with the 3DAh flip-flop reset). The search covers 3C0h only through a constant DX, which is why item 1 matters.
3. **Far calls.** A far call from an overlay into resident code has an unknown segment, so only the wrapper's offset was searched (none found). Overlay calls through INT 3Fh stubs into other overlays were not followed, but the byte scans still cover those bytes.
4. **Decoder.** 8086/186 one-byte map only. 286 and 386 opcodes (0F escape) would mis-length, and linear sweeps desynchronise inside data. The byte-level scans do not depend on the decoder.
5. **INT 10h AH values.** Every `CD 10` pair in both files is accounted for, and all 16 wrapper callers were checked. An AH=10h set through another register would still be caught by the wrapper check, because every INT 10h in the program goes through one of the 4 sites or the wrapper.
6. **Background claims.** The BIOS mode-set palette reset and the meaning of the INT 10h function numbers are background knowledge, not checked against a source in this session.

## 7. What this means for U6 and the IBM default

- **U6, scoped question (a DOS palette table or palette write anywhere in PoR):** no INT 10h palette service, and no constant-port attribute or DAC write, in either file. Not closed: 32 unresolved OUT sites and computed ports.
- **IBM default assumption:** the code found does not reprogram the attribute palette through any constant port. The EGA writes it does make are sequencer and graphics-controller writes, which do not change palette. So the runtime palette is whatever the BIOS mode set left, which is the IBM table on an EGA BIOS (background knowledge). That supports the assumption without proving it. The screen test in `gfx-palette-model.md` (T1) is still the test.
- **Not done, and out of scope here:** resolving the 32 unresolved OUT sites by disassembly of the callees, or a DOSBox-X trace that logs port 3C0h writes. Either would close item 1 in section 6.

## 8. Reproduce

From `data/work/gfx-palette-disasm/` with `/c/Python313/python -I`: `census3.py` (descriptor census), `scan.py` (sweeps, byte scans, table candidates; writes `decoded_hits.json` and `byte_and_table_hits.json`), `resolve.py` (DX resolution; writes `dx_resolution.json`), `wrapper_callers.py` (INT 10h wrapper callers), `helper_callers.py` (routine-entry OUT check), `make_doc.py` (tables). The raw outputs are throwaway and git-ignored under `data/`.
