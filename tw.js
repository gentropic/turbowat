#!/usr/bin/env node
const fs = require('node:fs');
const {nativeMemory} = require('./compiler/memory');
const path = require('node:path');
const {build,backend,compile,compileUnit,filter,read,units,targets} = require('./compiler');

// Only host failures reach the fallback serializer. PREFIX already supplied
// the complete record for a source diagnostic.
function writeFile(...args) {
    try { return fs.writeFileSync(...args); }
    catch (err) { err.driverStatus = 74; throw err; }
}

function usage(message) { return Object.assign(Error(message),{driverStatus:64}); }

function main(argv,json) {
    if (json) argv.splice(argv.indexOf('--diagnostics=json'),1);
    const [command,file,...args] = argv;
    const options = {file,diagnostics:json ? 'json' : 'text'};
    if (command==='prune' && file && args.length) {
        const input = new Map();
        for (const name of args) {
            const info = JSON.parse(fs.readFileSync(name+'.twi','utf8'));
            if (input.has(info.unit)) throw Error('Duplicate unit '+info.unit);
            input.set(info.unit,{interface:info,wasm:fs.readFileSync(name)});
        }
        const program = require('./compiler/prune')(input,{streams:true});
        // Use a new directory and numeric filenames. Interface names
        // remain data and cannot overwrite the input library objects.
        fs.mkdirSync(file);
        let i = 0;
        for (const {wasm,interface:info} of program.values()) {
            const out = path.join(file,'u'+(i++)+'.WAS');
            writeFile(out,wasm);
            writeFile(out+'.twi',JSON.stringify(info)+'\n');
            console.log(out,info.unit,wasm.length);
        }
        return;
    }
    const modules = build();
    if (command==='host' && ['windows','linux'].includes(file) && args.length===2 && args[0]==='-o') {
        const driver = backend(file==='windows'?'win64':'driver64',modules);
        const image = require('./tools/compiler64')(modules,undefined,undefined,driver);
        return writeFile(args[1],image,{mode:0o755});
    }
    if ((command==='build' || command==='dos') && !args.length) {
        const dir = file || path.join(__dirname,'build',command==='dos' ? 'dos' : 'compiler');
        fs.mkdirSync(dir,{recursive:true});
        const write = (name,data)=>writeFile(path.join(dir,name),data);
        const plan = Object.keys(units).join('\r\n')+'\r\n';
        write('units.lst',plan);
        for (const [id,name] of Object.entries(units)) {
            const source = read('frontend/'+name+'.tw');
            if (!compile(source,modules).equals(modules[id])) throw Error(id+' failed self-rebuild');
            write(id+'.TW',source);
            write(id+'.WAS',modules[id]);
        }
        const tools = {};
        for (const name of targets) {
            tools[name] = backend(name,modules);
            write(name+'.wasm',tools[name]);
        }
        const stream = filter(tools.i8086,tools.stream,'-Oz');
        if (command==='dos') {
            const result = require('./tools/dos')(dir,plan,stream,tools,write);
            console.log(JSON.stringify(result));
        } else write('TWE.BIN',stream);
        return;
    }
    if (command==='build' && file==='windows' && args.length===3 && args[1]==='-o') {
        const spec = compileUnit('MAIN',fs.readFileSync(args[0]),modules,64,{...options,file:args[0]});
        if (spec.interface.imports.some(sig=>sig.unit==='platform')) {
            const tools = {x64:backend('x86_64',modules),win64:backend('win64',modules)};
            const image = require('./tools/stream-images').windows(spec,tools);
            return writeFile(args[2],image,{mode:0o755});
        }
        const graph = require('./compiler/interface').checkUnits({MAIN:spec});
        const image = require('./tools/area64')(graph,{MAIN:spec},backend('x86_64',modules),'pe',modules);
        return writeFile(args[2],image,{mode:0o755});
    }
    if (command==='filter' && ['dos','linux'].includes(file) && args.length===3 && args[1]==='-o') {
        const layout = {};
        const wasm = compile(fs.readFileSync(args[0]),modules,64,layout,undefined,{...options,file:args[0]});
        if (layout.rawOrigin) throw Error('Resident filter headers require raw origin zero');
        const dos = file==='dos';
        const limits = nativeMemory(wasm);
        const code = filter(backend(dos?'i8086':'x86_64',modules),wasm,dos?'-Oz':undefined);
        const image = filter(backend(dos?'pack86':'pack64',modules),code,
            limits.max===2 && limits.min===2 ? undefined : limits);
        return writeFile(args[2],image,{mode:0o755});
    }
    if (command==='emit' && ['i8086','x86_64','dos'].includes(file) && args[0] && args[1]==='-o' &&
        (args.length===3 || (args.length===4 && file!=='x86_64'))) {
        const wasm = fs.readFileSync(args[0]);
        nativeMemory(wasm);
        if (!WebAssembly.validate(wasm)) throw Error('Invalid Wasm');
        return writeFile(args[2],filter(backend(file,modules),wasm,args[3]));
    }
    if (command==='compile' && file && args[0]==='-o') {
        if (args.length===2) return writeFile(args[1],compile(fs.readFileSync(file),modules,64,undefined,undefined,options));
        if (args.length===4 && args[2]==='--unit') {
            const unit = compileUnit(args[3],fs.readFileSync(file),modules,64,options);
            writeFile(args[1],unit.wasm);
            return writeFile(args[1]+'.twi',JSON.stringify(unit.interface)+'\n');
        }
    }
    if (command==='check' && file && !args.length) {
        compile(fs.readFileSync(file),modules,64,undefined,undefined,options);
        return;
    }
    if (command==='run' && file && args.length<=1) {
        const n = Number(args[0]??0);
        if (!Number.isInteger(n) || n<-(2**31) || n>=2**32) throw usage('Expected i32 argument');
        const wasm = compile(fs.readFileSync(file),modules,64,undefined,undefined,options);
        console.log(new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports.run(n));
        return;
    }
    throw usage('Usage: node tw.js [--diagnostics=json] check source | prune new-dir [library.WAS ...] main.WAS | build [dir] | build windows source -o program.exe | dos [dir] | host (linux|windows) -o twc | check source | compile source -o module [--unit NAME] | run source [n] | filter (dos|linux) source -o executable | emit (i8086|dos|x86_64) module -o binary [-O0|-Os|-Oz|-O2]');
}

const argv = process.argv.slice(2);
const json = argv[0]==='--diagnostics=json' || argv[1]==='--diagnostics=json';
try { main(argv,json); }
catch (err) {
    if (json && !err.renderedJSON) {
        const status = err.driverStatus ?? (err.syscall ? (err.syscall==='mkdir' ? 74 : 66)
            : (argv[0]==='prune' || (argv[0]==='build' && argv[1]==='windows')) ? 72 : 70);
        console.error(JSON.stringify({code:'TW00'+status,severity:'error',message:err.message,file:err.path}));
        process.exitCode = status;
    } else {
        console.error(err.message);
        process.exitCode = err.status || 1;
    }
}
