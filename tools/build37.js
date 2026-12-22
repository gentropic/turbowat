// E37. Build native Linux application tools with the E24 filter toolchain.
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {application} = require('./app35');
const root = path.resolve(__dirname,'..');
const args = process.argv[4]==='--args';
const source = name => fs.readFileSync(path.join(root,'src/backend',name+'.tw'),'utf8')
                         .replaceAll('\r\n','\n');

function replace(text, before, after) {
    if (!text.includes(before) || text.indexOf(before)!==text.lastIndexOf(before))
        throw Error('Unexpected E37 source: '+before);
    return text.replace(before,after);
}

function emitter(args=process.argv[4]==='--args') {
    // Share the complete E36 reader and validation. Raw function offsets
    // begin at 12, leaving 0 and 8 available as service table indices.
    const dos = application('emit86',false,args?'args':true);
    const linux = source('emit64');
    const start = dos.indexOf('fn ok('), end = dos.indexOf('fn cursor(');
    const code = linux.indexOf('fn put(');
    if (start<0 || end<=start || code<0) throw Error('Missing emitter boundary');
    let text = '// E37. Linux x86-64 applications.\n'+dos.slice(start,end)+linux.slice(code);
    text = replace(text,'a = 160\n','a = 0\n');
    text = replace(text,'a = 48\n','a = 8\n');
    if (args) {
        text = replace(text,'a = 256\n','a = 4\n');
        text = replace(text,'// Near call displacement relative to raw at CS:704.\n        a = a+64832',
                       '// Offsets within the service table at image-240.');
    } else {
        text = replace(text,'// Near call displacement relative to raw at CS:512.',
                       '// Offsets within the service table at image-128.');
        text = replace(text,'store8(341+2*i,0xfe)','store8(341+2*i,0)');
    }
    text = replace(text,'count = header(end)','count = header(end)\n        f = load8(36)');
    text = replace(text,'const p = 340+2*callee',
                   'const p = 340+2*callee\n    let target = load8(p)+256*load8(p+1)');
    return replace(text,'z = immediate(load32(4)+load8(p)+256*load8(p+1)-load32(20)-4)',
        'if target<12 { target = target-'+(args?240:128)+' }\n        z = immediate(load32(4)+target-load32(20)-4)');
}

function packager(args=process.argv[4]==='--args') {
    const base = source('pack64');
    const start = base.indexOf('fn header(');
    if (start<0) throw Error('Missing ELF header');
    const text = source(args?'adapter39linux':'adapter37')+'\n'+base.slice(start);
    const prefix = 232+(args?320:208);
    return replace(replace(text,'n+404','n+'+prefix),'n>65132','n>'+(65536-prefix));
}

function build(out, inputs) {
    const seed = path.join(out,'filters');
    const run = (name,...args) => execFileSync(process.execPath,[path.join(__dirname,name+'.js'),...args]);
    run('build24',seed);
    function stage(tool,data,wasm) {
        return execFileSync(process.execPath,[path.join(__dirname,tool+'.js'),wasm],{input:data});
    }
    function executable(name,bytes) {
        const file = path.join(out,name);
        fs.writeFileSync(file,bytes);
        fs.chmodSync(file,0o755);
        console.log(name,bytes.length);
    }
    const profile = process.argv.includes('--indices') ? './indices45' :
                    process.argv.includes('--packed') ? './packed44' :
                    process.argv.includes('--exports') ? './exports43' : './import38';
    for (const [name,text] of [['awc64',require(profile).frontend()],
                               ['awe64',emitter()],['awp64',packager()]]) {
        const base = path.join(out,name);
        fs.writeFileSync(base+'.tw',text);
        const wasm = stage('twc',Buffer.from(text),path.join(seed,'module.wasm'));
        fs.writeFileSync(base+'.wasm',wasm);
        const raw = stage('emit64',wasm,path.join(seed,'emit64.wasm'));
        executable(name,stage('pack64',raw,path.join(seed,'pack64.wasm')));
    }
    if (args && process.argv[5]==='--tools') return;
    for (const name of (args?[process.argv[5] || 'greet']:['greet','menu'])) {
        const wasm = fs.readFileSync(path.join(inputs,name.toUpperCase()+'.WAS'));
        const raw = stage('emit64',wasm,path.join(out,'awe64.wasm'));
        executable(name,stage('pack64',raw,path.join(out,'awp64.wasm')));
    }
}

if (require.main===module) {
    build(path.resolve(process.argv[2] || path.join(root,'build/e37')),
          path.resolve(process.argv[3] || path.join(root,'build/e36')));
}
module.exports = {emitter,packager};
