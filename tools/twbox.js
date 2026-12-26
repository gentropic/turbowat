const fs = require('node:fs');
const path = require('node:path');
const c = require('../compiler');
const commands = ['true','false','echo','yes','cat','head','wc'];

function source(command='twbox',linked=false) {
    const all = command==='twbox';
    if (!all && !commands.includes(command)) throw Error('Unknown command '+command);
    const parts = [];
    const include = name => parts.push(c.read('../src/'+name+'.tw').toString());
    const io = !['true','false'].includes(command);
    if (linked) parts.push('memory 1 1 frames area32 auto');
    else if (!io) parts.push('frames area32 auto');
    if (io) include(linked ? 'libwat/stdio-imports' : 'libwat/stdio');
    if (all) {
        c.read('../src/twbox/sources.txt').toString().trim().split(/\r?\n/).forEach(include);
        return Buffer.from(parts.join('\n')+'\n');
    }
    if (io) include('twbox/support');
    include('twbox/'+command);
    const entry = command==='true' ? 'succeed' : command==='false' ? 'fail' : command;
    parts.push('export fn run(seed:i32)->i32 { return '+entry+'() }');
    return Buffer.from(parts.join('\n')+'\n');
}

function nativeTools(modules,bytes) {
    // Share each backend across applets, including the resized DOS library.
    let x64, app64, win64, near, streams86, link;
    return {
        get x64() { return x64 ??= c.backend('x86_64',modules); },
        get app64() { return app64 ??= c.backend('app64',modules); },
        get win64() { return win64 ??= c.backend('win64',modules); },
        get near() { return near ??= c.backend('near',modules); },
        get streams86() { return streams86 ??= c.backend('streams86',modules); },
        get dosLink() { return link ??= require('./area86').watio(modules,bytes); }
    };
}

function images(specs,tools,modules) {
    const graph = require('../compiler/interface').checkUnits(new Map(Object.entries(specs)),{streams:true});
    let dos;
    function layout() { return dos ??= tools.dosLink(specs.MAIN); }
    return {
        get linux() { return require('./area64')(graph,specs,tools.x64,'elf',modules); },
        get windows() { return require('./area64')(graph,specs,tools.x64,'pe',modules); },
        get dos() {
            const {bridge,live} = layout();
            const plan = Buffer.from([...live.keys()].join('\n')+'\n');
            return require('./near')(tools.near,plan,{checked:Object.fromEntries(live),bridge,capacity:65536});
        },
        get dosLayout() { return layout().bridge.sizes; }
    };
}

// --all selects commands. Repeated --target selects native formats.
function selectTargets(opts) {
    const targets = new Set();
    const names = ['linux','windows','dos'];
    let index;
    while ((index=opts.indexOf('--target'))>=0) {
        const name = opts.splice(index,2)[1];
        if (name==='all') names.forEach(t=>targets.add(t));
        else if (names.includes(name)) targets.add(name);
        else throw Error('--target requires linux, windows, dos or all');
    }
    if (opts.includes('--wasm')) {
        if (targets.size || opts.includes('--reference') || opts.includes('--dos-buffer'))
            throw Error('--wasm cannot select native targets or options');
        return [];
    }
    if (opts.includes('--dos-buffer')) {
        if (targets.size && !targets.has('dos')) throw Error('--dos-buffer requires a DOS target');
        targets.add('dos');
    }
    return targets.size ? [...targets] : ['linux','windows'];
}

// Keep building independent images after a target failure, but never
// report success for a partial build.
function emitTargets(name,targets,result,write) {
    for (const target of targets) {
        try {
            write(target,result[target]);
        } catch (error) {
            console.error(name+' ('+target+'): '+error.message);
            process.exitCode = 1;
        }
    }
}

module.exports = {source,commands,images,nativeTools,selectTargets,emitTargets};

if (require.main===module) {
    const [dir,...opts] = process.argv.slice(2);
    const targets = selectTargets(opts);
    const linked = opts.includes('--linked');
    const reference = opts.includes('--reference');
    const index = opts.indexOf('--dos-buffer');
    let bytes;
    if (index>=0) {
        bytes = Number(opts.splice(index,2)[1]);
        if (!linked || !Number.isInteger(bytes) || bytes<61 || bytes>65536)
            throw Error('--dos-buffer requires --linked and 61..65536 bytes for TWBox');
    }
    if (!dir || dir.startsWith('--') || opts.some(s=>!['--all','--wasm','--reference','--linked'].includes(s)))
        throw Error('Usage: node tools/twbox.js DIR [--all] [--wasm | --target linux|windows|dos|all] [--reference | --linked [--dos-buffer BYTES]]');
    if (linked && reference) throw Error('Reference linker requires a single unit');
    fs.mkdirSync(dir,{recursive:true});
    const modules = c.build();
    const tools = nativeTools(modules,bytes);
    function save(stem,unit) {
        fs.writeFileSync(path.join(dir,stem+'.WAS'),unit.wasm);
        fs.writeFileSync(path.join(dir,stem+'.WAS.twi'),JSON.stringify(unit.interface)+'\n');
        return unit;
    }
    const WATIO = linked && save('WATIO',c.compileUnit('WATIO',c.read('../src/libwat/stdio.tw'),modules));
    if (WATIO) console.log('WATIO Wasm',WATIO.wasm.length);
    for (const name of opts.includes('--all') ? ['twbox',...commands] : ['twbox']) {
        const input = source(name,linked);
        const unit = c.compileUnit(linked?'MAIN':'BOX',input,modules);
        const stem = path.join(dir,name);
        fs.writeFileSync(stem+'.tw',input);
        let live;
        if (linked) {
            save(name==='twbox'?'MAIN':name,unit);
            live = require('../compiler/prune')({WATIO,MAIN:unit},{streams:true});
            const folder = path.join('linked',name);
            fs.mkdirSync(path.join(dir,folder),{recursive:true});
            for (const [id,spec] of live) save(path.join(folder,id),spec);
        } else fs.writeFileSync(stem+'.wasm',unit.wasm);
        if (!targets.length) continue;
        const result = linked ? images({WATIO,MAIN:unit},tools,modules) :
            require('./stream-images')(unit,tools,reference);
        const sizes = [name,'Wasm',unit.wasm.length];
        emitTargets(name,targets,result,(target,image)=>{
            if (target==='windows') {
                fs.mkdirSync(path.join(dir,'windows'),{recursive:true});
                fs.writeFileSync(path.join(dir,'windows',name+'.exe'),image);
            } else if (target==='linux') {
                fs.writeFileSync(stem,image,{mode:0o755});
            } else {
                if (linked) fs.writeFileSync(stem+'.layout.json',JSON.stringify(result.dosLayout));
                fs.writeFileSync(stem+'.exe',image);
            }
            sizes.push(target,image.length);
        });
        console.log(...sizes);
    }
}
