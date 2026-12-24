const fs = require('node:fs');
const path = require('node:path');
const c = require('../compiler');
const commands = ['true','false','echo','yes','cat','head','wc'];

function source(command='twbox') {
    const all = command==='twbox';
    if (!all && !commands.includes(command)) throw Error('Unknown command '+command);
    const parts = ['frames area32 auto'];
    const include = name => parts.push(c.read('../src/'+name+'.tw').toString());
    if (all) {
        c.read('../src/twbox/sources.txt').toString().trim().split(/\r?\n/).forEach(include);
        return Buffer.from(parts.join('\n')+'\n');
    }
    if (!['true','false'].includes(command)) {
        const files = ['cat','head','wc'].includes(command);
        if (files) include('libwat/files');
        include('libwat/io');
        include('libwat/args');
        if (command==='head') include('libwat/match');
        include('libwat/streams');
        if (files) include('libwat/inputs');
        if (command==='head') include('libwat/parse');
        if (command==='wc') include('libwat/format');
    }
    include('twbox/'+command);
    const entry = command==='true' ? 'succeed' : command==='false' ? 'fail' : command;
    parts.push('export fn run(seed:i32)->i32 { return '+entry+'() }');
    return Buffer.from(parts.join('\n')+'\n');
}

module.exports = {source,commands};

if (require.main===module) {
    const [dir,...opts] = process.argv.slice(2);
    if (!dir || opts.some(s=>!['--all','--wasm','--reference'].includes(s)))
        throw Error('Usage: node tools/twbox.js DIR [--all] [--wasm] [--reference]');
    fs.mkdirSync(dir,{recursive:true});
    const modules = c.build();
    const tools = opts.includes('--wasm') ? null :
        {near:c.backend('near',modules),streams86:c.backend('streams86',modules),
         app64:c.backend('app64',modules),x64:c.backend('x86_64',modules),win64:c.backend('win64',modules)};
    if (tools) fs.mkdirSync(path.join(dir,'windows'),{recursive:true});
    for (const name of opts.includes('--all') ? ['twbox',...commands] : ['twbox']) {
        const input = source(name);
        const unit = c.compileUnit('BOX',input,modules);
        const stem = path.join(dir,name);
        fs.writeFileSync(stem+'.tw',input);
        fs.writeFileSync(stem+'.wasm',unit.wasm);
        if (tools) {
            const {dos,linux,windows} = require('./stream-images')(unit,tools,opts.includes('--reference'));
            fs.writeFileSync(stem+'.exe',dos);
            fs.writeFileSync(stem,linux,{mode:0o755});
            fs.writeFileSync(path.join(dir,'windows',name+'.exe'),windows);
            console.log(name,'Wasm',unit.wasm.length,'DOS',dos.length,'Linux',linux.length,'Windows',windows.length);
        }
    }
}
