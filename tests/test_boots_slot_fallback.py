"""Synthetic tests for the A5 slot -13448 "Boots" fallback in src/main.c.

The helper seed_boots_slot() lives in main.c, which cannot be compiled on the
host (it pulls in the whole Toolbox shim). So the test extracts the block
between the BEGIN/END markers, compiles it with a tiny host harness, and runs
it against synthetic STRS blobs. No data/ is needed.

Covered: exact match at STRS+8954, the length boundary, a decoy "Boots" at
+1188 that must NOT be used, near-miss bytes, a populated slot (never touched),
and a missing resource (NULL base / zero size). Skipped when no host C compiler
is on PATH.
"""
import os
import shutil
import subprocess

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
MAIN_C = os.path.join(ROOT, "src", "main.c")
BEGIN = "/* BEGIN boots-slot-fallback"
END = "/* END boots-slot-fallback */"
OFF = 8954
DECOY_OFF = 1188
SENTINEL = 0x7001  # arbitrary non-zero value standing in for "already seeded"

HARNESS = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

%(block)s

int main(int argc, char **argv)
{
	char *base = NULL;
	long  size = atol(argv[2]);
	long  slot = 0;
	long  len  = 0;
	long  off  = -2;   /* -2 zero, -3 untouched sentinel, N = STRS+N */
	int   rc;

	if (strcmp(argv[1], "-") != 0) {
		FILE *f = fopen(argv[1], "rb");
		if (f == NULL) return 2;
		fseek(f, 0, SEEK_END);
		len = ftell(f);
		fseek(f, 0, SEEK_SET);
		base = (char *)malloc((size_t)len + 1);
		if (base == NULL || fread(base, 1, (size_t)len, f) != (size_t)len)
			return 3;
		fclose(f);
	}
	if (argv[3][0] == 's')
		slot = %(sentinel)ldL;
	rc = seed_boots_slot(&slot, base, size);
	if (slot == %(sentinel)ldL) {
		off = -3;
	} else if (slot != 0 && base != NULL) {
		long n;
		for (n = 0; n < len; n++)
			if ((long)(void *)(base + n) == slot) { off = n; break; }
	}
	printf("rc %%d off %%ld\n", rc, off);
	return 0;
}
"""


def _extract_block():
    with open(MAIN_C, encoding="utf-8") as fh:
        text = fh.read()
    i = text.index(BEGIN)
    j = text.index(END) + len(END)
    return text[i:j]


def _compiler():
    for name in ("cc", "gcc", "clang"):
        path = shutil.which(name)
        if path:
            return path
    return None


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    cc = _compiler()
    if cc is None:
        pytest.skip("no host C compiler on PATH")
    work = tmp_path_factory.mktemp("boots_slot")
    src = work / "harness.c"
    exe = str(work / ("boots_slot.exe" if os.name == "nt" else "boots_slot"))
    src.write_text(HARNESS % {"block": _extract_block(),
                              "sentinel": SENTINEL}, encoding="utf-8")
    # No -Werror: on an LLP64 host long is 32-bit, so the pointer<->long
    # casts warn. Both sides of the test truncate identically, and on the
    # 68k target long is pointer-sized, so the warning is host-only.
    subprocess.run([cc, "-std=gnu99", "-Wall", "-Wextra",
                    "-o", exe, str(src)], check=True)
    return exe


def _strs(tmp_path, blob, name="strs.bin"):
    path = tmp_path / name
    path.write_bytes(blob)
    return str(path)


def _pad(n=9000):
    return bytearray(b"." * n)


def _run(exe, base_arg, size, state):
    out = subprocess.run([exe, base_arg, str(size), state],
                         capture_output=True, text=True, check=True).stdout
    parts = out.split()
    return int(parts[1]), int(parts[3])


def _good_blob():
    b = _pad()
    b[OFF:OFF + 6] = b"Boots\0"
    return b


def test_block_has_markers_and_call_follows_a5_defaults():
    text = open(MAIN_C, encoding="utf-8").read()
    assert text.count(BEGIN) == 1 and text.count(END) == 1
    call = "seed_boots_slot(&g_a5_long(-13448), strs_base, strs_size);"
    assert text.count(call) == 1
    # Runs after the A5 seeding, so DATA replay / A4 map keep priority.
    assert text.index("boot_a5_seed_defaults();") < text.index(call)


def test_exact_match_seeds_slot_at_strs_offset(harness, tmp_path):
    blob = _strs(tmp_path, bytes(_good_blob()))
    assert _run(harness, blob, 9000, "z") == (1, OFF)


def test_length_boundary_exactly_long_enough(harness, tmp_path):
    blob = _strs(tmp_path, bytes(_good_blob()))
    assert _run(harness, blob, OFF + 6, "z") == (1, OFF)


def test_one_byte_short_is_rejected(harness, tmp_path):
    blob = _strs(tmp_path, bytes(_good_blob()))
    assert _run(harness, blob, OFF + 5, "z") == (0, -2)


def test_decoy_copy_at_1188_is_not_used(harness, tmp_path):
    b = _pad()
    b[DECOY_OFF:DECOY_OFF + 6] = b"Boots\0"   # the first copy, NOT the target
    blob = _strs(tmp_path, bytes(b))
    assert _run(harness, blob, 9000, "z") == (0, -2)


@pytest.mark.parametrize("bad", [
    b"Boot\0",     # missing last letter
    b"Bootsx\0",   # extra byte: the NUL is not at +5
    b"Boots",      # no terminating NUL inside the buffer edge
    b"boots\0",    # case differs
    b"Boots!\0",   # near miss
])
def test_near_miss_bytes_are_rejected(harness, tmp_path, bad):
    b = _pad()
    b[OFF:OFF + len(bad)] = bad
    blob = _strs(tmp_path, bytes(b))
    assert _run(harness, blob, 9000, "z") == (0, -2)


def test_populated_slot_is_never_touched(harness, tmp_path):
    blob = _strs(tmp_path, bytes(_good_blob()))
    assert _run(harness, blob, 9000, "s") == (0, -3)


def test_no_resource_is_a_safe_noop(harness, tmp_path):
    assert _run(harness, "-", 9000, "z") == (0, -2)


def test_empty_resource_is_a_safe_noop(harness, tmp_path):
    blob = _strs(tmp_path, b"")
    assert _run(harness, blob, 0, "z") == (0, -2)
