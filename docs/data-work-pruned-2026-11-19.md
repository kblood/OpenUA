# Pruned `data/work/` outputs (2026-11-19)

On 2026-11-19 the per-run scratch and probe outputs under `data/work/` were removed to free space (about 1.6 GB before, 175 MB after). They are git-ignored and were never committed, so the repo is unaffected.

Kept: `dosbox-x/` (the emulator copy in use), and `por-openua-areatest-20261117a` and `-b`, which `tests/test_areatest_modal_census.py` reads. Top-level files in `data/work/` were kept.

Many notes in `docs/` cite these folders by path. The findings in those notes stand as written. The raw files behind them are no longer on disk, so re-checking one means regenerating it with the tool named in the note.

## Removed folders

- `atari-runtime-bootstrap`
- `golden-gxjene13`
- `golden-qgtwff86`
- `hatari-package-check`
- `make-assume-old-smoke`
- `por-8x8d`
- `por-8x8d-archive-chain-probe`
- `por-8x8d-dos-sites-probe`
- `por-8x8d-entry-call-probe`
- `por-8x8d-loader-probe`
- `por-all-map-group`
- `por-area-evidence`
- `por-areatest-diag`
- `por-candidate-procs`
- `por-codewheel-probe`
- `por-door-caller-probe`
- `por-door-ds-entry-probe`
- `por-door-entry-route-census`
- `por-door-entry-route-census-0a087`
- `por-door-entry-route-census-final-20261118`
- `por-door-entry-route-census-review-20261118`
- `por-door-indirect-probe`
- `por-door-indirect-probe-ds-trace-20261117`
- `por-door-indirect-probe-ds-trace-20261117-final`
- `por-door-indirect-probe-relocation-20261117`
- `por-door-reader-branch-probe`
- `por-door-semantics`
- `por-ecl-1b-classifier-dump-probe`
- `por-ecl-21-dispatch-probe`
- `por-ecl-21-fixup-residue-probe`
- `por-ecl-21-operand-helper-dump-probe`
- `por-ecl-21-operand-helper-dump-probe-recheck`
- `por-ecl-21-scratch`
- `por-ecl-21-stub6-arg-scratch`
- `por-ecl-21-stub6-dump-probe`
- `por-ecl-21-stub7-dump-probe`
- `por-ecl-21-stub7-dump-probe-parent-check`
- `por-ecl-37-target-map`
- `por-ecl-base-probe`
- `por-ecl-census`
- `por-ecl-cfg-loadpieces-census`
- `por-ecl-cfg-probe`
- `por-ecl-chain-scratch`
- `por-ecl-codec-candidates`
- `por-ecl-codec-static`
- `por-ecl-descriptor-reference`
- `por-ecl-entry-origin-probe`
- `por-ecl-fixup-entry-probe`
- `por-ecl-fixup-probe`
- `por-ecl-golden`
- `por-ecl-handler-cursor`
- `por-ecl-length-xref`
- `por-ecl-loadpieces-operands-walldef-check`
- `por-ecl-menu-framing`
- `por-ecl-native-framing`
- `por-ecl-native-framing-review`
- `por-ecl-native-stream`
- `por-ecl-native-stream-census-20261118`
- `por-ecl-native-stream-review`
- `por-ecl-native-stream-review-final`
- `por-ecl-native-string-review-20261118`
- `por-ecl-opcode2d-probe`
- `por-ecl-strings`
- `por-ecl-stub6-key-arg-probe`
- `por-ecl-target-probe`
- `por-ecl-text-diagnostic`
- `por-ecl-validation`
- `por-ecl-vbase-scratch`
- `por-farcall-probe`
- `por-farcall-resolve`
- `por-flag2-candidate-20261118`
- `por-flag2-openua-runtime-20261118-o`
- `por-flag2-pipeline-check-20261118`
- `por-flag2-runtime-map-20261118-a`
- `por-gamelink-client-live-check`
- `por-gamelink-run`
- `por-geo-archive-selector-probe`
- `por-geo-archive-selector-review`
- `por-geo-archive-selector-scratch`
- `por-geo-buffer-fill-probe`
- `por-geo-buffer-fill-probe-final`
- `por-geo-buffer-fill-probe-final2`
- `por-geo-buffer-fill-probe-test`
- `por-geo-callee-identity-probe`
- `por-geo-capture-aid`
- `por-geo-copy-helper-probe`
- `por-geo-copy-helper-probe-review`
- `por-geo-descriptor-probe`
- `por-geo-farcall-census`
- `por-geo-farcall-census-20261118`
- `por-geo-farcall-census-final-a`
- `por-geo-farcall-census-final-b`
- `por-geo-farcall-dump-crosscheck`
- `por-geo-farcall-dump-crosscheck-20261118`
- `por-geo-farcall-dump-crosscheck-20261118-final-a`
- `por-geo-farcall-dump-crosscheck-20261118-final-b`
- `por-geo-loader-caller-frame-probe`
- `por-geo-loader-caller-frame-probe-final`
- `por-geo-loader-open-chain-probe`
- `por-geo-loader-open-chain-probe-review`
- `por-geo-loader-open-chain-probe-review-final`
- `por-geo-loader-open-probe-20261117`
- `por-geo-loader-open-probe-20261117-final`
- `por-geo-loader-open-probe-20261117b`
- `por-geo-loader-open-probe-20261117c`
- `por-geo-loader-open-probe-final`
- `por-geo-loader-open-probe-scratch`
- `por-geo-loader-output-probe`
- `por-geo-loader-output-probe-scratch`
- `por-geo-loader-target-probe`
- `por-geo-loader-target-probe-final2`
- `por-geo-loader-target-probe-final3`
- `por-geo-loader-target-probe-review`
- `por-geo-manifest`
- `por-geo-plane2-observe`
- `por-geo-plane2-observe-review`
- `por-geo-plane2-observe-review2`
- `por-geo-run`
- `por-geo-selector-format-probe`
- `por-geo-selector-formatter-inspection-20261118`
- `por-geo-selector-reference-probe`
- `por-geo-selector-reference-probe-final`
- `por-geo-selector-reference-probe-review`
- `por-geo-single-block-plan`
- `por-geo-smoke-plan`
- `por-geo-stub-farcall-argpush-frame`
- `por-geo-stub-farcall-argpush-frame-review`
- `por-geo-stub-farcall-argpush-shape`
- `por-geo-stub-farcall-argpush-shape-review`
- `por-geo-stub-farcall-census`
- `por-geo-stub-farcall-census-review`
- `por-geo2-b20-door-parity-20261118`
- `por-geosweep-isolated-20261118`
- `por-goal-continuation-20261117`
- `por-goal-recheck-20261117`
- `por-hatari-input-probe-deb`
- `por-hatari-input-probe-demo`
- `por-hatari-load-trace-20261117`
- `por-hatari-load-trace-review-20261117`
- `por-hatari-runtime-deps`
- `por-index-relation`
- `por-int3f-handler`
- `por-live-dump-identity`
- `por-live-memory-pid34644`
- `por-loadpieces-census`
- `por-loadpieces-handler`
- `por-loadpieces-trace`
- `por-map-axis-retail`
- `por-map-converter-20261118`
- `por-map-converter-20261118-reviewed`
- `por-map-gallery`
- `por-map-gallery-v2`
- `por-mapping-gate`
- `por-openua-areatest-20261117e`
- `por-openua-areatest-build-20261117`
- `por-openua-areatest-geosweep-run`
- `por-openua-party-autoplay-20261117`
- `por-openua-party-runtime-diag2-20261117`
- `por-openua-runtime-allmap-smoke-20261117`
- `por-overlay-group-map`
- `por-pdf-reader`
- `por-pipeline`
- `por-pipeline-ecl-candidates-20261118`
- `por-pipeline-flag2-candidate-review`
- `por-pipeline-flag2-default-review`
- `por-pipeline-retail-20261118`
- `por-plane3-field-layout-probe`
- `por-printed-maps`
- `por-proc-entry-anomalies`
- `por-proc-entry-anomalies-review-20261118`
- `por-proc-entry-model`
- `por-retail-validation`
- `por-runtime-capture-plan`
- `por-save-geo-candidate-check`
- `por-save-geo-join-plan`
- `por-save-geo-join-plan-review`
- `por-save-geo-join-runtime-20261118`
- `por-save-geo-payload-probe`
- `por-save-loader`
- `por-save-loader-trace`
- `por-save-record-callees`
- `por-save-state-probe`
- `por-stub-tail-byte`
- `por-stub-tail-byte-final-20261118`
- `por-stub-tail-byte-review-20261118`
- `por-stub-tail-scratch`
- `por-target-mask-probe`
- `por-wall-0111-bound-update-probe`
- `por-wall-0111-fill-callers-probe`
- `por-wall-0111-module-target-probe`
- `por-wall-0111-target-probe`
- `por-wall-32392-table-census`
- `por-wall-32392-trace-probe`
- `por-wall-callee-probe`
- `por-wall-candidates`
- `por-wall-far-target-probe`
- `por-wall-far-target-probe-followup`
- `por-wall-far-target-probe-followup-final`
- `por-wall-far-target-probe-reloc-final`
- `por-wall-group29-target-probe`
- `por-wall-owner-probe`
- `por-wall-owner-probe-review-20261117`
- `por-wall-render-probe`
- `por-walldef-table-link-probe`
- `por-walls`
- `por-wheel-dataflow-probe`
- `por-wheel-live-capture`
- `por-wheel-prompt-probe`
- `por-wheel-trace-scratch`
- `scratch-door-stops`

## In-place annotations

Every doc under `docs/` that cites a pruned `data/work/` folder carries a one-line banner directly under its H1 heading, pointing back to this note. The banner was added by script on 2026-11-19. It is the only change to those docs; the findings they record are unchanged. There are 141 annotated docs in two banner variants:

- **Pruned-folder variant** (103 docs): every `data/work/` path the doc cites is either listed in the index above or present on disk. The banner reads "the raw evidence folders cited below under `data/work/` were pruned".
- **Absent-path variant** (38 docs): the doc also cites at least one `data/work/` path that is neither listed above nor on disk. The banner reads "some `data/work/` paths cited below are absent from this checkout", says the listed folders were deleted as scratch, and names `docs/mac-release.md` for the Mac-release inputs, which this checkout never had (see the last section).

### Cited but not in this index

Two groups. Neither group is listed in the prune index above.

#### (a) Upstream Mac-workflow inputs — never present in this checkout

Evidence: the 2026-11-17 build log `data/work/por-default-build-20261117.log` reports `data/work/UnlimitedAdventures.rfork not found; skipping`, and this checkout was created 2026-11-16, so these inputs were never in it. They come from the upstream author's Mac workflow. Regenerating the first five needs the user's own Mac FRUA release archive, which this checkout does not have.

- `UnlimitedAdventures.rfork` — the Mac application resource fork; regenerate per `docs/mac-release.md`, from the Mac release archive.
- `UnlimitedAdventures-1.2.rfork` — the 1.2 resource fork; regenerate per `docs/mac-release.md` ("The 1.2 oracle").
- `mac12` — the unpacked 1.2 StuffIt tree; regenerate with `unar -o data/work/mac12 data/unlimited_adventures.sit` per `docs/mac-release.md` ("The 1.2 oracle").
- `disasm` — regenerate with `python3 tools/dis68k.py data/work/UnlimitedAdventures.rfork`.
- `disasm-1.2` — regenerate with `python3 tools/dis68k.py data/work/UnlimitedAdventures-1.2.rfork --out data/work/disasm-1.2` (see `docs/mac-release.md`).
- `gamedata` — no regeneration pointer in `docs/mac-release.md`.
- `frua.rsrc` — no regeneration pointer in `docs/mac-release.md`.
- `amiga-mount` — no regeneration pointer in `docs/mac-release.md`.

#### (b) Unverified origin

Origin not verified. These names are not in the prune index and not present on disk.

- `por-ecl` — not in the prune index, not present on disk.
- `por-ecl-cfg` — not in the prune index, not present on disk.
- `por-gamelink` — not in the prune index, not present on disk.
- `por-all-map-bundle-*` (glob) — not in the prune index; the top-level `por-all-map-bundle-*.json` plans on disk match the glob, but no folder of this name exists.
- `por-flag2-openua-runtime-20261118-*` (glob) — not in the prune index, not present on disk.
