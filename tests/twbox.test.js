const test = require('node:test');
const assert = require('node:assert/strict');
const c = require('../compiler');
const {source,commands} = require('../tools/twbox');
const execute = require('../runtime/streams');
const modules = c.build();
const box = new WebAssembly.Module(c.compile(source(),modules,1));

function run(args,input='',options={}) {
    const {app=box,read=4096,write=4096,limit=Infinity}=options;
    const data=Buffer.from(input), out=[], err=[];
    let pos=0, written=0;
    const status=execute(app,args,{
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
    return [status,Buffer.concat(out),Buffer.from(err).toString()];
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
    for(const args of [['wc','-x'],['wc','file'],['cat','file'],['head','-n'],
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

test('decimal formatting handles counts above the i32 range',()=>{
    const src='frames auto '+c.read('../src/libwat/format.tw')+
        ' export fn run(n:i32)->i32{return decimal(0,(i64(1)<<63)-1)}';
    const wasm=c.compile(Buffer.from(src),modules);
    const {memory,run}=new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports;
    assert.equal(run(0),19);
    assert.equal(Buffer.from(memory.buffer,65536,19).toString(),'9223372036854775807');
});
