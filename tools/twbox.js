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

function images(specs,tools,modules) {
    const graph = require('../compiler/interface').checkUnits(new Map(Object.entries(specs)),{streams:true});
    const link = require('./area64');
    const linux = link(graph,specs,tools.x64,'elf',modules);
    const windows = link(graph,specs,tools.x64,'pe',modules);
    const {bridge,live} = tools.dosLink(specs.MAIN);
    const plan = Buffer.from([...live.keys()].join('\n')+'\n');
    const dos = require('./near')(tools.near,plan,{checked:Object.fromEntries(live),bridge,capacity:65536});
    return {linux,windows,dos,dosLayout:bridge.sizes};
}

module.exports = {source,commands,images};

if (require.main===module) {
    const [dir,...opts] = process.argv.slice(2);
    const index = opts.indexOf('--dos-buffer');
    let bytes;
    if (index>=0) {
        bytes = Number(opts.splice(index,2)[1]);
        if (!opts.includes('--linked') || opts.includes('--wasm') ||
            !Number.isInteger(bytes) || bytes<61 || bytes>65536)
            throw Error('--dos-buffer requires --linked and 61..65536 bytes for TWBox');
    }
    if (!dir || opts.some(s=>!['--all','--wasm','--reference','--linked'].includes(s)))
        throw Error('Usage: node tools/twbox.js DIR [--all] [--wasm] [--reference | --linked [--dos-buffer BYTES]]');
    fs.mkdirSync(dir,{recursive:true});
    const modules = c.build();
    const tools = opts.includes('--wasm') ? null :
        {near:c.backend('near',modules),streams86:c.backend('streams86',modules),
         app64:c.backend('app64',modules),x64:c.backend('x86_64',modules),win64:c.backend('win64',modules)};
    if (tools) fs.mkdirSync(path.join(dir,'windows'),{recursive:true});
    const linked = opts.includes('--linked');
    if (linked && tools) tools.dosLink = require('./area86').watio(modules,bytes);
    if (linked && opts.includes('--reference')) throw Error('Reference linker requires a single unit');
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
        if (tools) {
            const {dos,linux,windows,dosLayout} = linked ? images({WATIO,MAIN:unit},tools,modules) :
                require('./stream-images')(unit,tools,opts.includes('--reference'));
            if (linked) fs.writeFileSync(stem+'.layout.json',JSON.stringify(dosLayout));
            fs.writeFileSync(stem+'.exe',dos);
            fs.writeFileSync(stem,linux,{mode:0o755});
            fs.writeFileSync(path.join(dir,'windows',name+'.exe'),windows);
            console.log(name,'Wasm',unit.wasm.length,'DOS',dos.length,'Linux',linux.length,'Windows',windows.length);
        }
    }
}
