// Seed standalone Linux x86-64 filters from the saved Wasm frontend.
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const root = path.resolve(__dirname, '..');
if (process.argv.length>3) throw Error('usage: build24.js [directory]');
const out = path.resolve(process.argv[2] || path.join(root,'build/e24'));
fs.mkdirSync(out, {recursive:true});
const tools = [
    ['module', 'src/frontend', 'twc'],
    ['emit64', 'src/backend', 'twe64'],
    ['pack64', 'src/backend', 'twp64'],
    ['upper', 'examples', 'upper'],
];

function stage(tool, input) {
    const args = [path.join(__dirname, tool+'.js')];
    if (tool!=='twc') args.push(path.join(out, tool+'.wasm'));
    return execFileSync(process.execPath, args, {input});
}
for (const [name,dir] of tools) {
    const source = fs.readFileSync(path.join(root,dir,name+'.tw'));
    fs.writeFileSync(path.join(out,name+'.wasm'), stage('twc',source));
}
for (const [name,,exe] of tools) {
    const raw = stage('emit64',fs.readFileSync(path.join(out,name+'.wasm')));
    fs.writeFileSync(path.join(out,name+'.bin'),raw);
    const image = stage('pack64',raw);
    const file = path.join(out,exe);
    fs.writeFileSync(file,image);
    fs.chmodSync(file,0o755);
    console.log(exe,image.length);
}
