const test = require('node:test');
const assert = require('node:assert/strict');
const {build,compile,read} = require('../compiler');
const modules = build();
const bytes = read('../src/libwat/bytes.tw').toString();
const suffix = read('../examples/borrow.tw').toString();
function compileSource(src,block=1) {
    return compile(Buffer.from(src),modules,block);
}
function run(src) {
    return new WebAssembly.Instance(new WebAssembly.Module(compileSource(src))).exports.run;
}
const program = body=>' export fn run(n:i32)->i32{'+body+'}';

for (const mode of ['frames','frames auto','frames area32','memory64 2 frames']) {
    test(mode+' forwards slices and reborrows through recursion',()=>{
        const src=suffix.replace('frames auto',mode);
        assert.deepEqual(compileSource(src),compileSource(src,128));
        const f=run(src);
        assert.deepEqual([0,1,2,3,4,5].map(n=>f(n)),[142,42,32,20,0,0]);
    });

    test(mode+' borrows packed fields and fixed subarrays with exact stride',()=>{
        const f=run(mode+' struct P{tag:u8,value:i64} '+
            'fn read(p:[]P,m:[][2]i32,k:i32)->i32{return p[k].tag+wrap32(p[k].value>>32)+m[k][1]}'+
            program('let a:[2]P=[] a[1]=P{tag:2,value:i64(10)<<32} '+
                'let m:[2][2]i32=[[1,2],[3,30]] return read(a,m,n)'));
        assert.equal(f(1),42);
        for(const n of [-1,2]) assert.throws(()=>f(n),WebAssembly.RuntimeError);
    });

    test(mode+' passes two aliases without losing the outer call cursor',()=>{
        const f=run(mode+' '+bytes+
            'fn check(a:[]u8,n:i32,b:[]u8,k:i32=1)->i32{return n+k+equalBytes(a,b)}'+
            program('let s="abc\\0d" let pair:[]u8=s[1:3] let empty="" '+
                'return check(pair,s.indexByte(0),b=pair)+s.startsWith(empty)+equalBytes(empty,empty)'));
        assert.equal(f(0),7);
    });

    test(mode+' keeps a by-value copy separate from two overlapping borrows',()=>{
        const f=run(mode+' fn mix(x:[]i32,y:[3]i32,z:[]i32)->i32{'+
            'y[1]=2 return x[1]+y[1]+z[0]}'+
            program('let a:[3]i32=[0,20,0] let tail:[]i32=a[1:] return mix(a,a,tail)'));
        assert.equal(f(0),42);
    });

    test(mode+' borrows whole arrays as receivers and observes changes between calls',()=>{
        const f=run(mode+' fn get(a:[]i32,i:i32=0)->i32{return a[i]}'+
            program('let a:[2]i32=[10,20] let b:[]i32=a[1:] let x=a.get(1) a[1]=22 return x+b.get()'));
        assert.equal(f(0),42);
    });
}

test('direct calls require no payload space and area32 reserves exactly two input words',()=>{
    const src=' fn last(a:[]u8)->i32{let k=a.len-1 return a[k]}'+
        program('let a:[4096]u8=[] a[4095]=42 return last(a)');
    for (const mode of ['frames 4096','frames 4096 auto','frames 4108 area32'])
        assert.equal(run(mode+src)(0),42);
    assert.throws(()=>run('frames 4104 area32'+src),{status:27});
});

test('borrowed parameters reject stores, escapes and untrusted descriptors',()=>{
    const tail=program('return n');
    for(const [src,status] of [
        ['fn f(x:[]i32)->i32{return x.len}'+tail,26],
        ['frames export fn run(x:[]i32)->i32{return x.len}',31],
        ['frames area32 export area32 fn run(x:[]i32)->i32{return x.len}',31],
        ['frames area32 import "lib" "f" fn f(x:[]u8)->i32 '+tail,31],
        ['frames struct Box{value:[]i32} '+tail,31],
        ['frames fn f(x:[]u8=[])->i32{return x.len}'+tail,31],
        ['frames fn f(x:[]u8)->[]u8{return x}'+tail,31],
        ['frames fn f()->[]i32{let a:[1]i32=[1] return a[:]}'+tail,31],
        ['frames fn f(x:[]u8)->(i32,[]u8){return 0,x}'+tail,31],
        ['frames fn f(x:[][]u8)->i32{return 0}'+tail,31],
        ['frames fn f(x:[]i32)->i32{x[0]=4 return x[0]}'+tail,12],
        ['frames auto struct P{x:i32} fn f(s:[]P)->i32{s[0].x=1 return 0}'+tail,12],
        ['frames area32 fn f(x:[]i32)->i32{x=[] return 0}'+tail,12],
        ['frames fn f(x:[]i32)->i32{return x}'+tail,24],
        ['frames fn f(x:[]i32)->i32{let s:[]i32=x s[0]=9 return 0}'+tail,12],
        ['frames fn f(a:[]u8)->i32{return a.len}'+program('view v=[0,1] return f(v)'),24],
        ['frames fn f(a:[]u8)->i32{return a.len}'+program('return f([])'),24],
        ['frames fn f(a:[]u8)->i32{return a.len}'+program('return f(n)'),24],
        ['frames fn f(a:[]u8)->i32{return a.len}'+program('if n {let x="z"} return f(x)'),24]
    ]) assert.throws(()=>compileSource(src),{status},src);
    assert.throws(()=>compileSource('frames fn f(a:[]u8)->i32{return a.len}'+
        program('let x:[4]i8=[] return f(x)')),/expected \[\]u8, got \[4\]i8/);
});
