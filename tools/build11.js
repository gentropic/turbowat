// Build the complete baseline DOS toolchain from bootstrap/module.wasm.
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const root = path.resolve(__dirname, '..');
const out = path.resolve(process.argv[2] || path.join(root, 'build/e11'));
fs.mkdirSync(out, {recursive:true});

function stage(tool, input, file) {
    const args = [path.join(__dirname, tool+'.js')];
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
