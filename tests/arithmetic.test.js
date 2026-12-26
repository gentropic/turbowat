const test = require('node:test');
const assert = require('node:assert/strict');
const {build,compile} = require('../compiler');
const modules = build();

function instantiate(input) {
    const bytes = compile(input,modules,1);
    assert.deepEqual(bytes,compile(input,modules,512));
    return new WebAssembly.Instance(new WebAssembly.Module(bytes)).exports;
}

const ops = [
    ['Add',(a,b)=>a+b],
    ['Sub',(a,b)=>a-b],
    ['Mul',(a,b)=>a*b],
];

for (const bits of [8,16,32,64]) for (const signed of [true,false]) {
    const type = (signed?'i':'u')+bits;
    test(type+' checked, saturating and overflow-reporting arithmetic',()=>{
        // Expose the specialized expressions through area32 to supply
        // exact bit patterns and inspect both output words and flags.
        const declarations = ['edition 0.9','frames area32 auto'];
        for (const [op] of ops) for (const [prefix,result] of [
            ['checked','?'+type],['saturating',type],['overflowing','('+type+',bool)']
        ]) {
            const name = prefix+op;
            declarations.push('export area32 fn test'+name+'(a:'+type+',b:'+type+')->'+result+
                '{return '+name+'(a,b)}');
        }
        const f = instantiate(Buffer.from(declarations.join('\n')));
        const mem = new DataView(f.memory.buffer);
        const size = bits===64 ? 8 : 4;
        const normalize = signed ? BigInt.asIntN : BigInt.asUintN;
        const limit = 1n << BigInt(bits-Number(signed));
        const min = signed ? -limit : 0n, max = limit-1n;
        const put = (p,x)=>size===4 ? mem.setInt32(p,Number(x),true) : mem.setBigInt64(p,x,true);
        const get = p=>normalize(bits,size===4 ? BigInt(mem.getInt32(p,true)) : mem.getBigInt64(p,true));
        const candidates = bits===8 ? Array.from({length:256},(_,i)=>min+BigInt(i)) :
            [min,min+1n,min+2n,max,max-1n,max-2n,0n,1n,2n,3n,-1n,-2n,-3n,
             127n,128n,255n,256n,32768n,65535n,65536n,2147483648n,4294967295n,
             4294967296n,4294967297n,-4294967296n].filter(x=>x>=min && x<=max);
        for (const [name,calc] of ops) {
            const overflow = f['testoverflowing'+name], checked = f['testchecked'+name], sat = f['testsaturating'+name];
            function compare(a,b) {
                const exact = calc(a,b);
                const bad = exact<min || exact>max;
                const wrapped = normalize(bits,exact);
                const clamped = exact<min ? min : exact>max ? max : exact;
                const args = size+4;
                put(args,a);
                put(args+size,b);
                if (overflow(0,args) || get(0)!==wrapped || mem.getInt32(size,true)!==Number(bad))
                    assert.fail(type+' overflowing'+name+' '+a+', '+b);
                put(args,a);
                put(args+size,b);
                if (checked(0,args) || mem.getInt32(0,true)!==Number(!bad) || get(4)!==(bad ? 0n : exact))
                    assert.fail(type+' checked'+name+' '+a+', '+b);
                put(size,a);
                put(size*2,b);
                if (sat(0,size) || get(0)!==clamped)
                    assert.fail(type+' saturating'+name+' '+a+', '+b);
            }
            for (const a of candidates) for (const b of candidates) compare(a,b);
            if (bits>8) {
                let seed = 93n;
                function next() {
                    seed = BigInt.asUintN(64,seed*6364136223846793005n+1442695040888963407n);
                    return normalize(bits,seed);
                }
                for (let i=0;i<2048;i++) compare(next(),next());
            }
        }
    });
}

function program(body,decl='') {
    return instantiate(Buffer.from('edition 0.9\nframes area32 auto\n'+decl+
        '\nexport fn run(n:i32)->i32 {\n'+body+'\n}')).run(1);
}

test('exact contextual magnitudes agree at compile time and runtime',()=>{
    for (const [type,expr,expected] of [
        ['u32','4294967295',-1],['i64','-9223372036854775808',-2147483648],
        ['i64','-2147483649',-1],['u64','(18446744073709551615)',-1],
        ['i64','4294967295+1i64',1],['u64','1u64+4294967295',1],
        ['u64','18446744073709551615+1u64',0],['u32','4294967295+1u32',0],
        ['i64','9223372036854775808'],['u64','18446744073709551616'],
        ['i64','-9223372036854775809'],['u64','-2147483649'],
        ['i32','2147483648'],['u8','256'],['u32','4294967296'],
    ]) for (const fold of [true,false]) {
        const binding = ' X:'+type+'='+expr+'\n';
        const result = 'return i32(X'+(type.endsWith('64')?'>>>32':'')+')';
        const run = ()=>fold ? program(result,'const'+binding) : program('let'+binding+result);
        if (expected===undefined) assert.throws(run,/Compiler error (4|24) /,expr);
        else assert.equal(run(),expected,expr);
    }
    assert.equal(program('let x:u64=1\nx+=18446744073709551615\nreturn i32(x)'),0);
    assert.throws(()=>program('let x=4294967295\nreturn i32(x)'),/Compiler error 4 /);
});

test('aggregate and product boundaries preserve whole ranges',()=>{
    const tag = 'enum E{A,B(u32)}';
    assert.equal(program('let x:u32=match E.B(4294967295) {A=>0,B(v)=>v}\nreturn i32(x)',tag),-1);
    assert.equal(program('let x:u32=match E.A {A=>4294967295,B(v)=>0}\nreturn i32(x)',tag),-1);
    assert.equal(program('let a:[2]u64=[1,18446744073709551615]\nreturn i32(a[1])'),-1);
    assert.equal(program('return i32(f(18446744073709551615))','fn f(v:u64)->u64{return v}'),-1);
    const pair = 'fn f()->(i8,u32){return -1,4294967295}\n';
    const result = '\nreturn i32(a>>32)+i32(b>>32)';
    assert.throws(()=>program('let a:i64,b:u64=f()'+result,pair),/error 24/);
    assert.equal(program('let x,y=f();let a=i64(x);let b=u64(y)'+result,pair),-1);
    assert.equal(program('let a,b=g()'+result,pair+'fn g()->(i64,u64){return f()}'),-1);
    assert.equal(program('let a:[2]u32=[0,4294967295]\nreturn i32(a[1])'),-1);
    assert.equal(program('let p=P{x:4294967295}\nreturn i32(p.x)','struct P{x:u32}'),-1);
    for (const [body,decl] of [
        ['let x=E.B(n)\nreturn 0',tag],
        ['let x:u8=match E.A {A=>n,B(v)=>0}\nreturn i32(x)',tag],
        ['let p=P{x:n}\nreturn p.x','struct P{x:u8}'],
        ['let a:[2]u8=[0,n]\nreturn a[1]'],
        ['return n','fn f(n:i32)->(i8,u32){return n,3}'],
        ['let a:u64,b:u64=f()'+result,pair],
        ['return n',pair+'fn g()->(i64,i32){return f()}'],
    ]) assert.throws(()=>program(body,decl),/Compiler error 24 /);
});

test('inferred match joins every arm before contextualizing literals',()=>{
    const types = 'enum E{A,B(u64)}';
    for (const arms of ['A=>0,B(x)=>x','B(x)=>x,A=>0']) {
        const code = 'let result=match E.B(4294967296) {'+arms+'}\nreturn i32(result>>>32)';
        assert.equal(program(code,types),1);
        assert.equal(program(code.replace('E.B(4294967296)','E.A').replace('A=>0','A=>18446744073709551615'),types),-1);
        assert.throws(()=>program(code.replace('A=>0','A=>-1'),types),/Compiler error 24 /);
        assert.throws(()=>program(code.replace('A=>0','A=>1i32'),types),/Compiler error 24 /);
    }
    for (const arms of ['A(x)=>x,B(y)=>y','B(y)=>y,A(x)=>x']) {
        const code = 'let v=match E.A(4294967295) {'+arms+'}\nreturn i32(v>>>32)';
        const decl = 'enum E{A(u32),B(i32)}';
        assert.equal(program(code,decl),0);
        assert.equal(program(code.replace('E.A(4294967295)','E.B(-1)'),decl),-1);
    }
    const decl = types+'\nfn next()->E {store32(0,load32(0)+1)\nreturn E.B(4294967296)}';
    assert.equal(program('let v=match next() {A=>0,B(x)=>match E.A {A=>x,B(y)=>y}}\nreturn load32(0)+i32(v>>>32)',decl),2);
});

test('array literals take their scalar domain from all typed leaves',()=>{
    for (const [expr,size] of [['[0,1u8]',2],['[1u8,0]',2],['[[0,0],[0,1u8]]',4],
                               ['[4294967296,1u64]',16],['[4294967296u64,0]',16]]) {
        assert.equal(program('let a='+expr+'\nreturn sizeof(a)'),size);
    }
    for (const expr of ['[0i32,1u8]','[1u8,0i32]','[0,256,1u8]','[[1u8,0],[0,256]]'])
        assert.throws(()=>program('let a='+expr+'\nreturn 0'),/Compiler error 24 /);
    assert.equal(program('let a=[0,next(),next()]\nreturn load32(0)*10+i32(a[2])',
        'fn next()->u8 {store32(0,load32(0)+1)\nreturn u8(load32(0))}'),22);
});

test('module constants, locals and array-valued matches agree in both orders',()=>{
    const tag = 'enum E{A,B}';
    for (const [lhs,rhs,width] of [
        ['0','1u8',1],['0','1u64',8],['4294967295','1u32',4],
        ['18446744073709551615','1u64',8],['[0]','[1u8]',1],
    ]) {
        for (const [x,y] of [[lhs,rhs],[rhs,lhs]]) {
            const pair = '['+x+','+y+']';
            assert.equal(program('let a=Values\nreturn sizeof(a)','const Values='+pair),2*width);
            assert.equal(program('let a='+pair+'\nreturn sizeof(a)'),2*width);
            const arms = x===lhs ? 'A=>['+x+'],B=>['+y+']' : 'B=>['+x+'],A=>['+y+']';
            for (const selected of ['A','B'])
                assert.equal(program('let a=match E.'+selected+' {'+arms+'}\nreturn sizeof(a)',tag),width);
        }
    }
    for (const [x,y] of [['1i32','1u8'],['1u8','1i32'],['256','1u8'],['1u8','256']]) {
        const pair = '['+x+','+y+']';
        assert.throws(()=>program('return n','const Values='+pair),/Compiler error 24 /);
        assert.throws(()=>program('let a='+pair+'\nreturn 0'),/Compiler error 24 /);
        assert.throws(()=>program('let a=match E.A {A=>['+x+'],B=>['+y+']}\nreturn 0',tag),/Compiler error 24 /);
    }
    assert.equal(program('let a=Values\nreturn i32(a[0]>>>32)','const Values=[18446744073709551615,0u64]'),-1);
    assert.equal(program('let a=match E.A {A=>[[4294967296]],B=>[[1u64]]}\nreturn i32(a[0][0]>>>32)',tag),1);
    assert.equal(program('let b=[2u8]\nlet a=match E.A {A=>[1],B=>b}\nreturn sizeof(a)+i32(a[0])',tag),2);
    assert.throws(()=>program('let a=match E.A {A=>[0],B=>[1u8,0]}\nreturn sizeof(a)',tag));
    assert.throws(()=>program('let a=match E.A {A=>[0],B=>1u8}\nreturn sizeof(a)',tag));
});

test('contextual array endpoints and their neighbours across all integer widths',()=>{
    for (const bits of [8,16,32,64]) for (const sign of ['i','u']) {
        const type = sign+bits;
        const max = (1n << BigInt(bits-Number(sign==='i')))-1n;
        const min = sign==='i' ? -max-1n : 0n;
        for (const value of [min-1n,min,max,max+1n]) {
            for (const [x,y] of [[value,'1'+type],['1'+type,value]]) {
                const pair = '['+x+','+y+']';
                for (const [expr,decl,count] of [
                    [pair,'',2],['Values','const Values='+pair,2],
                    ['match E.A {A=>['+x+'],B=>['+y+']}','enum E{A,B}',1],
                ]) {
                    const run = ()=>program('let a='+expr+'\nreturn sizeof(a)',decl);
                    const label = type+' '+expr+' '+decl;
                    if (value<min || value>max) assert.throws(run,/Compiler error (4|24) /,label);
                    else assert.equal(run(),count*bits/8,label);
                }
            }
        }
    }
});

// Use interval containment as the oracle, independently of the frontend's
// rank and signedness rules. A typed ?T result checks the exact domain.
test('all ordered pairs of integer types resolve like binary operators',()=>{
    const types = [];
    for (const bits of [8,16,32,64]) for (const sign of ['i','u']) {
        const span = 1n << BigInt(bits-Number(sign==='i'));
        types.push({name:sign+bits, min:sign==='i' ? -span : 0n, max:span-1n});
    }
    for (const a of types) for (const b of types) {
        const t = types.find(k=>k.min<=a.min && k.min<=b.min && k.max>=a.max && k.max>=b.max);
        const args = 'let a:'+a.name+'='+a.max+'\nlet b:'+b.name+'='+b.max+'\n';
        if (!t) {
            for (const expr of ['checkedAdd(a,b)','saturatingSub(a,b)','overflowingMul(a,b)'])
                assert.throws(()=>program(args+'let '+(expr.startsWith('overflow')?'x,y':'x')+'='+expr+'\nreturn 0'),
                    /Compiler error 24 /,expr);
            continue;
        }
        for (const [name,op] of ops) {
            const exact = op(a.max,b.max);
            const bad = exact<t.min || exact>t.max;
            const clamped = bad ? (exact<t.min ? t.min : t.max) : exact;
            const width = Number(t.name.slice(1));
            const wrapped = t.min<0 ? BigInt.asIntN(width,exact) : BigInt.asUintN(width,exact);
            const body = args+
                'let x:?'+t.name+'=checked'+name+'(a,b)\n'+
                'let y=saturating'+name+'(a,b)\n'+
                'let z,flag=overflowing'+name+'(a,b)\n'+
                'if (flag!='+bad+') | (y!='+clamped+t.name+') | (z!='+wrapped+t.name+') {return 0}\n'+
                'return match x {Some(v)=>'+(bad?'0':'i32(v=='+exact+t.name+')')+', None=>'+Number(bad)+'}';
            assert.equal(program(body),1,body);
        }
    }
});

test('arithmetic calls preserve inference, nesting, effects and try propagation',()=>{
    const decl = 'fn next(x:i32)->i32 {store32(0,load32(0)*10+x)\nreturn x}\n'+
        'fn limit(n:i32)->?i32 {let k=try checkedAdd(n,1)\nreturn checkedMul(k,2)}\n'+
        'fn get(x:?i32)->i32 {return match x {Some(v)=>v,None=>-1}}';
    for (const body of [
        'let x=checkedAdd(next(1),next(2))\nreturn load32(0)*10+get(x)',
        'let v,b=overflowingAdd(next(1),next(2))\nreturn load32(0)*10+v',
        'let x=((checkedAdd(next(1),next(2))))\nreturn get(x)+10*load32(0)',
        'let v,b=(overflowingAdd(next(1),next(2)))\nreturn load32(0)*10+v',
        'let v=saturatingAdd(next(1),next(2))\nreturn load32(0)*10+v',
        'return get(checkedAdd(next(1),next(2)))+10*load32(0)',
    ]) assert.equal(program(body,decl),123,body);
    assert.equal(program('let p=overflowingAdd(40,2)\nreturn p.0'),42);
    assert.equal(program('return get(limit(2147483647))',decl),-1);
    assert.equal(program('return get(limit(20))',decl),42);
    for (const expr of ['limit(20)','checkedAdd(40,2)','checkedMul(6,7)'])
        assert.equal(program('return match (('+expr+')) {Some(v)=>v,None=>0}',decl),42);
    assert.equal(program('let a=[checkedAdd(n,1),checkedSub(n,1)]\nreturn get(a[1])',decl),0);
    assert.equal(program('let a=match E.A {A=>checkedAdd(n,2),B=>checkedMul(n,2)}\nreturn get(a)',
        decl+'\nenum E{A,B}'),3);
    assert.equal(program('return saturatingMul(saturatingAdd(n,2),saturatingSub(16,2))'),42);
    assert.equal(program('let a=saturatingAdd(1i8,255u8)\nreturn sizeof(a)'),2);
    assert.equal(program('let a=saturatingAdd(4294967295,1u32)\nreturn i32(a)'),-1);
    assert.equal(program('let a=saturatingSub(-9223372036854775808,1i64)\nreturn i32(a>>>32)'),-2147483648);
    assert.equal(program('let a=checkedMul(18446744073709551615,2u64)\nreturn match a {None=>1,Some(v)=>0}'),1);
    for (const body of [
        'let a=checkedAdd(true,true)','let a=checkedAdd(256,1u8)','let a=checkedMul(1u8,-1)',
        'let a:?u32=checkedAdd(1,2)','let a=saturatingAdd(1)','let a,b=overflowingSub(1,2,3)',
        'let a:i32=overflowingAdd(1,2)','let a,b=checkedSub(1,2)','let a=1+checkedMul(1,2)',
    ]) assert.throws(()=>program(body+'\nreturn 0'),/Compiler error/,body);
});

test('policy names are edition-specific and add no host dependencies',()=>{
    const legacy = 'fn checkedAdd(a:i32,b:i32)->i32{return a+b}\n'+
        'export fn run(n:i32)->i32{return checkedAdd(n,1)}';
    assert.equal(instantiate(Buffer.from(legacy)).run(7),8);
    assert.throws(()=>instantiate(Buffer.from('edition 0.9\n'+legacy)),/Compiler error 10 /);
    const source = Buffer.from('edition 0.9\nexport fn run(n:i32)->i32{\n'+
        'let a,b=overflowingAdd(n,1)\n'+
        'let q:?i32=(checkedMul(a,2))\n'+
        'return match q {Some(v)=>saturatingSub(v,1),None=>0}}');
    const module = new WebAssembly.Module(compile(source,modules,1));
    assert.deepEqual(WebAssembly.Module.imports(module),[]);
    assert.equal(instantiate(source).run(7),15);
});
