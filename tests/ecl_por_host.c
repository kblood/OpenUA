/*
 * ecl_por_host.c -- scratch host for the Pool of Radiance ECL dialect (goal G-ECL, E2).
 *
 * Not part of the engine and not linked into frua. It drives upstream's
 * src/engine/ecl.c, unmodified (tools/ecl_por_host_run.py copies ecl.c and ecl.h
 * from `git show upstream/main:` into the scratch directory and builds this file
 * against them), over a list of ECL blocks. Every script effect goes to a MOCK
 * host that implements nothing: each host op is recorded (opcode and operand
 * summary) and answered ECL_HOST_UNHANDLED, so the script carries on past it.
 *
 * Dialect "por": upstream's gen1 frame table with ONE change, ECL_CLOCK (0x34)
 * takes 1 operand, and vbase 0x98FE (tools/por_ecl_framing_fit.py POR_FITTED_TABLE).
 * Other dialects (gen1, gen1-dok, gen2) and a --vbase override exist for tests.
 *
 * Runs: each block from each of its five header entries, with a fresh VM and
 * the instruction budget. The VM is advanced ONE instruction at a time
 * (ecl_run(vm, 1)); vm.ins then holds the instruction just executed, which is
 * how jump targets are seen without touching the core.
 *
 * usage: ecl_por_host MANIFEST TRACE [--budget N] [--dialect NAME] [--vbase HEX]
 *        ecl_por_host --dump-dialect NAME
 *   MANIFEST: one block per line, LABEL<TAB>PATH.
 *   TRACE:    tab-separated, one record per line (tools/ecl_por_host_run.py reads it):
 *     # ...                                      header comment
 *     L  label  NOLOAD|LOADFAIL                 block rejected by ecl_load
 *     R  label  entry  status  steps  unhandled  fault_pc  chain  ops  flags
 *     H  label  entry  opcode  count  first_step  first_off  sig
 *     J  label  entry  opcode  target  inblock  count
 *     C  label  hex                             instruction starts, union of the runs
 *   status: EXITED CHAIN WAIT COMBAT FAULT BUDGET ENTER_FAIL. ops: "XX:n,..." executed.
 *   sig: operands, "cXX:WWWW" numeric, "tOFF:\"...\"" inline text (block offset),
 *        "s:WWWW" string cell. Escapes: \xHH for non-printable, \" and \\.
 *
 * Plain C99. Exit 0 when the trace was written, 1 on usage or I/O error.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ecl.h"

#define MAX_BLOCKS      512
#define MAX_REQ         1024
#define MAX_JUMP        512
#define SIG_MAX         320
#define DEFAULT_BUDGET  200000L
#define BLOCK_MAX       0x10000UL

typedef struct {
	unsigned char  op;
	char           sig[SIG_MAX];
	unsigned long  count;
	unsigned long  first_step;
	unsigned       first_off;
} req_t;

typedef struct {
	unsigned char  op;
	unsigned       target;
	int            inblock;
	unsigned long  count;
} jump_t;

typedef struct {
	char *p;
	size_t left;
} buf_t;

static req_t    reqs[MAX_REQ];
static int      nreq, req_overflow;
static jump_t   jumps[MAX_JUMP];
static int      njump, jump_overflow;
static ecl_dialect g_por;
static unsigned long g_host_calls;

/* ---- bounded text ------------------------------------------------------ */

static void put(buf_t *b, const char *s)
{
	while (*s && b->left > 1) {
		*b->p++ = *s++;
		b->left--;
	}
	*b->p = 0;
}

static void put_num(buf_t *b, const char *fmt, unsigned long v)
{
	char tmp[48];

	snprintf(tmp, sizeof tmp, fmt, v);
	put(b, tmp);
}

static void put_escaped(buf_t *b, const unsigned char *s, unsigned n)
{
	unsigned i;
	char tmp[8];

	for (i = 0; i < n; i++) {
		unsigned char c = s[i];

		if (c == '"' || c == '\\' || c < 0x20 || c > 0x7e) {
			snprintf(tmp, sizeof tmp, "\\x%02X", (unsigned)c);
			put(b, tmp);
		} else {
			tmp[0] = (char)c;
			tmp[1] = 0;
			put(b, tmp);
		}
	}
}

/* ---- the dialects ------------------------------------------------------ */

static void set_frame(ecl_dialect *d, unsigned op, unsigned fixed, int count_at)
{
	d->frame[op].fixed    = (unsigned char)fixed;
	d->frame[op].count_at = (signed char)count_at;
}

/* Returns 0 for an unknown name. */
static const ecl_dialect *dialect_by_name(const char *name, unsigned long vbase_override,
					  int have_vbase)
{
	const ecl_dialect *base = 0;

	if (strcmp(name, "por") == 0) {
		base = ecl_dialect_get(ECL_GEN1);
		if (base == 0)
			return 0;
		g_por = *base;
		g_por.name   = "por";
		g_por.vbase  = 0x98FE;
		set_frame(&g_por, 0x34, 1, -1);     /* ECL_CLOCK: one operand, not two */
	} else if (strcmp(name, "gen1") == 0) {
		base = ecl_dialect_get(ECL_GEN1);
		if (base == 0)
			return 0;
		g_por = *base;
	} else if (strcmp(name, "gen1-dok") == 0) {
		base = ecl_dialect_get(ECL_GEN1_DOK);
		if (base == 0)
			return 0;
		g_por = *base;
	} else if (strcmp(name, "gen2") == 0) {
		base = ecl_dialect_get(ECL_GEN2);
		if (base == 0)
			return 0;
		g_por = *base;
	} else {
		return 0;
	}
	if (have_vbase)
		g_por.vbase = (unsigned short)vbase_override;
	return &g_por;
}

static void dump_dialect(const ecl_dialect *d)
{
	unsigned op;

	printf("D\tname=%s\theader_len=%u\tmagic=%u\tvbase=0x%04X\tdiv_rem=0x%04X\n",
	       d->name, (unsigned)d->header_len, (unsigned)d->magic,
	       (unsigned)d->vbase, (unsigned)d->div_rem);
	for (op = 0; op < ECL_NOPS; op++)
		printf("F\t%02X\t%u\t%d\n", op, (unsigned)d->frame[op].fixed,
		       (int)d->frame[op].count_at);
}

/* ---- the mock host ----------------------------------------------------- */

static void *mock_alloc(void *ctx, unsigned long bytes)
{
	(void)ctx;
	return calloc(1, bytes);
}

static void build_sig(const ecl_vm *vm, const ecl_insn *ins, char *sig, size_t max)
{
	buf_t b;
	unsigned i;

	b.p = sig;
	b.left = max;
	sig[0] = 0;
	for (i = 0; i < ins->argc; i++) {
		const ecl_opnd *a = &ins->arg[i];

		if (i)
			put(&b, " ");
		if (a->code == ECL_C_TEXT) {
			char txt[96];
			unsigned n = ecl_text(vm->raw, a->text_off, a->text_len, txt, sizeof txt);

			put_num(&b, "t%lu:\"", (unsigned long)a->text_off);
			put_escaped(&b, (const unsigned char *)txt, (unsigned)strlen(txt));
			(void)n;
			put(&b, "\"");
		} else if (a->code == ECL_C_STRPTR) {
			put_num(&b, "s:%04lX", (unsigned long)a->word);
		} else {
			char tmp[32];

			snprintf(tmp, sizeof tmp, "c%02X:%04lX", (unsigned)a->code,
				 (unsigned long)a->word);
			put(&b, tmp);
		}
	}
}

static void record_req(unsigned op, const char *sig, unsigned long step, unsigned off)
{
	int i;

	for (i = 0; i < nreq; i++)
		if (reqs[i].op == op && strcmp(reqs[i].sig, sig) == 0) {
			reqs[i].count++;
			return;
		}
	if (nreq >= MAX_REQ) {
		req_overflow++;
		return;
	}
	reqs[nreq].op = (unsigned char)op;
	strncpy(reqs[nreq].sig, sig, SIG_MAX - 1);
	reqs[nreq].sig[SIG_MAX - 1] = 0;
	reqs[nreq].count = 1;
	reqs[nreq].first_step = step;
	reqs[nreq].first_off = off;
	nreq++;
}

static int mock_op(void *ctx, ecl_vm *vm, const ecl_insn *ins)
{
	char sig[SIG_MAX];

	(void)ctx;
	g_host_calls++;
	build_sig(vm, ins, sig, sizeof sig);
	record_req(ins->opcode, sig, (unsigned long)vm->steps, ins->offset);
	return ECL_HOST_UNHANDLED;
}

/* ---- jump recording ---------------------------------------------------- */

static void record_jump(unsigned op, unsigned target, int inblock)
{
	int i;

	for (i = 0; i < njump; i++)
		if (jumps[i].op == op && jumps[i].target == target
		    && jumps[i].inblock == inblock) {
			jumps[i].count++;
			return;
		}
	if (njump >= MAX_JUMP) {
		jump_overflow++;
		return;
	}
	jumps[njump].op = (unsigned char)op;
	jumps[njump].target = target;
	jumps[njump].inblock = inblock;
	jumps[njump].count = 1;
	njump++;
}

/* A GOTO/GOSUB target as the core reads it (see target_of in ecl.c). */
static unsigned jump_offset(const ecl_dialect *d, unsigned w)
{
	return w >= d->vbase ? w - d->vbase : w;
}

static int in_block(const ecl_dialect *d, unsigned len, unsigned off)
{
	return off >= d->header_len && off < len;
}

/* ---- one run ----------------------------------------------------------- */

static const char *status_name(int r)
{
	switch (r) {
	case ECL_EXITED: return "EXITED";
	case ECL_CHAIN:  return "CHAIN";
	case ECL_WAIT:   return "WAIT";
	case ECL_COMBAT: return "COMBAT";
	case ECL_FAULT:  return "FAULT";
	case ECL_BUDGET: return "BUDGET";
	default:         return "?";
	}
}

static void run_entry(FILE *out, const char *label, const unsigned char *raw, unsigned len,
		      const ecl_dialect *d, int entry, long budget, unsigned char *cov)
{
	ecl_host host;
	ecl_vm vm;
	unsigned long ops[256];
	int status = ECL_BUDGET;
	int have_chain = 0;
	long n;
	unsigned i;
	char opstr[512];
	buf_t ob = { opstr, sizeof opstr };

	host.ctx   = 0;
	host.alloc = mock_alloc;
	host.op    = mock_op;
	host.var   = 0;
	nreq = req_overflow = 0;
	njump = jump_overflow = 0;
	memset(ops, 0, sizeof ops);

	ecl_init(&vm, &host);
	if (!ecl_load(&vm, raw, len, d)) {
		fprintf(out, "L\t%s\tNOLOAD\n", label);
		return;
	}
	if (!ecl_enter(&vm, entry)) {
		fprintf(out, "R\t%s\t%d\tENTER_FAIL\t0\t0\t-\t-\t-\t\n", label, entry);
		return;
	}
	for (n = 0; ; n++) {
		unsigned at = vm.pc;
		ecl_insn pre;
		int have, r;

		if (n >= budget) {
			status = ECL_BUDGET;
			break;
		}
		have = (in_block(d, len, at) && ecl_decode(raw, len, d, at, &pre)) ? 1 : 0;
		if (at < len && cov)
			cov[at] = 1;
		r = ecl_run(&vm, 1);
		if (have) {
			ops[pre.opcode]++;
			if (pre.opcode == ECL_OP_GOTO || pre.opcode == ECL_OP_GOSUB) {
				unsigned t = jump_offset(d, pre.arg[0].word);

				record_jump(pre.opcode, t, in_block(d, len, t));
			} else if (pre.opcode == ECL_OP_ON_GOTO || pre.opcode == ECL_OP_ON_GOSUB) {
				/* the core's next pc: a selected target, or the fall-through */
				record_jump(pre.opcode, vm.pc, in_block(d, len, vm.pc));
			}
		}
		if (r == ECL_BUDGET)
			continue;
		status = r;
		if (r == ECL_CHAIN)
			have_chain = 1;
		break;
	}

	/* executed opcodes, "XX:count,..." in opcode order */
	{
		int first = 1;

		opstr[0] = 0;
		for (i = 0; i < 256; i++)
			if (ops[i]) {
				char tmp[40];

				snprintf(tmp, sizeof tmp, "%s%02X:%lu", first ? "" : ",", i, ops[i]);
				put(&ob, tmp);
				first = 0;
			}
	}

	fprintf(out, "R\t%s\t%d\t%s\t%lu\t%lu\t", label, entry, status_name(status),
		(unsigned long)vm.steps, (unsigned long)vm.unhandled);
	if (status == ECL_FAULT)
		fprintf(out, "%u\t", (unsigned)vm.fault_pc);
	else
		fprintf(out, "-\t");
	if (have_chain)
		fprintf(out, "%u\t", (unsigned)vm.chain_block);
	else
		fprintf(out, "-\t");
	fprintf(out, "%s\t%s%s\n", opstr[0] ? opstr : "-",
		req_overflow ? "reqs_overflow " : "", jump_overflow ? "jumps_overflow" : "");

	for (i = 0; i < (unsigned)nreq; i++)
		fprintf(out, "H\t%s\t%d\t%02X\t%lu\t%lu\t%u\t%s\n", label, entry,
			(unsigned)reqs[i].op, reqs[i].count, reqs[i].first_step,
			reqs[i].first_off, reqs[i].sig);
	for (i = 0; i < (unsigned)njump; i++)
		fprintf(out, "J\t%s\t%d\t%02X\t%u\t%d\t%lu\n", label, entry,
			(unsigned)jumps[i].op, jumps[i].target, jumps[i].inblock,
			jumps[i].count);
}

/* ---- blocks ------------------------------------------------------------ */

static unsigned char *read_file(const char *path, unsigned long *len)
{
	FILE *f = fopen(path, "rb");
	unsigned char *buf;
	long n;

	if (f == 0)
		return 0;
	if (fseek(f, 0, SEEK_END) != 0) {
		fclose(f);
		return 0;
	}
	n = ftell(f);
	if (n < 0 || (unsigned long)n > BLOCK_MAX) {
		fclose(f);
		return 0;
	}
	rewind(f);
	buf = (unsigned char *)malloc(n ? (size_t)n : 1);
	if (buf == 0 || fread(buf, 1, (size_t)n, f) != (size_t)n) {
		free(buf);
		fclose(f);
		return 0;
	}
	fclose(f);
	*len = (unsigned long)n;
	return buf;
}

static void run_block(FILE *out, const char *label, const char *path,
		      const ecl_dialect *d, long budget)
{
	unsigned long lenl;
	unsigned char *raw = read_file(path, &lenl);
	unsigned len, i;
	unsigned char *cov;
	int e;

	if (raw == 0) {
		fprintf(out, "L\t%s\tLOADFAIL\n", label);
		return;
	}
	len = (unsigned)lenl;
	{
		ecl_vm probe;

		ecl_init(&probe, 0);
		if (!ecl_load(&probe, raw, len, d)) {
			fprintf(out, "L\t%s\tNOLOAD\n", label);
			free(raw);
			return;
		}
	}
	cov = (unsigned char *)calloc(len ? len : 1, 1);
	for (e = 0; e < 5; e++)
		run_entry(out, label, raw, len, d, e, budget, cov);
	/* coverage bitmap: bit i of byte i/8 is set when an instruction starts at i */
	fprintf(out, "C\t%s\t", label);
	for (i = 0; i < (len + 7) / 8; i++) {
		unsigned v = 0, b;

		for (b = 0; b < 8; b++)
			if (i * 8 + b < len && cov[i * 8 + b])
				v |= 1U << b;
		fprintf(out, "%02x", v);
	}
	fprintf(out, "\n");
	free(cov);
	free(raw);
}

/* ---- main -------------------------------------------------------------- */

static int usage(void)
{
	fprintf(stderr, "usage: ecl_por_host MANIFEST TRACE [--budget N] [--dialect NAME] "
		"[--vbase HEX]\n       ecl_por_host --dump-dialect NAME\n");
	return 1;
}

int main(int argc, char **argv)
{
	const char *manifest = 0, *trace = 0, *dname = "por";
	long budget = DEFAULT_BUDGET;
	unsigned long vbase = 0;
	int have_vbase = 0, dump_only = 0, a;
	const ecl_dialect *d;
	FILE *mf, *out;
	char line[1024];

	for (a = 1; a < argc; a++) {
		if (strcmp(argv[a], "--budget") == 0 && a + 1 < argc)
			budget = atol(argv[++a]);
		else if (strcmp(argv[a], "--dialect") == 0 && a + 1 < argc)
			dname = argv[++a];
		else if (strcmp(argv[a], "--vbase") == 0 && a + 1 < argc) {
			vbase = strtoul(argv[++a], 0, 16);
			have_vbase = 1;
		} else if (strcmp(argv[a], "--dump-dialect") == 0 && a + 1 < argc) {
			dump_only = 1;
			dname = argv[++a];
		} else if (manifest == 0)
			manifest = argv[a];
		else if (trace == 0)
			trace = argv[a];
		else
			return usage();
	}
	d = dialect_by_name(dname, vbase, have_vbase);
	if (d == 0) {
		fprintf(stderr, "ecl_por_host: unknown dialect '%s'\n", dname);
		return 1;
	}
	if (dump_only) {
		dump_dialect(d);
		return 0;
	}
	if (manifest == 0 || trace == 0 || budget <= 0)
		return usage();

	mf = fopen(manifest, "r");
	if (mf == 0) {
		fprintf(stderr, "ecl_por_host: cannot read %s\n", manifest);
		return 1;
	}
	out = fopen(trace, "w");
	if (out == 0) {
		fprintf(stderr, "ecl_por_host: cannot write %s\n", trace);
		fclose(mf);
		return 1;
	}
	fprintf(out, "# ecl_por_host dialect=%s vbase=0x%04X header_len=%u budget=%ld "
		"host=mock(all UNHANDLED)\n", d->name, (unsigned)d->vbase,
		(unsigned)d->header_len, budget);
	while (fgets(line, sizeof line, mf)) {
		char *tab = strchr(line, '\t');
		char *path;
		size_t n;

		n = strlen(line);
		while (n && (line[n - 1] == '\n' || line[n - 1] == '\r'))
			line[--n] = 0;
		if (n == 0 || line[0] == '#')
			continue;
		if (tab == 0) {
			fprintf(stderr, "ecl_por_host: bad manifest line\n");
			continue;
		}
		*tab = 0;
		path = tab + 1;
		run_block(out, line, path, d, budget);
	}
	fclose(mf);
	fclose(out);
	return 0;
}
