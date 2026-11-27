"""Source guard for the FRUA_ADDCHAR_DIAG Add-picker diagnostic in l12a0.

The diagnostic is a log-only probe of the party / design state around the Add
picker's jt590 / jt593 / save_roster commits. Three things must stay true, and
each is pinned here because a host build cannot run the 68k engine:

1. The macro-off expansions are no-ops ((void)0), so a default build's control
   flow is untouched.
2. The diagnostic helpers only read engine state. Writing g_a5 slots or the
   party list from a probe would change the very thing it is measuring.
3. In the picker, each diagnostic sits between the commit calls in the order
   pre-jt590 -> jt590 -> pre-jt593 -> jt593 -> pre-save_roster -> save_roster,
   in both the first-member arm (L1466) and the accept arm (L1538).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOOT = (ROOT / "src" / "engine" / "boot.c").read_text(encoding="utf-8")


def _strip_comments(src):
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    return re.sub(r"//[^\n]*", " ", src)


CODE = _strip_comments(BOOT)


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


def test_macro_off_expansions_are_noops():
    """Without FRUA_ADDCHAR_DIAG every ADDCHAR_DIAG* macro is ((void)0)."""
    off = BOOT[BOOT.index("#else", BOOT.index("#ifdef FRUA_ADDCHAR_DIAG")):]
    for name, params in (
        ("ADDCHAR_DIAG", "tag"),
        ("ADDCHAR_DIAG_PICK", "n, r, node, rec"),
        ("ADDCHAR_DIAG_EXIT", "i, b, o, x"),
    ):
        pat = rf"#define {name}\({re.escape(params)}\)\s+\(\(void\)0\)"
        assert re.search(pat, off), f"{name} is not a no-op when the macro is absent"


def test_diagnostic_helpers_are_read_only():
    """The helper bodies must not assign to engine state or step pointers."""
    helpers = CODE[CODE.index("static void addchar_diag_state(const char *tag)\n"):
                   CODE.index("#else", CODE.index("static void addchar_diag_state(const char *tag)\n"))]
    assert "addchar_diag_state" in helpers and "addchar_diag_exit" in helpers
    assert not re.search(r"g_a5_\w+\)?\s*=(?!=)", helpers), "helper writes a g_a5 slot"
    assert not re.search(r"\]\s*=(?!=)", helpers), "helper writes through an array"
    assert not re.search(r"\+\+|--", helpers), "helper mutates a counter"
    assert not re.search(r"\b(jt\d+|save_roster|l\w{4})\s*\(", helpers), \
        "helper calls into engine code"


def test_picker_diagnostics_bracket_each_commit_in_order():
    """Both picker commit arms log before/after jt590, jt593 and save_roster."""
    body = _function_body(CODE, "static void l12a0(void)")
    for arm in ("L1466", "L1538"):
        pat = (
            rf'ADDCHAR_DIAG\("{arm} pre-jt590"\);\s*'
            r"jt590\(picked_rec\);\s*"
            rf'ADDCHAR_DIAG\("{arm} post-jt590 pre-jt593"\);\s*'
            r"jt593\(1\);\s*"
            rf'ADDCHAR_DIAG\("{arm} post-jt593 pre-save_roster"\);\s*'
            r"save_roster\(\);\s*"
            rf'ADDCHAR_DIAG\("{arm} post-save_roster"\);'
        )
        assert re.search(pat, body), f"{arm} commit arm is not bracketed in order"


def test_picker_diagnostic_call_counts():
    """One entry log, four logs per commit arm, one pick, one exit decision."""
    body = _function_body(CODE, "static void l12a0(void)")
    assert len(re.findall(r'ADDCHAR_DIAG\("', body)) == 9
    assert len(re.findall(r"ADDCHAR_DIAG_PICK\(", body)) == 1
    assert len(re.findall(r"ADDCHAR_DIAG_EXIT\(", body)) == 1


def test_l23b4_breadcrumbs_are_guarded_and_log_only():
    """The first-iteration breadcrumbs around jt1085 / l2d3e are macro-guarded.

    Each FRUA_ADDCHAR_DIAG block in l23b4 may only log, plus advance its own
    iteration counter. Stripped of those blocks, the loop must still call
    jt1085() then l2d3e() back to back, exactly as before the diagnostic.
    """
    body = _function_body(CODE, "static short l23b4(short arg)\n{")
    # Raw BOOT (not CODE) so the #ifdef/#endif lines are visible.
    raw_body = _function_body(BOOT, "static short l23b4(short arg)\n{")
    blocks = re.findall(r"#ifdef FRUA_ADDCHAR_DIAG\n(.*?)\n\s*#endif", raw_body, flags=re.S)
    assert len(blocks) == 7, f"expected 7 ADDCHAR_DIAG blocks in l23b4, found {len(blocks)}"
    flag = "addchar_diag_l2d3e_active"
    for raw_blk in blocks:
        # Log labels contain "=" text; check code only, with literals removed.
        blk = re.sub(r'"[^"\n]*"', '""', raw_blk)
        assert not re.search(r"\bjt\d+\s*\(", blk), "breadcrumb calls a jt entry"
        assert not re.search(r"\bl[0-9a-f]{4}\s*\(", blk), "breadcrumb calls a CODE helper"
        assert not re.search(r"\bl2d3e\s*\(", blk), "breadcrumb calls l2d3e"
        assert not re.search(r"g_a5_\w+\)?\s*=(?!=)", blk), "breadcrumb writes a g_a5 slot"
        assert not re.search(r"\b(return|break|continue|goto)\b", blk), \
            "breadcrumb alters control flow"
        writes = re.findall(r"(?<![\w.])(\w+)\s*=(?!=)", blk)
        assert set(writes) <= {"diag_iter", flag, "addchar_diag_l2d3e_events"}, \
            f"breadcrumb writes {writes}"
        mutations = re.findall(r"(\w+)\s*(\+\+|--)", blk)
        assert set(mutations) <= {("diag_iter", "++")}, f"breadcrumb mutates {mutations}"
        if flag in writes:
            # The set-before and clear-after blocks write the flag and nothing else.
            assert writes == [flag], f"flag block writes {writes}"
    # With the diagnostic blocks removed, the loop's call order is unchanged.
    stripped = re.sub(r"#ifdef FRUA_ADDCHAR_DIAG\n.*?\n\s*#endif", "", body, flags=re.S)
    assert not re.search(r"diag_iter|L23B4_DIAG|addchar_diag", stripped), \
        "diagnostic state leaks outside its guards"
    # The FRUA_ANIMDIAG logging is a separate, pre-existing guard; only it may
    # still call dbg_file_num once the ADDCHAR blocks are gone.
    anim_stripped = re.sub(r"#ifdef FRUA_ANIMDIAG\n.*?\n\s*#endif", "", stripped, flags=re.S)
    assert "dbg_file_num" not in anim_stripped, "unguarded logging left in l23b4"
    assert re.search(r"rc\s*=\s*jt1085\(\);\s*item = \(short\)l2d3e\(\);", stripped), \
        "jt1085 / l2d3e call order changed inside l23b4"
    assert re.search(r"jt1163\(\) == 0.*?rc\s*=\s*jt1085\(\);\s*item = \(short\)l2d3e\(\);",
                     stripped, flags=re.S), "walk gate no longer precedes jt1085 / l2d3e"


def test_l23b4_iteration_log_is_bounded_to_16():
    """Logging covers the first 16 modal iterations of each l23b4 call, not just the first.

    The cap is a file-scope #define inside the guard. Each of the three logging
    blocks is gated on it, and the counter advances only inside the gated
    post-l2d3e block, so it saturates at the cap.
    """
    raw_body = _function_body(BOOT, "static short l23b4(short arg)\n{")
    blocks = re.findall(r"#ifdef FRUA_ADDCHAR_DIAG\n(.*?)\n\s*#endif", raw_body, flags=re.S)
    gate = "if (diag_iter < L23B4_DIAG_MAX_ITERS)"

    cap = re.search(
        r"#ifdef FRUA_ADDCHAR_DIAG\n(?:/\*.*?\*/\n)?#define L23B4_DIAG_MAX_ITERS (\d+)\n#endif",
        BOOT, flags=re.S)
    assert cap and int(cap.group(1)) == 16, "L23B4_DIAG_MAX_ITERS missing, guarded, or not 16"

    decl = [b for b in blocks if "int diag_iter = 0;" in b]
    assert len(decl) == 1, "diag_iter must be declared once, inside the guard"

    logging = [b for b in blocks if "dbg_file_num" in b]
    assert len(logging) == 3, f"expected 3 logging breadcrumbs, found {len(logging)}"
    for blk in logging:
        assert gate in blk, "a logging breadcrumb is not bounded by L23B4_DIAG_MAX_ITERS"
    assert raw_body.count(gate) == 3, "bound gate appears outside the three logging blocks"

    incs = [b for b in blocks if "diag_iter++" in b]
    assert len(incs) == 1 and "post-l2d3e" in incs[0], \
        "the counter must advance once, in the post-l2d3e block"
    assert len(re.findall(r"diag_iter\+\+", raw_body)) == 1


def test_l23b4_logs_required_fields_in_call_order():
    """Each logged iteration records the -13006 state around jt1085 and l2d3e,
    plus rc, the returned item, and the iteration index, in call order."""
    raw_body = _function_body(BOOT, "static short l23b4(short arg)\n{")
    blocks = re.findall(r"#ifdef FRUA_ADDCHAR_DIAG\n(.*?)\n\s*#endif", raw_body, flags=re.S)
    logging = [b for b in blocks if "dbg_file_num" in b]
    pre, post_jt, post_l2 = logging

    for blk in logging:
        assert "(long)diag_iter" in blk, "log line does not record the iteration index"
        assert "g_a5_byte(-13006)" in blk, "log line does not record -13006"
    assert "pre-jt1085" in pre and "post-jt1085" in post_jt and "post-l2d3e" in post_l2
    assert "(long)rc" in post_jt, "post-jt1085 log does not record rc"
    assert "(long)item" in post_l2, "post-l2d3e log does not record the returned item"

    call1 = re.search(r"rc\s*=\s*jt1085\(\);", raw_body).start()
    call2 = re.search(r"item = \(short\)l2d3e\(\);", raw_body).start()
    assert raw_body.index("pre-jt1085") < call1 < raw_body.index("post-jt1085") \
        < call2 < raw_body.index("post-l2d3e"), "log blocks are out of order around the calls"


def test_l2d3e_poll_log_follows_l3198_and_is_flag_gated():
    """The l2d3e poll log sits directly after key = l3198(...) and is gated on the flag.

    The block reads the flag, filters to non-idle polls, and may only bump its
    own event counter and call dbg_file_num. It records key (the l3198 event
    type), mouse_y, mouse_x, g_event_was_click, g_hall_roster_nav and
    g_a5_byte(-820). It must not write any other variable, branch out or call
    anything else.
    """
    raw_body = _function_body(BOOT, "static short l2d3e(void)\n{")
    m = re.search(
        r"key = l3198\(7, \(long\)&mouse_y, \(long\)&mouse_x\);\n"
        r"#ifdef FRUA_ADDCHAR_DIAG\n(.*?)\n\s*#endif",
        raw_body, flags=re.S)
    assert m, "l2d3e poll log is not directly after key = l3198(...)"
    blk = m.group(1)
    assert ("if (addchar_diag_l2d3e_active\n"
            "\t    && (key != 0 || g_event_was_click || g_a5_byte(-820) != 0)\n"
            "\t    && addchar_diag_l2d3e_events < L2D3E_DIAG_MAX_EVENTS)") in blk, \
        "poll log is not flag-gated on non-idle input under the event cap"
    for field in ("(long)key", "mouse_y", "mouse_x", "g_event_was_click",
                  "g_hall_roster_nav", "g_a5_byte(-820)"):
        assert field in blk, f"poll log does not record {field}"
    assert blk.count("dbg_file_num(") == 6, "poll log should emit exactly six lines"

    code = re.sub(r'"[^"\n]*"', '""', _strip_comments(blk))
    calls = re.findall(r"(\w+)\s*\(", code)
    assert set(calls) <= {"dbg_file_num", "if", "g_a5_byte"}, f"poll log calls {calls}"
    writes = re.findall(r"(?<![\w.])(\w+)\s*=(?!=)", code)
    assert writes == [], f"poll log writes a variable {writes}"
    mutations = re.findall(r"(\w+)\s*(\+\+|--)", code)
    assert mutations == [("addchar_diag_l2d3e_events", "++")], \
        f"poll log mutates state {mutations}"
    assert not re.search(r"\b(return|break|continue|goto)\b", code), \
        "poll log alters control flow"
    # Two flag reads: the poll gate here and the Phase 5 pending-key gate.
    assert raw_body.count("addchar_diag_l2d3e_active") == 2, \
        "l2d3e reads the flag outside the poll gate and the Phase 5 gate"
    # Four counter uses: poll gate + poll bump, Phase 5 gate + Phase 5 bump.
    assert raw_body.count("addchar_diag_l2d3e_events") == 4, \
        "l2d3e touches the event counter outside its gated bumps"


def test_l2d3e_event_cap_and_counter_are_guarded():
    """The 16-event cap and its counter exist only under FRUA_ADDCHAR_DIAG.

    The counter is declared once, file-scope, next to the active flag, and is
    reset in l23b4's guarded entry block so each l23b4 call gets a fresh budget.
    """
    guard_blocks = re.findall(r"#ifdef FRUA_ADDCHAR_DIAG\n(.*?)\n\s*#endif", BOOT, flags=re.S)
    caps = [b for b in guard_blocks if "#define L2D3E_DIAG_MAX_EVENTS 16" in b]
    assert len(caps) == 1, "L2D3E_DIAG_MAX_EVENTS missing, unguarded, or not 16"
    assert BOOT.count("define L2D3E_DIAG_MAX_EVENTS") == 1, "cap defined outside its guard"
    decl = [b for b in guard_blocks if "static int addchar_diag_l2d3e_events;" in b]
    assert len(decl) == 1, "event counter must be declared exactly once, inside the guard"
    total = BOOT.count("addchar_diag_l2d3e_events")
    guarded = sum(b.count("addchar_diag_l2d3e_events") for b in guard_blocks)
    # Declaration, l23b4 reset, two poll-log uses, two Phase 5 uses.
    assert total == guarded == 6, f"event counter appears outside its guard ({total}/{guarded})"

    l23b4 = _function_body(BOOT, "static short l23b4(short arg)\n{")
    entry = re.search(r"int diag_iter = 0;\n\taddchar_diag_l2d3e_events = 0;\n#endif", l23b4)
    assert entry, "event counter is not reset in l23b4's guarded entry block"
    assert l23b4.count("addchar_diag_l2d3e_events") == 1, "l23b4 touches the counter elsewhere"


def test_l23b4_sets_flag_around_every_l2d3e_call():
    """The flag is set before and cleared after every l2d3e() call in l23b4.

    There is no iteration bound on the flag: the event cap in l2d3e is what
    limits logging. The set and clear sit in their own guarded blocks, directly
    around the call, and the iteration bound is no longer used by the flag.
    """
    raw_body = _function_body(BOOT, "static short l23b4(short arg)\n{")
    flag = "addchar_diag_l2d3e_active"
    m = re.search(
        r"#ifdef FRUA_ADDCHAR_DIAG\n\s*addchar_diag_l2d3e_active = 1;\n#endif\n\s*"
        r"item = \(short\)l2d3e\(\);\n"
        r"#ifdef FRUA_ADDCHAR_DIAG\n\s*addchar_diag_l2d3e_active = 0;",
        raw_body)
    assert m, "flag is not set unconditionally before the l2d3e call and cleared after"
    assert raw_body.count(flag) == 2, "flag is written or read outside set and clear"
    assert raw_body.count("item = (short)l2d3e();") == 1, "l2d3e call duplicated"
    # Three iteration-bounded log gates only; the flag set no longer uses the bound.
    assert raw_body.count("diag_iter < L23B4_DIAG_MAX_ITERS") == 3, \
        "16-iteration bound used outside the three breadcrumb gates"


def test_active_flag_is_declared_and_used_only_under_the_guard():
    """addchar_diag_l2d3e_active exists only in FRUA_ADDCHAR_DIAG builds."""
    flag = "addchar_diag_l2d3e_active"
    guard_blocks = re.findall(r"#ifdef FRUA_ADDCHAR_DIAG\n(.*?)\n\s*#endif", BOOT, flags=re.S)
    decl_blocks = [b for b in guard_blocks if f"static int {flag};" in b]
    assert len(decl_blocks) == 1, "flag must be declared exactly once, inside the guard"
    assert BOOT.index(f"static int {flag};") < BOOT.index("static short l2d3e(void)\n{"), \
        "flag is declared after l2d3e uses it"

    total = BOOT.count(flag)
    guarded = sum(b.count(flag) for b in guard_blocks)
    assert total == guarded and total >= 4, \
        f"flag appears outside its guard ({total} uses, {guarded} guarded)"


def _strip_diag(src):
    """Drop every FRUA_ADDCHAR_DIAG block: the code a default build compiles."""
    return re.sub(r"#ifdef FRUA_ADDCHAR_DIAG\n(?:(?!#endif).)*?#endif\n?", "", src,
                  flags=re.S)


def test_phase5_diagnostic_is_gated_log_only_and_keeps_call_order():
    """The Phase 5 pending-key breadcrumbs in l2d3e are guarded, log-only, and
    leave the l31ea() / l31f0() calls in their original order.

    Pinned statically because a host build cannot run the 68k engine. The
    diagnostic is gated on the l23b4 flag AND a set -820 pending-key flag AND the
    shared per-entry event cap. It may only bump that counter, assign its own
    locals, and call dbg_file_num / g_a5 readers. The one l31ea() call is common
    code, so the default build reads `ph5_cond = l31ea(); if (ph5_cond != 0) {
    sel_key = l31f0();`, the same calls in the same order as before.
    """
    raw = _function_body(BOOT, "static short l2d3e(void)\n{")

    # Pre-l31ea breadcrumb: guarded, gated, and directly before the single call.
    m = re.search(
        r"#ifdef FRUA_ADDCHAR_DIAG\n(\t/\* Log-only \(l23b4 ADDCHAR diagnostic\): the pending-key path only.*?)"
        r"\n#endif\n\tint ph5_cond = l31ea\(\);\n",
        raw, flags=re.S)
    assert m, "l31ea call is not directly preceded by a guarded pre-log block"
    pre_blk = m.group(1)
    gate = ("addchar_diag_l2d3e_active && g_a5_byte(-820) != 0\n"
            "\t                && addchar_diag_l2d3e_events < L2D3E_DIAG_MAX_EVENTS")
    assert gate in pre_blk, "Phase 5 diagnostic is not gated on flag, -820 and the event cap"
    code = re.sub(r'"[^"\n]*"', '""', _strip_comments(pre_blk))
    assert "l31ea" not in code and "l31f0" not in code, "pre-log block calls a selector"
    calls = set(re.findall(r"(\w+)\s*\(", code))
    assert calls <= {"if", "dbg_file_num", "g_a5_byte"}, f"pre-log calls {calls}"
    writes = re.findall(r"(?<![\w.])(\w+)\s*=(?!=)", code)
    assert set(writes) <= {"diag_ph5"}, f"pre-log writes {writes}"
    mutations = re.findall(r"(\w+)\s*(\+\+|--)", code)
    assert mutations == [("addchar_diag_l2d3e_events", "++")], f"pre-log mutates {mutations}"
    assert pre_blk.count("dbg_file_num(") == 1, "pre-l31ea should emit one log line"

    # Returned-value breadcrumb sits between the call and the unchanged test.
    assert re.search(
        r"\tint ph5_cond = l31ea\(\);\n#ifdef FRUA_ADDCHAR_DIAG\n\tif \(diag_ph5\)\n"
        r"\t\tdbg_file_num\(\"l2d3e ph5 l31ea returned \", \(long\)ph5_cond\);\n#endif\n"
        r"\tif \(ph5_cond != 0\) \{\n", raw), \
        "returned-value breadcrumb is not between l31ea() and the original test"

    # l31f0 pair: pre- and post-logs bracket the single sel_key = l31f0() call,
    # and both are gated on diag_ph5 (the pending-key path only).
    m2 = re.search(
        r"#ifdef FRUA_ADDCHAR_DIAG\n\t\tif \(diag_ph5\) \{(.*?)\n\t\t\}\n#endif\n"
        r"\t\tsel_key = l31f0\(\);\n"
        r"#ifdef FRUA_ADDCHAR_DIAG\n\t\tif \(diag_ph5\) \{(.*?)\n\t\t\}\n#endif",
        raw, flags=re.S)
    assert m2, "pre/post-l31f0 breadcrumbs do not bracket the single sel_key = l31f0() call"
    pre, post = m2.groups()
    assert pre.count("dbg_file_num(") == 2 and "pre-l31f0" in pre, "pre-l31f0 log missing"
    assert post.count("dbg_file_num(") == 3 and "post-l31f0" in post, "post-l31f0 log missing"
    for blk in (pre, post):
        bcode = re.sub(r'"[^"\n]*"', '""', _strip_comments(blk))
        bcalls = set(re.findall(r"(\w+)\s*\(", bcode))
        assert bcalls <= {"dbg_file_num", "g_a5_word", "g_a5_byte", "if"}, \
            f"l31f0 breadcrumb calls {bcalls}"
        assert not re.findall(r"(?<![\w.])(\w+)\s*=(?!=)", bcode), "l31f0 breadcrumb writes"
        assert not re.search(r"\b(return|break|continue|goto)\b", bcode), \
            "l31f0 breadcrumb alters control flow"

    # Default build: the original calls, in the original order.
    stripped = _strip_diag(raw)
    assert _strip_comments(stripped).count("l31ea()") == 1, "l31ea call duplicated or removed"
    assert _strip_comments(stripped).count("l31f0()") == 1, "l31f0 call duplicated or removed"
    assert re.search(r"ph5_cond = l31ea\(\);\s*if \(ph5_cond != 0\) \{\s*sel_key = l31f0\(\);",
                     stripped), \
        "default build no longer calls l31ea() then l31f0() under the original test"
    assert "diag_ph5" not in stripped and "addchar_diag" not in stripped, \
        "diagnostic state leaks into the default build"


def _guard_blocks(src=BOOT):
    return re.findall(r"#ifdef FRUA_ADDCHAR_DIAG\n(.*?)\n\s*#endif", src, flags=re.S)


def _guard_spans(src=BOOT):
    return [m.span() for m in re.finditer(r"#ifdef FRUA_ADDCHAR_DIAG\n.*?\n\s*#endif", src, flags=re.S)]


def test_post_down_anchor_is_set_only_by_key_260_in_phase5():
    """addchar_diag_post_down is declared once under the guard and set in l2d3e's
    Phase 5 only: when sel_key == 260 (Down), after l31f0() and inside the
    ph5_cond arm, before the DLItem claim walk."""
    guard = [b for b in _guard_blocks() if "static int addchar_diag_post_down;" in b]
    assert len(guard) == 1, "anchor must be declared exactly once, inside the guard"
    total = BOOT.count("addchar_diag_post_down")
    guarded = sum(b.count("addchar_diag_post_down") for b in _guard_blocks())
    # Declaration, its header comment, the post and resume helper gates, the
    # non-idle poll gate, and the single anchor set.
    assert total == guarded == 6, f"anchor appears outside its guard ({total}/{guarded})"
    assert len(re.findall(r"addchar_diag_post_down\s*=(?!=)", BOOT)) == 1, \
        "anchor is written more than once"

    l2d3e = _function_body(BOOT, "static short l2d3e(void)\n{")
    anchor = re.search(
        r"#ifdef FRUA_ADDCHAR_DIAG\n\t\t\t/\* Post-Down anchor[^\n]*\*/\n"
        r"\t\t\tif \(sel_key == 260\)\n\t\t\t\taddchar_diag_post_down = 1;\n#endif\n",
        l2d3e)
    assert anchor, "anchor is not the sel_key == 260 test in Phase 5"
    after_l31f0 = l2d3e.index("sel_key = l31f0();")
    claim_walk = l2d3e.index("rec = (unsigned char *)g_a5_9254;", after_l31f0)
    assert after_l31f0 < anchor.start() < claim_walk, \
        "anchor is not between l31f0() and the DLItem claim walk"
    assert l2d3e.index("if (ph5_cond != 0) {") < anchor.start(), \
        "anchor sits outside the ph5_cond arm"


def test_post_down_caps_are_pinned_and_helpers_only_log_when_under_cap():
    """The line caps are 40 (all post-Down lines) and 8 (l23b4 resume lines), each
    defined once under the guard. Each helper logs only behind the anchor and its
    cap, advances its own counter once, and writes nothing else."""
    for name, val in (("ADDCHAR_DIAG_POST_MAX", 40), ("ADDCHAR_DIAG_IDLE_MAX", 8)):
        found = re.findall(rf"#define {name} (\d+)\b", BOOT)
        assert found == [str(val)], f"{name} missing, duplicated, or not {val}"
        assert any(f"#define {name} " in b for b in _guard_blocks()), \
            f"{name} is defined outside the guard"

    for header, counter, cap in (
        ("static void addchar_diag_post(const char *tag, long v)\n{",
         "addchar_diag_post_n", "ADDCHAR_DIAG_POST_MAX"),
        ("static void addchar_diag_resume(const char *tag, long v)\n{",
         "addchar_diag_idle_n", "ADDCHAR_DIAG_IDLE_MAX"),
    ):
        body = _function_body(BOOT, header)
        code = re.sub(r'"[^"\n]*"', '""', _strip_comments(body))
        assert f"if (addchar_diag_post_down && {counter} < {cap})" in code, \
            f"{header.split('(')[0]} is not gated on the anchor and {cap}"
        assert code.count(f"{counter}++") == 1, "counter must advance exactly once"
        assert re.findall(r"(?<![\w.])(\w+)\s*=(?!=)", code) == [], "helper writes a variable"
        assert code.count("dbg_file_num(tag, v);") == 1, "helper must log exactly once"
        calls = set(re.findall(r"(\w+)\s*\(", code))
        assert calls <= {"if", "dbg_file_num"}, f"helper calls {calls}"
        assert not re.search(r"\b(return|break|continue|goto)\b", code), \
            "helper alters control flow"


def test_post_down_breadcrumbs_sit_inside_guards_and_cover_a_b_c():
    """Every post-Down call site is inside a FRUA_ADDCHAR_DIAG block.

    Call-site inventory: l2d3e logs the non-idle poll (2), the Phase 5 claim
    (2), the commit bit (1) and the ten pre/done breadcrumbs around the five
    commit calls (10); l23b4 logs its exit item (1) and its resume line (1).
    Coverage: (a) item at exit, (b) claim and commit bit, (c) resume and exit,
    plus the non-idle poll for the Return/Escape question.
    """
    spans = _guard_spans()
    calls = [m.start() for m in re.finditer(r"addchar_diag_(post|resume)\(", BOOT)
             if BOOT[max(0, m.start() - 12):m.start()] != "static void "]
    assert len(calls) == 17, f"expected 17 post-Down call sites, found {len(calls)}"
    for at in calls:
        assert any(a <= at < b for a, b in spans), "post-Down call outside its guard"

    l2d3e = _function_body(BOOT, "static short l2d3e(void)\n{")
    l23b4 = _function_body(BOOT, "static short l23b4(short arg)\n{")
    assert len(re.findall(r"addchar_diag_post\(", l2d3e)) == 15
    assert len(re.findall(r"addchar_diag_resume\(", l2d3e)) == 0
    assert len(re.findall(r"addchar_diag_post\(", l23b4)) == 1
    assert len(re.findall(r"addchar_diag_resume\(", l23b4)) == 1
    for tag in ("post-Down l2d3e poll type ", "post-Down ph5 key ",
                "post-Down claimed at i ", "post-Down commit rec28 ",
                "l23b4 post-Down resumes poll item ", "l23b4 post-Down exit item "):
        assert tag in BOOT, f"missing breadcrumb {tag!r}"


def test_post_down_breadcrumbs_leave_control_flow_unchanged():
    """With the diagnostic stripped, the commit and exit paths are as before."""
    l2d3e = _strip_diag(_function_body(BOOT, "static short l2d3e(void)\n{"))
    assert l2d3e.rstrip().endswith("return (short)-1;"), "fall-through return changed"
    assert re.search(r"method\(rec, \(short\)27\);\s*if \(\(rec\[28\] & 0x10\) != 0\)\s*return i;",
                     l2d3e), "commit sequence changed"
    l23b4 = _strip_diag(_function_body(BOOT, "static short l23b4(short arg)\n{"))
    assert re.search(r"if \(l15bc\(\)\)\s*item = 0;\s*return item;", l23b4), \
        "l23b4 exit changed"
    assert len(re.findall(r"item = \(short\)l2d3e\(\);", l23b4)) == 1, "l2d3e call duplicated"


def test_post_down_state_is_absent_from_default_build():
    """Macro-off strips every post-Down name, cap, helper and tag."""
    stripped = _strip_diag(BOOT)
    for name in ("addchar_diag_post_down", "addchar_diag_post_n", "addchar_diag_idle_n",
                 "addchar_diag_post(", "addchar_diag_resume(", "ADDCHAR_DIAG_POST_MAX",
                 "ADDCHAR_DIAG_IDLE_MAX", "post-Down"):
        assert name not in stripped, f"{name} leaks into the default build"


# Phase 5 commit sequence, in the order the engine runs it. Each call is
# bracketed by a before ("pre") and after ("done") breadcrumb.
_PHASE5_CALL_PATTERNS = (
    r"method\(rec, \(short\)19\);",
    r"method\(rec, \(short\)1\);",
    r"jt1134\(\);",
    r"method\(rec, \(short\)4, \(short\)-1\);",
    r"method\(rec, \(short\)27\);",
)
_PHASE5_EXPECTED_EVENTS = [
    "post-Down pre method19 ", "CALL method19", "post-Down done method19 ",
    "post-Down pre method1 ", "CALL method1", "post-Down done method1 ",
    "post-Down pre jt1134 ", "CALL jt1134", "post-Down done jt1134 ",
    "post-Down pre method4 ", "CALL method4", "post-Down done method4 ",
    "post-Down pre method27 ", "CALL method27", "post-Down done method27 ",
    "post-Down commit rec28 ",
]
# Group 1 is the breadcrumb tag; groups 2-6 are the five original calls.
_PHASE5_EVENT = re.compile(
    r'addchar_diag_post\("([^"]*)"'
    r"|(method\(rec, \(short\)19\))|(method\(rec, \(short\)1\))|(jt1134\(\))"
    r"|(method\(rec, \(short\)4, \(short\)-1\))|(method\(rec, \(short\)27\))"
)
_PHASE5_CALL_NAMES = {2: "CALL method19", 3: "CALL method1", 4: "CALL jt1134",
                      5: "CALL method4", 6: "CALL method27"}


def _phase5_region():
    """Text from `if (i < count) {` to the rec[28] bit test, in the raw source."""
    # The Phase 3 action block has the same `if (i < count) {` prefix, so anchor
    # on the first Phase 5 breadcrumb and take the nearest preceding `if`.
    anchor = 'addchar_diag_post("post-Down pre method19 "'
    hdr = BOOT.index("static short l2d3e(void)\n{")
    body = _function_body(BOOT, "static short l2d3e(void)\n{")
    assert body.count(anchor) == 1, "Phase 5 commit block is not unique"
    start = BOOT.rindex("if (i < count) {", hdr, BOOT.index(anchor, hdr))
    end = BOOT.index("if ((rec[28] & 0x10) != 0)", start)
    return start, end


def test_phase5_breadcrumbs_bracket_each_call_in_original_order():
    """Event stream of the commit block: 10 breadcrumbs and 5 calls, in order.

    Each call is preceded by its own "pre" and followed by its own "done"
    breadcrumb, and the existing commit-bit breadcrumb still follows method27.
    Every call appears exactly once, so none were duplicated or moved.
    """
    start, end = _phase5_region()
    region = BOOT[start:end]
    events = []
    for m in _PHASE5_EVENT.finditer(region):
        events.append(m.group(1) if m.lastindex == 1 else _PHASE5_CALL_NAMES[m.lastindex])
    assert events == _PHASE5_EXPECTED_EVENTS, f"Phase 5 event order is {events}"

    body = _function_body(BOOT, "static short l2d3e(void)\n{")
    for pat in _PHASE5_CALL_PATTERNS:
        assert len(re.findall(pat, body)) == 1, f"{pat} is not called exactly once in l2d3e"


def test_phase5_breadcrumbs_are_individually_guarded_and_capped_by_helper():
    """Each of the ten pre/done breadcrumbs is its own FRUA_ADDCHAR_DIAG block,
    emits through addchar_diag_post() (so the anchor and the shared
    ADDCHAR_DIAG_POST_MAX cap apply), and the region calls no other logger."""
    start, end = _phase5_region()
    region = BOOT[start:end]
    guarded = re.findall(
        r'#ifdef FRUA_ADDCHAR_DIAG\n\t+addchar_diag_post\("post-Down (?:pre|done) [^"]*", [^;]*;\n\t*#endif',
        region)
    assert len(guarded) == 10, f"expected 10 individually guarded breadcrumbs, found {len(guarded)}"
    assert region.count("addchar_diag_post(") == 11, "region has unguarded or extra logging"
    spans = _guard_spans()
    for m in re.finditer(r"addchar_diag_post\(", BOOT[start:end]):
        at = start + m.start()
        assert any(a <= at < b for a, b in spans), "Phase 5 breadcrumb sits outside its guard"
    assert "dbg_file_num" not in region, "Phase 5 commit block logs without the helper"
    assert "ADDCHAR_DIAG_POST_MAX" not in region, "cap is applied outside the helper"


_PHASE5_DEFAULT_SEQUENCE = re.compile(
    r"if \(method != NULL\) \{\s*method\(rec, \(short\)19\);\s*method\(rec, \(short\)1\);"
    r"\s*jt1134\(\);\s*method\(rec, \(short\)4, \(short\)-1\);"
    r"\s*method\(rec, \(short\)27\);\s*if \(\(rec\[28\] & 0x10\) != 0\)\s*return i;"
)


def test_phase5_breadcrumbs_vanish_from_macro_off_build():
    """Stripped of FRUA_ADDCHAR_DIAG blocks, the commit block is exactly the five
    original calls in order, with no breadcrumb text or helper call left."""
    body = _function_body(BOOT, "static short l2d3e(void)\n{")
    stripped = _strip_diag(body)
    assert "addchar_diag_post(" not in stripped, "helper call leaks into default build"
    assert "post-Down" not in stripped, "breadcrumb tag leaks into default build"
    order = [m.group(0) for m in re.finditer(
        "|".join(f"(?:{p})" for p in _PHASE5_CALL_PATTERNS), stripped)]
    assert len(order) == 5, f"default build has {len(order)} commit calls, expected 5"
    assert _PHASE5_DEFAULT_SEQUENCE.search(stripped), "default build commit sequence changed"
