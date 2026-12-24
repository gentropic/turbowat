// Local-only DOS 2 media. Never distribute the operating system inputs.
import {createHash} from 'node:crypto';
import {planVolumes} from './dos-volumes.mjs';
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';

const [kit,system,dest,...flags] = process.argv.slice(2);
const separate = flags.includes('--work');
const [option,extra] = flags.filter(flag=>flag!=='--work');
if (!dest || extra || (separate && option==='--timed') || !process.env.STARSTEREO || (option && !['--probe','--timed'].includes(option)))
    throw Error('Set STARSTEREO and run node tools/dos-floppies.mjs KIT DOS2 NEW_DIRECTORY [--probe [--work] | --work | --timed]');
const formatter = path.resolve(process.env.STARSTEREO,'release/fat12.mjs');
const {makeFloppy,used,capacity,FORMATS} = await import(pathToFileURL(formatter));
const read = (dir,name)=>fs.readFileSync(path.join(dir,name));
const files = ['IO.SYS','MSDOS.SYS','COMMAND.COM'].map(name=>({
    name,data:read(system,name),attr:name==='COMMAND.COM'?32:7
}));
const loader = read(kit,'AWC.EXE');
let loaderOnB = false;
// A timed run cannot reboot between source volumes. Keep the emitter
// image on B for that layout, under a distinct name until the last use.
const timed = option==='--timed';
const link = [], sources = new Map(), staged = new Set();
for (const name of ['TWE.EXE','TWE.BIN','AWX.EXE','units.lst'])
    if (!timed || name!=='TWE.BIN') link.push({name,data:read(kit,name)});
const units = read(kit,'units.lst').toString('ascii').trim().split(/\r?\n/);
const backends = {NEAR:'near',LOAD:'loader86',EMIT:'stream',DISK:'disk86'};
const backendIds = Object.keys(backends);
for (const id of units) {
    if (!/^[A-Z0-9_]{1,8}$/.test(id)) throw Error('Invalid unit');
    sources.set(id,{name:id+'.TW',data:read(kit,id+'.TW')});
}
for (const [id,backend] of Object.entries(backends))
    sources.set(id,{name:id+'.TW',data:read('compiler/backend',backend+'.tw')});

if (option==='--timed') files.push({name:'TICK.COM',data:Buffer.from(
    '30e4cd1a89168000890e8200ba8000b90400bb0100b440cd21b8004ccd21','hex')});
if (option) files.push({name:'MEM.COM',data:read(system,'MEM2.COM')});

if (sources.size!==units.length+backendIds.length) throw Error('Duplicate unit or backend name');
const seed = read(kit,'AWC.BIN');
const boot = read(system,'BOOT.BIN');
// Carry progress in the seed's filename. REN needs no additional clusters.
const hash = createHash('sha256').update(boot).update(seed);
if (separate) hash.update('separate-plan');
for (const {name,data} of [...files,{name:'AWC.EXE',data:loader},...link,...sources.values()])
    hash.update(name+':'+data.length+':').update(data);
function ticket(index) {
    return hash.copy().update(String(index)).digest('hex').slice(0,8).toUpperCase()+'.OVL';
}

function batch(ids,index,last) {
    const input = !index && last ? 'TWSEED.OVL' : ticket(index);
    const lines = ['ECHO OFF','IF NOT EXIST B:'+input+' GOTO BUSY'];
    if (timed) lines.push('IF NOT EXIST B:TWEMIT.OVL GOTO BUSY');
    for (const id of staged) lines.push('IF NOT EXIST B:'+id+'.TW GOTO BUSY');
    if (loaderOnB) lines.push('IF NOT EXIST B:TWSEED.LDR GOTO BUSY');
    if (separate && last) lines.push('IF EXIST A:C.PLN GOTO BUSY');
    if (!index) {
        for (const ext of ['BIN','EXE','WAS','PLN','TIM','DAT','TXT'])
            lines.push('IF EXIST B:*.'+ext+' GOTO BUSY');
    } else lines.push('IF EXIST B:AWC.BIN GOTO BUSY');
    lines.push('REN B:'+input+' AWC.BIN','IF NOT EXIST B:AWC.BIN GOTO F');
    if (loaderOnB) lines.push('REN B:TWSEED.LDR AWC.EXE','IF NOT EXIST B:AWC.EXE GOTO F');
    if (option) lines.push('A:MEM >B:RAM.DAT','IF ERRORLEVEL 1 GOTO F');
    // INT 1Ah returns BIOS ticks since midnight in CX:DX. Record DX
    // then CX on redirected stdout. Share one cluster for intermediate stamps.
    function stamp(name) {
        if (option==='--timed') lines.push('A:TICK >B:'+name+'.TIM');
    }
    stamp('START');
    lines.push('B:');
    function step(tool,input,output) {
        if (tool==='A:TWE') tool+=timed?' B:\\TWEMIT.OVL':' A:\\TWE.BIN';
        lines.push(tool+' <'+input+' >'+output,'IF ERRORLEVEL 1 GOTO F',
                   'IF NOT EXIST '+output+' GOTO F');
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
    for (const id of ids) {
        step(loaderOnB?'B:AWC':'A:AWC',(staged.has(id)?'B:':'A:')+id+'.TW',id+'.WAS');
        if (staged.has(id)) lines.push('DEL B:'+id+'.TW');
        // Long compilations can span multiple BIOS midnights. Timestamp
        // each unit while still leaving room for the linker on B.
        if (option==='--timed') lines.push('A:TICK '+(id===units[0]?'>':'>>')+'B:UNITS.TIM');
        if (id===units[0]) stamp('FIRST');
        if (id===units.at(-1)) stamp('FRONT');
    }
    if (last) {
        stamp('COMPILED');
        lines.push('DEL AWC.BIN');
        if (loaderOnB) lines.push('DEL AWC.EXE');
        wrap('NEAR','L');
        stamp('LINKER');
        const plan = separate ? 'A:C.PLN' : 'C.PLN';
        step('AWL','A:UNITS.LST',plan);
        for (const id of units) lines.push('DEL '+id+'.WAS');
        stamp('LINKED');
        wrap('LOAD','PBE');
        step('AWP',plan,'AWC.EXE');
        step('AWB',plan,'AWC.BIN');
        if (!separate) lines.push('DEL C.PLN');
        stamp('PACKED');
        step('A:TWE','EMIT.WAS','TWE.BIN');
        lines.push('DEL EMIT.WAS');
        step('AWE','TWE.BIN','TWE.EXE');
        wrap('DISK','X');
        if (timed) lines.push('DEL TWEMIT.OVL');
        stamp('END');
        if (option) lines.push('ECHO OK>B:DONE.TXT');
        lines.push('ECHO Build finished. Compare all nine files.');
    } else {
        const next = ticket(index+1);
        const volume = separate && ids.at(-1)===backendIds.at(-1) ? 'PLAN' : 'A'+(index+2);
        lines.push('REN AWC.BIN '+next,'IF NOT EXIST '+next+' GOTO F',
                   option ? 'ECHO Boot '+volume+' with the same work disk.' :
                            'ECHO At the prompt insert '+volume+' in drive A and run A:RECOVER.');
    }
    lines.push('GOTO END',':BUSY','ECHO Check volume order and matching work disk.','GOTO END',
               ':F');
    if (option) lines.push('ECHO FAIL>B:FAIL.TXT');
    lines.push('ECHO Build failed. Discard the work disk.',':END','');
    return {name:option?'AUTOEXEC.BAT':'RECOVER.BAT',data:Buffer.from(lines.join('\r\n'),'ascii')};
}

function layout(ids,index,last) {
    const compiler = loaderOnB ? [] : [{name:'AWC.EXE',data:loader}];
    return [...files,...compiler,...(last ? link : []),...ids.filter(id=>!staged.has(id)).map(id=>sources.get(id)),batch(ids,index,last)];
}
function fits(entries) {
    // Reserve one root slot for the volume label.
    return entries.length<FORMATS['360'].root && used('360',entries)<=capacity('360');
}
// The launcher can share B with its overlay until both are released
// before linking. Move it only when doing so avoids a volume change.
const all = [...sources.keys()];
if (!separate && !fits(layout(all,0,true))) {
    loaderOnB = true;
    loaderOnB = fits(layout(all,0,true)) && fits([{data:seed},{data:loader}]);
}
// Single-boot measurements can borrow space on the fresh work disk.
// Stage the earliest sources first so their clusters are released early.
if (timed) {
    for (const id of units) {
        if (fits(layout(all,0,true))) break;
        staged.add(id);
    }
}
const volumes = planVolumes(units,backendIds,layout,fits,separate);
if (option==='--timed' && volumes.length>1)
    throw Error('Timed recovery needs a single uninterrupted boot');
const work = [{name:volumes.length===1?'TWSEED.OVL':ticket(0),data:seed}];
if (timed) work.push({name:'TWEMIT.OVL',data:read(kit,'TWE.BIN')});
for (const id of staged) work.push(sources.get(id));
if (loaderOnB) work.push({name:'TWSEED.LDR',data:loader});
const b = makeFloppy('360',work,{label:'TWWORK'});
fs.mkdirSync(dest);
for (const [index,entries] of volumes.entries()) {
    const isPlan = separate && index===volumes.length-1;
    const name = isPlan ? 'PLAN.img' : 'A'+(index ? index+1 : '')+'.img';
    const a = makeFloppy('360',entries,{label:isPlan?'TWPLAN':'TURBOWAT',boot});
    // Preserve the DOSBIOS boot record except for the formatter's geometry.
    a.copy(boot,11,11,28);
    boot.copy(a);
    fs.writeFileSync(path.join(dest,name),a,{flag:'wx'});
    console.log(name,'clusters',used('360',entries)/1024,'of',capacity('360')/1024);
}
fs.writeFileSync(path.join(dest,'B.img'),b,{flag:'wx'});
