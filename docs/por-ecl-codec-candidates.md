# Pool of Radiance 0x80 payloads under GoldBox's 6-bit codec: candidates, unverified
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: hypothesis-unverified. Acceptance: unverified. `playable: false`.** No string is accepted as
Pool of Radiance text. The tool never writes an accepted state, and the gate in its output is
`accepted: false`.

Builds on [por-ecl-strings-census.md](por-ecl-strings-census.md), which records the `0x80` operands and
their raw bytes and explicitly decodes no text. This note asks the next question the census left open:
does the 6-bit string codec that GoldBox documents produce plausible candidate text from those bytes,
and what would it take to accept any of it?

---

## Answer in short

- **Plausible, yes.** Under the GoldBox 6-bit codec, 1,532 of the 1,656 unique census operands decode to
  uppercase game text (1,512 use only the standard character set; 20 contain `<` and `>`). The other
  124 are zero-length. The decoded text is coherent Pool of Radiance
  material (for example `YOU DON'T HAVE ENOUGH MONEY!`, `AN ALARM IS SOUNDING.`, and
  `YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN.`).
- **Framing-stable, yes.** The two GoldBox readings of the codec, "stop at value 0" and "skip value 0",
  never disagree on this census. Every 6-bit zero in every payload is trailing padding. The terminator
  question GoldBox leaves open does not change any PoR output here.
- **Accepted, no.** Plausibility is a diagnostic. It is not evidence that a string is the game's text,
  that it sits on a given screen, or that its framing is right. No Pool of Radiance byte vector exists
  in the GoldBox material, and none of the GoldBox title scopes is Pool of Radiance (see below).

The result is strong enough to justify the next step, which is a runtime match. It is not enough to
accept anything.

---

## Inherited hypothesis (GoldBox material, not PoR evidence)

### The codec and where it is documented

| Reading | GoldBox source | What it states |
|---|---|---|
| `engine-terminator` | `packages/engine/src/ecl/disassemble.ts`, `decodeEclString` | Read 6-bit values MSB-first. Value 0 ends the string. Values 1..31 map to ASCII +64, and 32..63 are literal. |
| `coab-skip-zero` | `docs/engine/research/decompile-ovr008-ecl-strings.md` | Four-state unpacker, the inverse of `compressString`. Value 0 is "a terminator/skip" and is never emitted; the buffer is consumed to its declared length. |

Both readings agree on the character map. They disagree only on what value 0 does. The COAB doc
describes its own unpacker as an exact inverse of the game's `compressString`, but the C# source is not
in the repository. The tool reproduces the documented arithmetic, not a transcription of the binary.

### Title scope, checked

No GoldBox source applies this codec to Pool of Radiance bytes and reports a result. The scope is:

| Claim in GoldBox | Title(s) | Evidence type | Does it cover PoR? |
|---|---|---|---|
| Four-state unpacker round-trips "A BATTLE BEGINS" and "ABCD" | COAB (Curse of the Azure Bonds; the repo's `gen1-all-games-map.md` lists its `START.EXE` and `GAME.OVR`) | round-trip of a reimplementation; no byte-level check against the binary | No |
| `decodeEclString` "verified against EclDump output" (no title named in the comment) | unnamed | comment only | Unknown |
| 446 inline strings decode to clean English | Dark Queen of Krynn (`ECL.GLB`) | corpus count | No |
| 142/142 and 491/491 menu items decode to legal English | Death Knights; Pools of Darkness | corpus count, through a menu frame | No |
| "Pool of Radiance (long dialect ... 100/161)" | disassemble.ts comment on the `0x31` frame | a PoR-labelled count, with desync noted | Partly, see below |

The last row is the only GoldBox claim that touches PoR bytes, and it is weak. GoldBox also labels the
"long" dialect inconsistently: `disassemble.ts` calls Pool of Radiance the long dialect, while
`docs/engine/research/pools-ending-route.md` calls CoAB "the Gen1-LONG dialect". The count is for
a different opcode frame (`0x31` as a menu), and the comment itself says the legal fragments are
narration interleaved with desync garbage. It is not a codec result for PoR.

GoldBox's `ECL_POOL` dialect constant is an opcode and address-base fact (`vbase`), not a string-codec
fact.

### Discrepancy inside GoldBox

- The engine stops on value 0. The COAB doc skips it. These are different behaviours and both are
  presented as the same codec.
- The engine's `0x80` byte-count reading and the census's byte-count reading agree. The count is
  code-evidenced for PoR's own 0x80 arm (`docs/por-ecl-length-xref.md`); the GoldBox engine reading
  is not PoR evidence.
- By the documented deflate arithmetic, `@` (0x40) maps to 0, the same value as the terminator. The COAB
  doc does not discuss this. The engine reading treats 0 as end of string, so `@` cannot be stored
  under it. Nothing in GoldBox says how a stored string shows `@`. The tool refuses to encode it.

The tool records these as separate readings and does not choose between them. On PoR data the choice
makes no difference (see the counts below).

---

## PoR evidence (this repo's census)

Input: `data/work/por-ecl-strings/retail/por_ecl_strings.json`, SHA-256
`f4bbc2efd095826c26599f107ed74c92ff57ae3649f85ab7b3ffcbac43c52b71`, schema
`openua.por-ecl-strings` v1, `census-only`, `playable: false`. The census is read once and re-hashed
after the run. It is unchanged.

| Measure | Value |
|---|---|
| census frames (both framings, 185 conservative + 1,656 spec-menus) | 1,841 |
| unique operands (archive, TOC, operand offset) | 1,656 |
| zero-length payloads (frames) | 145 |
| payloads containing a 6-bit zero (frames) | 414 |
| zero followed by a nonzero value | **0** |
| the two readings disagree | **0** |
| nonzero partial trailing value (below one 6-bit value) | 0 |
| payload hash or unpacker faults | 0 |
| same operand, payload differs across framings | 0 |
| frames with a character outside the standard diagnostic set | 20 (all `<` and `>`) |
| candidates emitted (opt-in), all `hypothesis-unverified` | 1,696 |

What these numbers establish, and only these:

- Every zero is trailing padding, so the terminator-versus-skip choice is inert on this census.
- No payload ends in a nonzero partial value (the leftover bits of its last byte are all zero). The
  declared byte count is therefore consistent with a whole number of 6-bit values on every frame.
- The decoded strings are uppercase text drawn from the codec's alphabet, in English, with Pool of
  Radiance content. This is the plausibility evidence. It is a diagnostic; the tool never uses it as a
  gate.

Examples from the conservative prefix (`before-first-menu`, the strongest framing in the census):
`YOU DON'T HAVE ENOUGH MONEY!` (ECL2 TOC 0, operand `0x00F4`, PRINTCLEAR) and
`AN ALARM IS SOUNDING.` (ECL2 TOC 0, operand `0x02CB`, PRINTCLEAR).

### The `<` and `>` frames

All 20 frames with a character outside the standard set are `HORIZONTAL_MENU` payloads under the
contested `spec-menus` framing. They decode to `PRESS <RETURN> OR BUTTON TO CONTINUE` or
`PRESS BUTTON OR <RETURN> TO CONTINUE`. The angle brackets are 6-bit values 60 and 62, which the
standard map keeps literal. They look like a key-name placeholder, which is the right kind of text, but
the framing that puts them there is unproven. They stay unresolved.

### What is not PoR evidence

- That the codec applies to PoR at all. The plausibility above is consistent with it, but it does not
  show it. A different alphabet or table would also give some runs of valid-looking letters, and the
  census has no independent check.
- Which screen, message, or event each candidate belongs to.
- The `spec-menus` framing. 395 frames are `spec-menu-frame` and 1,076 are `after-spec-menu`. The census
  marks both as unproven, and the tool carries that status on each record.
- The run-time reach of PoR's 0x80 count code. The count itself is code-evidenced for PoR
  (`docs/por-ecl-length-xref.md`), so the byte-count reading is no longer listed as unverified.

---

## What the tool produces

`tools/por_ecl_codec_candidates.py`, with the census as input. It is opt-in in two ways:

- **Default run**: structural only. For each frame it writes the raw payload hex, hashes, offsets,
  declared and six-bit lengths, zero positions, terminator index, and whether the two readings agree.
  No decoded text and no text-derived metrics are written.
- **`--decode-candidates`**: adds the decoded text under each reading, a candidate text (emitted only
  when the readings agree, the payload hash matches, and nothing follows a terminator), and the
  diagnostic character and ratio fields. Every candidate is labelled `hypothesis-unverified`.

Outputs, under `data/` (git-ignored): `por_ecl_codec_candidates.json` and
`por_ecl_codec_candidates_report.md`. The report holds counts only. The tool writes no DSN, DAT, STRG,
OpenUA resource, or module, and it refuses any output folder inside the census folder.

```sh
tools/.venv/Scripts/python.exe tools/por_ecl_codec_candidates.py --decode-candidates \
    -o data/work/por-ecl-codec-candidates
tools/.venv/Scripts/python.exe -m pytest tests/test_por_ecl_codec_candidates.py
```

Exit codes: `0` written and every hash matched; `1` written but a payload hash or the two unpackers
disagreed (a fault listed in the summary); `2` named refusal.

### Tests

`tests/test_por_ecl_codec_candidates.py`, 32 tests, all passing:

- **Other-title vectors.** "A BATTLE BEGINS" (12 bytes) and "ABCD" (4 bytes, with a 00 pad) come from the
  COAB ovr008 doc. The tests pin the codec arithmetic against them. They are labelled OTHER TITLE in the
  test file and cannot validate PoR.
- **Doc rules, not vectors.** The inflate ranges (1 = `A`, 27 = `[`, 31 = `_`, 32 = space) and the
  refusal of `@` and lowercase come from the same doc and from `disassemble.ts`.
- **Unpacker equivalence.** The four-state and bit-stream unpackers agree on 1,640 seeded random
  payloads, lengths 0 to 40.
- **Framing rivals.** An interior zero makes the readings disagree, and the candidate is withheld. A
  nonzero value after a terminator is flagged. Zero-only tails are padding.
- **Gate and refusals.** Status is never anything but `hypothesis-unverified`, `accepted` is always
  false, the default run writes no decoded text, and the census is unchanged after a run. Refusals cover
  the wrong schema, `playable: true`, non-JSON, missing input, output inside the census folder, and
  output inside the repo outside `data/`.
- **Determinism.** Two runs in each mode are byte-identical.
- **Retail snapshot.** When the local census exists, the counts above are pinned. The test says in its
  docstring that this is a regression snapshot of this repo's census, not an independent check of PoR.

Run result at the time of writing: `tests/test_por_ecl_codec_candidates.py` 32 passed.
`tests/test_por_ecl_strings.py` and `tests/test_por_ecl.py` 53 passed, 2 skipped (the retail anchors
need `OPENUA_POR_ECL_STRINGS_INSTALL`).

---

## Evidence needed before anything is accepted

Nothing below is done here. No runtime input or emulator work was performed.

1. **A matched original-runtime screen.** A Pool of Radiance run, on a stock install, that displays a
   candidate's exact text, tied to the census key (archive, TOC index, block, operand offset). For a
   first check, `YOU DON'T HAVE ENOUGH MONEY!` at ECL2 TOC 0, operand `0x00F4`, PRINTCLEAR, is a good
   candidate: it is short, it is conservative-prefix, and it reads unambiguously.
2. **Menu labels in order.** For a `HORIZONTAL_MENU` or `VERTICAL_MENU` frame, the on-screen labels and
   their order must match the decoded items at that operand offset. This is also the only way to test
   the menu framing directly.
3. **Framing proof for `spec-menus`.** A runtime or static demonstration that the spec-menu framing puts
   operands on real instruction boundaries. Until then, all 395 `spec-menu-frame` and 1,076
   `after-spec-menu` candidates stay unresolved, whatever they look like.
4. **Zero-length payloads.** Show whether a 0-length `0x80` produces empty output, no output, or a
   different instruction path. Until then, the 145 zero-length frames are not known to be empty strings.
5. **The `<` and `>` values.** Show the screen for one `PRESS <RETURN>` frame. That confirms the
   bracketed text, or shows that the glyphs differ.
6. **An independent Pool of Radiance source for the codec.** For example, the game's own text-print
   routine, disassembled, and its character table read directly. Without this the codec remains
   inherited from other titles, and every candidate rests on that inheritance.

A candidate becomes `verified` only when items 1 and 6 both hold for it, and items 2 to 5 hold for its
frame type. Until then it stays `hypothesis-unverified`.

---

## Not claimed

- No string is accepted as Pool of Radiance text.
- No string is mapped to a screen, message, FRUA STRG resource, or event.
- No DSN, DAT, or OpenUA module output is produced.
- The codec's title scope is GoldBox's and is not Pool of Radiance's.
- Plausible English is a diagnostic. It is not evidence that a string is the game's text.
- The terminator-versus-skip-zero choice is not decided. On this census it does not matter.
- The `spec-menus` framing is inherited, not verified. The `0x80` byte-count reading is
  code-evidenced for PoR (`docs/por-ecl-length-xref.md`); its run-time reach is not shown.

---

## Source files

- `tools/por_ecl_codec_candidates.py` (this slice; new file)
- `tests/test_por_ecl_codec_candidates.py` (this slice; new file)
- `docs/por-ecl-codec-candidates.md` (this note)
- Read-only inputs: `data/work/por-ecl-strings/retail/por_ecl_strings.json`,
  `docs/por-ecl-strings-census.md`, `docs/por-ecl-decoder.md`
- GoldBox (read-only): `docs/engine/research/decompile-ovr008-ecl-strings.md`,
  `packages/engine/src/ecl/disassemble.ts`, `docs/engine/research/ecl-opcode-spec-for-asm.md`,
  `docs/engine/research/pools-ending-route.md` (for the `0x31` comment context)
