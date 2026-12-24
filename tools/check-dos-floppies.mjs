// Verify a booted DOS 2 rehearsal after the emulator releases the images.
// Optionally prepare the next seed from actual guest output.
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';

const [kit,dir,next,through] = process.argv.slice(2);
if (!dir) throw Error('Usage: node tools/check-dos-floppies.mjs KIT RUN_DIRECTORY [NEW_KIT | --handoff VOLUME]');
const read = name=>fs.readFileSync(path.join(dir,name));
function readDisk(disk) {
    assert.equal(disk.length,360*1024);
    assert.equal(disk.readUInt16LE(11),512);
    assert.equal(disk[13],2);
    assert(disk.subarray(512,1536).equals(disk.subarray(1536,2560)), 'FAT copies differ');

    function fat(c) {
        const pair = disk.readUInt16LE(512+Math.floor(c*3/2));
        return c&1 ? pair>>4 : pair&4095;
    }
    const files = new Map(), seen = new Set();
    for (let i=2560; i<6144 && disk[i]; i+=32) {
        if (disk[i]===229 || disk[i+11]&8) continue;
        const name = disk.toString('ascii',i,i+8).trim()+'.'+disk.toString('ascii',i+8,i+11).trim();
        assert(!files.has(name) && !(disk[i+11]&16), 'Unexpected directory or duplicate '+name);
        const size = disk.readUInt32LE(i+28);
        assert(size<=disk.length);
        const data = Buffer.alloc(size);
        let c = disk.readUInt16LE(i+26);
        for (let offset=0; offset<size; offset+=1024) {
            assert(c>=2 && c<356 && !seen.has(c),'Invalid cluster for '+name);
            seen.add(c);
            const pos = 6144+1024*(c-2);
            disk.copy(data,offset,pos,pos+1024);
            c = fat(c);
        }
        assert(size ? c>=4088 : c===0,'Bad chain end for '+name);
        files.set(name,data);
    }
    for (let c=2; c<356; c++) assert(seen.has(c) || !fat(c),'Orphan cluster '+c);
    return files;
}

const handoff = next==='--handoff';
const count = fs.readdirSync(dir).filter(name=>/^A[0-9]*\.img$/.test(name)).length;
const separate = fs.existsSync(path.join(dir,'PLAN.img'));
const end = handoff ? Number(through) : count;
assert(Number.isInteger(end) && end>0 && end<=count && (!handoff || separate || end<count));
const wasm = [];
for (let i=1; i<=end; i++) {
    const image = 'A'+(i===1?'':i)+'.img';
    const disk = read(image);
    assert(disk.equals(read(image.replace('A','before'))),image+' changed');
    if (handoff) {
        for (const name of readDisk(disk).keys())
            if (name.endsWith('.TW')) wasm.push(name.slice(0,-3));
    }
}
const files = readDisk(read('B.img'));
console.log('B disk', [...files.keys()].join(' '));
const ram = files.get('RAM.DAT');
assert(ram?.length===6,'Missing memory report');
const block = ram.readUInt16LE(2)*16;
console.log('DOS',ram[4]+'.'+ram[5],'BIOS KiB',ram.readUInt16LE(0),'free block',block);
assert.equal(ram.readUInt16LE(0),48);
assert.equal(ram[4],2);
assert.equal(block,23504);
if (handoff) {
    const batch = readDisk(read(end===count ? 'PLAN.img' : 'A'+(end+1)+'.img')).get('AUTOEXEC.BAT').toString('ascii');
    const marker = /IF NOT EXIST B:([A-F0-9]{8}\.OVL) GOTO BUSY/.exec(batch)?.[1];
    assert(marker && files.get(marker)?.equals(fs.readFileSync(path.join(kit,'AWC.BIN'))),
           'Missing or incorrect compiler for volume '+(end+1));
    const backend = {NEAR:'near.wasm',LOAD:'loader86.wasm',EMIT:'stream.wasm',DISK:'disk86.wasm'};
    for (const id of wasm) {
        const name = id+'.WAS';
        const expected = fs.readFileSync(path.join(kit,backend[id] ?? name));
        assert(files.get(name)?.equals(expected),name+' mismatch');
    }
    assert.equal(files.size,wasm.length+2);
    console.log('Verified compiler and',wasm.length,'units before volume',end+1);
    process.exit(0);
}
assert.equal(files.get('DONE.TXT')?.toString().trim(),'OK','Incomplete guest run');
if (separate) {
    const original = readDisk(read('before-plan.img'));
    const work = readDisk(read('PLAN.img'));
    assert.equal(work.size,original.size+1);
    for (const [name,data] of original)
        assert(work.get(name)?.equals(data),'Changed plan disk input '+name);
    const expected = execFileSync(process.execPath,
        [path.resolve('tools/link.js'),'near.wasm','256','grow','--dos-kit'],
        {cwd:kit,input:original.get('UNITS.LST'),maxBuffer:360*1024});
    assert(work.get('C.PLN')?.equals(expected),'Link plan mismatch');
    console.log('Verified separate plan',expected.length,'bytes');
}
const outputs = ['AWC.EXE','AWC.BIN','TWE.EXE','TWE.BIN','AWX.EXE','AWL.EXE','AWP.EXE','AWB.EXE','AWE.EXE'];
const timed = files.has('START.TIM');
const phases = ['START','FIRST','FRONT','COMPILED','LINKER','LINKED','PACKED','END'];
const intermediate = timed && files.has('UNITS.TIM');
assert.equal(files.size,outputs.length+2+(timed ? phases.length : 0)+Number(intermediate));
for (const name of outputs)
    assert(files.get(name)?.equals(fs.readFileSync(path.join(kit,name))),name+' mismatch');
console.log('Nine identical guest files, A unchanged');
if (timed) {
    // BIOS ticks wrap at midnight. Each interval must be under a day.
    const day = 0x1800b0;
    let previous, total = 0;
    const marks = [];
    if (intermediate) {
        const units = fs.readFileSync(path.join(kit,'units.lst'),'ascii').trim().split(/\r?\n/);
        const names = [...units,'NEAR','LOAD','EMIT','DISK'];
        const times = files.get('UNITS.TIM');
        assert.equal(times.length,4*names.length);
        names.forEach((name,i)=>marks.push([name,times.readUInt32LE(4*i)]));
    }
    for (const phase of phases) {
        const stamp = files.get(phase+'.TIM');
        assert(stamp?.length===4,'Missing timestamp '+phase);
        if (!intermediate || !['FIRST','FRONT','COMPILED'].includes(phase)) {
            const mark = [phase,stamp.readUInt32LE(0)];
            if (phase==='START') marks.unshift(mark);
            else marks.push(mark);
        }
    }
    for (const [phase,tick] of marks) {
        assert(tick<day);
        if (previous!==undefined) {
            const elapsed = (tick-previous+day)%day;

            total += elapsed;
            console.log(phase,elapsed,'ticks', (elapsed/18.2065).toFixed(2),'guest seconds');
        }
        previous = tick;
    }
    if (!intermediate) console.warn('Sparse timer samples: intervals may omit whole days');
    console.log('Recovery',total,'ticks',(total/18.2065).toFixed(2),'guest seconds');
}
if (next) {
    fs.mkdirSync(next);
    for (const name of outputs) fs.writeFileSync(path.join(next,name),files.get(name));
    for (const name of fs.readdirSync(kit).filter(n=>/^[A-Z0-9_]{1,8}\.TW$|^units\.lst$/.test(n)))
        fs.copyFileSync(path.join(kit,name),path.join(next,name));
}
