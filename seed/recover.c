/* Recovery host for the trusted TurboWAT sources only. C99, no Wasm library.
 * This is an interpreter for the emitted subset, not a Wasm validator.
 * The recovered compiler, machine code emitter, driver and linker all
 * come from the checkout. Only the final Linux x86-64 ELF goes to stdout. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint32_t U;
typedef unsigned char Byte;
typedef struct { Byte *p; size_t n, cap; } Buf;
typedef struct { const Byte *p; size_t n; } Slice;

static void fail(const char *why) {
    fprintf(stderr, "recovery: %s\n", why);
    exit(1);
}
#define need(x) do { if (!(x)) fail(#x); } while (0)

static void grow(Buf *b, size_t n) {
    need(n <= INT32_MAX);
    if (n > b->cap) {
        b->cap = n > INT32_MAX/2 ? n : 2*n;
        b->p = realloc(b->p, b->cap);
        need(b->p);
    }
    if (n > b->n) memset(b->p+b->n, 0, n-b->n);
    b->n = n;
}
static void append(Buf *b, const void *p, size_t n) {
    size_t off = b->n;
    grow(b, off+n);
    if (n) memcpy(b->p+off, p, n);
}
static Buf file(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) fail(path);
    Buf b = {0};
    Byte bytes[4096];
    size_t n;
    while ((n = fread(bytes, 1, sizeof bytes, f))) append(&b, bytes, n);
    need(!ferror(f) && !fclose(f) && b.n);
    return b;
}
static void check(Buf a, Buf b, const char *name) {
    if (a.n != b.n || memcmp(a.p,b.p,a.n)) fail(name);
    free(b.p);
}
static Slice take(Slice *s, size_t n) {
    need(n <= s->n);
    Slice result = {s->p,n};
    s->p += n;
    s->n -= n;
    return result;
}
static U byte(Slice *s) { return *take(s,1).p; }
static U leb(Slice *s, int sign) {
    U x = 0;
    for (U shift=0; shift<=28; shift+=7) {
        U b = byte(s);
        x |= (b & 127) << shift;
        if (b < 128) {
            if (sign && (b&64) && shift<28) x |= UINT32_MAX << (shift+7);
            return x;
        }
    }
    fail("invalid LEB");
    return 0;
}
static U number(Slice *s) { return leb(s,0); }
static Slice field(Slice *s) { return take(s,number(s)); }
static int same(Slice a, Slice b) {
    return a.n == b.n && !memcmp(a.p,b.p,a.n);
}
static Slice str(const char *s) { return (Slice){(const Byte *)s,strlen(s)}; }

typedef struct { U op, arg; } Ins;
typedef struct Module Module;
typedef struct {
    Module *module;
    U args, locals, count;
    Ins *code;
    Slice name;
} Func;
struct Module {
    Slice name;
    Buf wasm;
    Func *defs, **fn;
    U count, imported, maximum;
};

static void instruction_error(Func *f, U op, const char *why) {
    Module *m = f->module;
    size_t index = m->imported + (size_t)(f-m->defs);
    fprintf(stderr,"recovery: %.*s function %zu opcode %u: %s\n",
            (int)m->name.n,(const char *)m->name.p,index,op,why);
    exit(1);
}

/* Blocks in compiler code have empty signatures and empty operand
 * stacks at branches. Resolve jumps once. Each block keeps a linked
 * list of forward references in the unfinished instruction operands. */
static void decode(Func *f, Slice s) {
    U groups = number(&s);
    while (groups--) {
        f->locals += number(&s);
        need(byte(&s)==127);
    }
    Ins *code = calloc(s.n,sizeof *code);
    U *blocks = calloc(s.n,sizeof *blocks);
    need(code && blocks);
    U depth = 0, n = 0;
    while (s.n) {
        U op = byte(&s), i = n++;
        code[i].op = op;
        if (op>=2 && op<=4) {
            need(byte(&s)==64);
            blocks[depth++] = i;
        } else if (op==5) {
            need(depth && code[blocks[depth-1]].op==4);
            code[blocks[depth-1]].arg = n;
            blocks[depth-1] = i;
        } else if (op==11) {
            if (!depth) { need(!s.n); break; }
            U start = blocks[--depth];
            if (code[start].op==2) {
                U p = code[start].arg;
                while (p) {
                    U next = code[p].arg;
                    code[p].arg = n;
                    p = next;
                }
            } else code[start].arg = n;
        } else if (op==12 || op==13) {
            U d = number(&s);
            need(d<depth);
            Ins *target = code+blocks[depth-1-d];
            if (target->op==3) code[i].arg = blocks[depth-1-d]+1;
            else {
                need(target->op==2);
                code[i].arg = target->arg;
                target->arg = i;
            }
        } else if (op==16 || op==32 || op==33 || op==63 || op==64)
            code[i].arg = number(&s);
        else if (op==65) code[i].arg = leb(&s,1);
        else if (op==40 || op==45 || op==54 || op==58) {
            number(&s);
            code[i].arg = number(&s);
        } else {
            /* Check every body, including helpers this run never calls. */
            switch (op) {
            case 69: case 70: case 71: case 72: case 74: case 76: case 78:
            case 106: case 107: case 108: case 109: case 111:
            case 113: case 114: case 115: case 117:
                break;
            default: instruction_error(f,op,"unsupported instruction");
            }
        }
    }
    need(!depth && n && code[n-1].op==11);
    free(blocks);
    f->code = code;
    f->count = n;
}
static Func *lookup(Module *m, Slice name) {
    for (U i=m->imported;i<m->count;i++)
        if (same(m->fn[i]->name,name)) return m->fn[i];
    fail("missing export");
    return NULL;
}
static void load(Module *m, Slice name, Buf wasm, Module *first) {
    Slice s = {wasm.p,wasm.n}, sec[11] = {{0}};
    m->name = name;
    m->wasm = wasm;
    need(!memcmp(take(&s,8).p,"\0asm\1\0\0\0",8));
    while (s.n) {
        U id = byte(&s);
        need(id<=10 && !sec[id].p);
        sec[id] = field(&s);
    }
    Slice t = sec[1], imp = sec[2], fn = sec[3], mem = sec[5], ex = sec[7], body = sec[10];
    U nt = number(&t);
    U *arity = calloc(nt,sizeof *arity);
    need(arity);
    for (U i=0;i<nt;i++) {
        need(byte(&t)==96);
        arity[i] = number(&t);
        for (U j=0;j<arity[i];j++) need(byte(&t)==127);
        need(number(&t)==1 && byte(&t)==127);
    }
    need(number(&mem)==1 && number(&mem)==1 && number(&mem)==2);
    m->maximum = number(&mem);
    m->imported = imp.n ? number(&imp) : 0;
    U nf = number(&fn);
    need(number(&body)==nf);
    m->count = m->imported+nf;
    m->defs = calloc(nf,sizeof *m->defs);
    m->fn = calloc(m->count,sizeof *m->fn);
    need(m->defs && m->fn);
    for (U i=0;i<m->imported;i++) {
        Slice unit = field(&imp), symbol = field(&imp);
        Module *provider = first;
        while (provider!=m && !same(provider->name,unit)) provider++;
        need(provider!=m && byte(&imp)==0);
        U type = number(&imp);
        m->fn[i] = lookup(provider,symbol);
        need(type<nt && arity[type]==m->fn[i]->args);
    }
    for (U i=0;i<nf;i++) {
        U type = number(&fn);
        need(type<nt);
        Func *f = m->fn[m->imported+i] = m->defs+i;
        f->module = m;
        f->args = arity[type];
        decode(f,field(&body));
    }
    U count = number(&ex);
    while (count--) {
        Slice symbol = field(&ex);
        U kind = byte(&ex), id = number(&ex);
        if (!kind) {
            need(id>=m->imported && id<m->count);
            m->fn[id]->name = symbol;
        } else need(kind==2 && !id);
    }
    need(!t.n && !mem.n && !fn.n && !ex.n && !imp.n && !body.n);
    free(arity);
}
static void release(Module *m) {
    for (U i=m->imported;i<m->count;i++) free(m->fn[i]->code);
    free(m->defs);
    free(m->fn);
    free(m->wasm.p);
}

static Buf memory, input, prefix, body, records;
static size_t cursor;
static U selected;
static Func *refill, *write_byte;
static U read32(size_t p) {
    need(p+4<=memory.n);
    Byte *a = memory.p+p;
    return a[0] | (U)a[1]<<8 | (U)a[2]<<16 | (U)a[3]<<24;
}
static void put32(size_t p,U x) {
    need(p+4<=memory.n);
    for (U i=0;i<4;i++) memory.p[p+i] = x>>(8*i);
}

/* STREAM's two hooks. Missing record cells read zero. */
static U write_hook(U p,U b) {
    if (p==0) { need(b<input.n); return input.p[b]; }
    if (p==UINT32_MAX) {
        need(b<=1280);
        append(&prefix,memory.p+32,b);
    } else if (p==UINT32_MAX-1 || p==UINT32_MAX-2) selected = b;
    else if (p>INT32_MAX) {
        U col = (0u-p-4)/4;
        if (col>=records.n/sizeof(Buf)) grow(&records,((size_t)col+1)*sizeof(Buf));
        Buf *column = (Buf *)records.p+col;
        if (!(p&1)) return b<column->n/sizeof(U) ? ((U *)column->p)[b] : 0;
        if (selected>=column->n/sizeof(U)) grow(column,((size_t)selected+1)*sizeof(U));
        ((U *)column->p)[selected] = b;
    } else {
        need(p>=32 && p-32<=body.n);
        if (p-32==body.n) grow(&body,body.n+1);
        body.p[p-32] = b;
    }
    return 0;
}

/* Interpret the sign bit without an out-of-range conversion to int32_t.
 * The wider type also keeps INT32_MIN % -1 defined in C99. */
static int64_t signed_word(U x) {
    return (int64_t)(x ^ 0x80000000u) - 0x80000000u;
}

/* A call may relocate the value stack. Use indices across calls.
 * Only the trusted compiler's call depth consumes the C call stack. */
static U *stack;
static size_t capacity;
static U call(Func *f, size_t base) {
    if (f==refill) {
        U n = stack[base], dst = read32(0);
        need(cursor+n<=input.n && (size_t)dst+n<=memory.n);
        memcpy(memory.p+dst,input.p+cursor,n);
        cursor += n;
        return n;
    }
    if (f==write_byte) return write_hook(stack[base],stack[base+1]);
    size_t start = base+f->args+f->locals, sp = start;
    if (start+f->count>capacity) {
        capacity = 2*(start+f->count);
        stack = realloc(stack,capacity*sizeof *stack);
        need(stack);
    }
    memset(stack+base+f->args,0,f->locals*sizeof *stack);
    U pc = 0;
    while (pc<f->count) {
        Ins ins = f->code[pc++];
        U a = ins.arg, x, y;
        size_t addr;
        switch (ins.op) {
        case 2: case 3: case 11: break;
        case 4: case 13:
            need(sp>start);
            if ((stack[--sp]!=0)==(ins.op==13)) pc = a;
            break;
        case 5: case 12: pc = a; break;
        case 16: {
            need(a<f->module->count);
            Func *callee = f->module->fn[a];
            need(sp>=start+callee->args);
            sp -= callee->args;
            U result = call(callee,sp);
            stack[sp++] = result;
            break;
        }
        case 32: need(base+a<start); stack[sp++] = stack[base+a]; break;
        case 33: need(base+a<start && sp>start); stack[base+a] = stack[--sp]; break;
        case 40: case 45:
            need(sp>start);
            addr = (size_t)stack[sp-1]+a;
            need(addr<memory.n);
            stack[sp-1] = ins.op==40 ? read32(addr) : memory.p[addr];
            break;
        case 54: case 58:
            need(sp>=start+2);
            y = stack[--sp];
            addr = (size_t)stack[--sp]+a;
            need(addr<memory.n);
            if (ins.op==54) put32(addr,y);
            else memory.p[addr] = y;
            break;
        case 63: stack[sp++] = memory.n/65536; break;
        case 64:
            need(sp>start);
            x = memory.n/65536;
            y = stack[sp-1];
            stack[sp-1] = UINT32_MAX;
            if (y<=f->module->maximum-x && y<=32767-x) {
                grow(&memory,(size_t)(x+y)*65536);
                stack[sp-1] = x;
            }
            break;
        case 65: stack[sp++] = a; break;
        case 69: need(sp>start); stack[sp-1] = !stack[sp-1]; break;
        default:
            need(sp>=start+2);
            y = stack[--sp];
            x = stack[sp-1];
            if (ins.op>=72 && ins.op<=78) {
                x ^= 0x80000000u;
                y ^= 0x80000000u;
            }
            switch (ins.op) {
            case 70: x = x==y; break;
            case 71: x = x!=y; break;
            case 72: x = x<y; break;
            case 74: x = x>y; break;
            case 76: x = x<=y; break;
            case 78: x = x>=y; break;
            case 106: x += y; break;
            case 107: x -= y; break;
            case 108: x *= y; break;
            case 109: case 111: { /* i32.div_s, i32.rem_s */
                if (!y) instruction_error(f,ins.op,"integer division by zero");
                if (ins.op==109 && x==0x80000000u && y==UINT32_MAX)
                    instruction_error(f,ins.op,"integer overflow");
                int64_t lhs = signed_word(x), rhs = signed_word(y);
                x = (U)(ins.op==109 ? lhs/rhs : lhs%rhs);
                break;
            }
            case 113: x &= y; break;
            case 114: x |= y; break;
            case 115: x ^= y; break;
            case 117: x = x>>31 ? ~(~x>>(y&31)) : x>>(y&31); break;
            default: instruction_error(f,ins.op,"unsupported instruction");
            }
            stack[sp-1] = x;
        }
    }
    need(sp==start+1);
    return stack[start];
}

static void reset(Buf source) {
    memory.n = prefix.n = body.n = cursor = selected = 0;
    grow(&memory,131072);
    for (size_t i=0;i<records.n/sizeof(Buf);i++) ((Buf *)records.p)[i].n = 0;
    input = source;
}
static U run(Module *m) {
    Func *entry = lookup(m,str("run"));
    need(entry->args==1 && input.n<=INT32_MAX);
    stack[0] = input.n;
    U result = call(entry,0);
    if (result>INT32_MAX) {
        fprintf(stderr,"error %u at %u\n",0u-result,read32(24));
        fail("run");
    }
    return result;
}
static Buf extract(size_t p,size_t n) {
    Buf result = {0};
    need(p+n<=memory.n && n);
    append(&result,memory.p+p,n);
    return result;
}
static Buf filter(Module *m,Buf source) {
    reset(source);
    /* The frozen seed and bridge both declare exactly two pages. */
    need(input.n<=65536-4096);
    put32(0,4096);
    put32(4,65536);
    put32(8,65536);
    memcpy(memory.p+4096,input.p,input.n);
    return extract(65536,run(m));
}
static Buf compile(Module *m,Buf source) {
    reset(source);
    put32(0,2896);
    put32(4,32);
    put32(8,INT32_MAX-32);
    put32(1296,4096);
    U n = run(m);
    need(cursor==source.n && n>=prefix.n+body.n && n-prefix.n-body.n<=1280);
    Buf out = {0};
    append(&out,prefix.p,prefix.n);
    append(&out,memory.p+32,n-prefix.n-body.n);
    append(&out,body.p,body.n);
    return out;
}

int main(int argc,char **argv) {
    if (argc!=2) fail("usage: recover seed.wasm > twc");
    Module seed = {0}, bridge = {0};
    Buf source = file("bootstrap/module.tw");
    stack = malloc(sizeof *stack);
    need(stack && sizeof(size_t)>=8);
    load(&seed,str("seed"),file(argv[1]),&seed);
    check(seed.wasm,filter(&seed,source),"seed does not reproduce itself");
    free(source.p);
    source = file("bootstrap/bridge.tw");
    load(&bridge,str("bridge"),filter(&seed,source),&bridge);
    free(source.p);
    release(&seed);
    fprintf(stderr,"seed reproduced, bridge %zu bytes\n",bridge.wasm.n);

    /* The manifest's frontend ends at MODULE. Recheck each frontend
     * with the new compiler before using that compiler on the backend. */
    Buf plan = file("tools/twc.units"), bundle = {0};
    append(&plan,"",1);
    size_t count = 1;
    for (size_t i=0;i<plan.n;i++) count += plan.p[i]=='\n';
    Module *mods = calloc(count,sizeof *mods);
    char **paths = calloc(count,sizeof *paths);
    need(mods && paths);
    Module *front = NULL, *last = mods;
    for (char *line=strtok((char *)plan.p,"\r\n"); line; line=strtok(NULL,"\r\n")) {
        char *path = strchr(line,'=');
        need(path && last<mods+count);
        *path++ = 0;
        paths[last-mods] = path;
        source = file(path);
        Buf wasm = front ? compile(front,source) : filter(&bridge,source);
        free(source.p);
        load(last,str(line),wasm,mods);
        append(&bundle,line,strlen(line));
        append(&bundle,"\n",1);
        append(&bundle,wasm.p,wasm.n);
        if (!strcmp(line,"MODULE")) {
            front = last;
            need(!strcmp((char *)mods->name.p,"STREAM") && mods->count>=2);
            refill = mods->fn[0];
            write_byte = lookup(mods,str("write"));
            need(refill->args==1 && write_byte==mods->fn[1] && write_byte->args==2);
            for (Module *m=mods;m<=front;m++) {
                source = file(paths[m-mods]);
                check(m->wasm,compile(front,source),paths[m-mods]);
                free(source.p);
            }
            fprintf(stderr,"frontend reproduced\n");
        }
        last++;
    }
    need(front && same(last[-1].name,str("LINK")));
    append(&bundle,"END\n",4);
    /* The growable linker shares memory with EMIT and HOST. */
    reset(bundle);
    if (bundle.n>memory.n-4096) grow(&memory,((4096+bundle.n+65535)/65536)*65536);
    memcpy(memory.p+4096,bundle.p,bundle.n);
    U n = run(last-1);
    size_t out = read32(4);
    need(out==4096+bundle.n && out+n<=memory.n && n>=4);
    need(!memcmp(memory.p+out,"\177ELF",4));
    need(fwrite(memory.p+out,1,n,stdout)==n && !fflush(stdout));
    fprintf(stderr,"recovered twc: %u bytes\n",n);
    while (last!=mods) release(--last);
    release(&bridge);
    for (size_t i=0;i<records.n/sizeof(Buf);i++) free(((Buf *)records.p)[i].p);
    free(records.p); free(memory.p); free(prefix.p); free(body.p); free(stack);
    free(plan.p); free(paths); free(mods); free(bundle.p);
    return 0;
}
