# Gold Box hackdocs: which files matter to the PoR-to-FRUA conversion

Short map, written 2026-11-26 (T13.7). It records what each file covers and where the
repo already has a tool or doc that should be cross-checked against it. **No cross-check
has been done here**; each row is a to-do for T13.8.

Source: the hackdocs corpus at `D:\Modding\GoldBoxEditor\hackdocs\` (read only; the
folder is outside the repo and is not copied). Format names are the file names. Grep
the repo for the name to find the tool or doc.

| hackdoc file | What it covers | Cross-check against (repo) |
|---|---|---|
| `GEODATA.TXT` | `geo*.dat` module layout: header, height and width (26-27), wall slots (28-30), backdrop slots (32-35), overland big picture | `tools/geo.py`, `docs/geo-editor.md`, the `tools/por_geo_*` probes |
| `GEOGRIDS.TXT` | the 6-byte grid cells from offset 322: four walls, event number, backdrop and zone | `tools/geo.py`; `docs/engine/research/geo-map-format-cok.md` (the nibble-packed planes finding) |
| `GEOEVENT.TXT` | event records (20 bytes each from offset 3786, 100 slots) and string pointers; the dungeon-36 limit | `docs/por-frua-event-examples.md`, `docs/por-frua-event-hook.md`, `tools/geo.py` |
| `GEOENTRY.TXT` | entry points (offsets 38-68): X, Y and facing (0 N, 2 E, 4 S, 6 W) | `tools/geo.py` |
| `GEONOTES.TXT` | shared tables used by the event file (quest, NPC and item numbers) | `docs/por-frua-event-examples.md` (the event references) |
| `OPCODES.TXT` | the x86 (A86) opcode table of CKIT.EXE; an assembler reference, not the game's bytecode | the x86 decoding in the `tools/por_*` probes (check which table `tools/por_opcode_coverage.py` uses) |
| `SCRIPT.TXT` | `SCRIPT.GLB`: the editing-form definitions, in the HLIB/GLB container | `tools/hlib_extract.py`, `tools/glb2glib.py` (the container), `docs/converter-howto.md` |
| `STRGFORM.TXT` | `STRG.GLB`: default layout of the `STRG*.DAT` string files (also the GLB container) | `tools/glb2glib.py`, `tools/hlib_extract.py`, `docs/decompilation.md` (the string handling) |
| `GAMEDAT.TXT` | `game001.dat`: adventure name (0-31), starting XP (32), starting PP (36), gems (40) | none yet. Cross-check the generator's defaults for XP 15000 and platinum 100 (`tools/ua_make_party.py`) against a design's own starting values |
| `MONSTDAT.TXT` | `MONST.GLB` monster records: a count-byte run format, item and ability lists at the record end | `tools/por_monster_decode.py`, `tools/por_monster_layout_check.py` |
| `ITEM.TXT`, `ITEMFILE.TXT`, `ITEMLIST.TXT`, `ITEMS.TXT` | `item.dat`: 254 records of 18 bytes, the name vocabulary, and the item-name list | `tools/items.py`, `tools/itemnames.py`, `tools/por_item_decode.py`, `docs/dos-inventory.md`. The 18-byte item in a `.CCH` is the same size (`tools/ua_make_party.py`) |
| `SPELLS.TXT`, `SPELLEFF.TXT`, `SPELBOOK.TXT`, `SPLELIM.TXT` | spell codes; the unknown spell effects; the spellbook tables; removing cleric and druid spell acquisition | `docs/char-record-layout.md` (the spell fields), `tools/mk_caster_chr.py`. The `.CCH` spell blocks 198-381 are not written by the generator |
| `SPECAB.TXT` | special ability and effect codes, with the default racial and class abilities | `tools/ua_make_party.py` (the ability codes Elf 95, Half-Elf 18, Paladin 8, Ranger 105 are seen in the savegame; Dwarf, Gnome, Halfling not complete) |
| `CCHFORM.TXT` | `.CCH` character file layout (the basis of `tools/ua_make_party.py`) | `docs/ua-character-format.md` (cited per field) |
| `SAVGAM.TXT` | the saved-game header and the party block | `tools/ua_make_party.py savegame` (the reader; the header and the stride are decoded) |
| `VAULT.TXT` | `VAULTA.DAT` layout: PPs, gems, jewels, 50 item records of 18 bytes | the savegame's `VAULTA.DAT` (916 bytes, not decoded). `docs/dos-inventory.md` |
| `LEVLIM.TXT` | level limits, in UGE form | `tools/ua_make_party.py` (the level range 1..20 is not yet checked against it) |
| `SLOTDEF.TXT`, `SLOTSFRM.TXT` | the module's default slots (keys by metal, special items) | `docs/dos-inventory.md`; the kit's item slots (`tools/ua_make_party.py` copies 8..63) |
| `UAFILES.TXT` | the UA program's file structure (default folder `\frua`, version 1.2) | `docs/dos-inventory.md`, `docs/engine/research/frua-and-dungeon-craft.md` |
| `TLBFORM.TXT` | `TLB` drawing files (compressed art) | `tools/art_convert.py`, `tools/artview.py` (check for the TLB decoder before relying on it) |
| `CKITFORM.TXT` | `CKIT.EXE` (the editor) file format | `docs/engine/research/frua-and-dungeon-craft.md`, `docs/engine/research/prior-art-and-licensing.md` |
| `TRNGHALL.TXT` | the Training Hall (where the generated characters are tested live) | `docs/training-hall-architecture.md` |

Not listed (no PoR-to-FRUA relevance found): `ANIMATED`, `ANIMMISS`, `ANIMPATT`, `ANIMTITL`,
`DRAW18`, `DRAW23`, `FRM_DESC`, `HELPME`, `HISTORY`, `INITAGE`, `MEMOPT`, `MENUELIM`, `MONSTICN`,
`MONSTSUM`, `PCSPKR`, `TUNES`, `UAART`, `UAGIVENS`, `UAIMPORT`, `UAPALETT`, `UASOUND`, `UATFILES`,
`UA_INSTR`, `UA_PATCH`, `VLGICN`, `GEOGRIDS` (listed above), `CKITBYTE`. Some of these may matter later
(`MONSTICN` for monster art, `UAPALETT` for the palette), so read them before ruling them out.
