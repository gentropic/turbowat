const test = require('node:test');
const assert = require('node:assert/strict');
const {build,compile} = require('../compiler');
const modules = build();
const wasm = src=>compile(Buffer.from(src),modules);
const run = src=>new WebAssembly.Instance(new WebAssembly.Module(wasm(src))).exports.run;

const points = `
    struct Point { x:i32, y:i32 }
    const A = Point{x:10,y:20}
    const B:Point = Point{x:A.y,y:A.x+1}
    const List:[2]Point = [A,B]
    const Index = List.len-1
    const C = List[Index]
    struct Box { p:Point, items:[2]Point }
    const Default = Box{p:C,items:List}
`;

for (const mode of ['', 'frames auto ', 'frames area32 ']) {
    test((mode||'direct ')+'record and array defaults share values without aliasing',()=>{
        const f=run(mode+points+`
            fn sum(p:Point=Point{x:B.x,y:2},a:[2]Point=[C,A],k:i32=1)->i32 {
                return p.x+p.y+a[1].x+k
            }
            export fn run(n:i32)->i32 {
                let x = C
                x.y=n
                let a:[2]Point=Default.items
                a[1]=A
                return sum(k=n)+sum(A,List)+sum(p=Default.p)+x.y+a[1].x+C.y
            }`);
        assert.equal(f(3),32+3+51+42+3+10+11);
    });
    test((mode||'direct ')+'constant receivers use the selected record',()=>{
        const f=run(mode+points+`
            fn Point.sum(p:Point,bias:i32=1)->i32{return p.x+p.y+bias}
            export fn run(n:i32)->i32 {
                return A.sum()+Default.items[Index].sum(bias=n)
            }`);
        assert.equal(f(3),65);
    });
    test((mode||'direct ')+'nested defaults and aggregate returns',()=>{
        const f=run(mode+points+`
            fn make()->Box { return Default }
            fn change(b:Box=Default)->i32 {
                let a=b
                a.items[0].x=99
                return b.items[0].x
            }
            export fn run(n:i32)->i32 {
                let a=make()
                a.items=List
                a.items[0].x=n
                let b:Box=Default
                return a.items[0].x + b.items[0].x + change() + change(Default)
            }`);
        assert.equal(f(12),42);
        assert.equal(f(5),35);
    });
}

test('packed and wide leaves preserve byte layout and fresh defaults',()=>{
    const f=run(`frames area32
        struct Row { tag:u8, code:i64, flag:bool }
        const R = Row{tag:255,code:(1<<40)+9,flag:1}
        const Rows:[2]Row = [R,R]
        fn read(a:[2]Row=Rows,n:i32=0)->i32 {
            let b=a
            b[0].tag=0
            return a[0].tag+wrap32(a[1].code>>32)+a[0].flag+n
        }
        export fn run(n:i32)->i32 { return read(n=n)+read([R,Rows[0]]) }`);
    assert.equal(f(2),1026);
});

test('large zero subtrees stay compact and statically selectable',()=>{
    const source=n=>points+`const Z:[${n}]Box=[]
        const Sub = Z[0].items
        export fn run(n:i32)->i32{return Sub[1].y+Z[0].items.len}`;
    assert.deepEqual(wasm(source(1)),wasm(source(100000)));
    assert.equal(run(source(100000))(0),2);
});

test('invalid aggregate declarations and unused defaults fail before use',()=>{
    for (const bad of [
        'const Bad:Point=Point{y:1,x:2}', 'const Bad:Point=Point{x:1}',
        'const Bad:Point=Point{x:1,y:2,z:3}', 'const Bad:[2]Point=[A]',
        'const Bad:[1]Point=[A,B]', 'const Bad:[2]i32=[A,1]',
        'const Bad:[2]u8=[1,256]', 'const Bad:[2]i32=[1,1/0]',
        'const Bad=List[2]', 'const Bad=Default.p.missing', 'const Bad=A+1',
        'const Bad:i32=List','const Point=A', 'const Bad:Point=Bad',
        'struct Other{x:i32,y:i32} const Bad:Other=A',
        'fn f(x:[2]Point=[A])->i32{return 1}',
        'fn f(x:Point=Point{x:0,y:1/0})->i32{return 1}',
        'fn f(x:i32,y:Point=Point{x:x,y:0})->i32{return x}',
        'fn f(x:Point=List)->i32{return 1}'
    ]) assert.throws(()=>wasm(points+bad+' export fn run(n:i32)->i32{return n}'),/Compiler error/,bad);
});

test('omitted aggregate defaults can precede required parameters',()=>{
    for(const mode of ['','frames ','frames auto ','frames area32 ']) {
        const src=mode+points+`
            fn f(x:Point=A,y:i32,z:[2]Point=List)->i32{return x.x+y+z[1].x}
            export fn run(n:i32)->i32{return f(y=n)+f(z=[A,A],y=n)}
        `;
        assert.equal(run(src)(1),52);
    }
});

test('initialization stack survives deep records and repeated references',()=>{
    let defs='struct Leaf{x:i32} const A=Leaf{x:37} ';
    let name='Leaf', literal='A';
    for(let i=0;i<180;i++) {
        defs+='struct T'+i+'{p:'+name+'} ';
        name='T'+i;
        literal=name+'{p:'+literal+'}';
    }
    const path='.p'.repeat(180)+'.x';
    const f=run(defs+'const B='+literal+' const Alias=B '+
        'fn pick(v:'+name+'=Alias)->i32{return v'+path+'} '+
        'export fn run(n:i32)->i32{return pick()+Alias'+path+'}');
    assert.equal(f(0),74);
});

test('a nested constant can initialize a local, an assignment and a returned tuple',()=>{
    const f=run('frames area32 '+points+`
        fn split()->(Point,[2]Point) { return Default.p,Default.items }
        export fn run(n:i32)->i32 {
            let p,items=split()
            items[0]=p
            let other=Default
            other.items[1]=A
            other.items=Default.items
            return items[0].y+other.items[1].x+List[1].y
        }`);
    assert.equal(f(0),42);
});

test('build settings bind declared i32 constants before folding and preserve source offsets',()=>{
    const configured = (src,constants)=>compile(Buffer.from(src),modules,1,undefined,undefined,
        {constants,directLimit:4});
    const body = 'const Derived = Size+Bias fn f(n:i32=Derived)->i32{return n} '+
        'export fn run(n:i32)->i32{return f()}';
    const input = '// const Size=123\nconst Side=0 const Size=65536 const Bias=0 '+body;
    const settings = {Bias:-5,Size:47};
    assert.deepEqual(configured(input,settings),wasm('const Side=0 const Size=47 const Bias=-5 '+body));
    assert.equal(run(input)(0),65536);
    assert.throws(()=>configured(input,{Size:1,Missing:0}),{status:3});
    assert.throws(()=>configured(input,{Size:2**31}),/i32/);
    assert.throws(()=>configured('const Size:u8=1',{Size:2}),{status:24});
    assert.throws(()=>configured('const Size=1/0',{Size:2}));
    const broken = input+' ???';
    assert.throws(()=>configured(broken,settings),{offset:broken.indexOf('?')});
});

test('inferred dimensions and shorthand fields agree with explicit construction',()=>{
    const source=require('node:fs').readFileSync(require.resolve('../examples/inferred.tw'),'utf8');
    const explicit=source.replace('Axes =','Axes:[2]Point =')
        .replace('rows =','rows:[2][2]Point =').replace('totals =','totals:[2]i32 =')
        .replaceAll('{x,y}','Point{x:x,y:y}').replaceAll(', {x:',', Point{x:');
    for(const mode of ['', 'frames', 'frames auto', 'frames area32','memory64 2 frames']) {
        const infer=source.replace('frames auto',mode), typed=explicit.replace('frames auto',mode);
        const actual=compile(Buffer.from(infer),modules,1);
        assert.deepEqual(actual,wasm(infer));
        const a=run(infer), b=run(typed);
        for(const n of [-20,0,100]) {
            assert.equal(a(n),42+2*n);
            assert.equal(a(n),b(n));
        }
    }
});

test('the first inferred expression runs once, before the remaining elements',()=>{
    for (const mode of ['frames', 'frames auto', 'frames area32']) {
        const f=run(mode+`
            fn tick()->i32 { store32(0,load32(0)+1) return load32(0) }
            fn pair(x:i32,y:i32)->i32 { return x*10+y }
            export fn run(n:i32)->i32 {
                store32(0,0)
                let a=[[pair(tick(),tick()), // , ] }
                        tick()], [tick(),tick()]]
                let b=[a.len,',',']']
                return a[0][0]*1000+a[0][1]*100+a[1][0]*10+a[1][1]+b[0]
            }`);
        assert.equal(f(0),12347);
    }
});

test('inferred and contextual records share the default, copy and replacement paths',()=>{
    const src=`
        struct Pair { x:i32,y:i32 }
        const x=20
        const y=22
        const P:Pair={x,y}
        const Grid=[[P,{x,y}],[P,P]]
        fn pick(p:Pair={x,y})->i32{return p.x+p.y}
        export fn run(n:i32)->i32 {
            let src=Grid
            let a=[src[0],src[1]]
            let b:Pair={x,y}
            b={x:n,y}
            a[0][0]={x,y:n}
            return pick()+b.x+a[0][0].y+src[0][0].y
        }`;
    for (const mode of ['', 'frames', 'frames area32']) assert.equal(run(mode+src)(3),70);
});

test('the inferred first leaf keeps its width and subsequent stores are checked',()=>{
    const f=run(`frames area32
        const Big=[4294967296i64,2]
        export fn run(n:i32)->i32 {
            let a=[Big[0]+n,2]
            let small:u8=39
            let b=[small,n]
            return i32(a[0]>>32)+i32(a[1])+b[0]
        }`);
    assert.equal(f(1),42);
    assert.throws(()=>f(256),WebAssembly.RuntimeError);
    assert.equal(run('frames export fn run(n:i32)->i32{view v=[0,42] let a=[v.len,n] return a[0]}')(1),42);
});

test('untyped empty, ragged and mismatched literals fail at compile time',()=>{
    for(const decl of ['const E=[]','const E=[[],[1]]'])
        assert.throws(()=>wasm(decl+' export fn run(n:i32)->i32{return n}'),/empty array needs a type/);
    for(const value of ['[]','[[1],[2,3]]','[[1,2],[3]]','[1,2i64]','[A,Default]',
        '[A,{y:1,x:2}]','[A,{x,y}]','[n,]','[n','[n+1 n,2]','[1,2)']) {
        assert.throws(()=>wasm(points+'export fn run(n:i32)->i32{let a='+value+' return n}'),
            /Compiler error/,value);
    }
    assert.equal(run('export fn run(n:i32)->i32{let a=[[1,2],[]] return a[1][1]}')(0),0);
});

test('inference crosses refills with deep shapes and large element counts',()=>{
    const depth=96;
    const nest='['.repeat(depth)+'n'+']'.repeat(depth);
    const path='[0]'.repeat(depth);
    const list=Array.from({length:513},(_,i)=>i).join(',');
    const text='const Numbers=['+list+'] export fn run(n:i32)->i32{let a='+nest+
        ' let b=[a,a] return b[1]'+path+'+Numbers[512]}';
    const bytes=compile(Buffer.from(text),modules,1);
    assert.deepEqual(bytes,wasm(text));
    assert.equal(new WebAssembly.Instance(new WebAssembly.Module(bytes)).exports.run(1),513);
});
