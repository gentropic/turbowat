// E01 accepts only the Wasm grammar in README.md. Emit raw callable code.
#include "io.h"
static int compact, fused;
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
    if(xt && (d < -32768 || d>32767)) fail("8086 branch range");
    seek(p); little((uint32_t)d,xt?2:4); seek(here);
}
static void push(void) {
    if(++sp>64) fail("operand limit");
    if(sp>peak) peak=sp;
}
static void pop(void) { if(sp--<=0) fail("operand underflow"); }
// Locals are 32-bit slots at BP-4, BP-8, ... . AX holds the low word.
static void local(int i,int store) {
    int d=-4*(i+1);
    if(xt) {
        if(store) { EMIT(0x58,0x5a,0x89,0x46,d,0x89,0x56,d+2); }
        else { EMIT(0xff,0x76,d+2,0xff,0x76,d); }
    } else {
        if(store) { EMIT(0x58,0x89,0x45,d); }
        else { EMIT(0x8b,0x45,d,0x50); }
    }
}
static void literal(uint32_t x) {
    if(xt) {
        byte(0xb8); little(x,2); byte(0xba); little(x>>16,2);
        EMIT(0x52,0x50);
    } else { byte(0x68); little(x,4); }
}
static void binary(unsigned op) {
    pop(); pop(); push();
    if(xt) {
        EMIT(0x5b,0x59,0x58,0x5a); // CX:BX rhs, DX:AX lhs
        if(op==0x6a) { EMIT(0x01,0xd8,0x11,0xca); }
        else {
            EMIT(0x29,0xd8,0x19,0xca);
            // Keep signed flags from SBB until JGE.
            if(op==0x48) { EMIT(0xb8,0,0,0xba,0,0,0x7d,1,0x40); }
        }
        EMIT(0x52,0x50);
    } else {
        EMIT(0x59,0x58);
        if(op==0x6a) { EMIT(0x01,0xc8); }
        else if(op==0x6b) { EMIT(0x29,0xc8); }
        else { EMIT(0x39,0xc8,0x0f,0x9c,0xc0,0x0f,0xb6,0xc0); }
        byte(0x50);
    }
}
static unsigned sequence(void);
static void loop(void) {
    if(++level>32 || sp) fail("loop depth or stack");
    if(level>deepest) deepest=level;
    expect(0x40); expect(3); expect(0x40);
    long top=pos();
    if(sequence()!=0x45 || sp!=1) fail("condition");
    pop(); expect(0x0d); expect(1);
    // 8086 conditional jumps are short. Invert and skip a near jump.
    if(xt) { EMIT(0x58,0x5a,0x09,0xd0,0x75,3,0xe9); }
    else { EMIT(0x58,0x85,0xc0,0x0f,0x84); }
    long exit_patch=pos(); little(0,xt?2:4);
    if(sequence()!=0x0c || sp) fail("loop body");
    expect(0); expect(11); expect(11);
    byte(0xe9); long back=pos(); little(0,xt?2:4);
    jump(back,top); jump(exit_patch,pos()); level--;
}
// Hold at most the prefix of get k / const 1 / add / set k.
// At the first mismatch, issue that prefix before processing the new op.
// The recognition path never reads past a block boundary.
static unsigned sequence(void) {
    int state=0, k=0;
    for(;;) {
        unsigned op=get();
        uint32_t arg=0;
        if(op==0x20 || op==0x21) {
            arg=leb(0);
            if(arg>=(unsigned)nlocals) fail("bad local");
        } else if(op==0x41) arg=leb(1);
        if(state==1 && op==0x41 && arg==1) { push(); state=2; continue; }
        if(state==2 && op==0x6a) { pop(); state=3; continue; }
        if(state==3 && op==0x21 && arg==(unsigned)k) {
            int d=-4*(k+1);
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
        case 0x48: case 0x6a: case 0x6b: binary(op); break;
        case 2: loop(); break;
        default: return op;
        }
    }
}
int main(int argc,char **argv) {
    if(argc!=3 || (strcmp(argv[1],"86") && strcmp(argv[1],"86c") && strcmp(argv[1],"64")))
        fail("usage: back 86|86c|64 output.bin < input.wasm");
    compact=!strcmp(argv[1],"86c");
    xt=compact || !strcmp(argv[1],"86");
    start(argv[2]);
    const unsigned char head[]={0,97,115,109,1,0,0,0,1,6,1,96,1,127,1,127,
                                3,2,1,0,7,7,1,3,'r','u','n',0,0,10};
    for(size_t i=0;i<sizeof head;i++) expect(head[i]);
    uint32_t len=leb(0); long section=consumed;
    expect(1); uint32_t size=leb(0); long body=consumed;
    expect(1); uint32_t extra=leb(0);
    if(extra>=24) fail("local limit");
    nlocals=1+(int)extra; expect(127);
    if(xt) { EMIT(0x55,0x89,0xe5,0x83,0xec,4*nlocals,0x52,0x50); }
    else { EMIT(0x55,0x48,0x89,0xe5,0x48,0x83,0xec,4*nlocals,0x57); }
    local(0,1);
    for(int i=1;i<nlocals;i++) { literal(0); local(i,1); }
    if(sequence()!=11 || sp!=1) fail("expected one result");
    if(consumed-section!=len || consumed-body!=size || read1()!=EOF) fail("size or trailing bytes");
    if(xt) { EMIT(0x58,0x5a,0x89,0xec,0x5d,0xc3); }
    else { EMIT(0x58,0xc9,0xc3); }
    if(xt && pos()>65535) fail("code segment limit");
    fprintf(stderr,"operands=%d loops=%d ",peak,deepest);
    if(compact) fprintf(stderr,"fused=%d ",fused);
    finish();
}
