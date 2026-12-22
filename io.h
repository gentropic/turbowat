// Experiment E02. One-way input, seekable temporary output.
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
static FILE *out;
static long consumed;
static long seeks;
static void fail(const char *msg) {
    fprintf(stderr, "at input byte %ld: %s\n", consumed, msg);
    exit(1);
}
static int read1(void) {
    int c = getchar();
    if (ferror(stdin)) fail("read");
    if (c != EOF) consumed++;
    return c;
}
static long pos(void) {
    long p = ftell(out);
    if (p < 0 || p > 0x3fffffffL) fail("output limit");
    return p;
}
static void seek(long p) { seeks++; if (fseek(out,p,SEEK_SET)) fail("seek"); }
static void byte(unsigned v) { if (putc(v & 255,out)==EOF) fail("write"); }
static void bytes(const unsigned char *s,size_t n) {
    if (fwrite(s,1,n,out)!=n) fail("write");
}
#define EMIT(...) do { const unsigned char s_[]={__VA_ARGS__}; bytes(s_,sizeof s_); } while(0)
static void start(const char *path) {
    out=fopen(path,"wb");
    if (!out) fail("open output");
}
static void finish(void) {
    fprintf(stderr,"seeks=%ld in=%ld out=%ld\n",seeks,consumed,pos());
    if(fclose(out)) fail("close");
}
