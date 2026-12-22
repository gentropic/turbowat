// Build the complete DOS toolchain from bootstrap/module.wasm.
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const root = path.resolve(__dirname, '..');
const args = process.argv.slice(2);
const mode = args[0]?.startsWith('-') ? args.shift() : '-O0';
const directories = {'-O0':'build/e11', '-Os':'build/e12', '-Oz':'build/e13', '-O2':'build/e27'};
if (!Object.hasOwn(directories, mode) || args.length>1 || args[0]?.startsWith('-')) {
    throw Error('usage: build11.js [-O0|-Os|-Oz|-O2] [directory]');
}
const out = path.resolve(args[0] || path.join(root, directories[mode]));
fs.mkdirSync(out, {recursive:true});

function stage(tool, input, file) {
    const args = [path.join(__dirname, tool+'.js')];
    if (tool === 'emit86') args.push(mode);
    if (tool !== 'twc') args.push(path.join(out, tool+'.wasm'));
    const bytes = execFileSync(process.execPath, args, {input});
    fs.writeFileSync(path.join(out, file), bytes);
    console.log(file, bytes.length);
    return bytes;
}

const tools = [
    ['emit86', 'src/backend', 'TWE.EXE'],
    ['pack86', 'src/backend', 'TWP.EXE'],
    ['module', 'src/frontend', 'TWC.EXE'],
    ['calls', 'examples'],
];
for (const [name, dir] of tools) {
    stage('twc', fs.readFileSync(path.join(root, dir, name+'.tw')), name+'.wasm');
}
for (const [name, , exe] of tools) {
    const raw = stage('emit86', fs.readFileSync(path.join(out, name+'.wasm')), name+'.bin');
    if (exe) stage('pack86', raw, exe);
}
