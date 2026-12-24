// Local-only DOS 2 media. Never distribute the operating system inputs.
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';

const [kit,system,dest,option] = process.argv.slice(2);
if (!dest || !process.env.STARSTEREO || (option && !['--probe','--timed'].includes(option)))
    throw Error('Set STARSTEREO and run node tools/dos-floppies.mjs KIT DOS2 NEW_DIRECTORY [--probe|--timed]');
const formatter = path.resolve(process.env.STARSTEREO,'release/fat12.mjs');
const {makeFloppy,used,capacity} = await import(pathToFileURL(formatter));
const read = (dir,name)=>fs.readFileSync(path.join(dir,name));
const files = ['IO.SYS','MSDOS.SYS','COMMAND.COM'].map(name=>({
    name,data:read(system,name),attr:name==='COMMAND.COM'?32:7
}));
for (const name of ['AWC.EXE','TWE.EXE','TWE.BIN','AWX.EXE','units.lst'])
    files.push({name,data:read(kit,name)});
const units = read(kit,'units.lst').toString('ascii').trim().split(/\r?\n/);
const backends = {NEAR:'near',LOAD:'loader86',EMIT:'stream',DISK:'disk86'};
for (const id of units) {
    if (!/^[A-Z0-9_]{1,8}$/.test(id)) throw Error('Invalid unit');
    files.push({name:id+'.TW',data:read(kit,id+'.TW')});
}
for (const [id,backend] of Object.entries(backends))
    files.push({name:id+'.TW',data:read('compiler/backend',backend+'.tw')});

// Start with the matching work image. Rename its seed once per generation. AWC opens its BIN in the current
// directory. Pass TWE the explicit image path A:\TWE.BIN. Keep all writes on B.
const lines = ['ECHO OFF','IF NOT EXIST B:TWSEED.OVL GOTO BUSY'];
for (const ext of ['BIN','EXE','WAS','PLN','TIM','DAT','TXT'])
    lines.push('IF EXIST B:*.'+ext+' GOTO BUSY');
lines.push('REN B:TWSEED.OVL AWC.BIN','IF NOT EXIST B:AWC.BIN GOTO FAIL');
if (option) lines.push('A:MEM >B:RAM.DAT','IF ERRORLEVEL 1 GOTO FAIL');
// INT 1Ah returns BIOS ticks since midnight in CX:DX. Record DX
// then CX on redirected stdout. Share one cluster for intermediate stamps.
function stamp(name) {
    if (option==='--timed') lines.push('A:TICK >B:'+name+'.TIM');
}
stamp('START');
lines.push('B:');
function step(tool,input,output) {
    if (tool==='A:TWE') tool+=' A:\\TWE.BIN';
    lines.push(tool+' <'+input+' >'+output,'IF ERRORLEVEL 1 GOTO FAIL',
               'IF NOT EXIST '+output+' GOTO FAIL');
}
function emit(id) {
    step('A:TWE',id+'.WAS',id+'.BIN');
    lines.push('DEL '+id+'.WAS');
}
function wrap(id,modes) {
    emit(id);
    for (const mode of modes) step('A:AWX '+mode,id+'.BIN','AW'+mode+'.EXE');
    lines.push('DEL '+id+'.BIN');
}
for (const id of [...units,...Object.keys(backends)]) {
    step('A:AWC','A:'+id+'.TW',id+'.WAS');
    // Long compilations can span multiple BIOS midnights. Timestamp
    // each unit while still leaving room for the linker on B.
    if (option==='--timed') lines.push('A:TICK '+(id===units[0]?'>':'>>')+'B:UNITS.TIM');
    if (id===units[0]) stamp('FIRST');
    if (id===units.at(-1)) stamp('FRONT');
}
stamp('COMPILED');
lines.push('DEL AWC.BIN');
wrap('NEAR','L');
stamp('LINKER');
step('AWL','A:UNITS.LST','C.PLN');
for (const id of units) lines.push('DEL '+id+'.WAS');
stamp('LINKED');
wrap('LOAD','PBE');
step('AWP','C.PLN','AWC.EXE');
step('AWB','C.PLN','AWC.BIN');
lines.push('DEL C.PLN');
stamp('PACKED');
step('A:TWE','EMIT.WAS','TWE.BIN');
lines.push('DEL EMIT.WAS');
step('AWE','TWE.BIN','TWE.EXE');
wrap('DISK','X');
stamp('END');
if (option) lines.push('ECHO OK>B:DONE.TXT');
lines.push('ECHO Build finished. Compare all nine files.','GOTO END',
           ':BUSY','ECHO Supply a fresh matching work image.','GOTO END',
           ':FAIL');
if (option) lines.push('ECHO FAIL>B:FAIL.TXT');
lines.push('ECHO Build failed. Discard the work disk.',':END','');
if (option==='--timed') files.push({name:'TICK.COM',data:Buffer.from(
    '30e4cd1a89168000890e8200ba8000b90400bb0100b440cd21b8004ccd21','hex')});
if (option) files.push({name:'MEM.COM',data:read(system,'MEM2.COM')});
files.push({name:option?'AUTOEXEC.BAT':'RECOVER.BAT',data:Buffer.from(lines.join('\r\n'),'ascii')});
const boot = read(system,'BOOT.BIN');
const a = makeFloppy('360',files,{label:'TURBOWAT',boot});
// Preserve the DOSBIOS boot record except for the formatter's geometry.
a.copy(boot,11,11,28);
boot.copy(a);
const b = makeFloppy('360',[{name:'TWSEED.OVL',data:read(kit,'AWC.BIN')}],{label:'TWWORK'});
fs.mkdirSync(dest);
fs.writeFileSync(path.join(dest,'A.img'),a,{flag:'wx'});
fs.writeFileSync(path.join(dest,'B.img'),b,{flag:'wx'});
console.log('Seed clusters',used('360',files)/1024,'of',capacity('360')/1024);
