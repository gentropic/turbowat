// A DOS 2 compile with compiler, source, scratch and output on one disk.
// Only export results to the boot floppy after the timed interval.
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {setTimeout as sleep} from 'node:timers/promises';
import assert from 'node:assert/strict';

const profiles = {
    xt:['ibmxt','8088',4772728,'mfm_3600rpm'],
    '386':['asus386','i386dx',33333333,'1989_3500rpm'],
    '486':['isa486','i486dx',33333333,'1993_4000rpm']
};
const [kit,system,folder,profile,mode] = process.argv.slice(2);
if (process.argv.length!==(mode==='--full'?7:6) || !Object.hasOwn(profiles,profile))
    throw Error('Usage: node tools/bench-disk.mjs KIT DOS NEW_FOLDER xt|386|486 [--full]');
const full=mode==='--full';
const [machine,cpu,hz,speed] = profiles[profile];
const xt = cpu==='8088';
const {STARSTEREO,BOX86,BOX86_ROMS,BOX86_ASSETS} = process.env;
const {makeFloppy} = await import(pathToFileURL(path.resolve(STARSTEREO,'release/fat12.mjs')));
const read = (dir,name)=>fs.readFileSync(path.join(dir,name));
const text = lines=>Buffer.from([...lines,''].join('\r\n'),'ascii');
// Read CX:DX with INT 1Ah and write the four little-endian bytes to stdout.
const tick = Buffer.from('30e4cd1a89168000890e8200ba8000b90400bb0100b440cd21b8004ccd21','hex');
function file(disk, name) {
    const sector = disk.readUInt16LE(11), cluster = sector * disk[13];
    const fat = sector * disk.readUInt16LE(14);
    const directory = fat + disk[16] * disk.readUInt16LE(22) * sector;
    const data = directory + disk.readUInt16LE(17) * 32;
    const [base, ext=''] = name.split('.');
    for (let p=directory; p<data && disk[p]; p+=32) {
        if (disk.toString('latin1',p,p+11) !== base.padEnd(8)+ext.padEnd(3)) continue;
        const size = disk.readUInt32LE(p+28);
        if (size > disk.length) throw Error('invalid size');
        let c = disk.readUInt16LE(p+26);
        const out = Buffer.alloc(size);
        for (let i=0; i<size; i+=cluster) {
            const pos = data + (c-2)*cluster;
            if (c<2 || pos+cluster>disk.length) throw Error('incomplete FAT chain');
            disk.copy(out,i,pos,pos+cluster);
            const pair = disk.readUInt16LE(fat+Math.floor(c*1.5));
            c = (c & 1) ? pair>>4 : pair & 4095;
        }
        return out;
    }
}
const files = ['IO.SYS','MSDOS.SYS','COMMAND.COM'].map(name=>({
    name,data:read(system,name),attr:name==='COMMAND.COM'?32:7
}));
files.push({name:'MEM.COM',data:read(system,'MEM2.COM')},
    {name:'AUTOEXEC.BAT',data:text(['ECHO OFF','A:MEM >A:RAM.DAT','C:',
        'IF NOT EXIST C:RUN.BAT GOTO BAD','C:RUN.BAT',':BAD','ECHO FAIL>A:FAIL.TXT'])});
// Stage only seed tools and sources. Keep every timed operation on C.
const outputs = ['AWC.EXE','AWC.BIN','TWE.EXE','TWE.BIN','AWX.EXE',
                 'AWL.EXE','AWP.EXE','AWB.EXE','AWE.EXE'];
const inputs = new Map();
const phases = [];
const expected = new Map();
function rebuild() {
    const units=read(kit,'units.lst').toString('ascii').trim().split(/\r?\n/);
    const backends={NEAR:'near',LOAD:'loader86',EMIT:'stream',DISK:'disk86'};
    for (const name of ['AWC.EXE','AWC.BIN','TWE.EXE','TWE.BIN','AWX.EXE'])
        inputs.set(name,read(kit,name));
    inputs.set('UNITS.LST',read(kit,'units.lst'));
    for (const id of units) {
        assert(/^[A-Z0-9_]{1,8}$/.test(id));
        inputs.set(id+'.TW',read(kit,id+'.TW'));
        expected.set(id+'.WAS',id+'.WAS');
    }
    for (const [id,src] of Object.entries(backends)) {
        inputs.set(id+'.TW',read('compiler/backend',src+'.tw'));
        expected.set(id+'.WAS',src+'.wasm');
    }
    const lines=['ECHO OFF','ECHO READY>A:READY.TXT'];
    function stamp(id) {
        phases.push(id);
        lines.push('TICK >'+id+'.TIM');
    }
    function run(tool,src,dst) {
        lines.push(tool+' <'+src+' >'+dst,'IF ERRORLEVEL 1 GOTO BAD',
                   'IF NOT EXIST '+dst+' GOTO BAD');
    }
    function wrap(id,modes) {
        run('TWE',id+'.WAS',id+'.BIN');
        for (const mode of modes) run('AWX '+mode,id+'.BIN','AW'+mode+'.EXE');
    }
    stamp('START');
    for (const id of [...units,...Object.keys(backends)]) {
        run('AWC',id+'.TW',id+'.WAS');
        stamp(id);
    }
    // Retire the seeds so a stale file can never count as a rebuilt tool.
    lines.push('DEL AWC.BIN','DEL AWC.EXE');
    wrap('NEAR','L');
    stamp('LINKER');
    run('AWL','UNITS.LST','C.PLN');
    stamp('LINKED');
    wrap('LOAD','PBE');
    run('AWP','C.PLN','AWC.EXE');
    run('AWB','C.PLN','AWC.BIN');
    stamp('PACKED');
    // DOS truncates redirected output before starting the program.
    run('TWE','EMIT.WAS','NEWE.BIN');
    lines.push('DEL TWE.BIN','REN NEWE.BIN TWE.BIN','DEL TWE.EXE');
    run('AWE','TWE.BIN','TWE.EXE');
    // Exercise the newly rebuilt TWE loader, then replace AWX last.
    run('TWE','DISK.WAS','DISK.BIN');
    run('AWX X','DISK.BIN','NEWX.EXE');
    lines.push('DEL AWX.EXE','REN NEWX.EXE AWX.EXE');
    stamp('END');
    lines.push('ECHO OK>A:DONE.TXT','GOTO END',':BAD','ECHO FAIL>A:FAIL.TXT',':END');
    return text(lines);
}
const batch = full?rebuild():text(['ECHO OFF','ECHO READY>A:READY.TXT','TICK >START.TIM',
    'AWC <STREAM.TW >TEST.WAS','IF ERRORLEVEL 1 GOTO BAD','TICK >END.TIM',
    'COPY /B START.TIM A:START.TIM','COPY /B END.TIM A:END.TIM','COPY /B TEST.WAS A:TEST.WAS',
    'ECHO OK>A:DONE.TXT','GOTO END',':BAD','ECHO FAIL>A:FAIL.TXT',':END']);
const boot = read(system,'BOOT.BIN');
const a = makeFloppy('360',files,{label:'TURBOWAT',boot});
a.copy(boot,11,11,28);
boot.copy(a);
// DOSBIOS fixed disk BPB: 16 sectors per cluster, 2 eight-sector
// FAT12 copies and 512 root entries. Use a Type 1 partition after track 0.
const sectors = 306*4*17;
const disk = Buffer.alloc(sectors*512);
// When the BIOS boots C first, relocate the MBR to 0000:0600,
// read A sector 1 at 0000:7c00 via INT 13h and jump there.
disk.set(Buffer.from('31c08ed88ec0be007cbf0006b90001fcf3a5ea17060000bb007cb80102b9010031d2cd13ea007c0000','hex'));
disk.set([0,1,1,0,1,3,81,49],446);
disk.writeUInt32LE(17,454);
disk.writeUInt32LE(sectors-17,458);
disk.writeUInt16LE(0xaa55,510);
const part = disk.subarray(17*512);
part.set([0,2,16,1,0,2,0,2],11);
part.writeUInt16LE(sectors-17,19);
part.set([248,8,0,17,0,4,0,17,0],21);
part.writeUInt16LE(0xaa55,510);
const fat = part.subarray(512,9*512);
fat.set([248,255,255]);
let row=17*512, cluster=2;
function add(name,data) {
    const [base,ext] = name.split('.');
    part.write(base.padEnd(8)+ext.padEnd(3),row,'ascii');
    part[row+11]=32;
    part.writeUInt16LE(cluster,row+26);
    part.writeUInt32LE(data.length,row+28);
    row+=32;
    for (let i=0;i<data.length;i+=8192,cluster++) {
        const off=cluster*3>>1;
        const link=i+8192>=data.length?4095:cluster+1;
        const old=fat.readUInt16LE(off);
        fat.writeUInt16LE(cluster&1?(old&15)|(link<<4):(old&61440)|link,off);
        data.copy(part,49*512+(cluster-2)*8192,i,i+8192);
    }
}
if (full) {
    for (const [name,data] of inputs) add(name,data);
} else for (const name of ['AWC.EXE','AWC.BIN','STREAM.TW']) add(name,read(kit,name));
add('TICK.COM',tick);
add('RUN.BAT',batch);
fat.copy(part,9*512);
const dir=path.resolve(folder);
const local=name=>path.join(dir,name);
fs.mkdirSync(dir);
fs.mkdirSync(local('nvr'));
if (!xt) {
    const bytes=read(STARSTEREO,'test/86box/asus386.nvr');
    // One 360 KiB floppy and one BIOS type 1 fixed disk.
    bytes[0x10]=0x10;
    bytes[0x12]=0x10;
    bytes[0x19]=0;
    bytes[0x14]=0x0d;
    bytes.writeUInt16BE(bytes.subarray(16,46).reduce((s,x)=>s+x,0),46);
    fs.writeFileSync(local('nvr/'+machine+'.nvr'),bytes);
}
fs.writeFileSync(local('A.img'),a);

fs.writeFileSync(local('C.img'),disk);
const bus=xt?'mfm':'ide';
fs.writeFileSync(local('86box.cfg'),`[General]
confirm_exit = 0
confirm_reset = 0
confirm_save = 0
vid_renderer = qt_software
[Machine]
machine = ${machine}
cpu_family = ${cpu}
cpu_speed = ${hz}
cpu_multi = 1
cpu_use_dynarec = 0
mem_size = ${xt?256:4096}
[Video]
gfxcard = ${xt?'cga':'vga'}
[Storage controllers]
hdc_1 = ${xt?'st506_xt':'ide_isa'}
[Hard disks]
hdd_01_fn = C.img
hdd_01_${bus}_channel = ${xt?'0':'0:0'}
hdd_01_parameters = 17, 4, 306, 0, ${bus}
hdd_01_speed = ${speed}
[Floppy and CD-ROM drives]
fdd_01_type = 525_2dd
fdd_01_fn = A.img
fdd_02_type = none

`);
const args=['-P',dir,'-L',local('emulator.log'),'--fast-forward','--nohook','-R',BOX86_ROMS,'-A',BOX86_ASSETS];
const box=spawn(BOX86,args,{windowsHide:true,stdio:'ignore'});
const exited=once(box,'exit');
const start=Date.now();
const stop=()=>{ if (box.exitCode===null && box.signalCode===null) box.kill(); };
process.once('SIGINT',stop);
console.log(machine,box.pid,...args);
const limit=full?8*3600000:1200000;
const seen=new Set();
const progress = msg=>{
    const line=(Date.now()-start)/1000+' '+msg;
    console.log(line);
    fs.appendFileSync(local('progress.log'),line+'\n');
};
let next=0;
function checkProgress() {
    const buf=Buffer.alloc(512*32);
    const fd=fs.openSync(local('C.img'),'r');
    try { fs.readSync(fd,buf,0,buf.length,34*512); }
    finally { fs.closeSync(fd); }
    for (let p=0;p<buf.length && next<phases.length;p+=32) {
        if (buf.toString('ascii',p,p+11)===phases[next].padEnd(8)+'TIM'
            && buf.readUInt32LE(p+28)===4) progress(phases[next++]);
    }
}
try {
    while (box.exitCode===null && !seen.has('DONE.TXT')) {
        await sleep(1000);
        if (Date.now()-start>(seen.has('READY.TXT')?limit:90000)) throw Error('Timeout');
        if (full && seen.has('READY.TXT')) {
            try { checkProgress(); } catch (e) { if (!e.code) throw e; }
        }
        let img;
        try { img=read(dir,'A.img'); } catch { continue; }
        const root=(1+2*img.readUInt16LE(22))*512;
        for (let p=root;p<root+img.readUInt16LE(17)*32 && img[p];p+=32) {
            if (img[p]===229 || img[p+11]&8 || !img.readUInt32LE(p+28)) continue;
            const name=img.toString('ascii',p,p+8).trim()+'.'+img.toString('ascii',p+8,p+11).trim();
            if (!name.endsWith('.TXT') && name!=='RAM.DAT') continue;
            if (!seen.has(name)) progress(name);
            seen.add(name);
            if (name==='FAIL.TXT') throw Error('DOS failure');
        }
    }
    await sleep(2000);
} finally {
    stop();
    await exited;
    process.off('SIGINT',stop);
}
assert(seen.has('DONE.TXT'));

const ram=file(read(dir,'A.img'),'RAM.DAT');
// The ISA 486 BIOS reserves one KiB of conventional memory.
assert.equal(ram.readUInt16LE(),xt?256:profile==='486'?639:640);
assert.equal(ram[4],2);
const result=read(dir,'C.img').subarray(17*512);
if (full) {
    for (const name of outputs) assert(file(result,name)?.equals(read(kit,name)),name);
    for (const [name,reference] of expected)
        assert(file(result,name)?.equals(read(kit,reference)),name);
    progress('Nine identical guest files and '+expected.size+' matching Wasm modules');
} else assert(file(result,'TEST.WAS').equals(read(kit,'STREAM.WAS')));
let previous, ticks=0;
for (const id of full?phases:['START','END']) {
    const now=file(result,id+'.TIM').readUInt32LE();
    if (previous!==undefined) ticks+=(now-previous+0x1800b0)%0x1800b0;
    previous=now;
    progress(id+' cumulative ticks '+ticks);
}
assert(ticks>0);
progress([profile,speed,ticks,'ticks',ticks/18.2065,'seconds'].join(' '));
