const test = require('node:test');
const assert = require('node:assert/strict');
const c = require('../compiler');
const {source,commands} = require('../tools/twbox');
const execute = require('../runtime/streams');
const modules = c.build();
const box = new WebAssembly.Module(c.compile(source(),modules,1));

const WATIO = c.compileUnit('WATIO',c.read('../src/libwat/stdio.tw'),modules);
const linked = {WATIO, MAIN:c.compileUnit('MAIN',source('twbox',true),modules)};

test('libwat.blocks owns input tails and handles short or failed transfers',()=>{
    const src=c.read('../src/libwat/blocks.tw');
    const wasm=c.compile(src,modules,1);
    assert.deepEqual(wasm,c.compile(src,modules,512));
    let memory, count, sent, handle, writes;
    function transfer(name) {
        return (out,args)=>{
            const p=memory.readUInt32LE(args), n=memory.readUInt32LE(args+4);
            const buffer=memory.subarray(65536+p,65536+p+n);
            if (name==='write' || name==='putFile') {
                if (name==='putFile') assert.equal(memory.readInt32LE(args+8),handle);
                writes.push(Buffer.from(buffer));
                memory.writeInt32LE(sent,out);
            } else {
                assert.equal(n,4096);
                assert.equal(name,handle===-1 ? 'read' : 'readFile');
                if (name==='readFile') assert.equal(memory.readInt32LE(args+8),handle);
                buffer.fill(0xff);
                memory.writeInt32LE(count,out);
            }
            return 0;
        };
    }
    const platform=Object.fromEntries(['read','readFile','write','putFile'].map(k=>[k,transfer(k)]));
    const api=new WebAssembly.Instance(new WebAssembly.Module(wasm),{platform}).exports;
    memory=Buffer.from(api.memory.buffer);
    // area32 next writes tag, count and 1024 words. Reuse that Block as put's input.
    for (handle of [-1,7]) {
        for (count of [4096,1,2,3,0,4095,-1,4097]) {
            memory.writeInt32LE(handle,4104);
            assert.equal(api.next(0,4104),0);
            const failed=count<0 || count>4096;
            assert.equal(memory.readInt32LE(0),Number(failed));
            if (!failed) {
                assert.equal(memory.readInt32LE(4),count);
                assert.deepEqual(memory.subarray(8,4104),Buffer.alloc(4096).fill(255,0,count));
            }
        }
    }
    for (const size of [-1,0,3,4097]) {
        for (sent of [1,0,-1,4]) {
            writes=[];
            memory.writeInt32LE(size,4);
            memory.write('abc',8);
            assert.equal(api.put(0,4),0);
            const success=Number(size===0 || (size===3 && sent===1));
            const bytes=size!==3 ? [] : sent===1 ? ['abc','bc','c'] : ['abc'];
            assert.equal(memory.readInt32LE(0),success);
            assert.deepEqual(writes.map(b=>b.toString()),bytes);
            for (handle of [0,7,-1,-2]) {
                writes=[];
                memory.writeInt32LE(handle,4);
                memory.writeInt32LE(size,8);
                memory.write('abc',12);
                assert.equal(api.putTo(0,4),0);
                assert.equal(memory.readInt32LE(0),handle< -1 ? 0 : success);
                assert.deepEqual(writes.map(b=>b.toString()),handle< -1 ? [] : bytes);
            }
        }
    }
});

function run(args,input='',options={}) {
    // File callbacks keep mutable handle state and must run only once.
    const {app=options.open ? linked : box,read=4096,write=4096,limit=Infinity}=options;
    const data=Buffer.from(input), out=[], err=[];
    let pos=0, written=0;
    const invoke=app.MAIN ? execute.units : execute;
    const status=invoke(app,args,{
        open: options.open,
        read(b) {
            if (read<0) return -1;
            const n=data.copy(b,0,pos,pos+read);
            pos+=n;
            return n;
        },
        write(b) {
            if (written===limit) return -1;
            const n=Math.min(b.length,write,limit-written);
            out.push(Buffer.from(b.subarray(0,n)));
            written+=n;
            return n;
        },
        error(b) {
            err.push(b[0]);
            return 1;
        }
    });
    const result=[status,Buffer.concat(out),Buffer.from(err).toString()];
    if (app===box) assert.deepEqual(run(args,input,{...options,app:linked}),result);
    return result;
}
const ok = text=>[0,Buffer.from(text),''];

test('dispatch preserves empty arguments, spaces and raw UTF-8 bytes',()=>{
    assert.deepEqual(run(['true']),ok(''));
    assert.deepEqual(run(['false']),[1,Buffer.alloc(0),'']);
    assert.deepEqual(run(['echo','a b','','caf\u00e9'], '', {write:1}),ok('a b  caf\u00e9\n'));
    assert.deepEqual(run(['echo','x'.repeat(65536)]),ok('x'.repeat(65536)+'\n'));
    for (const args of [[],['c'],['catalog'],['echoo']]) {
        const [status,out,err]=run(args);
        assert.equal(status,2);
        assert.equal(out.length,0);
        assert.match(err,/^usage: twbox/);
    }
});

test('cat and wc -c handle binary inputs larger than guest memory',()=>{
    const input=Buffer.alloc(1024*1024+3);
    for(let i=0;i<input.length;i++) input[i]=i;
    assert.deepEqual(run(['cat'],input,{read:1031,write:73}),ok(input));
    assert.deepEqual(run(['wc','-c'],input),ok(input.length+'\n'));
});

test('head and wc preserve boundaries and distinguish LF from CR',()=>{
    const data='a\0b\r\nc d\nlast';
    for(const read of [1,2,4,6,4096]) {
        assert.deepEqual(run(['head','-n','1'],data,{read}),ok('a\0b\r\n'));
        assert.deepEqual(run(['head'],data,{read}),ok(data));
        assert.deepEqual(run(['wc'],data,{read}),ok('      2       4      13\n'));
        assert.deepEqual(run(['wc','-lw','-l'],data,{read}),ok('      2       4\n'));
        assert.deepEqual(run(['wc','-w'],data,{read}),ok('4\n'));
    }
    assert.deepEqual(run(['head','-n','0'],data,{read:-1}),ok(''));
    assert.deepEqual(run(['head','-n','2147483647'],data),ok(data));
    assert.deepEqual(run(['head'],'a\n'.repeat(11)),ok('a\n'.repeat(10)));
});

test('usage errors, read failure, zero progress and broken pipes use stderr',()=>{
    for(const args of [['wc','-x'],['cat','-z'],['head','-x'],['head','-n'],
        ['head','-n',''],['head','-n','-1'],['head','-n','2147483648'],['echo','z'.repeat(65537)]])
        assert.deepEqual(run(args),[2,Buffer.alloc(0),'twbox: invalid arguments\n']);
    for(const name of ['cat','head','wc'])
        assert.deepEqual(run([name],'',{read:-1}),[1,Buffer.alloc(0),'twbox: I/O error\n']);
    assert.deepEqual(run(['cat'],'abc',{write:0}),[1,Buffer.alloc(0),'twbox: I/O error\n']);
    for (const [args,line] of [[[],'y\n'],[['a b','','c'],'a b  c\n']])
        assert.deepEqual(run(['yes',...args],'',{limit:8301,write:97}),
            [1,Buffer.from(line.repeat(5000).slice(0,8301)),'twbox: I/O error\n']);
});

test('standalone modules omit dispatch and agree with the multicall build',()=>{
    for(const command of commands) {
        const app=c.compile(source(command),modules);
        const args=command==='echo'?['a b','c']:[];
        const data='a\nb\0c';
        const options={limit:100};
        assert.deepEqual(run(args,data,{...options,app}),run([command,...args],data,options));
    }
});

test('a standalone client uses only selected WATIO imports',()=>{
    const app={WATIO, MAIN:c.compileUnit('MAIN',c.read('../examples/streams/double.tw'),modules)};
    assert.deepEqual(run(['2147483647'],'',{app}),ok('4294967294\n'));
    assert.deepEqual(run(['2147483648'],'',{app}),[2,Buffer.alloc(0),'']);
});

test('a second WATIO client checks page bounds and formats the maximum i64',()=>{
    const src='frames area32 auto\n'+c.read('../src/libwat/stdio-imports.tw')+`
        export fn run(seed:i32)->i32 {
            store8(0,97)
            if !putByte(65536,1) | (getByte(-1)!=-1) { return 1 }
            if !writeAll(65535,2) | (nextArg(1,65536)!=-3) { return 2 }
            if (beginInput(65536)!=-2) | (readInput(-1,-2)!=-1) { return 3 }
            if (parseCount(65537)!=-1) | (repeatPrefix(0,4096)!=-1) { return 4 }
            if (decimal(65518,1)!=-1) | (decimal(0,1,65537)!=-1) { return 5 }
            let n = decimal(0,(i64(1)<<63)-1)
            if (n!=19) | (load8(0)!=97) { return 6 }
            return writeAll(0,n)
        }`;
    const app={WATIO, MAIN:c.compileUnit('MAIN',Buffer.from(src),modules)};
    assert.deepEqual(run([], '', {app,write:2}),ok('9223372036854775807'));
});

function memoryFiles(entries,events=[]) {
    let active=false;
    return path=>{
        const name=path.toString();
        assert.equal(active,false);
        events.push('open '+name);
        if (!Object.hasOwn(entries,name)) return null;
        active=true;
        const bytes=Buffer.from(entries[name]);
        let cursor=0;
        return {
            read(b) {
                assert.equal(active,true);
                const n=bytes.copy(b,0,cursor,cursor+Math.min(3,b.length));
                cursor+=n;
                return n;
            },
            close() {
                assert.equal(active,true);
                events.push('close '+name);
                active=false;
            }
        };
    };
}

test('files share a bounded workspace, preserve names and borrow stdin',()=>{
    const open=memoryFiles({'one two':'a\0b\nsecond','-opt':'one two\n','z':''});
    assert.deepEqual(run(['cat','--','-opt','-','one two'],'stdin',{open,write:2}),
        ok('one two\nstdina\0b\nsecond'));
    assert.deepEqual(run(['head','-n','1','-','one two','-'],'aaa\nbbb\n',{open}),
        ok('==> - <==\naaa\n\n==> one two <==\na\0b\n\n==> - <==\nbbb\n'));
    assert.deepEqual(run(['wc','-c','one two','z','-'],'abc',{open}),
        ok('     10 one two\n      0 z\n      3 -\n     13 total\n'));
    assert.deepEqual(run(['wc','--','-opt'],'',{open}),ok('1 2 8 -opt\n'));
    const long='x'.repeat(65475);
    assert.deepEqual(run(['wc','-c',long],'',{open:memoryFiles({[long]:'xyz'})}),ok('3 '+long+'\n'));
});

test('one owned handle at a time, including early exits and failures',()=>{
    const events=[];
    const open=memoryFiles({a:'abcdef\n',b:'ok\n'},events);
    assert.deepEqual(run(['cat','missing','b'],'',{open}),
        [1,Buffer.from('ok\n'),'twbox: missing: input error\n']);
    assert.deepEqual(run(['head','-n','0','a'],'',{open}),ok(''));
    assert.deepEqual(run(['cat','a','b'],'',{open,limit:1}),
        [1,Buffer.from('a'),'twbox: I/O error\n']);
    assert.deepEqual(events,['open missing','open b','close b','open a','close a','open a','close a']);
    assert.deepEqual(run(['cat','a']),[1,Buffer.alloc(0),'twbox: a: input error\n']);
    assert.equal(run(['cat','a\0b'],'',{open})[0],1);
    assert.equal(events.length,7);
});

test('Wasm adapter closes an owned file on a guest trap',()=>{
    const src='frames area32 auto '+c.read('../src/libwat/files.tw')+
        ' export fn run(n:i32)->i32{store8(0,97) let h=openRead(0,1) return load8(65536)}';
    const events=[];
    assert.throws(()=>execute(c.compile(Buffer.from(src),modules),[],
        {open:memoryFiles({a:'123'},events)}),WebAssembly.RuntimeError);
    assert.deepEqual(events,['open a','close a']);
});

test('linked streams share the argument cursor and isolate raw pages',()=>{
    const specs = {};
    for (const key of ['PRINT','MAIN'])
        specs[key] = c.compileUnit(key,c.read('../examples/streams/'+key.toLowerCase()+'.tw'),modules);
    const chunks = [];
    const io = {write(b){ chunks.push(Buffer.from(b)); return b.length; }};
    assert.equal(execute.units(specs,['first','second'],io),0);
    assert.equal(Buffer.concat(chunks).toString(),'second\nfirst\n');
    assert.equal(execute.units(specs,['only one'],io),2);
    assert.throws(()=>require('../compiler/link').link(specs),/missing provider/);
    const wrong = c.read('../examples/streams/print.tw').toString().replace('cap:i32','cap:u32');
    specs.PRINT = c.compileUnit('PRINT',Buffer.from(wrong),modules);
    assert.throws(()=>execute.units(specs,[],io),/Invalid platform signature/);
});

test('small WATIO leaves room for a private arena and heap in the same unit',()=>{
    const {workspace} = require('../tools/area86');
    for (const n of [0,0.5,65537,NaN]) assert.throws(()=>workspace(n));
    const src = Buffer.concat([c.read('../src/libwat/stdio.tw'),c.read('../src/libwat/arena.tw'),
        c.read('../src/libwat/heap.tw'),Buffer.from(`
        export fn run(seed:i32)->i32 {
            if !arenaInit(64,128,65536) | !heapInit(128,65536,65536) { return 1 }
            let a = arenaAlloc(64,4,4)
            let h = heapAlloc(128,4)
            if (a<0) | (h<0) { return 2 }
            store32(a,123)
            store32(h,456)
            if (readInput(-1,-1)!=61) | (getByte(60)!=120) { return 3 }
            if (getByte(61)!=-1) | !putByte(61,0) | !writeAll(60,2) { return 4 }
            if (readInput(-1,60)!=-1) | (decimal(43,1)!=-1) { return 5 }
            if (load32(a)!=123) | (load32(h)!=456) | !heapFree(128,h) { return 6 }
            return writeAll(0,61)
        }
    `)]);
    const app = c.compileUnit('BOX',src,modules,1,workspace(61)).wasm;
    assert.deepEqual(run([], 'x'.repeat(100), {app}),ok('x'.repeat(61)));
});

test('cat reports close failure and preserves an earlier transfer error',()=>{
    for (const stage of ['read','write','close']) {
        const events=[];
        const open=()=>{
            let left=1;
            return {
                read(buf) {
                    if (stage==='read') return -1;
                    if (!left) return 0;
                    left=0;
                    buf[0]=65;
                    return 1;
                },
                close() {
                    events.push('closed');
                    throw Object.assign(Error('close'),{code:'EIO'});
                }
            };
        };
        const result=run(['cat','input'],'',{open,limit:stage==='write'?0:Infinity});
        assert.deepEqual(result,[1,Buffer.from(stage==='close'?'A':''),
            stage==='write'?'twbox: I/O error\n':'twbox: input: input error\n']);
        assert.deepEqual(events,['closed']);
    }
});

test('wc -m counts Unicode scalars independently of byte and read boundaries',()=>{
    const s='a\0\u00e9\u20ac\ud83d\ude80e\u0301\n';
    for(const read of [1,2,3,4,7,4096]) {
        assert.deepEqual(run(['wc','-m'],s,{read}),ok('8\n'));
        assert.deepEqual(run(['wc','-lwmc'],s,{read}),ok('      1       1       8      15\n'));
    }
    for(const data of [[128],[192,128],[224,159,191],[237,160,128],[244,144,128,128],[245],[240,144,128],[195,65]]) {
        const b=Buffer.from(data);
        assert.equal(run(['wc','-m'],b,{read:1})[0],1);
        assert.deepEqual(run(['wc','-c'],b),ok(b.length+'\n'));
    }
});

test('UTF-8 encoding and incremental decoding round trip at scalar boundaries',()=>{
    const points=[0,127,128,2047,2048,0xd7ff,0xe000,65535,65536,0x10ffff];
    const src='frames area32 auto\n'+c.read('../src/libwat/stdio-imports.tw')+`
        export fn run(seed:i32)->i32 {
            let points=[${points}]
            let p=0
            let sentinel=putByte(65535,42)
            if (utf8.encode(65535,128)!= -1) | (getByte(65535)!=42) {return 1}
            if (utf8.size(-1)!= -1) | (utf8.size(0xd800)!= -1) | (utf8.size(0x110000)!= -1) {return 2}
            for scalar in points {
                let start=p
                p=utf8.encode(p,scalar)
                if p-start!=utf8.size(scalar) {return 3}
                let state=0
                for i in start..p {
                    let next,value=utf8.step(state,getByte(i))
                    if i==p-1 {if next | (value!=scalar) {return 4}}
                    else {if (next<=0) | (value!= -1) {return 5}}
                    state=next
                }
            }
            return writeAll(0,p)
        }`;
    const app={WATIO,MAIN:c.compileUnit('MAIN',Buffer.from(src),modules)};
    assert.deepEqual(run([], '', {app}),ok(String.fromCodePoint(...points)));
});

test('wc keeps UTF-8 state local to each operand and protects long paths',()=>{
    const long='x'.repeat(65475);
    const open=memoryFiles({[long]:'abc',bad:[0xf0,0x90],good:'hi'});
    assert.deepEqual(run(['wc','-lwmc',long],'',{open}),ok('0 1 3 3 '+long+'\n'));
    assert.deepEqual(run(['wc','-m','bad','good'],'',{open}),
        [1,Buffer.from('      2 good\n      2 total\n'),'twbox: bad: invalid UTF-8\n']);
});
