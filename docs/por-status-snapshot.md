# Pool of Radiance status snapshot (tool note)

Status: TOOL NOTE (read-only status snapshot; records no new result). `playable: false`.

`tools/por_status_snapshot.py` gives one summary of the working tree, so that a
loop tick does not have to re-read the plan, the logs and the output folders by
hand. It reads files and the process list. It runs no other tool, starts no
emulator and judges no result.

## Use

```sh
python tools/por_status_snapshot.py --out data/work/por-status-snapshot
```

`--out` must be a folder under the repository's `data/` folder. The tool writes
exactly two files there, `por-status-snapshot.md` and `por-status-snapshot.json`.
The JSON carries `"playable": false`, and so does the Markdown. Every path in both
files is relative to the repository root; none is absolute.

Tests: `tests/test_por_status_snapshot.py` (synthetic temp trees for each section,
plus a real-tree read-only smoke test that skips when `data/work` is absent).

## What it reads

1. **Tier A results.** Under each `data/work/por-*/` folder, every `.json`, `.md`
   or `.txt` file with a Tier A verdict: a JSON key `tier_a`, or a line
   `tier-a: VERDICT` in text. Each result is attributed in this order:
   - **by key**: a top-level JSON `tool` key (a `tools/*.py` path or stem) or
     `schema` key (`openua.por-x-y` names `tools/por_x_y.py`), when it names a
     tool file that exists;
   - **by file name**: the `tools/por_*.py` module whose source names the file and
     mentions tier-a. If more than one matches, the file's own text narrows the
     list; if that still leaves several, the row says `ambiguous` and names them.
     It does not pick one;
   - otherwise `unattributed`.

   A file under `data/work/por-handoff/**/observed/`, `**/source/` or `**/design/`
   is a copy made by a handoff pack. It is counted as `copies`, not as a result
   file, and is not attributed. The section 1 header gives the counts per class:
   by key, by file name, copies, ambiguous, unattributed.
2. **Full-suite logs.** `data/work/full-suite-*.txt`: the last line with pytest
   counts, and the file mtime. The latest log is the one with the newest mtime.
3. **Plan.** `docs/por-conversion-plan.md`: the latest dated progress-log entry
   (a line starting `- **YYYY-MM-DD`), and the task lines (starting `- T`) tagged
   `DONE`, `H`, `BLOCKED` or `STARTED` in their first 40 characters. These are
   line counts; an id can appear on more than one line.
4. **Notes and evidence.** `docs/por-*.md`: the files containing the wording
   `not run` or `NOT run`. Also the label counts of the table in
   `docs/por-evidence-status.md`, with its stated row count.
5. **Processes and overlay.** Running processes whose image name starts with
   `dosbox-x` (`tasklist` on Windows, `ps` elsewhere; reported as unavailable when
   the command is missing). And whether `data/work/dosbox-x/overlay/POOLRAD` is
   empty.

## What it does not do

- It makes no mtime-versus-evidence staleness comparison. Section 4 uses the
  wording rule only.
- It does not judge a verdict, a gate or a label. It counts what the files say.
- It does not write the plan, the overview or the index. Those are edited by hand.

## Status

Tool and synthetic tests only. The real-tree run is a read of the local working
tree; its output is git-ignored under `data/`.
