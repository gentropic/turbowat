// Minimal TurboWAT source -> a standard Wasm binary. No AST or code buffer.
#include "io.h"
#include <ctype.h>
#define NSYM 24
#define ID 32
#define MAXDEPTH 32
static char names[NSYM][ID], tok[ID];
static int c, count, depth, peak;
static int is(const char *s) { return !strcmp(tok,s); }
static void next(void) {
    for (;;) {
        while (isspace(c)) c=read1();
        if(c!='/') break;
        if(read1()!='/') fail("only // comments");
        while(c!='\n' && c!=EOF) c=read1();
    }
    unsigned k=0;
    if(isalnum(c)||c=='_') {
        do {
            if(k==ID-1) fail("token too long");
            tok[k++]=(char)c;
            c=read1();
        } while(isalnum(c)||c=='_');
    } else if(c!=EOF) {
        if(!c || c>127) fail("unexpected byte");
        tok[k++]=(char)c;
        c=read1();
        if(tok[0]=='-' && c=='>') {tok[k++]='>'; c=read1();}
    }
    tok[k]=0;
}
static void need(const char *s) { if(!is(s)) fail(s); next(); }
static int lookup(void) {
    for(int i=0;i<count;i++) if(is(names[i])) return i;
    return -1;
}
static void declare(void) {
    if(count==NSYM || !(isalpha((unsigned char)*tok)||*tok=='_') ||
       lookup()>=0 || is("while")||is("let")||is("return")||is("fn")||
       is("export")||is("i32")) fail("local name or limit");
    strcpy(names[count],tok);
    next();
}
static void enter(void) {
    if(++depth>MAXDEPTH) fail("nesting limit");
    if(depth>peak) peak=depth;
}
// Fixed-width legal u32 LEB slots avoid moving later bytes.
static void slot(uint32_t v) {
    for(int i=0;i<4;i++,v>>=7) byte((v&127)|128);
    byte(v);
}
static void patch(long p,uint32_t v) {
    long end=pos(); seek(p); slot(v); seek(end);
}
static void expr(int min) {
    enter();
    if(is("(")) { next(); expr(1); need(")"); }
    else if(isdigit((unsigned char)*tok)) {
        uint32_t x=0;
        for(char *p=tok;*p;p++) {
            if(!isdigit((unsigned char)*p)||x>(2147483647u-(*p-'0'))/10u)
                fail("positive i32 literal");
            x=x*10+(*p-'0');
        }
        byte(0x41);
        while(x>=64) { byte((x&127)|128); x>>=7; }
        byte(x); next();
    } else {
        int id=lookup();
        if(id<0) fail("unknown local");
        EMIT(0x20,id); next();
    }
    for(;;) {
        int prec=is("<")?1:is("+")||is("-")?2:0;
        if(prec<min) break;
        int op=is("<")?0x48:is("+")?0x6a:0x6b;
        next(); expr(prec+1); byte(op);
    }
    depth--;
}
static void statements(void) {
    enter();
    while(!is("}")&&!is("return")) {
        if(is("while")) {
            next(); EMIT(0x02,0x40,0x03,0x40);
            expr(1); EMIT(0x45,0x0d,1);
            need("{"); statements(); need("}");
            EMIT(0x0c,0,0x0b,0x0b);
        } else {
            int id=lookup();
            if(id<0) fail("assignment target");
            next(); need("="); expr(1); EMIT(0x21,id);
        }
    }
    depth--;
}
int main(int argc,char **argv) {
    if(argc!=2) fail("usage: front output.wasm < source.tw");
    start(argv[1]); c=read1(); next();
    need("export"); need("fn"); need("run"); need("(");
    declare(); count++; need(":"); need("i32"); need(")");
    need("->"); need("i32"); need("{");
    EMIT(0,97,115,109,1,0,0,0, 1,6,1,0x60,1,127,1,127,
         3,2,1,0, 7,7,1,3,'r','u','n',0,0, 10);
    long section=pos(); slot(0); byte(1);
    long body=pos(); slot(0); byte(1);
    long locals=pos(); slot(0); byte(127);
    while(is("let")) {
        next(); declare(); need("="); expr(1);
        EMIT(0x21,count); count++;
    }
    statements(); need("return"); expr(1); need("}"); need("");
    byte(0x0b);
    patch(locals,count-1); patch(body,pos()-body-5); patch(section,pos()-section-5);
    fprintf(stderr,"locals=%d parse_depth=%d ",count,peak);
    finish();
}
