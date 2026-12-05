# G-ART / G-ECL round Q: T-Q14 decision log (U1-U7)

Status: DECISIONS RECORDED, nothing executed. `playable: false`. Written 2026-11-30 (Monday, about 18:50 local).
The user delegated U1-U7 to the orchestrator's model ("the rest you can have Opus decide for you"); this file
records those decisions. Source of the items: `docs/gfx-plan-q2.md` section 5. O1 is an orchestrator item and is
not decided here.

Labels: OBSERVED = checked on disk in this session (command named); HYPOTHESIS = not settled or inferred.

Hard limits honoured while writing this: nothing deleted, moved, staged, committed or pushed; `.gitignore`,
`.claude/settings.json` and `save/` not edited; no DOSBox-X window, DOS run or install; `G:\` not touched; no
edit to `src/`, `tools/` or `tests/`. Items whose execution is destructive or outward-facing are marked
**NEEDS USER GO-AHEAD** with the exact command; nobody runs them until the user says so.

## 0. State checked before deciding (OBSERVED)

- `git status --short`: branch `main`; ` M docs/por-conversion-plan.md`; untracked `.claude/settings.json`,
  `save/`, the round-Q docs `docs/gfx-plan-q*.md` / `docs/gfx-q*.md`, and the `tools/gfx_q*.py` /
  `tests/test_gfx_q*.py` files. No `docs/gfx-q12*`, `gfx-q13*` or `gfx-q14*` existed before this file (`ls`).
- `git remote -v`: `origin` = `kblood/OpenUA`, `upstream` = `slaapliedje/OpenUA` (read-only use so far).
- `save/`: `1.sav` 264,422 B, `2.sav` 264,402 B, `3.sav` 272,484 B, all 2026-11-19 (`ls -la`). `git check-ignore`
  matches neither `save/1.sav` nor `.claude/settings.json` (exit 1). `.gitignore` ignores `/data/*` and
  `.claude/settings.local.json`; it has no `save` rule.
- `.claude/settings.json` (315 B, 2026-11-17): a `permissions.allow` list only: `python tools/por_:*`,
  `python -m pytest tests/test_por_:*`, one named pytest, `git status/diff/log/check-ignore`. No secrets.
  `.claude/settings.local.json` does not exist; `.claude/skills/` is tracked (last commit 5bd25ce0).
- `data/work/`: 96 `frua-dos-backup-*` entries (the T-Q11 census counted 95; the new one is
  `frua-dos-backup-QD4`). The 13 un-cited restore points T-Q11 lists and `frua-dos-backup-T14h` are all present.
  The four `tmp*` folders are present. `dosbox-x/dosbox-x.pdb` 93,024,256 B. `openua-build` 85 M (`du -sh`).
- `data/work/gfx-q2/`: `t-q2 t-q4 t-q5 t-q6 t-q7 t-q9`. T-Q9 packages: `area3-nopatch`, `area3-patched`,
  `area8-nopatch`, `area8-patched`, each with `install.ps1` / `restore.ps1` taking a mandatory `-Target`.
- Q-D4 is INCONCLUSIVE at a copy-protection codeword prompt (`docs/gfx-q-d4-run.md`). No later DOS run has a
  doc or shots folder (`ls data/work/frua-dos-shots/Q*` lists only `QD4`), so **Q-D1 and Q-D2 have not run**.
  No codeword was typed, guessed or looked up for this log.

## U1. G-ECL E5: integrate with upstream, or keep the FRUA conversion as the main path

- **Decision: DECIDED - keep the PoR -> FRUA conversion as the main path for now; defer E5 until E2-E4 have
  results.** Keep the `upstream` remote read-only (fetch, `git show`); no merge, rebase, subtree or patch set.
- **Reason.** E5 is defined as the decision point after E2-E4 (`docs/por-conversion-plan.md` lines 579-582,
  OBSERVED by grep), and the plan puts E5 in wave 4 after E3 (line 830, OBSERVED). Only E0/E1 have results: E1 is
  NOT MET under the block unit (U7 below) and branches are unchecked (`docs/gfx-q10-ecl-e1-verdict.md`,
  OBSERVED). E2 has a start on disk (`tests/ecl_por_host.c`, `docs/ecl-por-e1-e2.md`, OBSERVED) but no recorded
  host-op inventory, and E3/E4 (host handlers, PoR monster/item/rules/art readers) have nothing on disk that I
  found. Upstream lacks PoR rules, monsters, items, door states 2/3 and ECL semantics (T14.2, plan lines 557-559,
  OBSERVED in the doc; the upstream claim itself is HYPOTHESIS from commit titles and headers). The fork is 184
  commits behind and 119 ahead of upstream as of 2026-11-26 (plan line 538, OBSERVED in the doc), so any merge is
  large and outward-facing. Deciding the integration now would be deciding without the evidence E2-E4 exist to
  produce; the FRUA conversion is what has DOS screens today.
- **Reversible:** yes. Nothing changes in git; E5 can be reopened when E2-E4 report.
- **What it changes:** nothing on disk. Wave plans keep E2-E4 as static work in scratch copies of upstream files;
  E5 is re-asked after E3. Any future merge/rebase/subtree/push is outward-facing and needs the user.

## U2. Untracked `save/` and `.claude/settings.json`

- **Decision (two parts):**
  1. `save/`: **never commit; add a `/save/` ignore rule.** NEEDS USER GO-AHEAD (edits `.gitignore`, then a
     commit).
  2. `.claude/settings.json`: **do not commit it; make it a local file.** NEEDS USER GO-AHEAD (renames a file
     under `.claude/`).
- **Reason (`save/`).** The three files are DOSBox-X save states holding game memory (`docs/gfx-q11-hygiene.md`
  section 4: header keys `DOSBox-X_Version`, `Machine_Type`; OBSERVED there). Game memory is copyrighted data and
  falls under the same rule as `data/` (CLAUDE.md: never commit original assets). They are also the user's own
  states (`docs/dosbox-x-savestates.md`, "The first three states are not lost"), so moving them could break the
  user's DOSBox-X slot path (HYPOTHESIS: the cause is the launch working directory, unverified there). Ignoring
  is the smallest change that protects them from an accidental `git add -A` and leaves the files where they are.
- **Reason (`.claude/settings.json`).** It is a personal permission allowlist (OBSERVED). `Bash(python
  tools/por_:*)` also allows `tools/por_frua_dos.py start/stop`, which launches DOSBox-X windows, so committing it
  would share a broad, non-read-only allowance with every clone. `.gitignore` already ignores
  `.claude/settings.local.json` (OBSERVED), which is the intended place for per-user permissions; Claude Code reads
  both files, so behaviour on this PC is unchanged (HYPOTHESIS based on Claude Code's documented settings layering,
  not tested here).
- **Reversible:** yes. An ignore rule can be removed; the rename is undone by renaming the file back.
- **What it changes:** `save/` disappears from `git status`; the settings allowlist keeps working from the local
  file and disappears from `git status`.
- **Commands (not run):**

```powershell
# U2-a: ignore save/ (then commit .gitignore only when the user asks)
Add-Content -LiteralPath C:\Modding\OpenUA\.gitignore -Value "`n# DOSBox-X save states written to the repo root (game memory). Never committed.`n/save/"
git -C C:\Modding\OpenUA check-ignore -v save/1.sav     # expect a match on /save/
# U2-b: make the permission list local (no file content changes)
Rename-Item -LiteralPath C:\Modding\OpenUA\.claude\settings.json -NewName settings.local.json
git -C C:\Modding\OpenUA status --short .claude          # expect nothing listed
```

## U3. Pruning `frua-dos-backup-*`, `data/work/tmp*` and large regenerable folders

- **Decision: prune only the clearly dead items; keep every cited backup, all evidence, and the large cited
  folders.** Recommendation list below; **every deletion is NEEDS USER GO-AHEAD**, and none is run by an agent.
- **Reason.** All of `data/work` is about 1.2 GiB (T-Q11 section 2, MEAS there), so space is not pressing, and
  most bytes are evidence that cannot be regenerated without DOS runs (`por-text`, `frua-dos-shots`,
  `por-route-live`). The items with no citation, no evidence value and no writer are small (13 restore points
  1.20 MiB + 4 `tmp*` about 0.17 MiB, T-Q11 sections 3 and 5) and only clutter the backup namespace that the
  restore checks rely on. The one large non-evidence file is `dosbox-x/dosbox-x.pdb` (93 MB, OBSERVED): debug
  symbols for a third-party binary, used by no tool (T-Q11 section 7). T-Q11 warns the census was a moving target,
  so the census must be re-run immediately before any deletion and the list re-checked against it.
- **Recommendation list:**

| # | Item | Recommendation | Basis |
|---|---|---|---|
| 1 | `data/work/tmpiv4fp601`, `tmppbucc_m6`, `tmprnqo2z8f`, `tmpscuh6m3s` | delete | un-cited, no repo writer, test-like leftovers from 2026-11-21 (T-Q11 s.3; present, OBSERVED) |
| 2 | 13 restore points `frua-dos-backup-{T14c-r2,T14c-r3,T14e-r2..r5,T14h-r2..r4,T14o-r2,T14o-r3,T15c-r2,T15c-r3}` | delete | named by no doc; their stage bases are kept (T-Q11 s.5; all present, OBSERVED) |
| 3 | `data/work/dosbox-x/dosbox-x.pdb` | delete | debug symbols, not evidence; re-obtainable with the DOSBox-X download (T-Q11 s.7) |
| 4 | `frua-dos-backup-T14h` (+ `.sha256`) | keep | un-cited stage base; cannot prove it is not the final verified backup (T-Q11 s.5) |
| 5 | `frua-dos-backup-QD4` and every cited backup | keep | QD4 is the restore point of the latest DOS run (`docs/gfx-q-d4-run.md`) |
| 6 | `openua-build` (85 M) | keep | regenerable only through the WSL `make NOEMBED=1` build; cheap to keep, cited as a run record |
| 7 | `gfx-a4-var`, `gfx-a3-variants` | keep | cited by the plan and gfx docs (T-Q11 s.7) |
| 8 | weak candidates (`por-openua-areatest-20261117b`, `por-regress`, orphan build logs) | keep for now | T-Q11 s.8 item 5 says a tool may write them that the scan missed |
| 9 | `frua-dos-shots`, `por-text`, `frua-dos`, saves/state folders | keep | unique evidence or live work copy (plan rule) |

- **Reversible:** NO for rows 1-3 (deletion; `.pdb` only by re-downloading DOSBox-X). Keeping is reversible.
- **What it changes:** about 94 MiB freed (rows 1-3); fewer un-cited `-rN` names. No doc citation breaks (rows
  1-3 are cited by no doc per T-Q11; re-check with the census below).
- **Commands (not run; preconditions: no DOSBox-X process, no DOS agent active, census re-run first):**

```powershell
Get-Process dosbox-x -ErrorAction SilentlyContinue        # must return nothing
python C:\Modding\OpenUA\tools\gfx_q11_hygiene.py --markdown > $env:TEMP\q11-recheck.md   # re-check rows 1-3 are still prune-candidates
$w = 'C:\Modding\OpenUA\data\work'
Remove-Item -LiteralPath "$w\tmpiv4fp601","$w\tmppbucc_m6","$w\tmprnqo2z8f","$w\tmpscuh6m3s" -Recurse -Force -Confirm:$false
'T14c-r2','T14c-r3','T14e-r2','T14e-r3','T14e-r4','T14e-r5','T14h-r2','T14h-r3','T14h-r4','T14o-r2','T14o-r3','T15c-r2','T15c-r3' |
  ForEach-Object { Remove-Item -LiteralPath "$w\frua-dos-backup-$_" -Recurse -Force -Confirm:$false }
Remove-Item -LiteralPath "$w\dosbox-x\dosbox-x.pdb" -Force -Confirm:$false
```

## U4. Title / packaging changes into a real install

- **Decision: DECIDED - no install into any real install in this round.** The T-Q9 packages stay on the copy
  under `data/work/gfx-q2/t-q9/copy/`. A later install is **NEEDS USER GO-AHEAD**, run by the user, and only after
  the three gates below.
- **Reason.** Three things are unproven (all OBSERVED in `docs/gfx-q9-root-pack.md` section 6): the PowerShell
  `install.ps1` / `restore.ps1` have only been parse-checked, never executed on any folder; the PoR title in root
  `DISK1\TITLE.TLB` has never been seen in DOS (HYPOTHESIS that DOS reads it from the root); and U5 (which DUNGCOM)
  is open, so there is no default package. A root install also changes every module played from that install,
  not just the PoR design (root files are shared; HYPOTHESIS from the root-vs-design rule in T-Q4/T-Q5). And the
  game is currently stopped at a codeword prompt before any start view (`docs/gfx-q-d4-run.md`), so an installed
  package could not be verified in DOS without the user at the keyboard anyway.
- **Gates before any real install:** (1) `install.ps1` then `restore.ps1` executed once on a fresh copy under
  `data/work/gfx-q2/` with stock sha256 restored on both disks; (2) a DOS run on the work copy shows the PoR title
  and the area walls (after a person answers the codeword); (3) U5 confirmed by Q-D2.
- **Reversible:** yes (nothing is installed). An eventual install is reversible by `restore.ps1` (backup under
  `<Target>\OPENUA-GFX-Q9\backup`), but that script is itself untested (gate 1).
- **What it changes:** nothing now; T-Q9 output is "copy only".
- **Command for the eventual install (not run; user runs it; NEEDS USER GO-AHEAD; target is the user's choice,
  shown with the retail path the plan names as read-only):**

```powershell
& 'C:\Modding\OpenUA\data\work\gfx-q2\t-q9\pkg\area3-nopatch\install.ps1' -Target 'G:\Games\Unlimited Adventures'
# undo:
& 'C:\Modding\OpenUA\data\work\gfx-q2\t-q9\pkg\area3-nopatch\restore.ps1' -Target 'G:\Games\Unlimited Adventures'
```

## U5. Does the DOS package patch the root DUNGCOM palette?

- **Decision: DECIDED (provisional) - default to `nopatch` (stock root DUNGCOM, sha `d3b1eaa7`); confirm with
  Q-D2's "orc + stock root" screen before it becomes final.** If Q-D2 shows the orc unreadable or wrongly coloured
  under the stock root, switch to `patched` and record why.
- **Reason.** T-Q4 measured that `CPIC1003.TLB` (the orc) has two 24x24 picture items and **no palette item**, and
  A4f observed that DOS ignores a design-local palette, so the orc's colours come from whatever root DUNGCOM is
  installed (`docs/gfx-q4-combat-sets.md` section 3, MEAS/OBSERVED there). A root patch therefore cannot be
  scoped to PoR: it recolours stock FRUA pictures for every module (the 644 px counted in P3, plan section 5). The
  stock-root prediction for the orc is a coherent earthy set (entry 179: 179,147,67; 194: 171,111,99; 252:
  71,119,11), while the patched roots give saturated EGA-like colours, and the doc found an unresolved discrepancy
  (R2-R4 orc recorded green, A4e root predicts red) that means the patch's effect is not understood (HYPOTHESIS).
  Default-to-stock is the choice that changes the fewest shared bytes. It stays provisional because the orc's
  on-screen colour under the stock root has not been observed (Q-D2 not run, OBSERVED by `ls`).
- **Reversible:** yes. Both variants are built (`area{3,8}-{nopatch,patched}`, OBSERVED); only the label of the
  default changes.
- **What it changes:** the planned default package is `nopatch`. Recording it in the T-Q9 manifest (`default:
  null` now) or in `gfx_build_module.json` is a later tool/config edit, not done here (out of this task's scope).
  Q-D2's orc step becomes the confirming test for this decision.

## U6. Drop PoR CBODY entries to fit FRUA's 100, and which?

- **Decision: DECIDED - drop none and ship none: keep the stock FRUA `CBODY.TLB`; PoR party icons are out of the
  package until a probe proves what a FRUA CBODY id means.**
- **Reason.** T-Q5 found that FRUA's "100 items" are 2 tables + 98 images (ids 0-48 and 128-176) against PoR's 128
  RLE blocks, and that the shape match is too weak to choose a mapping (IoU up to 0.61; 93 drop candidates; "no
  mapping proven") (`docs/gfx-q5-cbody.md` sections 2 and 5, MEAS/OBSERVED there). The engine opens the plain name
  `CBODY` with no per-id probe and no design-folder lookup (boot.c `jt56` / `l33ac` / `jt997`, OBSERVED in source
  by T-Q5), so any PoR CBODY must replace the root file and changes the party icons of every module in the install,
  the same shared-root problem as U5. Choosing 30 entries to drop with no proven id meaning would be guessing, and
  the party icons are player-character figures that FRUA already provides.
- **Reversible:** yes. The T-Q5 mapping (`data/work/gfx-q2/t-q5/mapping.csv`) and contact sheets stay; the
  question can reopen after the DOS probe recipe in T-Q5 has been run.
- **What it changes:** no CBODY build or probe is scheduled; T-Q9-style packages do not carry `CBODY.TLB`.

## U7. Which unit counts as an E1 "event"?

- **Decision: DECIDED - the E1 status is recorded under the block unit: NOT MET (3 ECL blocks < 5). The
  print-site count (30 exact matches) is recorded beside it as supporting evidence, not as the verdict.**
- **Reason.** The criterion says "pick 5 scripted events ... check the decoded text/branches" (copied in
  `docs/gfx-q10-ecl-e1-verdict.md`). A scripted event in a Gold Box module is a triggered script (an ECL block or
  its entry), and print sites inside one block are not independent tests: 23 of the 30 sites come from one block,
  ECL2#20 (OBSERVED in the verdict table). The earlier E1 note and T15.4 already used the block unit (verdict doc,
  "Unit of event"), and the criterion names branches, of which 0 were checked. Choosing the stricter unit avoids
  overclaiming and keeps the status consistent with existing bookkeeping; the 30-site result is real evidence
  that the decoder is right on text and stays in the record.
- **Reversible:** yes; it is a wording choice in the plan log.
- **What it changes:** T-Q12's plan-log wording: "E1 NOT MET (block unit: 3 of 5 blocks; branches 0); text decode
  exact at 30 print sites in those 3 blocks". To meet E1, observed text (or a branch decision) is needed in at
  least 2 more ECL blocks, which needs a DOS run with a person at the codeword prompt.

## Summary

| # | Decision | Mark |
|---|---|---|
| U1 | Keep FRUA conversion as main path; E5 deferred until E2-E4 report; upstream stays read-only | DECIDED |
| U2 | `save/` never committed, add `/save/` to `.gitignore`; `.claude/settings.json` not committed, renamed to `settings.local.json` | NEEDS USER GO-AHEAD |
| U3 | Delete only 4 `tmp*`, 13 un-cited restore points and `dosbox-x.pdb`; keep everything else | NEEDS USER GO-AHEAD |
| U4 | No real install this round; later install only after 3 gates, run by the user | DECIDED (install itself: NEEDS USER GO-AHEAD) |
| U5 | Default `nopatch` (stock root DUNGCOM), provisional until Q-D2's orc screen | DECIDED (provisional) |
| U6 | Drop none, ship none: stock FRUA CBODY stays until a probe proves the id meaning | DECIDED |
| U7 | E1 recorded NOT MET under the block unit; 30 print sites recorded as supporting evidence | DECIDED |

NEEDS USER GO-AHEAD: U2 (`.gitignore` edit + commit; settings rename), U3 (three deletions), U4 (any real
install, when its gates hold). Blocker unchanged and outside these decisions: every DOS step (Q-D1, Q-D2, Q-D4
rerun) waits on a person typing the rule-book codeword; no agent types, guesses or looks it up.

## Update 2026-12-02: U5 confirmed by Q-D2 (orchestrator)

Q-D2 (`docs/gfx-q-d2-run.md`) ran the orc with the stock root `DUNGCOM` (`d3b1eaa7`): the orc drew in the stock
colours (entries 179/194/252 within 2-3 levels of the stock column; zero pixels of the A4e or P3 columns; checked by
eye on `data\work\frua-dos-shots\Q-D2\39-E-orc-combat.png`: olive and tan, not red). **U5 is CONFIRMED: default
`nopatch`.** Limit: no patched root was run in DOS, so this shows the stock root works, not that a patch would fail.
The older R2-R4 "green orc" note stays unexplained (HYPOTHESIS).

## U8 (new, 2026-12-02): ship areas 1 and 4 full-size or cropped? (orchestrator, delegated by the user)

- **Evidence (MEAS):** Q-D5 / Q-D5b (`docs/gfx-q-d5b-run.md`): full >= cropped on all six views, by at most +0.90
  (scanned) / +0.90 (fixed); two views identical. Single screenshots against a synthetic survey render.
- **Evidence (OBSERVED):** the full-size area-2 master hangs inside the multi-area PORSLICE design but draws in a
  single-area design (Q-D4b), so full-size masters carry a slice-specific risk that is not yet explained (gfx-q3
  rank 1 or 2: PORSLICE budget).
- **Decision: DECIDED - keep areas 1 and 4 `cropped` in the shipped config** (`tools/gfx_build_module.json`
  unchanged). The gain is under one point; the risk is a hang. Revisit after the slice test with GEO028..033 removed
  (gfx-q3 rank 3) explains the PORSLICE hang. Reversible: one config field per area.

## Outcome 2026-12-05 (user go-ahead)

- **U2 done.** `/save/` added to `.gitignore` (`git check-ignore -v save/1.sav` matches `.gitignore:76`);
  `.claude/settings.json` renamed to `.claude/settings.local.json` (already ignored by Claude Code convention, not
  committed).
- **U3 done.** Re-checked citations first (ripgrep over the repo outside `data/`): the 13 listed restore points
  are named only in the T-Q11 census table and a synthetic test fixture. Deleted: the 4 `tmp*` folders, those 13
  restore points and `dosbox-x/dosbox-x.pdb`. Kept `frua-dos-backup-T14e-r6` (cited, `docs/gfx-a3c-area-sets.md:62`)
  and every other `-rN` backup. The stray repo-root file `dataworkfrua-dos-shotsQ-D1W-01-boot.png` (an agent's
  path with lost backslashes) was moved to `data\work\frua-dos-shots\Q-D1W\01-boot.png`, not deleted.
- **U4 deferred** until the multi-area slice hang is explained.
- **Standing rule from the user:** commit and push, `.gitignore`/settings hygiene and pruning of un-cited
  temporary items are routine and need no go-ahead.
