// Prepare the cross-emitter and packager sources and offline byte references.
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {source} = require('./output17');
const folder = path.join(__dirname,'../build/e25');
fs.mkdirSync(folder,{recursive:true});
execFileSync(process.execPath,[path.join(__dirname,'build24.js')],{stdio:'inherit'});
for (const name of ['emit64','pack64']) {
    const text = source(name);
    const wasm = execFileSync(process.execPath,[path.join(__dirname,'twc.js')],{input:text});
    const raw = execFileSync(process.execPath,[path.join(__dirname,'emit86.js'),'-Oz'],{input:wasm});
    const file = path.join(folder,name);
    fs.writeFileSync(file+'.tw',text);
    fs.writeFileSync(file+'.wasm',wasm);
    fs.writeFileSync(file+'.bin',raw);
}
