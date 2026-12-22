// E06 restricted Wasm backend. Emit raw callable code.
#include "io.h"
static int compact, fused, app, win, ni, callback=-1;
static const char *bindings[48];
static int dense, multi, arity[48], current, inframe;
static long localb, litb, mathb, incb, exitb, helpers[256];
static int wraps, localops, literals, mathops, shared;
static int xt, nlocals, sp, peak, level, deepest;
static unsigned get(void) {
    int x=read1();
    if(x==EOF) fail("truncated");
    return (unsigned)x;
}
static void expect(unsigned x) { if(get()!=x) fail("unexpected token or unsupported module"); }
static uint32_t leb(int sign) {
    uint32_t x=0;
    for(int i=0;i<5;i++) {
        unsigned b=get();
        if(i==4 && ((b&128) || (sign ? ((b&120)!=0 && (b&120)!=120) : (b&112)!=0)))
            fail("bad leb");
        x|=(uint32_t)(b&127)<<(7*i);
        if(!(b&128)) {
            if(sign && (b&64) && i<4) x|=UINT32_MAX<<(7*(i+1));
            return x;
        }
    }
    fail("long leb"); return 0;
}
static void little(uint32_t x,int n) {
    for(int i=0;i<n;i++,x>>=8) byte(x);
}
static void jump(long p,long dest) {
    long here=pos(), d=dest-p-(xt?2:4);
    // A near transfer adds a word to IP within CS. Validate the whole
    // image (or individual movable function) before publishing output.
    if(xt && (d < -32768 || d>32767)) wraps++;
    seek(p); little((uint32_t)d,xt?2:4); seek(here);
}
static void push(void) {
    if(++sp>64) fail("operand limit");
    if(sp>peak) peak=sp;
}
static void pop(void) { if(sp--<=0) fail("operand underflow"); }
// On first use, call across a short jump that skips the new helper
// on return. Hardware return IP lives in SI while the helper works
// on the operand stack. Helpers are leaves and never clobber SI.
static int share(unsigned op) {
    long p=pos();
    byte(0xe8);
    if(helpers[op]) {
        little((uint32_t)(helpers[op]-p-3),2);
        shared++; return 0;
    }
    little(2,2); EMIT(0xeb,0);
    helpers[op]=pos(); byte(0x5e);
    return 1;
}
static void close_helper(unsigned op) {
    EMIT(0xff,0xe6);
    long end=pos(), start=helpers[op];
    if(end-start>127) fail("helper span");
    seek(start-1); byte(end-start); seek(end);
}
static int displacement(int i) {
    if(dense) {
        int a=arity[current];
        if(i<a) return (multi?6:4)+4*(a-1-i);
        i-=a;
    }
    return -4*(i+1);
}
// Locals are 32-bit slots at BP-4, BP-8, ... . AX holds the low word.
static void local(int i,int store) {
    long before=pos();
    int d=displacement(i);
    if(xt) {
        if(store && dense) { EMIT(0x8f,0x46,d,0x8f,0x46,d+2); }
        else if(store) { EMIT(0x58,0x5a,0x89,0x46,d,0x89,0x56,d+2); }
        else { EMIT(0xff,0x76,d+2,0xff,0x76,d); }
    } else {
        if(store) { EMIT(0x58,0x89,0x45,d); }
        else { EMIT(0x8b,0x45,d,0x50); }
    }
    if(!inframe){ localb+=pos()-before; localops++; }
}
static void literal(uint32_t x) {
    long before=pos();
    if(dense && !x) { EMIT(0x31,0xc0,0x50,0x50); }
    else if(dense && (x<=32767 || x>=0xffff8000u)) {
        byte(0xb8); little(x,2); EMIT(0x99,0x52,0x50);
    } else if(xt) {
        byte(0xb8); little(x,2); byte(0xba); little(x>>16,2);
        EMIT(0x52,0x50);
    } else { byte(0x68); little(x,4); }
    if(!inframe){ litb+=pos()-before; literals++; }
}

static long entry[48];
static int memops, calls;
static long memb,callb,frameb;
static void binary(unsigned op) {
    long before=pos();
    pop(); pop(); push(); mathops++;
    if(dense && !share(op)){ mathb+=pos()-before; return; }
    // x86 condition nibble for eq ne lt gt le ge, respectively.
    int cc=op==0x46?4:op==0x47?5:op==0x48?12:op==0x4a?15:op==0x4c?14:13;
    if(xt) {
        EMIT(0x5b,0x59,0x58,0x5a); // CX:BX rhs, DX:AX lhs
        if(op==0x6a) { EMIT(0x01,0xd8,0x11,0xca); }
        else if(op==0x6c) {
            // Low product plus the low words of both cross products.
            EMIT(0x50,0x52,0xf7,0xe1,0x89,0xc1,0x58,0xf7,0xe3,
                 0x01,0xc1,0x58,0xf7,0xe3,0x01,0xca);
        }
        else if(op==0x75) {
            // CL = count mod 32, JCXZ skips the SAR/RCR loop.
            EMIT(0x89,0xd9,0x83,0xe1,31,0xe3,6,0xd1,0xfa,0xd1,0xd8,0xe2,0xfa);
        }
        else if(op==0x73) { EMIT(0x31,0xd8,0x31,0xca); }
        else if(op==0x71) { EMIT(0x21,0xd8,0x21,0xca); }
        else if(op==0x72) { EMIT(0x09,0xd8,0x09,0xca); }
        else if(op==0x46 || op==0x47) {
            EMIT(0x31,0xd8,0x31,0xca,0x09,0xd0); // OR both XORs for whole-value ZF
            EMIT(0xb8,0,0,0xba,0,0,0x70+(cc^1),1,0x40);
        } else {
            // For > and <= reverse the subtraction: high-word ZF alone is insufficient.
            if(op==0x4a||op==0x4c) {
                EMIT(0x29,0xc3,0x19,0xd1); cc=op==0x4a?12:13;
            } else { EMIT(0x29,0xd8,0x19,0xca); }
            if(op!=0x6b) { EMIT(0xb8,0,0,0xba,0,0,0x70+(cc^1),1,0x40); }
        }
        EMIT(0x52,0x50);
    } else {
        EMIT(0x59,0x58);
        if(op==0x6a) { EMIT(0x01,0xc8); }
        else if(op==0x6b) { EMIT(0x29,0xc8); }
        else if(op==0x6c) { EMIT(0x0f,0xaf,0xc1); }
        else if(op==0x75) { EMIT(0xd3,0xf8); }
        else if(op==0x73) { EMIT(0x31,0xc8); }
        else if(op==0x71) { EMIT(0x21,0xc8); }
        else if(op==0x72) { EMIT(0x09,0xc8); }
        else { EMIT(0x39,0xc8,0x0f,0x90+cc,0xc0,0x0f,0xb6,0xc0); }
        byte(0x50);
    }
    if(dense) close_helper(op);
    mathb+=pos()-before;
}
// DS and ES point to two independent physical pages. Preserve DS.
// Address DX:BX, store value CX:AX, load result CX:AX. INT3 signals a trap.
// Check the entire effective range *before* the first access.
static void trap(void) {
    if(multi) { EMIT(0xb8,2,0x4c,0xcd,0x21); return; }
    if(!app) {byte(0xcc);return;}
    byte(0xe9); long p=pos(); little(0,xt?2:4); jump(p,0);
}
static void memory(unsigned op) {
    long start_at=pos();
    int store=op==0x36||op==0x3a, wide=op==0x36||op==0x28;
    if(leb(0)>(wide?2u:0u)) fail("alignment");
    uint32_t offset=leb(0), max=131072u-(wide?4:1);
    if(offset>max) fail("static offset outside profile");
    memops++;
    if(store) pop();
    pop(); if(!store) push();
    int reuse=dense && !offset;
    if(reuse && !share(op)){ memb+=pos()-start_at; return; }
    if(xt) {
        int traplen=multi?5:app?3:1;
        if(store) { EMIT(0x58,0x59); }
        EMIT(0x5b,0x5a);
        if(offset) {
            byte(0x81); byte(0xc3); little(offset,2); // add bx,lo
            EMIT(0x81,0xd2); little(offset>>16,2); // adc dx,hi
            EMIT(0x73,traplen); trap(); // carry traps
        }
        EMIT(0x1e,0x09,0xd2,0x74,(wide?15:8)+(traplen-1)*(wide?2:1)); // push ds, test dx, skip page1 path
        EMIT(0x83,0xfa,1,0x74,traplen); trap(); // only page 1 is legal here
        if(wide) { EMIT(0x81,0xfb,0xfc,0xff,0x76,traplen); trap(); }
        EMIT(0x06,0x1f); // push es / pop ds
        if(!store) { EMIT(0x31,0xc0,0x31,0xc9); }
        const unsigned reg[]={0,4,1,5}; // AL AH CL CH
        for(int i=0;i<(wide?4:1);i++) {
            if(i) { EMIT(0x43,0x75,2,0x06,0x1f); } // BX wraps into page 1
            EMIT(store?0x88:0x8a,7+8*reg[i]);
        }
        byte(0x1f);
        if(!store) { EMIT(0x51,0x50); }
    } else {
        if(store) byte(0x59); // ecx
        EMIT(0x58,0x89,0xc0,0x3d); little(max-offset,4);
        // jbe success, else restore entry stack and return sentinel 2^32.
        if(app) { EMIT(0x76,5); trap(); } else {
        EMIT(0x76,15,0x4c,0x89,0xdc,0x48,0xb8);
        little(0,4); little(1,4); EMIT(0x5d,0xc3); }
        if(offset){ byte(0x05); little(offset,4); }
        if(store) { EMIT(wide?0x89:0x88,0x0c,0x06); }
        else if(wide) { EMIT(0x8b,0x04,0x06,0x50); }
        else { EMIT(0x0f,0xb6,0x04,0x06,0x50); }
    }
    if(reuse) close_helper(op);
    memb+=pos()-start_at;
}
static void callfn(int f) {
    calls++; long start_at=pos();
    if(multi) {
        printf("C %d %ld %d\n",current,pos()-entry[current],f);
        EMIT(0,0,0,0,0);
    } else {
        byte(0xe8); long p=pos(); little(0,xt?2:4); jump(p,entry[f]);
    }
    if(xt) { EMIT(0x52,0x50); } else byte(0x50);
    callb+=pos()-start_at;
}
static unsigned sequence(void);
static long false_branch(void) {
    if(sp!=1) fail("branch condition");
    pop();
    if(xt) { EMIT(0x58,0x5a,0x09,0xd0,0x75,3,0xe9); }
    else { EMIT(0x58,0x85,0xc0,0x0f,0x84); }
    long patch=pos(); little(0,xt?2:4); return patch;
}
static void deeper(void) {
    if(++level>32) fail("control limit");
    if(level>deepest) deepest=level;
}
static void conditional(void) {
    deeper(); expect(64);
    long p=false_branch();
    unsigned end=sequence();
    if(sp) fail("if result");
    if(end==5) {
        byte(0xe9); long q=pos(); little(0,xt?2:4);
        jump(p,pos()); p=q;
        end=sequence();
    }
    if(end!=11||sp) fail("bad if");
    jump(p,pos()); level--;
}
static void loop(void) {
    deeper(); if(sp) fail("loop stack");
    expect(0x40); expect(3); expect(0x40);
    long top=pos();
    if(sequence()!=0x10d) fail("condition");
    expect(1);
    long exit_patch=false_branch();
    if(sequence()!=0x0c || sp) fail("loop body");
    expect(0); expect(11); expect(11);
    byte(0xe9); long back=pos(); little(0,xt?2:4);
    jump(back,top); jump(exit_patch,pos()); level--;
}
// Hold at most the prefix of get k / const 1 / add / set k.
// At the first mismatch, issue that prefix before processing the new op.
// The recognition path never reads past a block boundary.
static unsigned sequence(void) {
    int state=0, k=0, pending=-1;
    for(;;) {
        unsigned op=pending<0?get():(unsigned)pending; pending=-1;
        uint32_t arg=0;
        if(op==0x20 || op==0x21) {
            arg=leb(0);
            if(arg>=(unsigned)nlocals) fail("bad local");
        } else if(op==0x41) arg=leb(1);
        if(state==1 && op==0x41 && arg==1) { push(); state=2; continue; }
        if(state==2 && op==0x6a) { pop(); state=3; continue; }
        if(state==3 && op==0x21 && arg==(unsigned)k) {
            int d=displacement(k); incb+=8;
            // ADD word [bp+d],1 and ADC word [bp+d+2],0.
            EMIT(0x83,0x46,d,1,0x83,0x56,d+2,0);
            pop(); fused++; state=0; continue;
        }
        if(state) {
            local(k,0);
            if(state>=2) literal(1);
            if(state==3) {
                // Abstract ADD already accounted for, restore its input depth.
                push(); binary(0x6a);
            }
            state=0;
        }
        switch(op) {
        case 0x20:
            push();
            if(compact) { state=1; k=(int)arg; }
            else local((int)arg,0);
            break;
        case 0x21: pop(); local((int)arg,1); break;
        case 0x41: push(); literal(arg); break;
        case 0x10: {
            uint32_t f=leb(0);
            if(f>=(unsigned)current) fail("only earlier callees");
            for(int i=0;i<arity[f];i++) pop();
            callfn((int)f); push(); break;
        }
        case 4: conditional(); break;
        case 0x28: case 0x2d: case 0x36: case 0x3a: memory(op); break;
        case 0x45:
            // Keep eqz/br_if fused for loop exits. Other eqz yields an i32.
            pending=get();
            if(pending==0x0d) return 0x10d;
            push(); literal(0); binary(0x46); break;
        case 0x46: case 0x47: case 0x4a: case 0x4c: case 0x4e:
        case 0x6c: case 0x73: case 0x75: case 0x71: case 0x72: case 0x48: case 0x6a: case 0x6b: binary(op); break;
        case 2: loop(); break;
        default: return op;
        }
    }
}
static long payload(void) {
    uint32_t n=leb(0);
    if(n>0x3fffffff || consumed>0x3fffffffL-n) fail("length limit");
    return consumed+n;
}
static long section(int id) { expect(id); return payload(); }
static void endat(long limit) { if(consumed!=limit) fail("length mismatch"); }
static int limit(int max) {
    uint32_t x=leb(0); if(x>(unsigned)max) fail("count limit");
    return (int)x;
}
static void name(char *s) {
    int n=limit(31); if(!n) fail("empty name");
    for(int i=0;i<n;i++){
        unsigned b=get(); if(b<32||b>126) fail("non-ASCII binding");
        s[i]=(char)b;
    }
    s[n]=0;
}
static int header(void) {
    const unsigned char magic[]={0,97,115,109,1,0,0,0};
    for(int i=0;i<8;i++) expect(magic[i]);
    int types[48];
    long end=section(1);
    int nt=limit(48); if(!nt) fail("empty type list");
    for(int i=0;i<nt;i++) {
        expect(96); types[i]=limit(8);
        for(int j=0;j<types[i];j++) expect(127);
        expect(1); expect(127);
    }
    endat(end);
    int id=get(), visits=0, writes=0;
    if(id==2) {
        if(!app) fail("select an application target for imports");
        end=payload(); ni=limit(2);
        for(int i=0;i<ni;i++) {
            char mod[32],field[32];
            name(mod); name(field); expect(0);
            arity[i]=types[limit(nt-1)];
            if(strcmp(mod,"platform")) fail("unsupported host module");
            if(!strcmp(field,"write") && !writes++ && arity[i]==2) bindings[i]="host_write";
            else if(!strcmp(field,"visit") && !visits++ && arity[i]==1) bindings[i]="host_visit";
            else fail("unknown, duplicate or mistyped host function");
        }
        endat(end); id=get();
    }
    if(id!=3) fail("function section");
    end=payload();
    int nf=limit(48-ni)+ni; if(nf==ni) fail("missing run");
    for(int i=ni;i<nf;i++) arity[i]=types[limit(nt-1)];
    if(arity[nf-1]!=1) fail("entry arity");
    endat(end); end=section(5);
    expect(1); expect(1); expect(2); expect(2); endat(end);
    end=section(7);
    int ne=limit(3), memory_export=0, run=0;
    for(int i=0;i<ne;i++) {
        char field[32]; name(field);
        int k=get(), idx=limit(47);
        if(!strcmp(field,"memory") && k==2 && idx==0 && !memory_export) memory_export=1;
        else if(!strcmp(field,"run") && !k && idx==nf-1 && !run) run=1;
        else if(app && !strcmp(field,"on_visit") && !k && idx>=ni &&
                idx<nf-1 && arity[idx]==1 && callback==-1) callback=idx;
        else fail("unsupported export or signature");
    }
    if(!run || !memory_export || (visits && callback<0)) fail("missing run, memory or on_visit");
    endat(end); return nf;
}
static void function(int nargs,long end) {
    uint32_t size=leb(0);
    if(consumed>end || size>(uint32_t)(end-consumed)) fail("body size");
    long stop=consumed+size;
    nlocals=nargs;
    int groups=limit(24);
    for(int i=0;i<groups;i++){ nlocals+=limit(24-nlocals); expect(127); }
    entry[current]=pos();
    inframe=1;
    if(multi) {
        memset(helpers,0,sizeof helpers);
        printf("F %d %ld\n",current,entry[current]);
    }
    if(dense) {
        // Parameters are writable by-value slots above BP.
        EMIT(0x55,0x89,0xe5);
        if(nlocals>nargs) { EMIT(0x31,0xc0); }
        for(int i=nargs;i<nlocals;i++) { EMIT(0x50,0x50); }
    }
    else if(xt) { EMIT(0x55,0x89,0xe5,0x83,0xec,4*nlocals); }
    else if(win) { EMIT(0x55,0x89,0xe5,0x83,0xec,4*nlocals); }
    else { EMIT(0x55,0x48,0x89,0xe5,0x48,0x83,0xec,4*nlocals); }
    for(int i=0;!dense && i<nargs;i++) {
        int d=(xt?4:win?8:16)+((xt||win)?4:8)*(nargs-1-i);
        if(xt) { EMIT(0xff,0x76,d+2,0xff,0x76,d); }
        else { EMIT(0x8b,0x45,d,0x50); }
        local(i,1);
    }
    for(int i=nargs;!dense && i<nlocals;i++){literal(0);local(i,1);}
    inframe=0; frameb+=pos()-entry[current];
    sp=0;
    if(sequence()!=11 || sp!=1) fail("result count");
    endat(stop); long ep=pos();
    if(xt) { EMIT(0x58,0x5a,0x89,0xec,0x5d); }
    else { EMIT(0x58,0x89,0xc0,0xc9); }
    EMIT(multi?0xca:0xc2,((xt||win)?4:8)*nargs,0);
    exitb+=pos()-ep;
    if(multi && pos()-entry[current]>65536) fail("function exceeds segment");
}
// An object-like body plus a small, fixed import jump table. GAS sees only
// trusted binding labels and numeric offsets. No Wasm name becomes assembly.
static void glue(int nf) {
    int w=xt?3:5;
    printf(".text\n%s\ntw_body:\n",xt?".code16":win?".code32":".code64");
    for(int i=-1;i<ni;i++){
        printf(".byte 0xe9\n%s %s - . - %d\n",xt?".word":".long",
               i<0?"host_trap":bindings[i],w-1);
    }
    printf(".incbin \"body.bin\",%d\n",w*(ni+1));
    printf(".set tw_run,tw_body+%ld\n",entry[nf-1]);
    if(callback>=0) printf(".set tw_callback,tw_body+%ld\n",entry[callback]);
    else puts(".set tw_callback,host_trap");
}
int main(int argc,char **argv) {
    if(argc!=3) fail("back 86|86c|86d|86m|64|dos|linux|win output.bin");
    win=!strcmp(argv[1],"win");
    app=win || !strcmp(argv[1],"dos") || !strcmp(argv[1],"linux");
    multi=!strcmp(argv[1],"86m");
    dense=multi || !strcmp(argv[1],"86d");
    compact=dense || !strcmp(argv[1],"86c")||!strcmp(argv[1],"dos");
    xt=compact || !strcmp(argv[1],"86");
    if(!app && !xt && strcmp(argv[1],"64")) fail("target");
    int nf=header();
    long end=section(10); expect(nf-ni);
    start(argv[2]);
    long p=0;
    if(multi) { /* The segmented linker provides startup. */ }
    else if(app) {
        for(int i=-1;i<ni;i++){
            if(i>=0) entry[i]=pos();
            for(int j=0;j<(xt?3:5);j++) byte(0);
        }
    } else {
        if(xt){ EMIT(0x52,0x50,0xe8); }
        else { EMIT(0x55,0x49,0x89,0xe3,0x57,0xe8); }
        p=pos(); little(0,xt?2:4);
        if(!xt) byte(0x5d);
        byte(0xc3);
    }
    for(current=ni;current<nf;current++) function(arity[current],end);
    endat(end); if(read1()!=EOF) fail("trailing bytes");
    if(xt && !multi && pos()>65536) fail("code segment limit");
    if(app) glue(nf); else if(!multi) jump(p,entry[nf-1]);
    if(multi && fflush(stdout)) fail("metadata write");
    long rest=pos()-frameb-exitb-localb-litb-mathb-incb-memb-callb;
    fprintf(stderr,"local_bytes=%ld literal_bytes=%ld math_bytes=%ld inc_bytes=%ld exit_bytes=%ld control_bytes=%ld wraps=%d shared=%d locals=%d constants=%d maths=%d ",
            localb,litb,mathb,incb,exitb,rest,wraps,shared,localops,literals,mathops);
    fprintf(stderr,"operands=%d depth=%d fused=%d calls=%d memory=%d ",peak,deepest,fused,calls,memops);
    fprintf(stderr,"prologue_bytes=%ld call_bytes=%ld memory_bytes=%ld ",frameb,callb,memb);
    finish();
}
