// Build a bootable stress kit without changing the production unit list.
// Each extra source fits one 1 KiB cluster on the 360 KiB system disk.
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const dos = require('../tools/dos');

if (!process.argv[2]) throw Error('Usage: node tests/extended-dos.js NEW_DIRECTORY [--work] [--json]');
const dir = path.resolve(process.argv[2]);
fs.mkdirSync(dir);
const cli = path.join(__dirname,'../tw.js');
execFileSync(process.execPath,[cli,'dos',dir]);
const read = name=>fs.readFileSync(path.join(dir,name));
const write = (name,data)=>fs.writeFileSync(path.join(dir,name),data);
const units = read('units.lst').toString('ascii').trim().split(/\r?\n/);
const extra = ['AUXONE','AUXTWO','AUXTHR','AUXFOUR','AUXFIVE'];
// Push the combined plan, tools and compiler beyond a single work disk.
if (process.argv.includes('--work')) extra.push('AUXSIX','AUXSEV','AUXEIGHT','AUXNINE','AUXTEN');
const source = 'export fn run(n:i32)->i32 { return n'+'+5'.repeat(445)+' }';
write('AUXONE.TW',source);
execFileSync(process.execPath,[cli,'compile','AUXONE.TW','-o','AUXONE.WAS'],{cwd:dir});
for (const unit of extra.slice(1)) {
    write(unit+'.TW',source);
    write(unit+'.WAS',read('AUXONE.WAS'));
}
units.splice(-1,0,...extra);
const plan = units.join('\r\n')+'\r\n';
write('units.lst',plan);
const tools = {};
for (const name of ['i8086','near','loader86','disk86','streams86']) tools[name]=read(name+'.wasm');
const {bounds,slot} = dos(dir,plan,read('TWE.BIN'),tools,write);
assert(bounds.at(-2)>=65536,'Final compiler unit must start above the first 64 KiB');
console.log(process.argv.includes('--json') ? JSON.stringify({bounds,slot}) : {bounds,slot});
