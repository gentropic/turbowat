// One measured recovery on an original IBM PC. Use the verified guest
// kit as input for another generation if desired.
import fs from 'node:fs';
import path from 'node:path';
import {once} from 'node:events';
import {spawn,execFileSync} from 'node:child_process';
import {setTimeout as sleep} from 'node:timers/promises';

const [kit,system,dest] = process.argv.slice(2);
const {BOX86,BOX86_ROMS,BOX86_ASSETS} = process.env;
if (!dest || !BOX86) throw Error('Set BOX86 and run node tools/boot-86box.mjs KIT DOS2 NEW_DIRECTORY');
const dir = path.resolve(dest);
const local = name=>path.join(dir,name);
const run = (...args)=>execFileSync(process.execPath,args,{stdio:'inherit',windowsHide:true});
run('tools/dos-floppies.mjs',kit,system,dir,'--timed');
fs.copyFileSync(local('A.img'),local('before.img'));
fs.mkdirSync(local('nvr'));
fs.writeFileSync(local('86box.cfg'),`[General]
confirm_exit = 0
confirm_reset = 0
confirm_save = 0
vid_renderer = qt_software
[Machine]
machine = ibmpc
cpu_family = 8088
cpu_speed = 4772728
cpu_multi = 1
cpu_use_dynarec = 0
mem_size = 48
[Video]
gfxcard = cga
[Floppy and CD-ROM drives]
fdd_01_type = 525_2dd
fdd_01_fn = ${local('A.img')}
fdd_02_type = 525_2dd
fdd_02_fn = ${local('B.img')}
`);
const args = ['-P',dir,'-L',local('emulator.log'),'--fast-forward'];
if (process.platform==='win32') args.push('--nohook');
if (BOX86_ROMS) args.push('-R',BOX86_ROMS);
if (BOX86_ASSETS) args.push('-A',BOX86_ASSETS);
const box = spawn(BOX86,args,{windowsHide:true,stdio:'ignore'});
const exited = once(box,'exit');
const start = Date.now();
function log(...fields) {
    const line = [(Date.now()-start)/1000,...fields].join(' ');
    fs.appendFileSync(local('progress.log'),line+'\n');
    console.log(line);
}
log('PID',box.pid,...args);
const stop = ()=>{ if (box.exitCode===null && box.signalCode===null) box.kill(); };
process.once('SIGINT',stop);
const seen = new Set();
let done = false;
try {
    while (box.exitCode===null && box.signalCode===null) {
        await sleep(1000);
        if (!seen.size && Date.now()-start>180000) throw Error('No boot probe');
        let disk;
        try { disk = fs.readFileSync(local('B.img')); } catch { continue; }
        for (let p=2560;p<6144 && disk[p];p+=32) {
            if (disk[p]===229 || disk[p+11]&24) continue;
            const name = disk.toString('ascii',p,p+8).trim()+'.'+disk.toString('ascii',p+8,p+11).trim();
            const n = disk.readUInt32LE(p+28);
            if (!n || seen.has(name)) continue;
            const data = 6144+(disk.readUInt16LE(p+26)-2)*1024;
            if (data<6144 || data>=disk.length) continue;
            seen.add(name);
            if (name==='RAM.DAT') {
                log('BIOS KiB',disk.readUInt16LE(data),'block',disk.readUInt16LE(data+2)*16,'DOS',disk[data+4],disk[data+5]);
                if (disk.readUInt16LE(data)!==48 || disk[data+4]!==2) throw Error('Unexpected machine');
            } else if (name.endsWith('.TIM')) log(name,disk.readUInt32LE(data),'ticks');
            else log(name,n);
            if (name==='FAIL.TXT') throw Error('DOS batch failed');
            if (name==='DONE.TXT') done=true;
        }
        if (done) { await sleep(2000); break; }
    }
} finally {
    stop();
    await exited;
    process.off('SIGINT',stop);
}
if (!done) throw Error('Guest stopped before completion');
run('tools/check-dos-floppies.mjs',kit,dir,local('guest-kit'));
