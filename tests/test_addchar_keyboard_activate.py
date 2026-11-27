"""Source guard for the Add Character keyboard commit (Return commits the row).

A host build cannot run the 68k engine, so the contract is pinned statically:

1. Return (13) is claimed only while l12a0 has the gate raised, and only by the
   roster row whose ordinal is the list's current selection (desc[12]). The
   row is the DLItem at pool index desc[12] + 1, because l1bfe installs the key
   item at index 0 and l1aea installs the rows after it.
2. The claim helper only reads. It writes no g_a5 slot and no record byte.
3. The gate is raised immediately before the l12a0 jt169 call and lowered
   immediately after it, so no other list picker can see it.
4. The mouse path is untouched: jt223, l0c82, l23b4 and l2d3e's Phase 1 hit-test
   never mention the gate or the claim helper. jt378 cmd 4 reads the gate once,
   in a guard that returns before the mouse proc runs for the (-1) keyboard
   sentinel, so a Return that claims the list cell cannot enter jt223's drag loop.
5. The new state is not under FRUA_ADDCHAR_DIAG, so the default build has it.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOOT = (ROOT / "src" / "engine" / "boot.c").read_text(encoding="utf-8")


def _strip_comments(src):
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    return re.sub(r"//[^\n]*", " ", src)


CODE = _strip_comments(BOOT)
FLAG = "addchar_return_commit"
HELPER = "addchar_return_claims"


def _function_body(src, header):
    """Return the text between the braces of the function whose header is `header`."""
    start = src.index(header)
    open_at = src.index("{", start)
    depth = 0
    for i in range(open_at, len(src)):
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                return src[open_at + 1:i]
    raise AssertionError(f"unbalanced braces after {header!r}")


def _strip_diag(src):
    """Drop every FRUA_ADDCHAR_DIAG block: the code a default build compiles."""
    return re.sub(r"#ifdef FRUA_ADDCHAR_DIAG\n(?:(?!#endif).)*?#endif\n?", "", src,
                  flags=re.S)


def test_gate_is_declared_once_outside_the_diagnostic_guard():
    """The gate is a plain file-scope static, present in the default build."""
    decl = re.findall(rf"static int {FLAG};", BOOT)
    assert len(decl) == 1, "gate must be declared exactly once"
    assert f"static int {FLAG};" in _strip_diag(BOOT), "gate sits under FRUA_ADDCHAR_DIAG"
    assert BOOT.index(f"static int {FLAG};") < BOOT.index("static short l1676(unsigned char *rec, short cmd, ...)\n{"), \
        "gate is declared after l1676 uses it"


def test_helper_is_read_only():
    """addchar_return_claims only reads the pool, the list descriptor and the record."""
    body = _function_body(CODE, f"static int {HELPER}(const unsigned char *rec)\n{{")
    assert not re.search(r"g_a5_\w+\)?\s*=(?!=)", body), "helper writes a g_a5 slot"
    assert not re.search(r"\]\s*=(?!=)", body), "helper writes through an array"
    assert not re.search(r"(?:^|[;{])\s*\*[^;]*=(?!=)", body), "helper stores through a pointer"
    # Locals are initialised in their declarations; nothing else may be assigned.
    targets = set(re.findall(r"(?<![\w.\]])(\w+)\s*=(?!=)", body))
    assert targets <= {"ld", "d", "base", "idx", "cur_sel"}, f"helper assigns {targets}"
    assert not re.search(r"\+\+|--", body), "helper mutates a counter"
    calls = set(re.findall(r"(\w+)\s*\(", body))
    assert calls <= {"g_a5_long", "if", "return"}, f"helper calls {calls}"
    assert not re.search(r"\b(break|continue|goto)\b", body), "helper alters control flow"


def test_helper_matches_only_the_selected_row_by_pool_ordinal():
    """The row is the item at pool index desc[12] + 1, and only label-bearing items match."""
    body = _function_body(CODE, f"static int {HELPER}(const unsigned char *rec)\n{{")
    assert "rec + 12" in body and "== 0" in body, "label-pointer guard missing"
    assert "d + 12" in body, "selection is not read from the list descriptor's cur_sel"
    assert re.search(r"idx\s*==\s*\(long\)cur_sel\s*\+\s*1", body), \
        "row is not matched at pool index cur_sel + 1"
    assert "cur_sel >= 0" in body, "negative selection can match the key item"
    assert "DLITEM_BYTES" in body and "g_a5_9254" in body, "pool index is not computed from the pool base"


def test_l1676_cmd5_claims_return_only_when_gated_and_after_shortcuts():
    """The Return claim is the last test in the cmd-5 arm, behind the gate."""
    body = _function_body(CODE, "static short l1676(unsigned char *rec, short cmd, ...)\n{")
    arm = re.search(r"case 5: \{(.*?)\n\t\}", body, flags=re.S)
    assert arm, "cmd-5 arm not found in l1676"
    text = arm.group(1)
    claim = (f"if ({FLAG} && key == 13\n\t\t    && {HELPER}(rec_b))\n\t\t\treturn 1;")
    assert claim in text, "Return claim is missing or not gated on the flag, key 13 and the helper"
    shortcut2 = text.index("l13e8((short)(signed char)rec_b[30], key)")
    assert shortcut2 < text.index(claim), "Return claim sits before the existing shortcut tests"
    assert text.rstrip().endswith("return 0;"), "cmd-5 arm does not still end in return 0"
    assert text.count(f"{FLAG}") == 1 and text.count(f"{HELPER}(") == 1, "claim used more than once"


def test_l12a0_brackets_only_the_jt169_call():
    """Gate raised right before the jt169 call, lowered right after, and nowhere else."""
    body = _function_body(CODE, "static void l12a0(void)\n{")
    pat = (
        rf"loop_flag = 1;\s*jt179\(1\);\s*{FLAG} = 1;\s*"
        r"input = \(short\)jt169\(g_a5_14216, g_a5_13792, 1, 2, 38, 22,\s*"
        r"head, 1, 0,\s*&loop_flag, &idx, &entry\);\s*"
        rf"{FLAG} = 0;"
    )
    assert re.search(pat, body), "gate is not raised immediately before, and lowered after, the jt169 call"
    writes = re.findall(rf"{FLAG}\s*=(?!=)\s*(\w+)", BOOT)
    assert sorted(writes) == ["0", "1"], f"gate is written outside l12a0's bracket: {writes}"


def test_gate_is_read_only_inside_the_claim_arm():
    """Outside its declaration and l12a0's bracket, the gate is read in one place only."""
    reads = [m.start() for m in re.finditer(rf"\b{FLAG}\b", BOOT)]
    # declaration, set, clear, the read in the l1676 claim arm, and the read in
    # the jt378 cmd-4 sentinel guard (see test_cell_commit_sentinel_guard_*).
    assert len(reads) == 5, f"gate appears {len(reads)} times, expected 5 (decl, set, clear, claim read, sentinel read)"


def test_cell_commit_sentinel_guard_is_the_only_jt378_gate_use():
    """jt378 cmd 4 returns before the mouse proc when Add Character passes the (-1) sentinel.

    Phase 5 sends cmd 4 with cy = -1 when a keyboard Return claims the list cell
    through its '@' shortcut. jt223 would turn that into clicked_row -3 and enter
    its mouse drag loop, which never ends on a keyboard Return. The guard must be
    the only gate use in jt378, must come before the proc call, and must not
    touch the claim helper.
    """
    body = _function_body(CODE, "static short jt378(void *rec_v, short cmd, ...)\n{")
    assert body.count(FLAG) == 1, "jt378 uses the gate more than once"
    assert HELPER not in body, "jt378 references the claim helper"
    guard = re.search(rf"if \({FLAG} && cy < 0\)\s*return 0;", body)
    assert guard, "sentinel guard missing from jt378 cmd 4"
    proc_call = body.index("((void (*)(short, short, short))(uintptr_t)proc)")
    assert guard.start() < proc_call, "sentinel guard sits after the proc call"


def test_mouse_activation_paths_do_not_mention_the_new_state():
    """jt223, l0c82, l23b4 and l2d3e's Phase 1 never see the gate or the claim.

    jt378 is covered by test_cell_commit_sentinel_guard_is_the_only_jt378_gate_use.
    """
    for header in (
        "static void jt223(short itemNo, short y, short x)\n{",
        "static void l0c82(long ldesc_l, short flag)\n{",
        "static short l23b4(short arg)\n{",
        "static short l2d3e(void)\n{",
    ):
        body = _strip_diag(_function_body(BOOT, header))
        assert FLAG not in body and HELPER not in body, f"{header.split('(')[0]} references the Add Character claim"
    jt223 = _function_body(BOOT, "static void jt223(short itemNo, short y, short x)\n{")
    assert "jt444(itemNo, 20, 0, 0);" in jt223, "mouse commit (jt223 -> jt444 cmd 20) changed"
    l2d3e = _function_body(BOOT, "static short l2d3e(void)\n{")
    assert "hm(hr, (short)4, cy, cx, key);" in l2d3e, "mouse commit path changed"
    assert "if (hm(hr, (short)3, cy, cx, key) == 0)" in l2d3e, "mouse track path changed"


def test_default_build_phase5_sequence_is_unchanged():
    """With diagnostics stripped, Phase 5 still calls l31ea, then l31f0, then the walk."""
    body = _strip_diag(_function_body(BOOT, "static short l2d3e(void)\n{"))
    assert re.search(r"int ph5_cond = l31ea\(\);\s*if \(ph5_cond != 0\) \{\s*sel_key = l31f0\(\);",
                     body), "Phase 5 entry changed"
    assert re.search(r"method\(rec, \(short\)5,\s*sel_key\)", body), "Phase 5 claim walk changed"
