/* Reference CPU for the TW0 porting exercise. No TW0 opcodes here.
 * Boot a trusted flat RAM image, optionally saving RAM after power-off. */
#ifdef _MSC_VER
#define _CRT_SECURE_NO_WARNINGS
#endif
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

typedef uint32_t U;
static unsigned char mem[512*1024];
static U r[16], pc;
static uint64_t counts[12];

static void fault(const char *message) {
    fprintf(stderr, "CPU at %08lx: %s\n", (unsigned long)pc, message);
    exit(1);
}

static U fetch(void) {
    if (pc >= sizeof mem) fault("instruction outside RAM");
    return mem[pc++];
}

static U immediate(unsigned bytes) {
    U value = 0;
    for (unsigned i = 0; i < bytes; ++i) value |= fetch() << (8*i);
    return value;
}

static int run(void) {
    U eof = 0;
    for (;;) {
        U ins = fetch(), op = ins >> 4, d = ins & 15, s = 0;
        if (op >= 12) fault("undefined opcode");
        counts[op]++;
        if (op < 8 && op != 3) {
            s = fetch();
            if (s >= 16) fault("invalid register");
        }
        switch (op) {
        case 0: /* LOAD8 */
            if (r[s] < sizeof mem) r[d] = mem[r[s]];
            else if (r[s] == UINT32_MAX) {
                fflush(stdout);
                int ch = getchar();
                if (ferror(stdin)) fault("input failure");
                eof = ch == EOF;
                r[d] = eof ? 0 : (U)ch;
            } else if (r[s] == UINT32_MAX-1) r[d] = eof;
            else fault("unmapped read");
            break;
        case 1: /* STORE8 */
            if (r[d] < sizeof mem) mem[r[d]] = (unsigned char)r[s];
            else if (r[d] == UINT32_MAX) {
                if (putchar((int)(r[s]&255)) == EOF) fault("output failure");
            } else if (r[d] == UINT32_MAX-1) return (int)(r[s]&255);
            else fault("unmapped write");
            break;
        case 2: r[d] = r[s]; break;
        case 3: r[d] = immediate(4); break;
        case 4: r[d] += r[s]; break;
        case 5: r[d] -= r[s]; break;
        case 6: r[d] &= r[s]; break;
        case 7: r[d] ^= r[s]; break;
        case 8: r[d] >>= 1; break;
        case 9: pc = r[d]; break;
        case 10: case 11: {
            U target = immediate(2);
            if (op == 10 ? !r[d] : (r[d] >> 31)) pc = target;
            break;
        }
        }
    }
}

int main(int argc, char **argv) {
    if (argc < 2 || argc > 3) {
        fprintf(stderr, "usage: twelve BOOT.img [DUMP.img]\n");
        return 1;
    }
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    FILE *f = fopen(argv[1], "rb");
    if (!f || fread(mem, 1, sizeof mem, f) != sizeof mem ||
        fgetc(f) != EOF || ferror(f) || fclose(f)) fault("expected a 512 KiB boot image");
    int status = run();
    if (fflush(stdout)) fault("flush failure");
    if (argc == 3) {
        f = fopen(argv[2], "wb");
        if (!f || fwrite(mem, 1, sizeof mem, f) != sizeof mem || fclose(f))
            fault("dump failure");
    }
    uint64_t total = 0;
    unsigned used = 0;
    for (int i = 0; i < 12; ++i) {
        total += counts[i];
        used += counts[i] != 0;
    }
    fprintf(stderr, "%llu instructions, %u opcodes\n", (unsigned long long)total, used);
    return status;
}
