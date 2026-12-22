// E03 seed compiler. Scan one input stream, spool only encoded bodies.
#include "io.h"
#include <ctype.h>
#define NF 48
#define NL 24
#define ID 32
#define DEPTH 32
typedef struct { char name[ID]; int arity; } Func;
static Func funcs[NF];
static struct { char module[ID], field[ID]; } imports[NF];
static int ni, exported[NF];
static char names[NL][ID], tok[ID];
static int ro[NL], nf, nl, c, kind, depth, peak, locals_peak, trace;
static long offset, length, sites;
static int is(const char *s) { return !strcmp(s,tok); }
static void eat(void) {
    if(length<ID-1) tok[length]=(char)c;
    length++; c=read1();
}
static void next(void) {
    for(;;) {
        while(c==' '||c==9||c==13||c==10) c=read1();
        offset=consumed-(c!=EOF); length=0;
        if(c!='/') break;
        eat();
        if(c!='/') break;
        while(c!=EOF && c!=13 && c!=10) c=read1();
    }
    if(length) kind=3;
    else if(c==EOF) kind=0;
    else if(isalpha(c)||c=='_') {
        kind=1; while(isalnum(c)||c=='_') eat();
    } else if(isdigit(c)) {
        kind=2; eat();
        if(trace!=2&&tok[0]=='0' && c=='x'){ eat(); while(isxdigit(c)) eat(); }
        else while(isdigit(c)) eat();
    } else {
        int first=c; kind=3; eat();
        if((trace!=2&&first=='>'&&c=='>') || (first=='-'&&c=='>') ||
           ((first=='='||first=='!'||first=='<'||first=='>')&&c=='=')) eat();
    }
    if(!trace && (length>=ID || (kind && !tok[0]))) fail("token length or NUL");
    tok[length<ID?length:ID-1]=0;
}
static void need(const char *s) { if(!is(s)) fail(*s?s:"end of input"); next(); }
static int lookup(void) {
    for(int i=0;i<nl;i++) if(is(names[i])) return i;
    return -1;
}
static int function(void) {
    for(int i=0;i<nf;i++) if(is(funcs[i].name)) return i;
    return -1;
}
static void ident(char *to) {
    static const char *reserved[]={"if","else","while","fn","let","const","return",
        "export","i32","load8","load32","store8","store32","import","declare",NULL};
    if(kind!=1 || lookup()>=0 || function()>=0) fail("invalid or duplicate name");
    for(int i=0;reserved[i];i++) if(is(reserved[i])) fail("reserved name");
    strcpy(to,tok); next();
}
static void bind(int fixed) {
    if(nl>=NL) fail("local limit");
    ident(names[nl]); ro[nl]=fixed;
}
static void enter(void) {
    if(++depth>DEPTH) fail("nesting limit");
    if(depth>peak) peak=depth;
}
static void slot(uint32_t v) {
    for(int i=0;i<4;i++,v>>=7) byte((v&127)|128);
    byte(v);
}
static void patch(long p,uint32_t v) {
    long end=pos(); seek(p); slot(v); seek(end);
}
static void expr(int min);
static void arguments(int n) {
    need("(");
    for(int j=0;j<n;j++){ if(j) need(","); expr(1); }
    need(")");
}
typedef struct { const char *name; int prec,op; } Op;
static const Op ops[]={
    {"|",2,0x72},{"^",3,0x73},{"&",4,0x71},{"==",1,0x46},{"!=",1,0x47},{"<",1,0x48},
    {">",1,0x4a},{"<=",1,0x4c},{">=",1,0x4e},{">>",5,0x75},
    {"+",6,0x6a},{"-",6,0x6b},{"*",7,0x6c},{NULL,0,0}
};
static void expr(int min) {
    enter();
    if(is("(")) arguments(1);
    else if(is("-")||is("!")||is("~")){
        int op=tok[0]; next();
        if(op=='-') EMIT(0x41,0);
        expr(8);
        if(op=='~') EMIT(0x41,127,0x73);
        else byte(op=='-'?0x6b:0x45);
    } else if(kind==2) {
        uint32_t x=0;
        if(tok[1]=='x'){
            if(length<3||length>10) fail("hex width");
            x=(uint32_t)strtoul(tok+2,NULL,16);
        } else for(char *p=tok;*p;p++) {
            if(x>(2147483647u-(*p-'0'))/10u) fail("positive i32 literal");
            x=x*10+(*p-'0');
        }
        if(isalpha(c)||c=='_') fail("numeric suffix");
        byte(0x41);
        while(x>=64 && x<0xffffffc0u){
            byte((x&127)|128);
            x=(x>>7)|((x&0x80000000u)?0xfe000000u:0);
        }
        byte(x&127); next();
    } else if(is("load8")||is("load32")) {
        unsigned op=is("load8")?0x2d:0x28;
        next(); arguments(1); EMIT(op,0,0);
    } else {
        int id=lookup(), f=function();
        if(id>=0) { EMIT(0x20,id); next(); }
        else if(f>=0) { next(); arguments(funcs[f].arity); EMIT(0x10,f); sites++; }
        else fail("unknown name or missing expression");
    }
    int compared=0;
    for(;;) {
        const Op *op=ops;
        while(op->name && !is(op->name)) op++;
        if(op->prec<min) break;
        if(op->prec==1 && compared++) fail("comparison chain");

        next(); expr(op->prec+1); byte(op->op);
    }
    depth--;
}
static void statements(void);
static void block(void) { need("{"); statements(); need("}"); }
static void statements(void) {
    enter();
    while(!is("}")&&!is("return")) {
        if(is("while")) {
            next(); EMIT(2,64,3,64);
            expr(1); EMIT(0x45,0x0d,1); block(); EMIT(0x0c,0,11,11);
        } else if(is("if")) {
            next(); expr(1); EMIT(4,64); block();
            if(is("else")) { next(); byte(5); block(); }
            byte(11);
        } else if(is("store8")||is("store32")) {
            unsigned op=is("store8")?0x3a:0x36;
            next(); arguments(2); EMIT(op,0,0);
        } else {
            int id=lookup();
            if(id<0||ro[id]) fail("unknown or const assignment");
            next(); need("="); expr(1); EMIT(0x21,id);
        }
    }
    depth--;
}
// Scan import strings with the current byte still just after the quote.
// Trace mode keeps the E02 lexical classes, including separate quote tokens.
static void string(char *to) {
    if(!is("\"")) fail("expected import string");
    int n=0;
    while(c!='"') {
        if(c<32 || c>126 || c==92 || n>=ID-1) fail("invalid import string");
        to[n++]=(char)c; c=read1();
    }
    if(!n) fail("empty import string");
    to[n]=0; c=read1(); next();
}
static void text(const char *s) {
    byte(strlen(s)); bytes((const unsigned char *)s,strlen(s));
}
static void definition(int external,int pub) {
    if(nf>=NF) fail("function limit");
    nl=0;
    if(external) {
        need("import"); string(imports[nf].module); string(imports[nf].field);
        for(int i=0;i<ni;i++) if(!strcmp(imports[i].module,imports[nf].module) &&
            !strcmp(imports[i].field,imports[nf].field)) fail("duplicate import");
    }
    exported[nf]=pub; need("fn");
    if(pub && is("memory")) fail("export collision");
    ident(funcs[nf].name); need("(");
    if(!is(")")) for(;;) {
        bind(0); nl++; need(":"); need("i32");
        if(!is(",")) break;
        next();
    }
    int args=nl;
    if(args>8) fail("arity");
    funcs[nf].arity=args;
    need(")"); need("->"); need("i32");
    if(external) { ni++; nf++; return; }
    need("{");
    long body=pos(); slot(0); byte(1);
    long locals=pos(); slot(0); byte(127);
    while(is("let")||is("const")) {
        int fixed=is("const"); next(); bind(fixed);
        if(is(":")){ next(); need("i32"); }
        need("="); expr(1); EMIT(0x21,nl); nl++;
    }
    statements(); need("return"); expr(1); need("}"); byte(11);
    patch(locals,nl-args); patch(body,pos()-body-5);
    if(nl>locals_peak) locals_peak=nl;
    nf++;
}
// Signatures deduplicated by arity. Emit complete sections before the spool.
static void module(FILE *spool,long n) {
    int sig[9], order[9], nt=0, len=1;
    for(int i=0;i<9;i++) sig[i]=-1;
    for(int i=0;i<nf;i++) {
        int a=funcs[i].arity;
        if(sig[a]<0) { sig[a]=nt; order[nt++]=a; len+=4+a; }
    }
    EMIT(0,97,115,109,1,0,0,0,1); slot(len); byte(nt);
    for(int i=0;i<nt;i++){
        EMIT(96,order[i]);
        for(int j=0;j<order[i];j++) byte(127);
        EMIT(1,127);
    }
    if(ni) {
        int nbytes=1;
        for(int i=0;i<ni;i++) nbytes+=4+strlen(imports[i].module)+strlen(imports[i].field);
        byte(2); slot(nbytes); byte(ni);
        for(int i=0;i<ni;i++) {
            text(imports[i].module); text(imports[i].field); EMIT(0,sig[funcs[i].arity]);
        }
    }
    byte(3); slot(nf-ni+1); byte(nf-ni);
    for(int i=ni;i<nf;i++) byte(sig[funcs[i].arity]);
    byte(5); slot(4); EMIT(1,1,2,2);
    int nexports=1,esize=10;
    for(int i=ni;i<nf;i++) if(exported[i]) {
        nexports++; esize+=3+strlen(funcs[i].name);
    }
    byte(7); slot(esize); byte(nexports); text("memory"); EMIT(2,0);
    for(int i=ni;i<nf;i++) if(exported[i]) { text(funcs[i].name); EMIT(0,i); }
    byte(10); slot(n+1); byte(nf-ni);
    while(n-->0){ int x=getc(spool); if(x==EOF) fail("spool read"); byte(x); }
}
int main(int argc,char **argv) {
    if(argc!=2) fail("front output.wasm | --tokens");
    static char input[512]; if(setvbuf(stdin,input,_IOFBF,sizeof input)) fail("buffer");
    trace=!strcmp(argv[1],"--e02-tokens")?2:!strcmp(argv[1],"--tokens"); c=read1(); next();
    if(trace) {
        while(kind) { printf("%d %ld %ld\n",kind,offset,length); next(); }
        return 0;
    }
    FILE *spool=tmpfile(); if(!spool) fail("scratch");
    out=spool;
    while(is("import")) definition(1,0);
    while(is("fn") || is("export")) {
        int pub=is("export"); if(pub) next();
        definition(0,pub);
    }
    need("");
    if(nf==ni || !exported[nf-1] || strcmp(funcs[nf-1].name,"run") ||
       funcs[nf-1].arity!=1) fail("last definition must export run(i32)");
    long n=pos(); seek(0);
    start(argv[1]); module(spool,n); fclose(spool);
    fprintf(stderr,"functions=%d calls=%ld locals=%d depth=%d spool=%ld ",nf,sites,locals_peak,peak,n);
    finish();
}
