const test = require('node:test');
const assert = require('node:assert/strict');
const {build,compile,compileUnit,read,filter,backend} = require('../compiler');
const {nativeMemory,limits,validateOutput} = require('../compiler/memory');
const modules = build();
const {link} = require('../compiler/link');
const {units} = require('../examples/geometry/link');
const wasm = text=>compile(Buffer.from(text),modules,1);
const instantiate = text=>new WebAssembly.Instance(new WebAssembly.Module(wasm(text))).exports;
const program = body=>' export fn run(n:i32) -> i32 { '+body+' }';

test('the compiler workspace and application declaration are independent',()=>{
    const small = {};
    for (const [name,code] of Object.entries(modules)) {
        const {end} = limits(code);
        small[name] = Buffer.from(code);
        small[name].fill(1,end-2,end);
    }
    const source = Buffer.from('memory 65536'+program('return memsize()'));
    assert.deepEqual(compile(source,small),compile(source,modules));
});

test('page declarations use full LEBs and preserve fixed defaults',()=>{
    const body = program('return memsize()');
    assert.deepEqual(wasm(body),wasm('memory 2 2'+body));
    for (const min of [0,1,127,128,16383,16384,65536])
        assert.deepEqual(nativeMemory(wasm('memory '+min+' 65536'+body)),{min,max:65536});
    for (const decl of ['memory','memory 3 2','memory 65537','memory 2147483648',
                        'memory 0 frames','memory 1 frames 3','memory 1 frames 65540'])
        assert.throws(()=>wasm(decl+body),{status:29});
});

test('zero initial pages, failure atomicity and persistent growth',()=>{
    const {run,memory} = instantiate('memory 0 3'+program('return memgrow(n)'));
    for (const [delta,old] of [[0,0],[1,0],[-1,-1],[3,-1],[2,1],[1,-1],[0,3]])
        assert.equal(run(delta),old);
    assert.equal(memory.buffer.byteLength,196608);
});

test('frames and views respect the current size and raw origin',()=>{
    for (const kind of ['memory','memory64']) {
        const {run,memory} = instantiate(kind+' 1 2 frames 400'+program(
            'let a:[100]i32=[] a[99]=9 let old=memgrow(1) view v=[n,1] '+
            'store8(n,a[99]) let i=0 let x=0 x+=v[i] return x'));
        assert.equal(run(131071-400),9);
        assert.equal(new Uint8Array(memory.buffer)[131071],9);
        for (const p of [131072-400,-1]) assert.throws(()=>run(p),WebAssembly.RuntimeError);
    }
});

test('Memory64 uses high and low words above 4 GiB',()=>{
    const src = 'memory64 1 65537'+program(
        'let old=memgrow(65536) store32p(1,4,n) store8p(1,8,3) return load32p(1,4)+load8p(1,8)');
    assert.throws(()=>nativeMemory(wasm(src)),/Memory64/);
    assert.equal(instantiate(src).run(39),42);
});

test('cross compilation preserves Memory64 limits beyond engine capacity',()=>{
    const bytes = wasm('memory64 1 2147483647'+program('return memsize()'));
    assert.equal(limits(bytes).max,2147483647);
    bytes[bytes.length-1] = 255;
    assert.throws(()=>validateOutput(bytes),/Invalid Wasm/);
});

test('large array indices and compact zero fill',()=>{
    const {run} = instantiate('memory 3'+program(
        'let a:[40000]i32=[] a[39999]=42 let r=a[n] a=[] return r+a[39999]'));
    assert.equal(run(39999),42);
    assert.throws(()=>run(40000),WebAssembly.RuntimeError);
    assert.throws(()=>wasm('memory 65536 struct P { x:i32,y:i32,z:i32 }'+
        program('let a:[178956971]P=[] return 1')),{status:27});
});

test('host grows its body store past 64 KiB',()=>{
    const code = compile(Buffer.from(program('n=n+1 '.repeat(12000)+'return n')),modules);
    assert.ok(code.length>65536);
    assert.equal(new WebAssembly.Instance(new WebAssembly.Module(code)).exports.run(1),12001);
});

test('arena checks growth, alignment, overflow and stale handles',()=>{
    const {run} = instantiate('memory 1 3 frames 4096\n'+read('../src/libwat/arena.tw')+
        program('let ok=arenaInit(0,300000,4096) let mark=arenaMark(0) let e=arenaEpoch(0) '+
        'let p=arenaAlloc(0,70000,64) ok=ok & (p==64) & arenaLive(0,p,70000,e) '+
        'ok=ok & (arenaAlloc(0,130000,4)==-1) & (arenaMark(0)==70064) '+
        'ok=ok & (arenaAlloc(0,-1,4)==-1) & (arenaAlloc(0,4,3)==-1) '+
        'ok=ok & arenaRewind(0,mark,e) & (arenaAlloc(0,70000,64)==64) '+
        'return ok & !arenaLive(0,p,4,e) & !arenaRewind(0,mark,e)'));
    assert.equal(run(0),1);
});

test('ELF reserves the declared maximum including the growth counter',()=>{
    const code = filter(backend('x86_64',modules),wasm('memory 2 65536'+program('return memgrow(n)')));
    const image = filter(backend('pack64',modules),code,{min:2,max:65536});
    assert.equal(image.readBigUInt64LE(160),2n**32n+4096n);
});

test('generated interfaces retain source arguments, private IDs and import aliases',()=>{
    const decl = 'struct Point { x:i32,y:i32 } struct Line { points:[2]Point } ';
    const provider = 'struct Hidden { n:i32 } '+decl+
        'fn private(a:i32,b:i32)->i32 { return a+b } '+
        'export fn sum(line:Line)->i32 { return private(line.points[0].x,line.points[1].y) }';
    const client = decl+'import "geometry" "sum" fn total(l:Line)->i32 '+
        program('return total(Line { points:[Point { x:n,y:0 },Point { x:0,y:2 }] })');
    const make = (name,text)=>compileUnit(name,Buffer.from(text),modules,1);
    const geometry = make('geometry',provider);
    const main = make('main',client);
    assert.deepEqual(geometry.wasm,wasm(provider));
    assert.deepEqual(geometry,compileUnit('geometry',Buffer.from(provider),modules,64));
    assert.equal(geometry.interface.types.length,4);
    assert.equal(geometry.interface.exports[0].index,1);
    assert.equal(main.interface.imports[0].params.length,1);
    assert.equal(main.interface.imports[0].arity,4);
    assert.equal(link({main,geometry}).main.run(40),42);
    for (const [source,message] of [
        [client.replaceAll('Point','Other'),/expected Other, got Point/],
        [client.replace('x:i32,y:i32','y:i32,x:i32').replaceAll('x:n,y:0','y:0,x:n')
            .replaceAll('x:0,y:2','y:2,x:0'),/expected y, got x/],
        [client.replace('[2]Point','[1][2]Point')
            .replace('points:[Point','points:[[Point').replace('2 }]','2 }]]'),/expected \[1\], got \[2\]/]
    ]) assert.throws(()=>link({main:make('main',source),geometry}),message);
});

test('ABI benchmark fixtures agree on the original and modified points',()=>{
    const cases = require('../tools/bench-abi').cases(modules);
    for (const {row,run} of cases) {
        if (!run) {
            assert.equal(row.mode,'direct');
            assert.ok(row.error);
            continue;
        }
        assert.equal(run(7),42);
        if (row.mode==='area32') assert.equal(row.parameters,2);
    }
});

test('area32 uses two offsets even when an argument spans a page',()=>{
    for (const count of [2,16385]) {
        const text = 'memory 3 frames 150000 area32 '+
            'fn sum(a:['+count+']i32,x:i32,y:i32)->i32 { a[0]=x return a[0]+a['+(count-1)+']+y } '+
            program('let a:['+count+']i32=[] a['+(count-1)+']=n return sum(a,1,2)+a[0]');
        const binary = wasm(text);
        // Type section, padded length, then the private and public signatures.
        assert.deepEqual([...binary.subarray(14,26)],[2,96,2,127,127,1,127,96,1,127,1,127]);
        const {run} = new WebAssembly.Instance(new WebAssembly.Module(binary)).exports;
        assert.equal(run(39),42);
        assert.equal(run(0),3);
    }
});

test('automatic calls price aggregate width, scalar packing and return copies',()=>{
    for (const [width,delta,record,choice] of [
        [2,false,false,'direct32'], [4,false,false,'area32'],
        [4,true,false,'direct32'], [5,true,false,'area32'],
        [5,true,true,'direct32'], [8,true,true,'area32']
    ]) {
        const shape = '['+width+']i32';
        const head = 'frames auto struct P { x:i32 } fn f(a:'+shape+
            (delta?',d:i32':'')+')->'+(record?'P':'i32')+' { let x=a[0]'+(delta?'+d':'')+
            ' return '+(record?'P { x:x }':'x')+' }';
        const source = head+program('let a:'+shape+'=[] a[0]=n let r=f(a'+(delta?',1':'')+
            ') return r'+(record?'.x':''));
        assert.deepEqual(wasm(source),wasm(source.replace('fn f','fn '+choice+' f')));
        assert.equal(instantiate(source).run(41),delta?42:41);
    }
});

test('auto accounts for a separate copy loop per aggregate',()=>{
    const src = 'frames auto fn pick(a:[3]i32,b:[3]i32,d:i32)->i32 { return a[1]+b[2]+d }'+
        program('let v:[3]i32=[1,2,3] return pick(v,v,n)');
    assert.deepEqual(wasm(src),wasm(src.replace('fn pick','fn direct32 pick')));
    assert.equal(instantiate(src).run(37),42);
});

test('auto leaves room for the original and honors forced calls',()=>{
    const src = 'frames 64 auto fn f(x:[8]i32)->i32 { return x[7] }'+
        program('let a:[8]i32=[] a[7]=n return f(a)');
    assert.deepEqual(wasm(src),wasm(src.replace('fn f','fn direct32 f')));
    assert.equal(instantiate(src).run(42),42);
    const roomy = src.replace('64 auto','68 auto');
    assert.deepEqual(wasm(roomy),wasm(roomy.replace('fn f','fn area32 f')));
    assert.deepEqual(wasm(roomy.replace('fn f','fn direct32 f')),wasm(roomy.replace(' auto','')));
    assert.throws(()=>wasm(src.replace('fn f','fn area32 f')),{status:27});
    assert.throws(()=>wasm(src.replace('64 auto','28 auto')),{status:27});
    assert.throws(()=>wasm('memory64 2 '+src),{status:29});
});

test('automatic recursive calls keep one convention and recover after exhaustion',()=>{
    const src = `frames 112 auto
        fn descend(a:[8]i32,n:i32)->i32 {
            let x=a[0]
            if n { x=x+descend(a,n-1) }
            return x
        }`+program('let a:[8]i32=[] a[0]=21 return descend(a,n)');
    assert.deepEqual(wasm(src),wasm(src.replace('fn descend','fn area32 descend')));
    const {run} = instantiate(src);
    assert.equal(run(1),42);
    assert.throws(()=>run(2),WebAssembly.RuntimeError);
    assert.equal(run(0),21);
});

test('auto keeps only two physical parameters for long scalar lists',()=>{
    const params = Array.from({length:1000},(_,i)=>'p'+i+':i32');
    const src = 'frames auto fn ends('+params.join(',')+')->i32 { return p0+p999 }'+
        program('return ends('+params.map((_,i)=>i===999?'2':'n').join(',')+')');
    assert.deepEqual(wasm(src),wasm(src.replace('fn ends','fn area32 ends')));
    assert.equal(instantiate(src).run(40),42);
});

test('auto lays out compact rows in both directions and preserves published entries',()=>{
    const text = `frames area32 auto struct P { x:i32,y:i32 }
        fn auto(a:i32,p:P,b:i32)->i32 { return a+p.x+p.y+b }
        fn pick(x:i32,a:[8]P,y:i32,p:P)->i32 { return auto(x,a[7],y)+p.x }
        export area32 fn total(a:[8]P)->i32 { return pick(1,a,2,a[0]) }
        export fn run(n:i32)->i32 { let a:[8]P=[] a[7].x=n return total(a) }`;
    const automatic = unit('a',text);
    const manual = unit('a',text.replace('area32 auto','area32')
        .replace('fn auto','fn direct32 auto').replace('fn pick','fn area32 pick'));
    assert.deepEqual(automatic,manual);
    assert.equal(link({a:automatic}).a.run(39),42);
});

test('auto preserves area imports and exports even for scalar signatures',()=>{
    const client = 'frames area32 auto import "lib" "inc" fn inc(n:i32)->i32 '+
        'fn twice(n:i32)->i32 { return inc(inc(n)) }'+program('return twice(n)');
    const provider = 'frames area32 auto export area32 fn inc(n:i32)->i32 { return n+1 }';
    const main = unit('main',client), lib = unit('lib',provider);
    assert.deepEqual(main,unit('main',client.replace(' auto','').replace('fn twice','fn direct32 twice')));
    assert.deepEqual(lib,unit('lib',provider.replace(' auto','')));
    assert.equal(link({main,lib}).main.run(40),42);
});

test('the same scene operation works with every combination of four private forms',()=>{
    const text = read('../examples/abi/mixed.tw').toString().replaceAll('[100]','[4]');
    for (let mask=0;mask<16;mask++) {
        let i = 0;
        const source = text.replace(/fn (direct32|area32) /g,
            ()=>mask & (1<<i++) ? 'fn area32 ' : 'fn direct32 ');
        assert.equal(i,4);
        const {run} = instantiate(source);
        assert.equal(run(5),2442,'mask '+mask);
        assert.equal(run(-19),42,'mask '+mask);
    }
});

test('mixed calls preserve sibling snapshots, empty calls and nested literal cursors',()=>{
    const text = `frames area32
        struct P { x:i32, y:i32 }
        fn direct32 zero()->P { return P { x:0,y:1 } }
        fn area32 one()->P { return P { x:1,y:2 } }
        fn direct32 point(n:i32)->P { return P { x:n,y:n+1 } }
        fn pair(a:P,b:P)->[2]P { return [a,b] }
        fn direct32 sum(p:[2]P)->i32 { return p[0].x+p[1].y }
        fn total(p:[2]P,n:i32)->i32 { return sum(p)+n }
        export fn run(n:i32)->i32 {
            return total([point(n),zero()],sum(pair(point(n),one()))+sum(pair(one(),point(1))))
        }`;
    const {run} = instantiate(text);
    assert.equal(run(18),42);
    assert.equal(run(0),6);
});

test('private overrides preserve default signatures and contextual identifiers',()=>{
    const body = ' fn bump(n:i32)->i32 { return n+1 }'+program('return bump(n)');
    const direct = wasm('frames'+body);
    const area = wasm('frames area32'+body);
    assert.notDeepEqual(direct,area);
    assert.deepEqual(wasm('frames area32'+body.replace('fn bump','fn direct32 bump')),direct);
    assert.deepEqual(wasm('frames'+body.replace('fn bump','fn area32 bump')),area);
    const names = 'frames fn area32(n:i32)->i32 { return n+1 } '+
        'fn direct32(n:i32)->i32 { return area32(n) }'+program('return direct32(n)');
    assert.equal(instantiate(names).run(41),42);
    assert.throws(()=>wasm('memory64 2 frames'+body.replace('fn bump','fn area32 bump')),{status:29});
    assert.throws(()=>wasm(body.replace('fn bump','fn area32 bump')));
});

test('private helpers can change form without changing cross-unit entries',()=>{
    const a = unit('a',`frames area32 struct P { x:i32 }
        import "b" "inc" fn inc(p:P)->P
        fn direct32 take(p:P)->i32 { return p.x }
        export fn run(n:i32)->i32 { return take(inc(P { x:n })) }`);
    const text = `frames area32 struct P { x:i32 }
        fn direct32 next(p:P)->P { return P { x:p.x+1 } }
        export area32 fn inc(p:P)->P { return next(p) }`;
    const b = unit('b',text);
    const other = unit('b',text.replace('direct32','area32'));
    assert.deepEqual(b.interface.exports,other.interface.exports);
    for (const lib of [b,other]) assert.equal(link({a,b:lib}).a.run(41),42);
});

test('area32 packs nested literals, empty inputs and sibling results in order',()=>{
    const text = 'frames area32 struct P { x:i32, y:i32 } '+
        'fn origin()->P { return P { x:1,y:2 } } '+
        'fn point(n:i32)->P { return P { x:n,y:n+1 } } '+
        'fn score(a:[2]P,b:[2]i32,c:i32)->i32 { return a[0].y+a[1].x+b[1]+c } '+
        program('store32(0,3) return score([origin(),point(n)],[],load32(0)+(n*2))');
    const {run} = instantiate(text);
    assert.equal(run(10),35);
    assert.equal(run(1),8);
    assert.throws(()=>wasm(text.replace('frames','memory64 2 frames')),{status:29});
    assert.throws(()=>wasm(text.replace('point(n)]','n]')),{status:24});
});

test('private results survive sibling calls and stay out of the public signature',()=>{
    for (const kind of ['memory','memory64']) {
        const source = kind+' 2 frames 256 struct P { x:i32 } '+
            'fn make(n:i32)->P { return P { x:n } } '+
            'fn add(a:P,b:P)->i32 { return a.x+b.x } '+
            program('return add(make(n),make(n+2))');
        let run;
        if (kind==='memory64') {
            run = instantiate(source).run;
        } else {
            const main = compileUnit('main',Buffer.from(source),modules,1);
            assert.equal(main.interface.exports.length,1);
            run = link({main}).main.run;
        }
        assert.equal(run(20),42);
        assert.equal(run(0),2);
    }
});

test('generated graphs reject stale, mixed or contradictory interfaces',()=>{
    const src = Buffer.from('struct P { x:i32 } export fn run(p:P)->i32 { return p.x }');
    const unit = ()=>compileUnit('main',src,modules);
    for (const [edit,message] of [
        [m=>m.format='tw.interface/2.0',/version/],
        [m=>m.form='area32',/form/],
        [m=>m.memory.max++,/memory/],
        [m=>m.exports[0].index++,/signature/],
        [m=>m.exports[0].params.push(0),/signature/],
        [m=>m.types[1].fields[0][1]=1,/cyclic/]
    ]) {
        const main = unit();
        edit(main.interface);
        assert.throws(()=>link({main}),message);
    }
    const main = unit();
    assert.throws(()=>link({other:main}),/misnamed/);
    assert.throws(()=>link({main,other:{wasm:main.wasm}}),/missing/);
    main.wasm = wasm(program('return n+1'));
    assert.throws(()=>link({main}),/stale/);
});

test('source records cross units by value with explicit flat signatures',()=>{
    const decl = 'struct Point { x:i32,y:i32 } ';
    const point = {name:'geometry.Point',fields:[['x','i32'],['y','i32']]};
    const sig = {passing:'flat',params:Array(9).fill(point),result:'i32'};
    const params = sig.params.map((_,i)=>'p'+i+':Point').join(',');
    const args = sig.params.map(()=>'p').join(',');
    const specs = {
        geometry:{exports:{sum:sig},wasm:wasm(decl+
            'export fn sum('+params+')->i32 { p0.x = 9 return p0.x+p8.x+p8.y }')},
        main:{imports:{geometry:{sum:structuredClone(sig)}},wasm:wasm(decl+
            'import "geometry" "sum" fn sum('+params+')->i32 '+
            program('let p = Point { x:n,y:1 } return sum('+args+')+p.x'))}
    };
    assert.equal(link(specs).main.run(16),42);
    delete specs.main.imports.geometry.sum.passing;
    assert.throws(()=>link(specs),/Incompatible/);
    specs.main.imports.geometry.sum = sig;
    sig.params.pop();
    assert.throws(()=>link(specs),/flat signature/);
});

test('flat array signatures check each dimension across units',()=>{
    const sig = {passing:'flat',params:[{count:2,element:{count:3,element:'i32'}}],result:'i32'};
    const specs = {
        rows:{exports:{pick:sig},wasm:wasm('export fn pick(a:[2][3]i32)->i32 { return a[1][2] }')},
        main:{imports:{rows:{pick:structuredClone(sig)}},wasm:wasm(
            'import "rows" "pick" fn pick(a:[2][3]i32)->i32 '+
            program('return pick([[],[1,2,n]])'))}
    };
    assert.equal(link(specs).main.run(42),42);
    specs.main.imports.rows.pick.params[0] = {count:3,element:{count:2,element:'i32'}};
    assert.throws(()=>link(specs),/Incompatible/);
});

test('record linkage checks nominal identity, order and physical signatures',()=>{
    const specs = units();
    assert.equal(link(specs).main.run(18),42);
    const desc = specs.geometry.exports.move;
    const other = structuredClone(desc);
    specs.main.imports.geometry.move = other;
    other.params[0].name = 'other.Point';
    assert.throws(()=>link(specs),/Incompatible/);
    other.params[0].name = 'geometry.Point';
    other.params[0].fields.reverse();
    assert.throws(()=>link(specs),/Incompatible/);
    specs.main.imports.geometry.move = desc;
    specs.main.wasm = wasm('import "geometry" "move" fn move(x:i32)->i32'+program('return move(n)'));
    assert.throws(()=>link(specs),/arity/);
});

const areaUnits = require('../examples/abi/area').units;
const unit = (name,text)=>compileUnit(name,Buffer.from(text),modules,1);

test('generated area32 copies a scene across memories and returns the changed vertex',()=>{
    const specs = areaUnits(modules);
    for (const [name,spec] of Object.entries(specs)) {
        const input = read('../examples/abi/'+name+'.tw');
        assert.deepEqual(spec,compileUnit(name,input,modules,1));
        assert.deepEqual(spec.wasm,wasm(input));
        spec.interface = JSON.parse(JSON.stringify(spec.interface));
    }
    const {client,geometry} = link(specs);
    assert.notEqual(client.memory,geometry.memory);
    assert.equal(client.run(5),2442);
    assert.equal(new DataView(client.memory.buffer).getInt32(452,true),19);
    assert.equal(new DataView(geometry.memory.buffer).getInt32(460,true),24);
    assert.equal(client.run(0),1942);
    // Even a raw caller bypassing the bridge must respect the partition.
    for (const [out,args] of [[1,9],[0,4],[4,12],[-8,0]])
        assert.throws(()=>geometry.probe(out,args),WebAssembly.RuntimeError);
});

test('area32 passes a point by value across units with a direct host entry',()=>{
    const decl = 'frames area32 struct Point { x:i32,y:i32 } ';
    const a = unit('a',decl+'import "b" "shift" fn move(p:Point,d:i32)->Point '+
        program('let p=Point { x:n,y:3 } let q=move(p,2) return p.x+q.x+q.y'));
    const b = unit('b',decl+'export area32 fn shift(p:Point,d:i32)->Point { p.x=p.x+d return p }');
    const graph = link({a,b});
    assert.equal(graph.a.run(20),45);
    assert.equal(graph.a.run(1),7);
});

test('area32 links check the result identity and distinguish identical core signatures',()=>{
    const caller = 'frames area32 struct P { x:i32 } import "b" "f" fn f(x:i32,y:i32)->P '+
        program('let p=f(n,1) return p.x');
    const provider = 'frames area32 struct Q { x:i32 } export area32 fn f(x:i32,y:i32)->Q { return Q { x:x+y } }';
    const a = unit('a',caller);
    assert.throws(()=>link({a,b:unit('b',provider)}),/result: expected P, got Q/);
    assert.throws(()=>link({a,b:unit('b','export fn f(x:i32,y:i32)->i32 { return x+y }')}),
        /calling convention/);
    const b = unit('b',provider.replaceAll('Q','P'));
    assert.equal(link({a,b}).a.run(41),42);
    for (const [edit,reason] of [
        [m=>m.frameBytes=8,/insufficient frame/],
        [m=>m.frameBytes=3,/partition/],
        [m=>m.exports[0].result=2,/type reference/],
        [m=>m.exports[0].form='unknown',/signature/],
    ]) {
        const other = {...b,interface:structuredClone(b.interface)};
        edit(other.interface);
        assert.throws(()=>link({a,b:other}),reason);
    }
});

test('area32 protects live frames across callbacks, growth and exhaustion',()=>{
    const a = unit('a',`memory 1 3 frames 32 area32
        import "b" "bounce" fn bounce(n:i32)->i32
        export area32 fn again(n:i32)->i32 {
            let old=memgrow(1)
            let x=n
            if n { x=bounce(n-1) }
            return x+1
        }
        export fn run(n:i32)->i32 {
            let live:[2]i32=[40,n]
            let v=bounce(n)
            return live[0]+v
        }`);
    const b = unit('b',`memory 1 3 frames 32 area32
        import "a" "again" fn again(n:i32)->i32
        export area32 fn bounce(n:i32)->i32 {
            let old=memgrow(1)
            return again(n)+1
        }`);
    const graph = link({a,b});
    assert.equal(graph.a.run(0),42);
    assert.throws(()=>graph.a.run(1),/Call storage exhausted/);
    assert.equal(graph.a.run(0),42);
    assert.equal(graph.a.memory.buffer.byteLength,3*65536);
    assert.equal(graph.b.memory.buffer.byteLength,3*65536);
});

test('area32 supports empty input and preserves a destination across callee traps',()=>{
    const a = unit('a',`frames area32
        import "b" "start" fn start()->[2]i32
        import "b" "replace" fn replace(n:i32)->[2]i32
        export fn run(n:i32)->i32 {
            let dst=start()
            dst=replace(n)
            return dst[0]+dst[1]
        }`);
    const b = unit('b',`frames 24 area32
        export area32 fn start()->[2]i32 { return [1,2] }
        export area32 fn replace(n:i32)->[2]i32 {
            let data:[1]i32=[2]
            return [40,data[n]]
        }`);
    const graph = link({a,b});
    assert.throws(()=>graph.b.start(0,8),WebAssembly.RuntimeError);
    assert.throws(()=>graph.a.run(1),WebAssembly.RuntimeError);
    assert.deepEqual([...new Int32Array(graph.a.memory.buffer,0,2)],[1,2]);
    assert.equal(graph.a.run(0),42);
});

test('area32 draft passes a scene and returns two words through the existing bridge',()=>{
    const specs = require('../examples/abi/link').units(modules);
    const {main} = link(specs);
    const data = new DataView(main.memory.buffer);
    assert.equal(main.run(5),0);
    assert.deepEqual([16,20,516,520].map(p=>data.getInt32(p,true)),[24,23,19,23]);
    specs.geometry.scratch[1]-=4;
    assert.throws(()=>link(specs),/Insufficient call storage/);
    specs.geometry.scratch[1]+=4;
    const fields = specs.main.imports.geometry.probe.params[0].fields;
    fields[0][1].element.name = 'other.Polygon';
    assert.throws(()=>link(specs),/Incompatible/);
});

test('record calls recover after traps and commit only successful results',()=>{
    const specs = units();
    specs.main.wasm = wasm('import "geometry" "move" fn move(o:i32,p:i32,x:i32)->i32'+
        program('store32(0,19) let s=move(0,0,n) return load32(0)'));
    specs.geometry.wasm = wasm('memory 1 2 export fn move(o:i32,p:i32,x:i32)->i32 { '+
        'if x<0 { store32(-1,0) } let old=memgrow(1) store32(o,load32(p)+23) return x }');
    const {main} = link(specs);
    assert.throws(()=>main.run(-1),WebAssembly.RuntimeError);
    assert.equal(main.run(1),19);
    assert.equal(main.run(0),42);
});

test('reentrant cross-unit calls use disjoint storage and unwind after exhaustion',()=>{
    const step = {params:[{name:'main.Value',fields:[['n','i32']]}],result:'i32'};
    const unit = peer=>({
        wasm:wasm('import "'+peer+'" "step" fn next(p:i32)->i32 '+
            'export fn step(p:i32)->i32 { let n=load32(p) let r=0 if n { '+
            'store32(p,n-1) r=next(p)+load32(p)+1 } return r }'+
            program('store32(0,n) return next(0)')),
        scratch:[4,12],imports:{[peer]:{step}},exports:{step}
    });
    const {main} = link({main:unit('other'),other:unit('main')});
    assert.equal(main.run(3),6);
    assert.throws(()=>main.run(4),/exhausted/);
    assert.equal(main.run(3),6);
});

test('destructuring evaluates one call and its components left to right',()=>{
    for (const mode of ['frames','frames auto','frames area32','memory64 2 frames']) {
        const app = instantiate(mode+`
            fn tick(n:i32)->i32 {
                store32(0,load32(0)+1)
                return n+load32(0)
            }
            fn pair(n:i32)->(i32,i32) { return tick(n),tick(n) }
        `+program('const a,b=pair(n) return a*10+b'));
        assert.equal(app.run(1),23);
        assert.equal(app.run(0),34);
    }
});

test('wide result lists use growable storage and multi-byte indices',()=>{
    const a = Array.from({length:270},(_,i)=>'v'+i);
    const app = instantiate('fn many()->('+a.map(()=>'i32')+') { return '+
        a.map((_,i)=>i)+' }'+program('let '+a+'=many() return v128+v269'));
    assert.equal(app.run(0),397);
});

test('discarded results preserve effects and leave ordinary underscore bindings alone',()=>{
    for (const mode of ['frames','frames auto','frames area32','memory64 2 frames']) {
        const app = instantiate(mode+' fn tick()->(i32,i32,i32){'+
            'store32(0,load32(0)+1) return 1,2,3}'+program(
            'let _=10 const _:i32,b,_=tick() let _,_,_=tick() _,_,_=tick() return _+b+load32(0)'));
        assert.equal(app.run(0),15);
    }
});

test('a discarded array needs no additional local copy',()=>{
    const src = 'frames fn split(n:i32)->([8192]i32,i32){return [],n}';
    assert.equal(instantiate(src+program('let _,v=split(n) return v')).run(42),42);
    assert.throws(()=>instantiate(src+program('let a,v=split(n) return v')).run(42),WebAssembly.RuntimeError);
});

test('typed bindings and simultaneous assignment preserve packed values and input order',()=>{
    for (const mode of ['frames','frames auto','frames area32']) {
        const app = instantiate(mode+' fn split(n:i32)->(i32,[3]u8,i32){return n,[4,5,6],n+2}'+
            ' fn swap(x:i32,y:i32)->(i32,i32){return y,x}'+program(
            'let a:i32,b:[3]u8,c=split(n) a,_,c=split(c) a,c=swap(a,c) _,b,_=split(a) return a*100+c*10+b[1]'));
        assert.equal(app.run(1),535);
    }
});

test('result diagnostics identify the count, component or invalid destination',()=>{
    const pair = 'fn pair()->(i32,u8){return 1,2} ';
    for (const [body,reason] of [
        ['let x=pair()',/expected 1 result, got 2/],
        ['let x,_,y=pair()',/expected 3 results, got 2/],
        ['let _,x:i32=pair()',/result 2 expected i32, got u8/],
        ['let _:u8,x=pair()',/result 1 expected u8, got i32/],
        ['let x=1 _,x=pair()',/result 2 expected i32, got u8/],
    ]) assert.throws(()=>wasm(pair+program(body+' return n')),reason);
    assert.throws(()=>wasm(pair+'fn bad()->(i32,i32){return pair()}'+program('return n')),
        /result 2 expected i32, got u8/);
    for (const body of ['let x=1 x,x=f()','const x=1 x,_=f()','_,missing=f()'])
        assert.throws(()=>wasm('fn f()->(i32,i32){return 1,2}'+program(body+' return n')),undefined,body);
});

test('reordered argument errors name the declared parameter',()=>{
    const src = 'struct P{x:i32} fn f(p:P,b:i32)->i32{return b} ';
    assert.throws(()=>wasm(src+program('return f(b=n,p=n)')),/argument p expected P, got i32/);
});

test('result lists require complete bindings and matching returns',()=>{
    const pair = 'fn pair(n:i32)->(i32,i32) { return n,n } ';
    for (const body of ['let a=pair(n)','let a,b,c=pair(n)','let a,a=pair(n)',
        'let a,b=pair(a)','const a,b=pair(n) b=1','let a,b=n','let a,b=pair']) {
        assert.throws(()=>wasm(pair+program(body+' return n')),undefined,body);
    }
    for (const decl of ['(i32) { return n }','(i32,i32) { return n }',
        '(i32,i32) { return n,n,n }','(i32,[1]i32) { return pair(n) }',
        '(i32,i32,i32) { return pair(n) }']) {
        assert.throws(()=>wasm(pair+'fn bad(n:i32)->'+decl+program('return n')),undefined,decl);
    }
});

test('area32 checks result order and count across separate memories',()=>{
    const a = unit('a','frames area32 import "b" "split" fn split(n:i32)->(i32,[1]i32) '+
        program('let x,y=split(n) return x+y[0]'));
    const provider = decl=>unit('b','frames area32 export area32 fn split(n:i32)->'+decl);
    const b = provider('(i32,[1]i32) { return n,[2] }');
    assert.equal(b.interface.format,'tw.interface/2.1');
    assert.equal(link({a,b}).a.run(40),42);
    const caller = unit('a','frames area32 import "b" "split" fn split(n:i32)->(i32,[1]i32) '+
        program('let _,y:[1]i32=split(n) n,_=split(y[0]) return n'));
    assert.equal(link({a:caller,b}).a.run(40),2);
    assert.throws(()=>link({a,b:provider('(i32,i32) { return n,2 }')}),/result 2/);
    assert.throws(()=>link({a,b:provider('[2]i32 { return [n,2] }')}),/result count/);
    b.interface.exports[0].result = 0;
    assert.throws(()=>link({a,b}),/physical signature/);
});

test('nested result copies survive recursion and subsequent calls',()=>{
    for (const mode of ['frames','frames auto','frames area32']) {
        const app = instantiate(mode+`
            fn count(n:i32)->([1]i32,[1]i32) {
                let a:[1]i32=[0]
                if n>0 {
                    let left,right=count(n-1)
                    left[0]=left[0]+1
                    a[0]=left[0]+right[0]
                }
                return a,a
            }
        `+program('let x,y=count(n) let a,b=count(1) x[0]=0 return y[0]+b[0]'));
        assert.equal(app.run(5),32);
    }
});

test('declaration expressions fold to the same Wasm as ordinary literals',()=>{
    for (const [expr,expected] of [
        ['1+2*3',7],['(1+2)*3',9],['9-3-2',4],['-2147483648',-2147483648],
        ['2147483647+1',-2147483648],['0xffffffff*3',-3],['~0 >> 31',-1],
        ['~(1|2)&7',4],['!0 + (2<3) + (4>=5)',2],['- - 4',4],
        ['5^3&2',7],['42 >> 32',42],['4!=5',1],['(3<=3)==(2>1)',1],
        ["'A' + 1",66],["'\\t'",9],["'\\r'",13],["'\\0'",0],
        ["'\\xFf'",255],["'\\''",39],["'\\\\'",92]
    ]) {
        const source = value=>'fn f(x:i32='+value+')->i32 { return x } '+program('return f()');
        assert.deepEqual(wasm(source(expr)),wasm(source(expected)),expr);
        assert.equal(instantiate(program('return '+expr)).run(0),expected,expr);
    }
    const depth = 1500;
    const nested = '('.repeat(depth)+'42'+')'.repeat(depth);
    assert.equal(instantiate('const answer='+nested+program('return answer')).run(0),42);
});

test('constants survive collisions and appear folded in source interfaces',()=>{
    const defs = 'const Ab = 21 const BA:i32 = Ab*2 ';
    const lib = unit('lib',defs+'export fn add(n:i32,k:i32=BA-Ab)->i32 { return n+k }');
    assert.equal(lib.interface.exports[0].sourceParams[1].default,21);
    const main = unit('main',defs+'import "lib" "add" fn add(n:i32,k:i32=BA-Ab)->i32 '+
        program('return add(Ab)'));
    assert.equal(instantiate(defs+program('let a:[2][BA+1]i32=[] a[1][BA]=Ab return 2*a[1][BA]')).run(0),42);
    assert.equal(link({main,lib}).main.run(0),42);
    assert.equal(instantiate('fn id(x:i32)->i32 {return x} '+program("return id(')')+1")).run(0),42);
});

test('reject invalid compile-time values before a call is needed',()=>{
    for (const decl of ['const x=y const y=1','const x=x','const x=2 const x=3',
        'const x=1 struct x { a:i32 }','const x=1 fn x()->i32 {return 1}',
        'const n=2','const x=memsize()','const x=(1+2','const x=1+',
        "const x='ab'","const x='\\q'","const x='\\x0'","const x=''","const x='\\xGG'",
        'fn f(a:i32,b:i32=a+1)->i32 {return b}']) {
        assert.throws(()=>wasm(decl+program('return n')),/Compiler error/,decl);
    }
    for (const body of ['let a:[4-4]i32=[]','let a:[-1]i32=[]','let a:[n]i32=[]',
        'let a:[2]i32=[] a[Limit]=3','break','if n {continue}','if n {return 1 n=0}',
        'while n { break n=0 }']) {
        assert.throws(()=>wasm('const Limit=2 '+program(body+' return n')),/Compiler error/,body);
    }
});

test('nested returns, loop jumps and multi-result exits preserve scopes',()=>{
    const text = 'frames auto fn pair(n:i32)->(i32,i32) { if n {return 20,22} return 1,2 } '+
        program('let x,y=pair(n) while n { while x { if x {break} } if n {return x+y} n=0 } return y');
    const {run} = instantiate(text);
    assert.equal(run(0),2);
    assert.equal(run(1),42);
    const depth = 150;
    const code = program('while n { '+'if n {'.repeat(depth)+'break'+'}'.repeat(depth)+' } return 42');
    assert.equal(instantiate(code).run(1),42);
    for (const target of ['x86_64','i8086']) filter(backend(target,modules),wasm(code));
});

test('i32 arithmetic agrees in constants, defaults and runtime expressions',()=>{
    for (const [expr,value] of [
        ['-7 / 3',-2],['7 % -3',1],['-7 % -3',-1],['-2147483648 % -1',0],
        ['4 + 12 / 3 * 2',12],['1 << 32 + 3',8],['-2 >>> 1',2147483647],
        ['-2 >> 33',-1],['1 << -1',-2147483648],['-1 >>> 32',-1],
        ['div_u(-1,2)',2147483647],['rem_u(-1,0x80000000)',2147483647],
        ['div_u(rem_u(-1,256),wrap8(259))',85],['sign8(255)',-1],
        ['wrap16(-1)',65535],['sign16(98304)',-32768],['lt_u(-1,1)',0],
        ['le_u(1,-1)',1],['gt_u(-1,1)',1],['ge_u(-1,-1)',1]
    ]) {
        assert.equal(instantiate(program('return '+expr)).run(0),value,expr);
        const decl = 'const X = '+expr+' fn f(x:i32=X)->i32{return x} ';
        assert.equal(instantiate(decl+program('return f()')).run(0),value,expr);
    }
    assert.equal(instantiate('fn div_u(a:i32,b:i32)->i32{return a+b} '+
                             program('return div_u(4,2)')).run(0),6);
});

test('reject invalid numeric arguments and preserve Wasm arithmetic traps',()=>{
    for (const expr of ['1/0','-2147483648 / -1','1%0','div_u(1,0)','rem_u(1,0)']) {
        assert.throws(()=>wasm('const X = '+expr+program('return X')),{status:4});
        assert.throws(()=>instantiate(program('return '+expr)).run(0),WebAssembly.RuntimeError);
    }
    for (const expr of ['div_u(1)','sign8(1,2)','wrap16()','ge_u(1,2,3)','1 < 2 < 3']) {
        assert.throws(()=>wasm('const X = '+expr+program('return X')),/Compiler error/,expr);
        assert.throws(()=>wasm(program('return '+expr)),/Compiler error/,expr);
    }
});

test('typed integer declarations promote small values and select unsigned operations',()=>{
    for (const mode of ['','frames ','frames auto ','frames area32 ']) {
        const decl = mode+'const Max:u32=0xffffffff const Half=Max/2 '+
            'fn half(x:u32,d:u8=2)->u32{return x/d} ';
        const run = body=>instantiate(decl+program(body)).run;
        assert.equal(run('let y=half(n) return y/2')(-1),1073741823);
        assert.equal(run('let y=half(n,d=1) return y >> 31')(-1),1);
        assert.equal(run('let x:u32=n return x % 7')(-1),3);
        assert.equal(run('let x:u32=n return i32(x) % 7')(-1),-1);
        assert.equal(run('return Half')(-1),2147483647);
        assert.equal(run('return Half * 2 > n')(0),1);
        assert.equal(run('return n >> u32(1)')(-1),-1);
        assert.equal(run('return (u32(n) < 1) - 1 < 0')(-1),1);
        assert.equal(run('return -1 < u32(1)')(0),0);
        assert.equal(run('let x:u8=255 return x + 1')(0),256);
        assert.equal(run('let x:i16=-1 return x >> 1')(0),-1);
        assert.equal(run('let x=u32(n) let y=x y=half(y) return y/2')(-1),1073741823);
    }
});

test('checked narrowing protects bindings, assignments, casts, arguments and results',()=>{
    for (const [type,min,max] of [['i8',-128,127],['u8',0,255],['i16',-32768,32767],['u16',0,65535]]) {
        for (const mode of ['','frames area32 ']) {
            const decl = mode+'fn input(x:'+type+')->i32{return x} fn output(x:i32)->'+type+'{return x} ';
            for (const body of ['let x:'+type+'=n return x','let x:'+type+'=0 x=n return x',
                'let x='+type+'(0) x=n return x','return '+type+'(n)','return input(n)','return output(n)']) {
                const run=instantiate(decl+program(body)).run;
                for (const n of [min,max]) assert.equal(run(n),n,body);
                for (const n of [min-1,max+1,2147483647,-2147483648])
                    assert.throws(()=>run(n),WebAssembly.RuntimeError,body);
            }
        }
        for (const n of [min-1,max+1]) {
            for (const prefix of ['const Bad:'+type+'='+n,'const Bad='+type+'('+n+')',
                 'fn f(x:'+type+'='+n+')->i32{return x}'])
                assert.throws(()=>wasm(prefix+program('return 0')),{status:24});
        }
    }
    const code = 'fn next()->i32{store32(0,load32(0)+1) return load32(0)} ';
    assert.equal(instantiate(code+program('let x=u8(next()) return x+load32(0)')).run(0),2);
});

test('integer casts and unsigned operators fold like runtime expressions',()=>{
    for (const expr of ['u32(-1) / 7','u32(-1) % 7','u32(-1) >> 31','u32(-1) < 0',
        '1 < u32(-1)','i32(u32(-1)) >> 1','u8(255)+1','i16(-32768)','u16(65535)',
        'u32(0x80000000) >= u32(-1)','u32(1) + (u32(-1) >> 1) > 1']) {
        const expected=instantiate(program('return '+expr)).run(0);
        assert.equal(instantiate('const X='+expr+program('return X')).run(0),expected,expr);
    }
    for (const src of ['export fn run(n:u8)->i32{return n}', 'export fn run(n:i32)->u32{return n}',
        'import "X" "f" fn f(n:u16)->i32'+program('return 0'),
        'struct X { x:u8 } export fn run(x:X)->i32{return x.x}',program('let a:[2]Missing=[] return 0')])
        assert.throws(()=>wasm(src),/Compiler error/);
});

test('packed fields and arrays have byte strides and checked little endian writes',()=>{
    const decl='struct H {tag:u8,x:i16,count:u16,live:bool,v:u32} ';
    const layout='let a:[2]H=[] return sizeof(a)+offsetof(H,v)+alignof(H)+sizeof(H)';
    assert.equal(instantiate(decl+program(layout)).run(0),37);
    assert.equal(instantiate(program('let a:[1024]u8=[] return sizeof(a)')).run(0),1024);
    for (const mode of ['','frames ','frames auto ']) {
        const app=instantiate(mode+decl+program(`
            let a:[2]H=[]
            a[1]=H{tag:7,x:-257,count:65535,live:true,v:0xfffffffe}
            let b=a
            b[1].x=n
            let sum=0
            for r in b { if r.live { sum=sum+r.x } }
            return sum+(a[1].v>>31)
        `));
        assert.equal(app.run(-42),-41);
        assert.deepEqual([...new Uint8Array(app.memory.buffer,10,10)],[7,255,254,255,255,1,254,255,255,255]);
        assert.throws(()=>app.run(32768),WebAssembly.RuntimeError);
        assert.deepEqual([...new Uint8Array(app.memory.buffer,30,10)],[7,255,254,255,255,1,254,255,255,255]);
    }
});

test('odd-sized by-value calls and typed results preserve the next argument',()=>{
    for (const mode of ['frames auto ','frames area32 ']) {
        const decl=mode+'struct P{ a:i8,b:u16 } '+
            'fn pair(p:P,d:u8=2)->(i8,u16,bool){return p.a,p.b+d,true} ';
        const run=instantiate(decl+program('let a,b,c=pair(P{a:-2,b:41}) return a+b+c')).run;
        assert.equal(run(0),42);
        const app=instantiate(mode+'fn sum(a:[3]u8=[],b:u8=42)->i32{return a[2]+b} '+
            program('return sum()+sum([0,1,2],b=1)'));
        assert.equal(app.run(0),45);
    }
});

test('nested dynamic indices preserve exact strides across word boundaries',()=>{
    for (const mode of ['','frames ','frames area32 ','frames auto ']) {
        for (let pad=1;pad<=12;pad++) {
            const app=instantiate(mode+`
                struct P { tag:u8, v:i16 }
                struct Packet { h:[${pad}]u8,p:[3]P,end:u8 }
                export fn run(n:i32)->i32 {
                    let data:[4]Packet=[]
                    let i=n/3
                    let k=n%3
                    data[i].p[k].tag=42
                    data[i].p[k].v=-299
                    data[i].end=77
                    let b=data
                    return b[i].p[k].v+b[i].p[k].tag+b[i].end
                }`);
            for (let n=0;n<12;n++) {
                assert.equal(app.run(n),-180);
                const expected=Buffer.alloc((pad+10)*4);
                const offset=(pad+10)*Math.floor(n/3)+pad;
                expected[offset+n%3*3]=42;
                expected.writeInt16LE(-299,offset+n%3*3+1);
                expected[offset+9]=77;
                assert.deepEqual(Buffer.from(app.memory.buffer,0,expected.length),expected);
            }
        }
    }
});

test('packed return forwarding and cross-unit ABI boundaries',()=>{
    const record='struct P{ x:u8,y:i16 } ';
    for (const mode of ['frames auto ','frames area32 ']) {
        const code=mode+record+
            'fn make(n:i32)->(P,u8){return P{x:3,y:n},4} '+
            'fn forward(n:i32)->(P,u8){return make(n)} '+
            program('let p,k=forward(n) return p.x+p.y+k');
        assert.equal(instantiate(code).run(35),42);
    }
    for (const fn of ['export fn api(p:P)->i32{return p.x}',
        'export fn api(n:i32)->(i32,u8){return n,1}',
        'export fn api(n:i32)->[3]u8{return []}',
        'fn direct32 api(p:P)->i32{return p.x}'])
        assert.throws(()=>wasm((fn.startsWith('export')?'frames area32 ':'frames auto ')+record+fn),{status:30});
});

test('packed copies preserve adjacent bytes at unaligned nested offsets',()=>{
    const src='struct P { x:i8, y:u16 } struct S { a:u8, p:P, b:u8 } '+
        program('let a:[2]S=[] a[1].b=99 a[1].a=77 a[0].p.y=456 a[1].p=a[0].p return a[1].p.y');
    const app=instantiate(src);
    assert.equal(app.run(0),456);
    assert.deepEqual([...new Uint8Array(app.memory.buffer,5,5)],[77,0,200,1,99]);
});

test('checked booleans, wasm32 size aliases and layout queries',()=>{
    const app=instantiate('const S:usize=sizeof(i16) const T:bool=true '+
        program('let b:bool=false b=n let x:isize=-1 return b+S+T+x'));
    assert.equal(app.run(1),3);
    assert.throws(()=>app.run(2),WebAssembly.RuntimeError);
    assert.equal(instantiate(program('let n1:usize=-1 return n1>>31')).run(0),1);
    for (const src of ['const X:bool=2'+program('return 0'),program('return offsetof(i32,x)'),
        program('return sizeof(Unknown)'), 'struct T{x:u8} '+program('return offsetof(T,z)'),
        'memory64 2 '+program('let x:usize=0 return x')])
        assert.throws(()=>wasm(src),/Compiler error/);
});

const weighted = 'fn weighted(x:i32,scale:i32=1,offset:i32=0)->i32 { return x*scale+offset } ';

test('ordered labels and inserted defaults emit ordinary positional calls',()=>{
    for (const mode of ['','frames','frames auto','frames area32','memory64 2 frames']) {
        const code = args=>wasm(mode+' '+weighted+program('return weighted('+args+')'));
        for (const [args,full] of [
            ['n','n,1,0'],['n,offset = 3','n,1,3'],['x=n,scale=4','n,4,0'],
            ['n == 1,scale=n==2','n==1,n==2,0'],
            ['x=weighted(x=n),offset=weighted(n,scale=3)','weighted(n,1,0),1,weighted(n,3,0)']
        ]) assert.deepEqual(code(args),code(full));
    }
});

test('reject missing, unknown, repeated and malformed arguments',()=>{
    for (const args of ['', 'offset=1','n,x=1','x=1,4','n,scale=2,scale=3',
        'n,typo=2','n,','n,scale=','n,1,2,3','x=weighted(n),2','n,offset=3,4']) {
        assert.throws(()=>wasm(weighted+program('return weighted('+args+')')),/Compiler error/,args);
    }
    for (const params of ['x:i32=2147483648','x:i32=-2147483649',
        'x:i32=0x100000000','x:i32=0x','x:i32=','x:i32=1+','x:[1]i32=1','x:i32,y:i32=x']) {
        assert.throws(()=>wasm('fn bad('+params+')->i32 { return 0 } '+program('return n')),/Compiler error/,params);
    }
});

test('required parameters can follow defaults and labels can fill any remaining slot',()=>{
    for (const mode of ['','frames','frames auto','frames area32','memory64 2 frames']) {
        const src=mode+' fn f(x:i32=1,y:i32,z:i32=3)->i32{return x*100+y*10+z} ';
        for(const [args,value] of [['y=2',123],['z=4,y=2',124],['2,z=3,y=1',213],
            ['z=2,x=3,y=1',312],['2,1',213],['y=2,x=n==1',123]]) {
            assert.equal(instantiate(src+program('return f('+args+')')).run(1),value,args);
        }
        assert.throws(()=>wasm(src+program('return f(2)')),/missing argument y/);
    }
});

test('label diagnostics identify the missing, repeated or unknown argument across refills',()=>{
    for(const [args,error] of [['offset=1',/missing argument x/],['n,x=1',/duplicate argument x/],
        ['x=n,scale=1,scale=2',/duplicate argument scale/],['nope=n',/unknown argument nope/],
        ['n,offset=3,4',/expected a named argument/]]) {
        const source=weighted+program('return weighted('+args+')');
        assert.throws(()=>wasm(source),error);
    }
});

test('nested reordered calls preserve source effects and resume the enclosing argument list',()=>{
    for(const mode of ['frames','frames auto','frames area32','memory64 2 frames']) {
        const src=mode+`
            fn tick()->i32 { store32(0,load32(0)+1) return load32(0) }
            fn f(a:i32,b:i32,c:i32)->i32 { return a*100+b*10+c }
        `+program('return f(c=tick(),b=f(c=tick(),a=tick(),b=tick()),a=tick())');
        assert.equal(instantiate(src).run(0),3921);
    }
});

test('reordered aggregates, skips and receiver calls keep value copies and source order',()=>{
    for(const mode of ['frames','frames auto','frames area32']) {
        const src=mode+`
            struct P{x:i32,y:i32}
            fn tick()->i32 { store32(0,load32(0)+1) return load32(0) }
            fn make()->P { return {x:tick(),y:0} }
            fn P.f(p:P,a:P=P{x:1,y:2},b:[2]i32,c:i32)->(i32,i32) {
                return p.x*1000+a.x*100+b[0]*10+b[1],c
            }
        `+program(`let v,w=make().f(c=tick(), // , )
            b=[tick(),tick()],a={x:tick(),y:','}) return v*10+w`);
        assert.equal(instantiate(src).run(0),15342);
    }
});

test('out-of-order borrowing, packed and wide slots use the declared layout',()=>{
    const src=`frames area32
        fn f(x:u8=3, a:[]i32, y:u64, z:u16)->i32 {
            return x+a[0]+i32(y>>32)+z
        }
    `+program('let a=[10] return f(z=27,y=8589934592u64,a=a)');
    assert.equal(instantiate(src).run(0),42);
});

test('reordered import labels keep the caller signature independent of the provider',()=>{
    const a=unit('a','frames area32 import "b" "add" fn add(n:i32=10,k:i32)->i32 '+
        program('return add(k=n,n=2)+add(k=1)'));
    const b=unit('b','frames area32 export area32 fn add(i:i32,j:i32)->i32{return i+j}');
    assert.equal(link({a,b}).a.run(29),42);
});

test('signed and hex defaults cover the i32 boundaries, even for empty calls',()=>{
    for (const value of ['-2147483648','2147483647','-65','0xffffffff','0x80000000','-0x80','0']) {
        const app = instantiate('fn f(x:i32='+value+')->i32 { return x } '+program('return f()'));
        assert.equal(app.run(0),value.startsWith('-0x') ? -128 : Number(value)|0);
    }
});

test('labels on aggregates and defaults compose with destructuring and side effects',()=>{
    for (const mode of ['frames','frames auto','frames area32']) {
        const app = instantiate(mode+`
            struct P { x:i32 }
            fn tick()->i32 { store32(0,load32(0)+1) return load32(0) }
            fn pair(p:P, a:[1]i32, b:i32=3, c:i32=4)->(i32,i32) {
                return p.x*1000+a[0]*100,b*10+c
            }
        `+program('let x,y=pair(p=P { x:tick() },a=[tick()],c=tick()) return x+y'));
        assert.equal(app.run(0),1233);
    }
});

test('empty array defaults are fresh values on both calling conventions',()=>{
    for (const mode of ['frames','frames auto','frames area32']) {
        const app = instantiate(mode+`
            struct P {x:i32}
            fn sum(p:[2]P=[], b:i32=1+1)->i32 {
                let x=p[0].x
                p[0].x=999
                return x+b
            }
        `+program('return sum(b=40)+sum()'));
        assert.equal(app.run(0),42);
        assert.equal(app.run(0),42);
    }
    const lib=unit('lib','frames area32 export area32 fn val(a:[2]i32=[])->i32 {return a[0]}');
    assert.deepEqual(lib.interface.exports[0].sourceParams,[{name:'a',default:[]}]);
    const caller=unit('caller','frames area32 import "lib" "val" fn val(a:[2]i32=[]) -> i32 '+program('return val()+42'));
    assert.equal(link({lib,caller}).caller.run(0),42);
});

test('source interfaces retain nested defaults independently of compiler row IDs',()=>{
    const src='frames area32 struct P { a:[2]i32, b:i64 } '+
        'export area32 fn val(p:P=P{a:[2,40],b:1<<32})->i32 {return p.a[0]}';
    const params=s=>unit('lib',s).interface.exports[0].sourceParams;
    assert.deepEqual(params(src),[{name:'p',default:{words:[2,2,2,40,0,1]}}]);
    assert.deepEqual(params(src),params(src.replace('struct','const X=5 struct')));
    assert.notDeepEqual(params(src),params(src.replace('40','41')));
});

test('label lookup survives collisions and growable nested argument lists',()=>{
    const count=600;
    const names=Array.from({length:count},(_,i)=>'v'+i);
    const params=names.map(name=>name+':i32').join(',');
    const args=names.map((name,i)=>name+'='+i).reverse().join(',');
    const src='frames area32 fn f('+params+')->i32{return v0+v128+v599} ';
    assert.equal(instantiate(src+program('return f('+args+')')).run(0),727);
    const pair='fn pair(Ax:i32,BW:i32)->i32{return Ax+BW} ';
    const depth=120;
    const expr='pair(BW=1,Ax='.repeat(depth)+'n'+')'.repeat(depth);
    assert.equal(instantiate(pair+program('return '+expr)).run(1),121);
});

test('reordered nested direct and area calls retain independent destination cursors',()=>{
    const src=`frames auto
        fn direct32 direct(a:i32=2,b:i32)->i32{return a*10+b}
        fn area32 area(x:i32,y:i32=1,z:i32)->i32{return x+y+z}
    `+program('return area(z=direct(b=1),x=direct(b=0,a=2))');
    assert.equal(instantiate(src).run(1),42);
    assert.throws(()=>wasm('fn zero()->i32{return 1} '+program('return zero(y=n)')),/unknown argument y/);
});

test('a late label can skip hundreds of defaults',()=>{
    const params = Array.from({length:300},(_,i)=>'v'+i+':i32='+i);
    const app = instantiate('frames auto fn sum('+params+')->i32 { return v128+v299 } '+
        program('return sum(v299=n)'));
    assert.equal(app.run(2),130);
});

test('area32 imports use the source declaration and preserve positional linkage',()=>{
    const a = unit('a','frames area32 import "b" "add" fn add(n:i32,k:i32=2)->i32 '+
        program('return add(n=n)'));
    const b = unit('b','frames area32 export area32 fn add(n:i32,k:i32=2)->i32 { return n+k }');
    assert.equal(link({a,b}).a.run(40),42);
});

test('source signatures retain labels and defaults independently of binary compatibility',()=>{
    const provider = x=>unit('lib','export fn add(n:i32,k:i32='+x+')->i32 { return n+k }');
    const old = provider('-1'), current = provider('0');
    assert.deepEqual(old.wasm,current.wasm);
    assert.deepEqual(old.interface.exports[0].sourceParams,[{name:'n'},{name:'k',default:-1}]);
    assert.deepEqual(current.interface.exports[0].sourceParams,[{name:'n'},{name:'k',default:0}]);
    const a = unit('a','import "lib" "add" fn add(n:i32,k:i32=-1)->i32 '+program('return add(n=n)'));
    assert.equal(link({a,lib:current}).a.run(43),42);
});

const methods = `
    struct Point { x:i32,y:i32 }
    fn Point.new(x:i32,y:i32)->Point { return Point { x:x,y:y } }
    fn Point.shift(p:Point,dx:i32,dy:i32=0)->Point {
        return Point.new(p.x+dx,p.y+dy)
    }
    fn height(p:Point)->i32 { return p.y }
`;

test('qualified and receiver calls emit the same instructions for chained values',()=>{
    for (const mode of ['','frames','frames auto','frames area32','memory64 2 frames']) {
        const code = expr=>wasm(mode+methods+program('let p=Point.new(n,4) return '+expr));
        assert.deepEqual(code('p.shift(dx=2).height()'),code('height(Point.shift(p,2,0))'));
        assert.deepEqual(code('Point.new(n,4).shift(2,dy=3).height()'),
            code('height(Point.shift(Point.new(n,4),2,3))'));
    }
});

test('associated names take precedence, fields stay distinct, and explicit free calls work',()=>{
    const decl = methods+'fn Point.height(p:Point)->i32 { return p.x } fn Point.x(p:Point)->i32 { return p.y } ';
    const app = instantiate(decl+program('let p=Point.new(n,1) return p.height()+height(p)+p.x+p.x()'));
    assert.equal(app.run(20),42);
    for (const bad of ['p:i32','p:Point,y:i32','']) {
        assert.throws(()=>wasm(methods+'fn Point.height('+bad+')->i32 { return 0 } '+
            program('let p=Point.new(n,1) return p.height()')),/Compiler error/);
    }
    for (const body of ['p.unknown()','p.shift().height()','p.shift(p=p,dx=1).height()',
        'p.shift(1).missing','p.new(2)','Point.shift(n,1).height()','Missing.new(n)']) {
        assert.throws(()=>wasm(methods+program('let p=Point.new(n,1) return '+body)),/Compiler error/,body);
    }
    assert.throws(()=>wasm(methods+'fn Missing.f(p:Point)->i32 { return 1 } '+program('return n')));
    assert.throws(()=>wasm(methods+'fn Point.new(n:i32)->i32 { return n } '+program('return n')));
});

test('indexed receivers, inferred values and destructuring preserve copies',()=>{
    const src = methods+`
        fn Point.parts(p:Point)->(i32,i32) { return p.x,p.y }
        fn Point.moved(p:Point)->Point { return p.shift(2) }
    `+program(`
        let ps:[2]Point=[Point.new(0,0),Point.new(20,1)]
        let copy=ps[n].moved()
        let x,y=copy.parts()
        return x+ps[n].x
    `);
    for (const mode of ['','frames','frames area32','frames auto']) {
        const app = instantiate(mode+src);
        assert.equal(app.run(1),42);
        assert.throws(()=>app.run(2),WebAssembly.RuntimeError);
    }
});

test('evaluate a call receiver once before its arguments under mixed conventions',()=>{
    const src = 'frames '+methods+`
        fn tick()->i32 { store32(0,load32(0)+1) return load32(0) }
        fn area32 next()->Point { return Point.new(tick(),0) }
        fn area32 Point.join(p:Point,x:i32)->i32 { return p.x*10+x }
    `+program('return next().shift(0 // ) (\n).join(x=tick())');
    const app = instantiate(src);
    assert.equal(app.run(0),12);
    assert.equal(app.run(0),34);
});

test('computed places check and evaluate each index once before the RHS',()=>{
    const src = methods+`
        fn tick()->i32 { store32(0,load32(0)+1) return load32(0) }
        fn count()->i32 { return load32(0) }
    `+program(`
        if n==99 { return count() }
        store32(0,0)
        let ps:[2]Point=[Point.new(0,0),Point.new(20,1)]
        let ids:[2]i32=[1,0]
        ps[ids[tick()-1]+n].x += tick()*10
        return ps[ids[0]+0].shift(count()).x
    `);
    for (const mode of ['frames','frames auto','frames area32']) {
        const app=instantiate(mode+src);
        assert.equal(app.run(0),42);
        assert.throws(()=>app.run(1),WebAssembly.RuntimeError);
        assert.equal(app.run(99),1);
    }
});

test('projections, grouped methods and computed indices compose across conventions',()=>{
    const source=read('../examples/paths.tw').toString().replace('frames auto','');
    for (const mode of ['','frames','frames auto','frames area32','memory64 2 frames']) {
        const app=instantiate(mode+source);
        assert.equal(app.run(1),42);
        assert.equal(app.run(2),44);
        const src=mode+methods+`
            fn points(n:i32)->[2]Point { return [Point.new(1,n),Point.new(n,42)] }
            fn add(a:i32,b:i32)->i32 { return a+b }
        `+program(`
            let p=points(n)[points(1)[0].y+0]
            return (p.shift(1)).height()+2.add(1)-3
        `);
        assert.equal(instantiate(src).run(7),42);
    }
});

test('computed slice reads, wide receivers and logical shifts retain their types',()=>{
    const src=`frames area32
        fn at(a:[]i32,i:i32)->i32 { return a[i+1] }
        fn narrow(x:i64)->i32 { return i32(x) }
    `+program(`
        let a:[2]i32=[1,38]
        let x=-1
        x >>>= 31
        return at(a,n-1)+(n+1i64).narrow()+x+a[0x0]
    `);
    const app=instantiate(src);
    assert.equal(app.run(1),42);
    assert.throws(()=>app.run(-1),WebAssembly.RuntimeError);
});

test('nested index evaluation grows with the operator stack',()=>{
    const depth=120;
    const sub='a['.repeat(depth)+'n+0'+']'.repeat(depth);
    assert.equal(instantiate(program('let a:[2]i32=[1,0] return '+sub)).run(1),1);
});

test('compound arithmetic uses ordinary promotion, precedence and checked stores',()=>{
    for (const mode of ['','frames','frames area32','memory64 2 frames']) {
        const app=instantiate(mode+program(`
            let x=5
            x *= 3+1 x -= 2 x /= 2 x %= 7
            x <<= 4 x >>= 1 x |= 3 x ^= 1 x &= 31
            let a:[2]u8=[0,20]
            a[n+0] += x
            let y:i64=1
            y <<= 34 y >>= 33 y *= 2
            return a[n]+i32(y)
        `));
        assert.equal(app.run(1),42);
        assert.throws(()=>instantiate(mode+program('let a:[1]u8=[255] a[n+0]+=1 return a[0]')).run(0),
            WebAssembly.RuntimeError);
    }
    for (const body of ['const a=1 a+=2','let a:[1]i32=[] a[n+1i64]=0','let a=1 a+=1i64',
        'let a:[1]i32=[] a[1]+=2','let a:[1]i32=[] a[n+]=0','let a=1 a<=2']) {
        assert.throws(()=>wasm(program(body+' return 0')),/Compiler error/,body);
    }
});

test('method chains use growable rows and explicit calls share the lookup result',()=>{
    const app = instantiate(methods+program('let p=Point.new(n,0) return p'+
        '.shift(0,1)'.repeat(150)+'.height()'));
    assert.equal(app.run(0),150);
});

test('area32 imports can declare qualified local method names',()=>{
    const decl = 'frames area32 struct Point { x:i32 } ';
    const a = unit('a',decl+'import "b" "read" fn Point.value(p:Point)->i32 '+
        program('let p=Point { x:n } return p.value()+Point.value(p)'));
    const b = unit('b',decl+'export area32 fn read(p:Point)->i32 { return p.x }');
    assert.equal(link({a,b}).a.run(21),42);
});

test('same-name methods distinguish colliding owners and retain earlier free calls',()=>{
    // Ax and BW collide under h*33+c.
    const src = `struct Ax { n:i32 } struct BW { n:i32 }
        fn read(a:Ax)->i32 { return a.n }
        fn before(a:Ax)->i32 { return a.read() }
        fn Ax.read(a:Ax)->i32 { return a.n+1 }
        fn BW.read(b:BW)->i32 { return b.n+2 }
        fn twice(x:i32)->i32 { return x*2 }
    `+program('let a=Ax { n:n } let b=BW { n:n } return before(a)+a.read()+b.read().twice()');
    assert.equal(instantiate(src).run(10),45);
});

test('qualified exports link by their complete names',()=>{
    const decl = 'struct Point { x:i32 } ';
    const a = unit('a',decl+'import "b" "Point.read" fn Point.read(p:Point)->i32 '+
        program('let p=Point { x:n } return p.read()'));
    const b = unit('b',decl+'export fn Point.read(p:Point)->i32 { return p.x }');
    assert.equal(link({a,b}).a.run(42),42);
});

test('direct target hint prices hidden frames and leaves explicit calls alone',()=>{
    const text = 'frames auto fn plus(a:i32,b:i32)->i32 { return a+b }'+program('return plus(n,2)');
    const target = (limit,src=text)=>compile(Buffer.from(src),modules,1,undefined,undefined,{directLimit:limit});
    assert.deepEqual(target(2),wasm(text.replace('fn plus','fn area32 plus')));
    assert.deepEqual(target(3),wasm(text));
    assert.deepEqual(target(2,text.replace('fn plus','fn direct32 plus')),wasm(text));
    assert.throws(()=>target(-1),/parameter budget/);
});

test('Node signature rejection includes logical and physical counts',()=>{
    const params = Array.from({length:1000},(_,i)=>'p'+i+':i32').join(',');
    const src = 'fn wide('+params+')->i32 { return p0 }'+program('return n');
    wasm(src);
    assert.throws(()=>wasm('frames '+src),{code:'TW_HOST_SIGNATURE',fn:'wide',logical:1000,
        physical:1001,limit:1000,hiddenFrame:true,form:'direct32'});
    wasm('frames auto '+src);
});

test('explicit 8086 optimization modes agree with the backend option parser',()=>{
    const tool = backend('i8086',modules), code = wasm(program('return n+2'));
    assert.deepEqual(filter(tool,code,'-O0'),filter(tool,code));
    assert.ok(filter(tool,code,'-Os').length);
    assert.throws(()=>filter(tool,code,'-O9'),/Unknown optimization/);
});

test('private integer signatures retain scalar defaults and declared types',()=>{
    const text = 'fn f(x:u32,a:u8=42,b:u16=9,c:i8=-3,d:i16=-8)->u8{return a} '+program('return f(n)');
    let seen = false;
    compile(Buffer.from(text),modules,1,undefined,(_wasm,_get,_base,_frames,info)=>{
        const sig = info.signature(0);
        const args = Array.from({length:sig.end-sig.first},(_,i)=>info.parameter(sig.first+i));
        assert.deepEqual(args.map(a=>info.shape(a.type).kind),['u32','u8','u16','i8','i16']);
        assert.deepEqual(args.map(a=>a.source.default),[undefined,42,9,-3,-8]);
        assert.equal(info.shape(sig.result).kind,'u8');
        seen = true;
    });
    assert.ok(seen);
});

test('equal physical signatures retain their distinct source types and frame conventions',()=>{
    let seen = false;
    compile(read('../examples/results.tw'),modules,1,undefined,(_wasm,_get,_base,_frames,info)=>{
        const split = info.signature(0), forward = info.signature(1);
        assert.equal(split.physical,2);
        assert.equal(forward.physical,2);
        assert.equal(split.form,'direct32');
        assert.equal(split.hiddenFrame,true);
        assert.equal(forward.form,'area32');
        assert.equal(forward.hiddenFrame,false);
        for (const sig of [split,forward]) {
            assert.equal(sig.end-sig.first,1);
            assert.deepEqual(info.parameter(sig.first),{source:{name:'n'},type:0});
            const result = info.shape(sig.result);
            assert.equal(result.kind,'results');
            assert.deepEqual(result.items.map(info.shape),[
                {kind:'i32'},
                {kind:'record',name:'Point',fields:[['x',0],['y',0]]},
                {kind:'array',element:0,count:2}
            ]);
        }
        seen = true;
    });
    assert.ok(seen);
});

test('constant bindings retain immutability across inference and slot reuse',()=>{
    const prefix = 'frames auto struct P { x:i32 } fn make(n:i32)->P { return P { x:n } } ';
    for (const bind of ['const p=make(n)','const p:P=make(n)','const p=P { x:n }']) {
        const text = prefix+program('if n { let p=P { x:1 } p.x=2 } '+bind+' return p.x');
        assert.equal(instantiate(text).run(42),42);
        assert.throws(()=>wasm(text.replace('return p.x','p.x=1 return p.x')),{status:12});
    }
});

test('integer interfaces preserve signedness and exact packed record strides',()=>{
    const caller=read('../examples/abi/scaled.tw').toString();
    const provider=read('../examples/abi/readings.tw').toString();
    const MAIN=unit('MAIN',caller), DATA=unit('DATA',provider);
    assert.equal(DATA.interface.format,'tw.interface/3.0');
    assert.equal(link({MAIN,DATA}).MAIN.run(40),42);
    for (const [before,after] of [['step:u64','step:i64'],['tag:u8','tag:bool'],
        ['value:i64','value:u64'],['-> i64','-> u64']]) {
        assert.throws(()=>link({MAIN,DATA:unit('DATA',provider.replace(before,after))}),/expected/);
    }
    DATA.interface.format='tw.interface/2.1';
    assert.throws(()=>link({MAIN,DATA}),/invalid type/);
});

test('mixed-width result lists and odd arrays align each component separately',()=>{
    const shared='frames area32 ';
    const lib=unit('lib',shared+'export area32 fn f(a:[3]u8,b:i64)->(u8,i64,[3]u8){return a[1],b,a}');
    const app=unit('app',shared+'import "lib" "f" fn f(a:[3]u8,b:i64)->(u8,i64,[3]u8) '+
        program('let k,x,a=f([1,2,3],i64(n)<<32) return i32((x>>32)+k+a[2])'));
    assert.equal(link({app,lib}).app.run(37),42);
});

test('optional heap splits, merges, grows and isolates caller-owned arenas',()=>{
    const src = 'memory 1 3\n'+read('../src/libwat/arena.tw')+read('../src/libwat/heap.tw')+`
        export fn init(a:i32,end:i32)->i32{return heapInit(a,end,0)}
        export fn alloc(a:i32,n:i32)->i32{return heapAlloc(a,n)}
        export fn free(a:i32,p:i32)->i32{return heapFree(a,p)}
        export fn live(a:i32)->i32{return heapLive(a)}
        export fn peak(a:i32)->i32{return heapPeak(a)}
        export fn run(n:i32)->i32{return arenaMark(n)}`;
    const h=instantiate(src);
    assert.equal(h.init(0,128),1);
    assert.equal(h.init(128,300000),1);
    const blocks=[1,2,3,4].map(()=>h.alloc(0,12));
    assert.deepEqual(blocks,[28,44,60,76]);
    assert.equal(h.free(0,28),1);
    assert.equal(h.free(0,60),1);
    assert.equal(h.free(0,44),1);
    for (const ptr of [44,28,80,-1]) assert.equal(h.free(0,ptr),0);
    assert.equal(h.alloc(0,32),28);
    assert.equal(h.alloc(0,8),64);
    assert.equal(h.live(0),64);
    for (const n of [0,-1,-8,37]) assert.equal(h.alloc(0,n),-1);
    assert.equal(h.peak(0),64);
    assert.equal(h.alloc(128,70000),156);
    assert.equal(h.memory.buffer.byteLength,2*65536);
    assert.equal(h.alloc(128,130000),-1);
    assert.equal(h.live(128),70004);
    for (const ptr of [76,28,64]) assert.equal(h.free(0,ptr),1);
    assert.equal(h.run(0),24);
    assert.equal(h.live(0),0);
    assert.equal(h.peak(0),64);
    assert.equal(h.free(128,156),1);
    assert.equal(h.run(128),152);
});

test('namespaces preserve dotted exports, aliases and private visibility',()=>{
    const make=(name,src)=>compileUnit(name,Buffer.from(src),modules,1);
    const LIB=make('LIB','namespace util namespace other '+
        'private fn util.secret(n:i32)->i32{return n+1} '+
        'export fn util.inc(n:i32)->i32{return util.secret(n)} '+
        'export fn other.inc(n:i32)->i32{return n-1}');
    const src='namespace up namespace down '+
        'import "LIB" "util.inc" fn up.inc(n:i32)->i32 '+
        'import "LIB" "other.inc" fn down.inc(n:i32)->i32 '+
        program('return up.inc(n)-down.inc(n)');
    assert.deepEqual(LIB.interface.exports.map(e=>e.fn),['util.inc','other.inc']);
    assert.equal(link({LIB,MAIN:make('MAIN',src)}).MAIN.run(42),2);
    assert.throws(()=>link({LIB,MAIN:make('MAIN',src.replace('util.inc','util.secret'))}),/secret/);
    assert.equal(instantiate('namespace util fn util.put(n:i32)->void{store32(0,n)} '+
        'fn work(n:i32)->void{defer util.put(n)}'+program('work(42) return load32(0)')).run(0),42);
    for(const bad of ['namespace x namespace x','namespace x struct x{n:i32}',
        'namespace x const x=1','namespace x fn x(n:i32)->i32{return n}',
        'namespace x fn f(n:x)->i32{return 0}','fn x.f(n:i32)->i32{return n}',
        'namespace x fn x.f()->i32{return 1} fn x.f()->i32{return 2}']) {
        assert.throws(()=>wasm(bad+program('return 0')),/Compiler error/);
    }
});
