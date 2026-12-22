// Build a refillable variant without changing the import-free bootstrap.
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const source = (name,dir='backend') => fs.readFileSync(path.join(__dirname, '../src', dir, name+'.tw'), 'utf8').replaceAll('\r\n','\n');
const stub = 'fn refill(n:i32) -> i32 { return -1 }';
const service = 'import "platform" "refill" fn refill(n:i32) -> i32';

// Keep the frozen E05 source intact. These are the five functions whose
// byte loads refer to source rather than symbol tables or emitted bodies.
function frontend(binding) {
    let text = source('module','frontend');
    function edit(old, replacement) {
        const found = text.indexOf(old);
        if (found<0 || found!==text.lastIndexOf(old)) throw Error('Unexpected E05 source: '+old);
        text = text.replace(old,replacement);
    }
    for (const name of ['peek','literal','keyword','binding','symbol']) {
        const start = text.indexOf('fn '+name+'(');
        const body = text.slice(start,text.indexOf('\n}',start));
        if (!body.includes('load8(')) throw Error('Missing input load: '+name);
        edit(body,body.replaceAll('load8(','sourceByte('));
    }
    // Save the initial character before scanning an arbitrarily long word.
    for (const [pos,decl] of [['start','const stop = word(start,end)'], ['p','const q = word(p,end)']]) {
        const fn = pos==='start' ? 'binding' : 'symbol';
        const start = text.indexOf('fn '+fn+'(');
        const body = text.slice(start,text.indexOf('\n}',start));
        const first = 'letter(peek('+pos+',end))';
        if (!body.includes(first) || !body.includes(decl)) throw Error('Unexpected '+fn);
        edit(body,body.replace(first,'valid').replace(decl,'const valid = '+first+'\n    '+decl));
    }
    edit('pub = keyword(p,word(p,end))==9','pub = keyword(p,word(p,probeEnd(p,end)))==9');
    const layout = text.slice(text.indexOf('    if (start<2624)'),text.indexOf('    if !load32(16) { p = skip(start,end) }'));
    if (!layout.includes('fail(8)')) throw Error('Unexpected frontend layout');
    edit(layout,'    ignore = streamLayout(n)\n');
    edit('    store32(24,p-start)', '    if (load32(16)==19) | (load32(16)==20) { p = load32(2632) }\n    store32(24,p-start)');
    return binding+'\n'+source('refill','frontend')+'\n'+text;
}

function variant(binding, tool) {
    if (tool==='twc') return frontend(binding);
    if (!['emit86','emit64','pack86','pack64'].includes(tool)) throw Error('Unknown streaming tool');
    let text = source(tool);
    function replace(part, replacement) {
        const begin = '// BEGIN resident '+part;
        const end = '// END resident '+part;
        const i = text.indexOf(begin), j = text.indexOf(end);
        if (i<0 || j<i) throw Error('Missing '+tool+' '+part);
        text = text.slice(0,i)+replacement+text.slice(j+end.length);
    }
    if (tool==='emit86' || tool==='emit64') {
        replace('reader', source('refill'));
        replace('layout', 'z = streamLayout(n)');
    } else {
        text = source('copy86')+'\n'+text;
        replace('layout', `if streamLayout(n) {`);
        replace('copy', `i = copyImage(p,n)
            if i { result = -i p = out+size }
            else { p = p+n }`);
    }
    return binding+'\n'+text;
}

function compileSource(text) {
    return execFileSync(process.execPath, [path.join(__dirname,'twc.js')], {input:text});
}

function compile(tool='emit86') {
    return compileSource(variant(stub,tool));
}

// E05 writes five-byte length slots and one-byte counts. Turn the first
// definitions into imports of the same types. No call or export index moves.
function bind(wasm, names=['refill']) {
    let pos = 8;
    const chunks = [wasm.subarray(0,pos)];
    function length() {
        let n = 0;
        for (let i=0; i<5; i++) {
            const b = wasm.readUInt8(pos++);
            if ((b<128) !== (i===4)) throw Error('Expected E05 length slot');
            n += (b&127)*2**(7*i);
        }
        return n;
    }
    function section(id, bytes) {
        const n = bytes.length;
        chunks.push(Buffer.from([id, n|128, (n>>7)|128, (n>>14)|128, 128, 0]),bytes);
    }
    for (const id of [1,3,5,7,10]) {
        if (wasm[pos++]!==id) throw Error('Unexpected E05 section');
        const n = length(), start = pos, end = start+n;
        const count = wasm[pos++];
        if (id===3) {
            const imports = [Buffer.of(names.length)];
            for (const name of names) {
                imports.push(Buffer.from('\x08platform'),Buffer.of(name.length),Buffer.from(name),
                             Buffer.of(0,wasm[pos++]));
            }
            section(2, Buffer.concat(imports));
        } else if (id===10) {
            for (const name of names) {
                const size = length();
                pos += size;
            }
        }
        if (id===3 || id===10) {
            section(id, Buffer.concat([Buffer.of(count-names.length),wasm.subarray(pos,end)]));
        } else section(id,wasm.subarray(start,end));
        pos = end;
    }
    if (pos!==wasm.length) throw Error('Unexpected E05 length');
    return Buffer.concat(chunks);
}

function create(read, wasm=bind(compile()), write) {
    function refill(want) {
        const base = header.getUint32(0,true);
        try {
            const n = read(bytes.subarray(base,base+want));
            return Number.isInteger(n) && n>=0 && n<=want ? n : -1;
        } catch {
            return -1;
        }
    }
    const {memory,run} = new WebAssembly.Instance(new WebAssembly.Module(wasm),{platform:{refill,write}}).exports;
    const bytes = Buffer.from(memory.buffer);
    const header = new DataView(memory.buffer);
    return {bytes,run};
}

module.exports = {create, compile, bind, variant, stub, service, compileSource, importSource:tool=>variant(service,tool)};
