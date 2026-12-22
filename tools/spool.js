// E17 disk-backed experiment. Each invocation owns its new output file.
// Never overwrite an existing file, including the source or another stage.
const fs = require('node:fs');
const {create} = require('./refill');
const {compile} = require('./output17');
const layouts = {twc:[2672,2624,181],emit86:[608,592,0],pack86:[36,32,218]};

function run(tool,input,output,{mode='-Oz',block=512,log=false,io=fs,wasm,guard=false}={}) {
    if (!Object.hasOwn(layouts,tool) || !Number.isInteger(block) || block<1 || block>8192 ||
        !['-O0','-Os','-Oz','-O2'].includes(mode) || (log && tool!=='emit86')) throw Error('Invalid filter options');
    const [base,slot,reserve] = layouts[tool], out = base+block;
    const front = tool==='twc';
    const scratch = front || log;
    const tmp = output+(front?'.bodies':'.patches');
    const stats = {tool,block,guestBytes:out+reserve,bufferBytes:block+3,
                   patches:0,randomWrites:0,scratchBytes:0,outputBytes:0};
    const buf = Buffer.alloc(block), record = Buffer.alloc(3);
    let dest, aux, complete=false;
    const opened = [];
    function open(file,flags) {
        const fd = io.openSync(file,flags);
        opened.push(fd);
        return fd;
    }

    function writeAll(fd,data,position) {
        let sent = 0;
        while (sent<data.length) {
            const n = io.writeSync(fd,data,sent,data.length-sent,position+sent);
            if (!(n>0 && n<=data.length-sent)) throw Error('Short write');
            sent += n;
        }
    }
    function readExact(data,position) {
        let got = 0;
        while (got<data.length) {
            const n = io.readSync(aux,data,got,data.length-got,position+got);
            if (!(n>0 && n<=data.length-got)) throw Error('Truncated scratch file');
            got += n;
        }
    }

    let length = 0, used = 0;
    function flush() {
        writeAll(front?aux:dest,buf.subarray(0,used),length-used);
        used = 0;
    }
    function write(address,value) {
        const pos = address-out;
        if (pos<0 || pos>length || pos>=65536) throw Error('Invalid output position');
        if (pos===length) {
            buf[used++] = value;
            length++;
            if (used===block) flush();
        } else {
            stats.patches++;
            if (log) {
                record.writeUInt16LE(pos);
                record[2] = value;
                writeAll(aux,record,stats.scratchBytes);
                stats.scratchBytes += 3;
            } else if (pos>=length-used) {
                buf[pos-length+used] = value;
            } else {
                stats.randomWrites++;
                record[0] = value;
                writeAll(front?aux:dest,record.subarray(0,1),pos);
            }
        }
        return 0;
    }
    try {
        const src = open(input,'r');
        const stat = io.fstatSync(src);
        if (!stat.isFile() || stat.size>0x7fffffff-base-1) throw Error('Expected a regular input file');
        const guest = create(b=>io.readSync(src,b,0,b.length,null),wasm || compile(tool),write);
        dest = open(output,'wx');
        if (scratch) aux = open(tmp,'wx+');
        const bytes = guest.bytes;
        [base,out,65536,0x4f540000].forEach((v,i)=>bytes.writeUInt32LE(v,i*4));
        if (tool==='emit86') {
            bytes[36] = 3;
            bytes.write(mode,37);
        }
        bytes.writeUInt32LE(block,slot);
        // Tests only. Keep the unused part of the two-page ABI poisoned.
        const unused = bytes.subarray(stats.guestBytes);
        if (guard) unused.fill(0xa5);
        const n = guest.run(stat.size);
        if (guard && unused.some(x=>x!==0xa5)) throw Error('Guest wrote past workspace');
        if (n<0) throw Error(tool+' error '+(-n)+' at byte '+bytes.readUInt32LE(front?24:28));
        flush();
        const prefix = n-length;
        if (prefix<0 || prefix>reserve || (!front && prefix)) throw Error('Output length mismatch');
        if (front) {
            stats.scratchBytes = length;
            writeAll(dest,bytes.subarray(out,out+prefix),0);
            for (let p=0;p<length;p+=block) {
                const part = buf.subarray(0,Math.min(block,length-p));
                readExact(part,p);
                writeAll(dest,part,prefix+p);
            }
        }
        if (log) {
            for (let i=0;i<stats.scratchBytes;i+=3) {
                readExact(record,i);
                const pos = record.readUInt16LE();
                if (pos>=length) throw Error('Invalid patch');
                stats.randomWrites++;
                writeAll(dest,record.subarray(2),pos);
            }
        }
        stats.outputBytes = n;
        complete = true;
        return stats;
    } finally {
        // A delayed write failure can surface on close. Try all descriptors
        // before deciding whether the output may be kept.
        let failure;
        for (const fd of opened.reverse()) {
            try { io.closeSync(fd); } catch (e) { failure ??= e; }
        }
        if (aux!==undefined) {
            try { io.unlinkSync(tmp); } catch (e) { failure ??= e; }
        }
        if (dest!==undefined && (!complete || failure)) io.unlinkSync(output);
        if (failure) throw failure;
    }
}

if (require.main===module) {
    try {
        const [tool,input,output,...flags] = process.argv.slice(2);
        if (!output || flags.some(f=>tool!=='emit86' || !['-O0','-Os','-Oz','-O2','--log'].includes(f)))
            throw Error('usage: spool.js twc|emit86|pack86 input new-output [-O0|-Os|-Oz|-O2] [--log]');
        console.log(JSON.stringify(run(tool,input,output,{
            mode:flags.find(f=>f.startsWith('-O')),log:flags.includes('--log')
        })));
    } catch (e) {
        console.error(e.message);
        process.exitCode = 1;
    }
}
module.exports = {run};
