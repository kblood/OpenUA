# Abnormal-shot owner (T9.9): which record each abnormal-NN file belongs to

Status: HYPOTHESIS. `playable: false`. Nothing here is a game rule, a conversion, or a runtime result of this session (no emulator was run and no key was sent).
Date: 2026-11-21. Tool: [`tools/por_abnormal_shot_owner.py`](../tools/por_abnormal_shot_owner.py). Test: `tests/test_por_abnormal_shot_owner.py` (23 tests: synthetic run trees with real PNG frames and set mtimes, the refusals, and three real-data tests that read `data/work/por-text` and skip when the folders are absent). Output (git-ignored): `data/work/por-abnormal-shot-owner/por_abnormal_shot_owner.{json,md}`.

## Question

The T9.8 note (`docs/por-event-t97-check.md`, Result 2) reads the `shots/abnormal-01*.png` files of `ev-t97` as the key-try shots of record 1 (plane-2 143). Records 1 and 3 both failed as abnormal-stuck. Which record do those files belong to, and which record does each abnormal episode of the other six runs belong to?

## Answer for ev-t97

**The abnormal-01 files belong to record 3 (cell (0,0), plane-2 140), not to record 1 (cell (3,10), plane-2 143).** The T9.8 attribution to record 1 is wrong. The name `abnormal-01` is not a record index, and the probe's counter gave both failed chains the number 1.

The evidence, in order of strength:

1. **Bytes.** `shots/abnormal-01.png` and all six `shots/abnormal-01-after-{f1,e1,f2,e2,f3,e3}.png` files are byte-identical to `shots/cell003-after.png` (SHA-256 begins `1f8f5428`). They are not identical to record 1's start shot `shots/cell001-after.png` (begins `d2806b13`). The chain writes the head file from the same bytes it saved as its start shot, so a head file with record 3's start bytes was written by record 3's chain. No other record of the run starts on those bytes.
2. **Mtimes.** `cell003-after.png` was written 1.0 ms before `abnormal-01.png`, and the six key-try files follow at intervals of about 3 to 4 s. Record 1's chain ran between its own start shot (about 3.9 s into the run) and record 2's before shot (about 35.3 s). Any file it wrote under these names was overwritten by record 3's chain, which ran later.
3. **The keys changed nothing that survives.** All seven frames (the head and the six key tries) are the same frame (`c5f041e2b26f6b82`) and the same as record 3's own start frame. The six key tries left the screen as it was. So the surviving files do not show "the keys advanced 'YOU HAVE ALERTED THE GUARDS.' to a treasure award". They show record 3's own screen, unchanged by the keys.
4. **What the evidence does not decide.** Record 1's own key tries are not on disk: its files were overwritten. The evidence does not show what record 1's keys did to the 143 screen. The award screen is record 3's start screen; whether it is a follow-up of record 1 is not established. The text of the award is T9.8's reading (the tool here reads no text; it classifies the bar, the pane and the red rope). The screen classifier calls both record 1's start and the award screen `message (press-prompt)`, so it cannot separate them.

## Why the names mislead: the probe's rules

From `tools/por_explore.py` and `tools/por_event_probe.py`:

- **The number.** `Explorer.recover` names its files `abnormal-NN` with `NN = Explorer.recoveries + 1`. `Explorer` is created once per run, so the counter is per run, not per record. It is advanced only when a chain succeeds (`self.recoveries += 1` at the end of a successful recover). A failed chain (`abnormal-stuck`) raises before that, so the next chain writes the same names. Every failed chain in these runs reports `recovery.n = 1`. In the records, `recovery.n` is the number, and it is not the record index.
- **Overwrite.** The chain writes `abnormal-NN.png` first, then one `abnormal-NN-after-LABEL.png` per key try. A later chain with the same number overwrites those names. A failed chain keeps no per-key digest in `events.json`, so the overwrite cannot be seen in the record.
- **The start shot.** `_cell` in `por_event_probe.py` starts the chain on the after-keys shot when the keys were pressed and the screen was still abnormal, else on the AFTER shot when it was abnormal, else on the BEFORE shot. The tool follows that order (`chain_start`).
- **The classifier's attribution.** `tools/por_observed_screen_class.py` (`run_shots`) assigns every `abnormal-*.png` that `events.json` does not name to the FIRST abnormal record of the run, by name. For `ev-t97` that is record 1. This is the source of the T9.8 attribution. Within the seven runs below, the attribution gives the wrong record in `ev-t97` and `ev-t228q`. It changes the plane-2 value only in `ev-t97` (143 instead of 140); in `ev-t228q` both records are plane-2 129.

## The method (what the tool does)

For each run it reads `events.json` and the `shots/` folder, and works out for each abnormal file its owner by these rules, in this order:

1. **Byte identity.** `abnormal-NN.png` is compared with the start shot of each chain with number NN. If exactly one candidate has the same bytes, the method is `byte-identical-start`.
2. **Identical starts.** If several candidates share the bytes, byte identity cannot separate them. The method is `identical-start-bytes-shared: mtime order decides`, and the owner is the candidate whose start shot was written last before the file.
3. **No byte match.** The owner is the latest start before the file, with the method `no-byte-match: mtime order only (unconfirmed)`.
4. **Key files.** `abnormal-NN-after-LABEL.png` belongs to the latest chain that pressed LABEL and started before the file. A recorded per-key digest is checked where one exists (successful chains only).

The tool also gives the mtime timeline, the frames of each episode (before the keys, then after each key try) with a SHA-256 prefix, the frame's classifier reading and a red-rope pixel count, and the classifier's own attribution for comparison.

## Results per run

Seven runs. Owner = the record the file is attributed to. "Overwritten" = the episode's key-try names exist on disk but belong to a later record.

| run | records | chains (record: outcome, NN) | abnormal files | owner of abnormal-NN.png | method | episodes with overwritten key frames | classifier attribution (record) | files the attribution gets wrong |
| --- | ---: | --- | ---: | --- | --- | --- | --- | ---: |
| ev-t97 | 3 | 1 failed NN 1; 3 failed NN 1 | 7 | record 3 | byte-identical start (bytes of record 3 only) | record 1 | record 1 | 7 |
| ev-t227 | 8 | none (records 2 to 8 are approach-readback failures) | 0 | none | none | none | none | 0 |
| ev-t228p | 4 | 1 failed NN 1 (after-keys start, always mode) | 7 | record 1 | byte-identical start | none | record 1 | 0 |
| ev-t228q | 3 | 1, 2 and 3 failed NN 1 (all after-keys start) | 7 | record 3 | identical start bytes shared by records 1 and 3; mtime decides | records 1 and 2 | record 1 | 7 |
| ev-t227b | 4 | 4 recovered NN 1 (`f1`, encounter-flee) | 2 | record 4 | byte-identical start | none | record 4 | 0 |
| ev-t316 | 8 | 6 failed NN 1 (`f1` restored the menu; the chain then raised "the recovery moved the player from (4,8) to (12,7)") | 2 | record 6 | byte-identical start | none | record 6 | 0 |
| ev-t318 | 11 | 3 failed NN 1 (after-keys start, always mode) | 7 | record 3 | byte-identical start | none | record 3 | 0 |

Notes on the table:

- **ev-t228q, records 1 and 3.** Their start shots are byte-identical (`eae2350d0e73`), and record 2's is different (`17daf914d340`). The head file has the same bytes as records 1 and 3, so the bytes do not separate them. The owner is record 3 because record 3's start shot (`cell003-after-keys.png`) is the last one written before `abnormal-01.png`, by about 1 ms, and record 2's start is about 40 s earlier. This is a timing inference at millisecond resolution, labelled as such (`identical-start-bytes-shared`), not a byte match.
- **ev-t227b, ev-t316.** Each has one chain with one or two frames in the names; the head file is byte-identical to the chain's start (`d5c66d50…` and `c84dbb61…`). ev-t227b's recorded `f1` digest also matches the disk (the successful chain keeps one).
- **ev-t318 and ev-t228p.** A single chain each. Their start is the after-keys shot, and the head matches it byte for byte.
- **ev-t227.** No abnormal file at all. Its records 2 to 8 fail as `approach-readback`, which is a different failure, not an abnormal screen.

## Frames per episode

Digest = first 16 hex digits of SHA-256 of the file (`frame` digests in the JSON are of the decoded 320x200 frame). "same as start" compares the decoded frame with the episode's own before-keys frame. "not this record" = the file on disk belongs to a later record.

### ev-t97 record 1 (cell (3,10), plane-2 143, failed, NN 1)

Only the before-keys row is this record's own file. Its key-try files were overwritten by record 3's chain.

| frame | file | owner | digest | same as start | classifier reading |
| --- | --- | --- | --- | --- | --- |
| before-keys | shots/cell001-after.png | record 1 | 945acac4894908bc | - | message (press-prompt); bar PRESS; message ink 0.0502; red top rope 444 px |
| f1 | shots/abnormal-01-after-f1.png | record 3 (not this record) | c5f041e2b26f6b82 | no | message (press-prompt); bar PRESS; message ink 0.0; red top rope 456 px |
| e1 | shots/abnormal-01-after-e1.png | record 3 (not this record) | c5f041e2b26f6b82 | no | message (press-prompt); bar PRESS; message ink 0.0; red top rope 456 px |
| f2 | shots/abnormal-01-after-f2.png | record 3 (not this record) | c5f041e2b26f6b82 | no | message (press-prompt); bar PRESS; message ink 0.0; red top rope 456 px |
| e2 | shots/abnormal-01-after-e2.png | record 3 (not this record) | c5f041e2b26f6b82 | no | message (press-prompt); bar PRESS; message ink 0.0; red top rope 456 px |
| f3 | shots/abnormal-01-after-f3.png | record 3 (not this record) | c5f041e2b26f6b82 | no | message (press-prompt); bar PRESS; message ink 0.0; red top rope 456 px |
| e3 | shots/abnormal-01-after-e3.png | record 3 (not this record) | c5f041e2b26f6b82 | no | message (press-prompt); bar PRESS; message ink 0.0; red top rope 456 px |

### ev-t97 record 3 (cell (0,0), plane-2 140, failed, NN 1)

| frame | file | owner | digest | same as start | classifier reading |
| --- | --- | --- | --- | --- | --- |
| before-keys | shots/cell003-after.png | record 3 | c5f041e2b26f6b82 | - | message (press-prompt); bar PRESS; message ink 0.0; red top rope 456 px |
| f1 | shots/abnormal-01-after-f1.png | record 3 | c5f041e2b26f6b82 | yes | message (press-prompt); bar PRESS; message ink 0.0; red top rope 456 px |
| e1 | shots/abnormal-01-after-e1.png | record 3 | c5f041e2b26f6b82 | yes | message (press-prompt); bar PRESS; message ink 0.0; red top rope 456 px |
| f2 | shots/abnormal-01-after-f2.png | record 3 | c5f041e2b26f6b82 | yes | message (press-prompt); bar PRESS; message ink 0.0; red top rope 456 px |
| e2 | shots/abnormal-01-after-e2.png | record 3 | c5f041e2b26f6b82 | yes | message (press-prompt); bar PRESS; message ink 0.0; red top rope 456 px |
| f3 | shots/abnormal-01-after-f3.png | record 3 | c5f041e2b26f6b82 | yes | message (press-prompt); bar PRESS; message ink 0.0; red top rope 456 px |
| e3 | shots/abnormal-01-after-e3.png | record 3 | c5f041e2b26f6b82 | yes | message (press-prompt); bar PRESS; message ink 0.0; red top rope 456 px |

### ev-t228p record 1 (cell (11,0), plane-2 129, failed, NN 1, always mode)

| frame | file | owner | digest | same as start | classifier reading |
| --- | --- | --- | --- | --- | --- |
| before-keys | shots/cell001-after-keys.png | record 1 | 51a096a38661dce4 | - | combat (grey-no-known-bar); bar unknown; message ink 0.9508; red top rope 444 px |
| f1 | shots/abnormal-01-after-f1.png | record 1 | f2f976f30601f000 | no | combat (grey-battlefield-move-bar); bar MOVE; message ink 0.9222; red top rope 444 px |
| e1 | shots/abnormal-01-after-e1.png | record 1 | f2f976f30601f000 | no | combat (grey-battlefield-move-bar); bar MOVE; message ink 0.9222; red top rope 444 px |
| f2 | shots/abnormal-01-after-f2.png | record 1 | f2f976f30601f000 | no | combat (grey-battlefield-move-bar); bar MOVE; message ink 0.9222; red top rope 444 px |
| e2 | shots/abnormal-01-after-e2.png | record 1 | f2f976f30601f000 | no | combat (grey-battlefield-move-bar); bar MOVE; message ink 0.9222; red top rope 444 px |
| f3 | shots/abnormal-01-after-f3.png | record 1 | f2f976f30601f000 | no | combat (grey-battlefield-move-bar); bar MOVE; message ink 0.9222; red top rope 444 px |
| e3 | shots/abnormal-01-after-e3.png | record 1 | f2f976f30601f000 | no | combat (grey-battlefield-move-bar); bar MOVE; message ink 0.9222; red top rope 444 px |

### ev-t228q records 1, 2 and 3 (cell (11,0), plane-2 129, failed, NN 1, always mode)

Records 1, 2 and 3 each have a before-keys frame. Their key-try files are the same bytes and belong to record 3.

| record | frame | file | owner | digest | same as start | classifier reading |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | before-keys | shots/cell001-after-keys.png | record 1 | 51a096a38661dce4 | - | combat (grey-no-known-bar); bar unknown; message ink 0.9508; red top rope 444 px |
| 1 | f1 to e3 (six files) | shots/abnormal-01-after-{f1..e3}.png | record 3 (not this record) | f2f976f30601f000 | no | combat (grey-battlefield-move-bar); bar MOVE; message ink 0.9222; red top rope 444 px |
| 2 | before-keys | shots/cell002-after-keys.png | record 2 | c3835fb0cf51effc | - | combat (grey-no-known-bar); bar unknown; message ink 0.9508; red top rope 444 px |
| 2 | f1 to e3 (six files) | shots/abnormal-01-after-{f1..e3}.png | record 3 (not this record) | f2f976f30601f000 | no | as above |
| 3 | before-keys | shots/cell003-after-keys.png | record 3 | 51a096a38661dce4 | - | combat (grey-no-known-bar); bar unknown; message ink 0.9508; red top rope 444 px |
| 3 | f1 to e3 (six files) | shots/abnormal-01-after-{f1..e3}.png | record 3 | f2f976f30601f000 | no | combat (grey-battlefield-move-bar); bar MOVE; message ink 0.9222; red top rope 444 px |

### ev-t227b record 4 (cell (14,1), plane-2 128, recovered by f1, NN 1)

| frame | file | owner | digest | same as start | classifier reading |
| --- | --- | --- | --- | --- | --- |
| before-keys | shots/cell004-after-keys.png | record 4 | 9b7d173ad4e8b6da | - | menu (encounter-command-bar); bar CMD; message ink 0.0651; red top rope 444 px |
| f1 | shots/abnormal-01-after-f1.png | record 4 | 4949c82dd0e2c205 | no | message (text-in-pane); bar AREA; message ink 0.0312; red top rope 444 px |

### ev-t316 record 6 (cell (4,8), plane-2 130, failed, NN 1, always mode)

| frame | file | owner | digest | same as start | classifier reading |
| --- | --- | --- | --- | --- | --- |
| before-keys | shots/cell006-after-keys.png | record 6 | 62690decc79c9b67 | - | other (unknown-bar); bar unknown; message ink 0.0686; red top rope 444 px |
| f1 | shots/abnormal-01-after-f1.png | record 6 | c0067a9be5d73766 | no | message (text-in-pane); bar AREA; message ink 0.0473; red top rope 444 px |

### ev-t318 record 3 (cell (14,8), plane-2 134, failed, NN 1, always mode)

| frame | file | owner | digest | same as start | classifier reading |
| --- | --- | --- | --- | --- | --- |
| before-keys | shots/cell003-after-keys.png | record 3 | 9fa8b0c7faa75a3e | - | other (unknown-bar); bar unknown; message ink 0.071; red top rope 444 px |
| f1 to e3 (six files) | shots/abnormal-01-after-{f1..e3}.png | record 3 | 9fa8b0c7faa75a3e | yes | other (unknown-bar); bar unknown; message ink 0.071; red top rope 444 px |

## Mtime order: ev-t97

Milliseconds after the first written file of the run (the tool's timeline; the cell shots are included).

| ms | file | owner or record |
| ---: | --- | --- |
| 0.0 | shots/cell001-before.png | record 1 |
| 3892.9 | shots/cell001-after.png | record 1 |
| 35286.5 | shots/cell002-before.png | record 2 |
| 39148.1 | shots/cell002-after.png | record 2 |
| 48918.2 | shots/cell003-before.png | record 3 |
| 52747.6 | shots/cell003-after.png | record 3 |
| 52748.6 | shots/abnormal-01.png | record 3 |
| 55833.9 | shots/abnormal-01-after-f1.png | record 3 |
| 59964.1 | shots/abnormal-01-after-e1.png | record 3 |
| 63137.3 | shots/abnormal-01-after-f2.png | record 3 |
| 67286.6 | shots/abnormal-01-after-e2.png | record 3 |
| 70386.1 | shots/abnormal-01-after-f3.png | record 3 |
| 74490.0 | shots/abnormal-01-after-e3.png | record 3 |

Record 1's chain would have written the same seven names between 3.9 s and 35.3 s. No file of that write survives: every name carries a later write from record 3.

## Limits

- **Mtimes.** The ordering uses file mtimes. The sequence fits the probe's own timing (1 ms between a start shot and its head file, 3 to 4 s between key tries), so the folder looks like it was not copied after the run. If it had been copied, the times would be copy times and the timing evidence would fail. The byte evidence does not depend on mtimes, except for the ev-t228q tie.
- **Bytes.** A digest match says the file holds the same bytes as a start shot. It does not say which key produced the screen.
- **Scope.** Seven runs of one layout, read from `events.json` and the PNGs. `ev-reload1`, `ev-reload2`, `ev-geo2-9` and `ev-oos-ceiling` are not analysed here. The T9.8 counts of "24 files of one frame" include files from those runs and are not re-checked here.
- **Classifier.** The class names and the one-line readings are the shared classifier's (`por_observed_screen_class.classify_frame`), with its bar references and thresholds. The reading "message (press-prompt)" for both record 1's start and the award frame is the classifier's and does not separate them. This tool reads no text.
- **Not verified.** I did not look at the PNG files by eye in this session. I did not run the emulator, send keys, or re-run any probe. The award text is T9.8's reading.
- **Effect on T9.8.** T9.8's claim that the abnormal-01 key-try frames belong to record 1 (plane-2 143) is superseded: they belong to record 3 (plane-2 140). T9.8's other results (the picture for 143, the full-screen class on one frame, the text walk) are not re-checked here and are not changed by this note. This note does not edit T9.8.

## Reproduce

```
python tools/por_abnormal_shot_owner.py --out data/work/por-abnormal-shot-owner
python -m pytest tests/test_por_abnormal_shot_owner.py -q --no-header -p no:cacheprovider
```

The run folders are read only; the output is under `data/` (git-ignored), and it holds frame digests and classifier readings, not the frames.
