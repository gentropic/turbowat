// Local 86Box integration, following Auditable's StarStereo FreeDOS bench.
// Only use trusted inputs. The temporary floppy contains private boot files.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {pathToFileURL} from 'node:url';
import {setTimeout as sleep} from 'node:timers/promises';

const [machine, order='CD', argument, ...extra] = process.argv.slice(2);
const calls = order==='calls';
const bootstrap = order==='bootstrap';
const bounds = order==='bounds' || order==='bounds-reverse';
const slices = order==='slices' || order==='slices-reverse';
const reverse = order==='speed-reverse' || order==='bounds-reverse' || order==='slices-reverse';
const study = order==='speed-calls';
const speed = slices || bounds || order==='speed' || reverse || study;
const bench = slices ? 'build/e53/' : bounds ? 'build/e33/timing/' : study ? 'build/e26/calls/' : 'build/e26/';
const cross = order==='linux64';
const args = order==='args' || order==='args-run';
const tag = order==='tag' || order==='tag-run';
const imports = tag || args || order==='imports' || order==='imports-run';
const input = imports || ['read','read-run','keys','menu'].includes(order);
const recovery = ['recover','recover58','recover60','recover64-dos','struct65','compact66','nested67','array68','frame69'].includes(order) ? 'dos' : ['recover64','recover58-linux','recover64-linux'].includes(order) ? 'linux' : '';
const recoveryRoot = order==='frame69' ? 'build/e69/' : order==='array68' ? 'build/e68/' : order==='nested67' ? 'build/e67/' : order==='compact66' ? 'build/e66/' : order==='struct65' ? 'build/e65/' : order.startsWith('recover64-') ? 'build/e64/' : order==='recover60' ? 'build/e60/' : order.startsWith('recover58') ? 'build/e58/' : 'build/e50/';
const incremental = ['incremental','incremental-run'].includes(order);
const library = incremental || ['library','library-run'].includes(order);
const segmented = library || ['segments','segments-run'].includes(order);
const wide = segmented || ['indices','indices-run'].includes(order);
const packed = wide || ['packed','packed-run'].includes(order);
const named = packed || ['exports','exports-run'].includes(order);
const direct = named || ['files','files-run','files-big'].includes(order);
const link = direct || order==='link' || order==='link-run' || order==='link-big';
const checked = order==='checked56' || order==='checked56-run';
const compiler57 = order==='compiler57' || order==='compiler57-reverse';
const app = compiler57 || checked || link || input || order==='write' || order==='write-run' || order==='compact55';
const dual = recovery || app || order==='dual';
const tight = dual || cross || order==='dos2-17';
const dos2 = speed || tight || order==='dos2' || order==='probe2';
const probe = order==='probe' || order==='probe2';
const small = order==='small' || probe || dos2;
const ram = small ? Number(argument) : 640;
const emit = small || order==='emit' || calls || bootstrap;
const variant = argument ?? (bootstrap ? '-O0' : emit ? 'emit' : 'timed');
const builds = {'-O0':'build/e11/', '-Os':'build/e12/', '-Oz':'build/e13/'};
const valid = small ? (machine==='xt' || (machine==='pc' && dos2)) && Number.isInteger(ram) && ram>=(dos2?48:64) && ram<=640 && ram%16===0
    : bootstrap ? Object.hasOwn(builds,variant)
    : emit ? variant==='emit'
    : /^(CD|DC|C|D)$/.test(order) && ['timed','stock'].includes(variant);
if ((compiler57 && (machine!=='xt' || ram!==256)) || (speed && (machine!=='xt' || ram!==640)) || extra.length || !['xt','386','pc'].includes(machine) || (machine==='pc' && !dos2) || !valid) {
    throw Error('usage: node tools/bench86.mjs xt|386|pc [speed[-reverse|-calls] 640 | bounds[-reverse] 640 | slices[-reverse] 640 | compact55 KiB | checked56[-run] KiB | compiler57[-reverse] 256 | linux64 KiB | write[-run] KiB | read[-run] KiB | keys KiB | menu KiB | imports[-run] KiB | args[-run] KiB | tag[-run] KiB | link[-run|-big] KiB | files[-run|-big] KiB | exports[-run] KiB | packed[-run] KiB | indices[-run] KiB | segments[-run] KiB | library[-run] KiB | incremental[-run] KiB | recover|recover64|recover58|recover58-linux|recover60|recover64-dos|recover64-linux|struct65|compact66|nested67|array68|frame69 KiB | dual KiB | dos2 KiB | dos2-17 KiB | probe2 KiB | small KiB | probe KiB | bootstrap [-O0|-Os|-Oz] | calls | emit | CD|DC|C|D [timed|stock]]');
}
const xt = machine !== '386';
const timed = variant === 'timed';
const root = path.resolve(import.meta.dirname, '..');
const read = file => fs.readFileSync(path.join(root, file));
if (!process.env.STARSTEREO || !process.env.BOX86) throw Error('Set STARSTEREO and BOX86 first');
const ss = path.resolve(process.env.STARSTEREO);
const load = file => fs.readFileSync(path.join(ss, file));
const {makeFloppy} = await import(pathToFileURL(path.join(ss,'release/fat12.mjs')));

// Read just one root file from the known FAT12 floppy layouts. Reject partial chains.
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

// The private boot images use FAT12 and a single flat root directory.
function allocation(disk) {
    const sector = disk.readUInt16LE(11), cluster = sector * disk[13];
    const fat = sector * disk.readUInt16LE(14);
    const data = fat + disk[16]*disk.readUInt16LE(22)*sector + disk.readUInt16LE(17)*32;
    const total = Math.floor((disk.length-data)/cluster);
    let used = 0;
    for (let c=2; c<total+2; c++) {
        const pair = disk.readUInt16LE(fat+Math.floor(c*1.5));
        if ((c & 1) ? pair>>4 : pair & 4095) used++;
    }
    return {used:used*cluster, free:(total-used)*cluster};
}

const boot = dos2 ? null : load('build/dist/starstereo-1440k-boot30.img');
const files = dos2 ? ['IO.SYS','MSDOS.SYS','COMMAND.COM'].map(name=>({
    name,data:read('build/'+name),attr:name==='COMMAND.COM'?32:7
})) : ['KERNEL.SYS','COMMAND.COM'].map(name => ({name,data:file(boot,name)}));
// INT 1Ah returns BIOS ticks in CX:DX. Write the little-endian pair to stdout.
files.push({name:'TICK.COM',data:dos2?Buffer.from('30e4cd1a89168000890e8200ba8000b90400bb0100b440cd21b8004ccd21','hex'):load('build/86box/TICK.COM')});
const batch = dos2 ? ['TICK BOOT'] : ['@echo off','TICK BOOT'];
const examples = small ? [] : calls || bootstrap ? [['CALLS',132]] : [['AFFINE',43],['SUM',144]];
const outputs = [];
const work = [];
const cases = speed ? JSON.parse(read(bench+'cases.json')) : [];
const trials57 = [];
const stub = Buffer.from('31d2b80c00e80400b44ccd21','hex');
if (small) {
    files.push({name:'MEM.COM',data:read(dos2?'build/MEM2.COM':'build/e18/MEM.COM')});
    batch.push(dual?'MEM >B:RAM.BIN':'MEM >RAM.BIN','if errorlevel 1 goto fail','TICK READY');
    if (speed) {
        if (!cases.length) throw Error('No benchmarks');
        for (const {stem} of reverse ? [...cases].reverse() : cases) {
            files.push({name:stem+'.COM',data:read(bench+stem+'.COM')});
            batch.push(stem+' >'+stem+'.DAT','if errorlevel 1 goto fail');
        }
    } else if (compiler57) {
        const dir = 'build/e57/';
        const tools = ['A54','A55'];
        for (const tool of tools)
            for (const ext of ['EXE','BIN']) {
                const name = tool+'.'+ext;
                files.push({name,data:read(dir+name)});
            }
        for (const name of JSON.parse(read(dir+'cases.json'))) {
            work.push({name:name+'.TW',data:read(dir+name+'.TW')});
            for (const tool of tools) trials57.push({tool,name,stem:tool+name});
        }
        if (order.endsWith('-reverse')) trials57.reverse();
        batch.push('B:','TICK START');
        for (const {tool,name,stem} of trials57)
            batch.push(`A:${tool} <${name}.TW >${stem}.DAT`,'if errorlevel 1 goto fail','TICK '+stem);
    } else if (checked) {
        const dir = 'build/e56/';
        batch.push('B:');
        if (order==='checked56') {
            for (const tool of ['AWC','TWE','TWP'])
                for (const ext of ['EXE','BIN']) {
                    const name = tool+'.'+ext;
                    files.push({name,data:read(dir+'A/'+name)});
                }
            for (const name of ['SUM','BAD']) {
                work.push({name:name+'.TW',data:read(dir+'B/'+name+'.TW')});
                for (const [tool,from,to] of [['AWC','TW','WAS'],['TWE','WAS','BIN'],['TWP','BIN','EXE']]) {
                    batch.push(`A:${tool} <${name}.${from} >${name}.${to}`,'if errorlevel 1 goto fail');
                    outputs.push([name+'.'+to,dir+'ref/'+name+'.'+to]);
                }
                batch.push('TICK '+name);
            }
        } else {
            for (const name of ['SUM.EXE','BAD.EXE']) {
                const data = read(dir+'verified/'+name);
                if (!data.equals(read(dir+'ref/'+name))) throw Error('Stale guest file '+name);
                work.push({name,data});
            }
            work.push({name:'INPUT.DAT',data:read(dir+'ref/INPUT.DAT')});
            batch.push('SUM <INPUT.DAT >SUM.OUT','if errorlevel 1 goto fail',
                       'BAD <INPUT.DAT >BAD.OUT','if errorlevel 254 goto fail',
                       'if not errorlevel 253 goto fail');
            for (const name of ['SUM.OUT','BAD.OUT']) outputs.push([name,dir+'ref/'+name]);
        }
    } else if (order==='compact55') {
        for (const name of ['TWE.EXE','AWC.EXE'])
            files.push({name,data:read('build/e55/'+name)});
        for (const name of ['TWE.BIN','AWC.WAS','SUM.TW'])
            work.push({name,data:read('build/e55/'+name)});
        batch.push('B:','A:TWE <AWC.WAS >AWC.BIN','if errorlevel 1 goto fail',
                   'TICK AWC','A:AWC <SUM.TW >SUM.WAS','if errorlevel 1 goto fail');
        for (const name of ['AWC.BIN','SUM.WAS']) outputs.push([name,'build/e55/'+name]);
    } else if (recovery) {
        const dir = recoveryRoot+recovery+'/';
        const manifest = JSON.parse(read(dir+'files.json'));
        for (const name of manifest.A) files.push({name,data:read(dir+'A/'+name)});
        for (const name of manifest.B) {
            if (!/\.(TW|LST)$/.test(name)) throw Error('Unexpected work disk input '+name);
            work.push({name,data:read(dir+'B/'+name)});
        }
        for (const name of manifest.ref) outputs.push([name,dir+'ref/'+name]);
        for (const line of read(dir+'A/RECOVER.BAT').toString('ascii').split('\r\n')) {
            if (line==='echo Recovery complete') break;
            if (line==='BUILD.BAT') {
                work.push({name:'TAIL.BAT',data:Buffer.from('IF NOT EXIST APP.EXE GOTO BAD\r\nA:TICK >B:END.TIM\r\nGOTO FIN\r\n:BAD\r\nA:TICK >B:FAIL.TIM\r\n:FIN\r\n')});
                batch.push('COPY /B BUILD.BAT+TAIL.BAT GO.BAT','if errorlevel 1 goto fail','GO.BAT');
            } else batch.push(line.replace(/^rem tick /,'TICK '));
        }
    } else if (cross) {
        // Only sources, DOS loaders and the original 8086 compiler and emitter go on disk.
        for (const name of ['TWC.EXE','TWE.EXE','TWP.EXE','TWC.BIN','TWE.BIN']) {
            files.push({name,data:read(name==='TWC.EXE'?'build/TWC17.EXE':'build/e18/'+name)});
        }
        const step = cmd => batch.push(cmd,'if errorlevel 1 goto fail');
        for (const [key,name] of [['E','emit64'],['P','pack64']]) {
            const base = 'build/e25/'+name;
            files.push({name:key+'.TW',data:read(base+'.tw')});
            step('TWC <'+key+'.TW >'+key+'.WAS');
            step('TWE <'+key+'.WAS >NEW'+key+'.BIN');
            outputs.push([key+'.WAS',base+'.wasm'],['TW'+key+'.BIN',base+'.bin']);
            batch.push('TICK NEW'+key);
        }
        step('ren TWE.BIN OLD.BIN');
        step('ren NEWE.BIN TWE.BIN');
        step('ren NEWP.BIN TWP.BIN');
        for (const [guest,src,exe] of [['UPPER','examples/upper','upper'],
            ['TWC','src/frontend/module','twc'],['TWE64','src/backend/emit64','twe64'],
            ['TWP64','src/backend/pack64','twp64']]) {
            const base = 'build/e24/'+path.basename(src);
            files.push({name:guest+'.TW',data:read(src+'.tw')});
            step('TWC <'+guest+'.TW >'+guest+'.WAS');
            step('TWE <'+guest+'.WAS >'+guest+'.RAW');
            step('TWP <'+guest+'.RAW >'+guest+'.ELF');
            outputs.push([guest+'.WAS',base+'.wasm'],[guest+'.RAW',base+'.bin'],
                         [guest+'.ELF','build/e24/'+exe]);
            batch.push('TICK '+guest);
        }
    } else if (order==='link-big' || order==='files-big') {
        const dir = direct?'build/e42/':'build/e41/';
        for (const name of ['AWL.EXE','AWL.BIN','AWP.EXE','AWP.BIN'])
            files.push({name,data:read(dir+name)});
        if (direct) {
            const list = read(dir+'big/PROJECT.LST');
            work.push({name:'PROJECT.LST',data:list});
            for (const stem of list.toString('ascii').trim().split(/\r?\n/)) {
                const name = stem.slice(1)+'.WAS';
                work.push({name,data:read(dir+'big/'+name)});
            }
        } else work.push({name:'BIG.LNK',data:read(dir+'BIG.LNK')});
        batch.push('B:',direct?'A:AWL <PROJECT.LST >BIG.BIN':'A:AWL <BIG.LNK >BIG.BIN','if errorlevel 1 goto fail',
                   'A:AWP <BIG.BIN >BIG.EXE','if errorlevel 1 goto fail');
        for (const name of ['BIG.BIN','BIG.EXE']) outputs.push([name,dir+(direct?'big/':'')+name]);
    } else if (link) {
        const dir = incremental?'build/e49/':library?'build/e48/':segmented?'build/e47/':wide?'build/e45/':packed?'build/e44/':named?'build/e43/':direct?'build/e42/':'build/e41/';
        const plan = direct?'PROJECT.LST':'DEMO.LST';
        const tools = ['MKWAT','AWC','AWL','AWP'];
        if (library) tools.push('AWS');
        for (const tool of tools)
            for (const ext of ['.EXE','.BIN'])
                files.push({name:tool+ext,data:read(dir+tool+ext)});
        const members = library && !incremental?['LEFT.WAS','RIGHT.WAS','UNUSED.WAS']:['LEFT.TW','RIGHT.TW'];
        for (const name of [plan,...members,'MAIN.TW'])
            work.push({name,data:read(dir+name)});
        // DOS 2 chains batch files. Append a timing tail to the actual
        // guest-generated build without keeping another shell in RAM.
        batch.push('B:','A:MKWAT <'+plan+' >BUILD.BAT','if errorlevel 1 goto fail',
                   'COPY /B BUILD.BAT+TAIL.BAT GO.BAT','if errorlevel 1 goto fail','GO.BAT');
        const tail = ['IF NOT EXIST APP.EXE GOTO BAD'];
        if (library) outputs.push(['LINK.LST',dir+'LINK.LST']);
        if (library && !incremental) outputs.push(['UNUSED.WAS',dir+'UNUSED.WAS']);
        if (!direct) outputs.push(['MK1.LNK',dir+'MK1.LNK']);
        if (incremental) {
            for (const name of ['BUILD.BAT','WARM.BAT','LEFT.C49','RIGHT.C49','MAIN.C49'])
                outputs.push([name,dir+'reference/'+name]);
            outputs.push(['COLD.EXE',dir+'APP.EXE']);
            const again = ['IF NOT EXIST APP.EXE GOTO BAD','REN APP.EXE COLD.EXE','A:TICK >B:COLD.TIM',
                           'A:MKWAT <PROJECT.LST >WARM.BAT',
                           'IF ERRORLEVEL 1 GOTO BAD','COPY /B WARM.BAT+LAST.BAT AGAIN.BAT',
                           'IF ERRORLEVEL 1 GOTO BAD','AGAIN.BAT',':BAD','A:TICK >B:FAIL.TIM',''];
            work.push({name:'TAIL.BAT',data:Buffer.from(again.join('\r\n'))});
        } else outputs.push(['BUILD.BAT',dir+'BUILD.BAT']);
        for (const name of ['LEFT.WAS','RIGHT.WAS','MAIN.WAS','APP.BIN','APP.EXE'])
            outputs.push([name,dir+name]);
        if (order.endsWith('-run')) {
            tail.push('APP >APP.TXT','if errorlevel 1 goto bad');
            outputs.push(['APP.TXT',dir+'APP.TXT']);
        }
        tail.push('A:TICK >B:END.TIM','goto finished',':bad','A:TICK >B:FAIL.TIM',':finished','');
        work.push({name:incremental?'LAST.BAT':'TAIL.BAT',data:Buffer.from(tail.join('\r\n'))});
    } else if (app) {
        const dir = tag?'build/e40/':args?'build/e39/':imports?'build/e38/':input?'build/e36/':'build/e35/';
        const program = tag?'TAG':args?'GREET':imports || order==='menu'?'MENU':input?'GREET':'HELLO';
        for (const name of ['AWE.EXE','AWE.BIN','AWP.EXE','AWP.BIN'])
            files.push({name,data:read(dir+name)});
        batch.push('B:');
        if (imports) {
            for (const name of ['AWC.EXE','AWC.BIN'])
                files.push({name,data:read(dir+name)});
            work.push({name:program+'.TW',data:read(args || tag?dir+program+'.TW':'examples/menu.tw')});
            if (order==='imports' || order==='tag') {
                files.push({name:'NEXT.EXE',data:read(dir+'NEXT.EXE')});
                for (const name of ['TWE.EXE','TWE.BIN'])
                    files.push({name,data:read('build/e34/A/'+name)});
                work.push({name:'AWC.TW',data:read(dir+'AWC.TW')});
                batch.push('A:AWC <AWC.TW >AWC.WAS','if errorlevel 1 goto fail',
                           'A:TWE <AWC.WAS >AWC.BIN','if errorlevel 1 goto fail',
                           `A:NEXT <${program}.TW >${program}.WAS`,'if errorlevel 1 goto fail');
                outputs.push(['AWC.WAS',dir+'AWC.WAS'],['AWC.BIN',dir+'AWC.BIN']);
            } else batch.push(`A:AWC <${program}.TW >${program}.WAS`,'if errorlevel 1 goto fail');
            outputs.push([program+'.WAS',dir+program+'.WAS']);
        } else work.push({name:program+'.WAS',data:read(dir+program+'.WAS')});
        batch.push(`A:AWE <${program}.WAS >${program}.BIN`,'if errorlevel 1 goto fail',
                   `A:AWP <${program}.BIN >${program}.EXE`,'if errorlevel 1 goto fail');
        for (const ext of ['.BIN','.EXE']) outputs.push([program+ext,dir+program+ext]);
        if (order==='tag-run') {
            work.push({name:'INPUT.TXT',data:read(dir+'INPUT.TXT')});
            batch.push('TAG "Build log" <INPUT.TXT >TAG.TXT','if errorlevel 1 goto fail');
            outputs.push(['TAG.TXT',dir+'TAG.TXT']);
        } else if (order==='args-run') {
            batch.push('GREET --name "Ada Lovelace" >GREET.TXT','if errorlevel 1 goto fail',
                       'GREET --help >HELP.TXT','if errorlevel 1 goto fail');
            for (const name of ['GREET.TXT','HELP.TXT']) outputs.push([name,dir+name]);
        } else if (order==='menu' || order==='imports-run') {
            files.push({name:'CHOICES.COM',data:read(dir+'CHOICES.COM')});
            batch.push('A:CHOICES','if errorlevel 1 goto fail','MENU >MENU.TXT','if errorlevel 1 goto fail');
            outputs.push(['MENU.TXT',dir+'MENU.TXT']);
        } else if (order==='keys') {
            files.push({name:'KEYS.COM',data:read(dir+'KEYS.COM')});
            batch.push('A:KEYS','if errorlevel 1 goto fail','GREET >CONSOLE.TXT','if errorlevel 1 goto fail');
        } else if (order.endsWith('-run')) {
            if (input) work.push({name:'NAME.TXT',data:read(dir+'NAME.TXT')});
            batch.push(program+(input?' <NAME.TXT':'')+' >'+program+'.TXT','if errorlevel 1 goto fail');
            outputs.push([program+'.TXT',dir+program+'.TXT']);
        }
    } else if (dual) {
        const stage = (disk,drive,name) => disk.push({name,data:read('build/e34/'+drive+'/'+name)});
        for (const key of 'CEP') {
            const tool = 'TW'+key;
            for (const name of [tool+'.EXE',tool+'.BIN','NEW'+key+'.EXE']) stage(files,'A',name);
            stage(work,'B',tool+'.TW');
            outputs.push([tool+'.WAS','build/e18/'+tool+'.WAS'],[tool+'.BIN','build/e18/'+tool+'.BIN']);
        }
        stage(work,'B','MOD.TW');
        stage(files,'A','REBUILD.BAT');
        const lines = read('build/e34/A/REBUILD.BAT').toString('ascii').split('\r\n');
        for (const line of lines) {
            if (line==='echo Rebuild complete') break;
            batch.push(line.replace(/^rem NEW/, 'TICK NEW'));
        }
        outputs.push(['MOD.WAS','bootstrap/module.wasm'],['MOD.BIN','tests/fixtures/module86d.bin'],
                     ['MOD.EXE','build/e13/TWC.EXE']);
    } else if (!probe) {
        for (const key of 'CEP') {
            const tool = 'TW'+key;
            for (const ext of ['EXE','BIN','TW']) {
                const name = tool+'.'+ext;
                files.push({name,data:read(tight && name==='TWC.EXE'?'build/TWC17.EXE':'build/e18/'+name)});
            }
            batch.push('TWC <'+tool+'.TW >'+tool+'.WAS','if errorlevel 1 goto fail',
                       'TWE <'+tool+'.WAS >NEW'+key+'.BIN','if errorlevel 1 goto fail','TICK NEW'+key);
            outputs.push([tool+'.WAS','build/e18/'+tool+'.WAS'],[tool+'.BIN','build/e18/'+tool+'.BIN']);
        }
        // Keep both generations on disk. Load the second by its ordinary name.
        for (const key of 'CEP') {
            batch.push('ren TW'+key+'.BIN OLD'+key+'.BIN','if errorlevel 1 goto fail',
                       'ren NEW'+key+'.BIN TW'+key+'.BIN','if errorlevel 1 goto fail');
        }
        files.push({name:'MOD.TW',data:read('src/frontend/module.tw')});
        batch.push('TWC <MOD.TW >MOD.WAS','if errorlevel 1 goto fail',
                   'TWE <MOD.WAS >MOD.BIN','if errorlevel 1 goto fail',
                   'TWP <MOD.BIN >MOD.EXE','if errorlevel 1 goto fail');
        outputs.push(['MOD.WAS','bootstrap/module.wasm'],['MOD.BIN','tests/fixtures/module86d.bin'],
                     ['MOD.EXE','build/e13/TWC.EXE']);
    }
} else if (bootstrap) {
    for (const name of ['TWC.EXE','TWE.EXE','TWP.EXE']) {
        files.push({name,data:read(builds[variant]+name)});
        outputs.push(['NEW'+name.slice(2),name]);
    }
    for (const [name,src] of Object.entries({
        'MODULE.TW':'src/frontend/module.tw', 'EMIT86.TW':'src/backend/emit86.tw',
        'PACK86.TW':'src/backend/pack86.tw', 'CALLS.TW':'examples/calls.tw',
    })) files.push({name,data:read(src)});
    files.push({name:'STUB.BIN',data:stub});
    outputs.push(['AGAIN.EXE','TWP.EXE'],['CALLS.WAS','calls.wasm'],['CALLS.BIN','calls.bin']);
    batch.push(...read('tests/dos/bootstrap.bat').toString('ascii').trim().split(/\r?\n/)
                   .map(line => line.replace(/^(TWE|NEWE) </, '$1 '+variant+' <')),
               'if not exist OK.TXT goto failed');
} else if (emit) {
    outputs.push(['EMIT86.WAS','emit86.wasm']);
    for (const [name,src] of Object.entries({
        'TWC.EXE':calls?'build/e10/TWC.EXE':'bootstrap/TWC.EXE',
        'TWE.EXE':calls?'build/e10/TWE.EXE':'build/TWE.EXE',
        'EMIT86.TW':'src/backend/emit86.tw',
    })) files.push({name,data:read(src)});
    // DOS .COM prefix: DX:AX = 12, CALL the appended image, exit with AL.
    files.push({name:'STUB.BIN',data:stub});
    batch.push('TWC <EMIT86.TW >EMIT86.WAS','if errorlevel 1 goto fail','TICK REBUILT');
    if (calls) {
        batch.push('TWE <EMIT86.WAS >SELF.BIN','if errorlevel 1 goto fail','TICK SELF');
        outputs.push(['SELF.BIN','emit86.bin']);
    }
    for (const [name,want] of examples) {
        const key = name.toLowerCase();
        files.push({name:name+'.TW',data:read('examples/'+key+'.tw')});
        outputs.push([name+'.WAS',key+'.wasm'],[name+'.BIN',key+'.bin']);
        batch.push(`TWC <${name}.TW >${name}.WAS`,'if errorlevel 1 goto fail',
                   `TWE <${name}.WAS >${name}.BIN`,'if errorlevel 1 goto fail',
                   `copy /b STUB.BIN+${name}.BIN ${name}.COM`,'if errorlevel 1 goto fail',
                   name+'.COM',`if errorlevel ${want+1} goto fail`,`if not errorlevel ${want} goto fail`,
                   'TICK '+name);
    }
} else {
    files.push({name:'MODULE.TW',data:read('src/frontend/module.tw')});
}
for (const mode of emit ? '' : order) {
    const exe = timed ? 'build/BENCH'+mode+'.EXE' :
        (mode==='C' ? 'tests/fixtures/TWC05.EXE' : 'bootstrap/TWC.EXE');
    files.push({name:mode+'.EXE',data:read(exe)});
    batch.push('TICK '+mode+'0',mode+'.EXE <MODULE.TW >'+mode+'.WAS',
               'if errorlevel 1 goto fail','TICK '+mode+'1');
    if (timed) batch.push('ren CLOCK.BIN '+mode+'.BIN','if errorlevel 1 goto fail');
}
batch.push('TICK END','goto finished',bootstrap?':failed':':fail','TICK FAIL',':finished','');
const stamps = [];
if (dos2) {
    for (let i=0; i<batch.length; i++) {
        if (!batch[i].startsWith('TICK ')) continue;
        const stamp = batch[i].slice(5);
        if (incremental && stamp==='END') stamps.push('COLD');
        stamps.push(stamp);
        batch[i] = (dual?'A:TICK >B:':'TICK >')+stamp+'.TIM';
    }
}
files.push({name:'AUTOEXEC.BAT',data:Buffer.from(batch.join('\r\n'))});
const sector = dos2 ? read('build/BOOT.BIN') : load('release/freedos/BOOTFD.BIN');
const floppy = makeFloppy(xt?'360':'1440',files,{label:'TURBOWAT',boot:sector});
if (dos2) {
    // Keep DOSBIOS's complete boot record except for the 360 KiB geometry.
    floppy.copy(sector,11,11,28);
    sector.copy(floppy,0);
}
const vm = fs.mkdtempSync(path.join(os.tmpdir(),'tw86-'));
const img = path.join(vm,'bench.img');
const outputImage = dual ? path.join(vm,'work.img') : img;
if (dual) {
    const disk = makeFloppy('360',work,{label:'TWWORK'});
    fs.writeFileSync(outputImage,disk);
    console.log('Initial B: bytes',allocation(disk));
}
const cfg = path.join(vm,'86box.cfg');
fs.mkdirSync(path.join(vm,'nvr'));
if (!xt) fs.writeFileSync(path.join(vm,'nvr/asus386.nvr'),load('test/86box/asus386.nvr'));
fs.writeFileSync(img,floppy);
fs.writeFileSync(cfg,[
    '[General]','confirm_exit = 0','confirm_reset = 0','confirm_save = 0','vid_renderer = qt_software',
    '[Machine]','machine = '+(machine==='pc'?'ibmpc':xt?'ibmxt86':'asus386'),'cpu_family = '+(xt?'8088':'i386dx'),
    'cpu_speed = '+(xt?4772728:33333333),'cpu_multi = 1','cpu_use_dynarec = 0',
    'mem_size = '+(xt?ram:4096),'[Video]','gfxcard = '+(xt?'cga':'vga'),
    '[Floppy and CD-ROM drives]','fdd_01_type = '+(xt?'525_2dd':'35_2hd'),
    'fdd_01_fn = '+img,...(dual?['fdd_02_type = 525_2dd','fdd_02_fn = '+outputImage]:['fdd_02_type = none']),''
].join('\n'));
const started = Date.now();
// Only request the startup switch on builds that support it (6.0 does not).
const boxArgs = ['-P',vm,'-L',path.join(vm,'log.txt')];
if (process.env.BOX86_ROMS) boxArgs.push('-R',process.env.BOX86_ROMS);
if (process.env.BOX86_ASSETS) boxArgs.push('-A',process.env.BOX86_ASSETS);
if (process.env.BOX86_FAST_FORWARD==='1') {
    boxArgs.push('--fast-forward');
    if (process.platform==='win32') boxArgs.push('--nohook');
    console.log('Requested native fast-forward');
}
else console.log('Starting at normal speed. Fast-forward can be toggled during the run.');
const box = spawn(process.env.BOX86, boxArgs,{stdio:'ignore',windowsHide:true});
console.log(machine,variant,order,vm,'PID',box.pid);
const stop = () => { if (box.exitCode===null && !box.killed) box.kill(); };
process.once('SIGINT',stop);
const runs = order==='recover60' || order.startsWith('recover64-') ? 45 : recovery ? 25 : link ? 6 : imports ? 5 : app ? 2 : small ? (probe?0:8) : bootstrap ? 4 : calls ? 2 : emit ? 1 : order.length;
const deadline = Date.now() + (compiler57 ? 3600000 : xt ? 100000+190000*runs : 30000+35000*runs);
if (bootstrap || small) console.log('Initial data bytes',allocation(floppy));
let times = '';
let result;
try {
    while (Date.now()<deadline && box.exitCode===null && !box.killed) {
        await sleep(1000);
        let text, disk;
        try {
            disk = fs.readFileSync(outputImage);
            if (dos2) {
                text = '';
                for (const stamp of stamps) {
                    const value = file(disk,stamp+'.TIM');
                    if (value?.length===4) text += stamp+' '+value.readUInt32LE(0)+'\n';
                }
            } else text = file(disk,'TIMES.TXT')?.toString('ascii') || '';
        }
        catch { continue; } // The guest may be updating the FAT.
        if (text.includes('\0') || !text.endsWith('\n')) continue;
        if (text!==times) console.log(text.trim().replaceAll(/\s+/g,' '));
        if ((bootstrap || small) && text!==times) console.log('Data bytes',allocation(disk));
        if (small && text!==times && /^READY /m.test(text)) {
            const info = file(disk,'RAM.BIN');
            if (info?.length===(dos2?6:4)) {
                const actual = info.readUInt16LE(0);
                console.log('BIOS KiB',actual,'DOS largest block',info.readUInt16LE(2)*16);
                if (dos2) console.log('DOS',info[4],info[5]);
                if (actual!==ram) throw Error('Emulator selected '+actual+' KiB instead of '+ram);
            }
        }
        times=text;
        if (/^(END|FAIL) /m.test(times)) break;
    }
    if (!/^END /m.test(times)) throw Error('incomplete guest run');
    result = fs.readFileSync(outputImage);
} finally {
    if (box.exitCode===null && box.signalCode===null) {
        const exited = once(box,'exit');
        stop();
        await exited;
    }
    const unchanged = !dual || fs.readFileSync(img).equals(floppy);
    fs.unlinkSync(img);
    if (dual) {
        fs.unlinkSync(outputImage);
        if (!unchanged) throw Error('System disk changed');
        console.log('A: unchanged');
    }
}
const ticks = Object.fromEntries(times.trim().split(/\r?\n/).map(line=>line.split(' ')));
if (order==='keys') {
    const consoleText = file(result,'CONSOLE.TXT')?.toString('ascii');
    console.log('Console output',JSON.stringify(consoleText));
    if (consoleText!=='Name? Hi, Ada!') throw Error('Console mismatch');
}
if (emit) {
    const directory = small ? '' : bootstrap ? builds[variant] : calls ? 'build/e10/' : 'build/';
    for (const [guest,host] of outputs) {
        const bytes = file(result,guest);
        if (!bytes?.equals(read(directory+host))) throw Error(guest+' mismatch');
        console.log(guest,bytes.length,'bytes verified');
    }
    for (const [name,want] of examples) console.log('PASS guest ran',name,'with 12, exit status',want);
    if (order==='checked56') {
        const dir = path.join(root,'build/e56/verified');
        fs.mkdirSync(dir,{recursive:true});
        for (const [name] of outputs) fs.writeFileSync(path.join(dir,name),file(result,name));
    }
}
if (small) {
    const info = file(result,'RAM.BIN');
    if (info?.length!==(dos2?6:4) || info.readUInt16LE(0)!==ram || !ticks.READY ||
        !info.readUInt16LE(2) || info.readUInt16LE(2)*16>=ram*1024) throw Error('Invalid RAM measurement');
    if (dos2 && info[4]!==2) throw Error('Expected DOS 2.x');
    console.log('Wall seconds including boot', (Date.now()-started)/1000);
}
if (compiler57) {
    let previous = Number(ticks.START);
    for (const row of trials57) {
        const expected = read('build/e57/'+row.name+'.WAS');
        const data = file(result,row.stem+'.DAT');
        if (data?.length!==expected.length+8 || !data.subarray(0,-8).equals(expected))
            throw Error('Wasm mismatch for '+row.stem);
        const start = data.readUInt32LE(expected.length), end = data.readUInt32LE(expected.length+4);
        const stop = Number(ticks[row.stem]);
        if (!(previous<=start && start<end && end<=stop)) throw Error('Bad timing for '+row.stem);
        Object.assign(row,{bytes:expected.length,previous,start,end,stop,core:end-start,batch:stop-previous});
        previous = stop;
        console.log(row.stem,expected.length,'bytes verified',row.core,'core ticks',row.batch,'batch ticks');
    }
    fs.writeFileSync(path.join(root,'build/e57/'+order+'.json'),JSON.stringify(trials57,null,2)+'\n');
} else if (speed) {
    for (const row of cases) {
        const data = file(result,row.stem+'.DAT');
        if (data?.length!==10) throw Error('missing timing for '+row.stem);
        const [count,pilot,...samples] = Array.from({length:5},(_,i)=>data.readUInt16LE(2*i));
        if (!count || (count & (count-1)) || pilot<32 || samples.some(t=>t<1 || t>pilot*2))
            throw Error('invalid timing for '+row.stem);
        const median = [...samples].sort((a,b)=>a-b)[1];
        const ms = median*1000/(18.2065*count);
        Object.assign(row,{count,pilot,samples,ms});
        console.log(row.case,row.mode,count,pilot,samples,ms.toFixed(3),'ms');
    }
    fs.writeFileSync(path.join(root,bench,machine+(reverse?'-reverse':'')+'.json'),JSON.stringify(cases,null,2)+'\n');
} else if (bootstrap || (small && !probe)) {
    const points = order==='compact55' ? ['READY','AWC','END'] : recovery ? stamps.slice(1,-1) : incremental ? ['READY','COLD','END'] : app ? ['READY','END'] : cross ? ['READY','NEWE','NEWP','UPPER','TWC','TWE64','TWP64','END']
                         : [small?'READY':'BOOT','NEWC','NEWE','NEWP','END'];
    for (const [i,point] of points.entries()) {
        if (!i) continue;
        const elapsed = ticks[point]-ticks[points[i-1]];
        if (!(elapsed>0)) throw Error('invalid timestamp for '+point);
        console.log(point,elapsed,'ticks');
    }
    if (cross) {
        const dir = fs.mkdtempSync(path.join(root,'build/e25/floppy-'));
        for (const [guest,host] of outputs) {
            if (guest.endsWith('.ELF')) fs.writeFileSync(path.join(dir,path.basename(host)),file(result,guest));
        }
        console.log('Verified guest files',dir);
    }
    const total = ticks.END-ticks[points[0]];
    if (recovery) {
        const dir = fs.mkdtempSync(path.join(root,recoveryRoot+recovery+'/verified-'));
        for (const [name] of outputs) fs.writeFileSync(path.join(dir,name),file(result,name));
        console.log('Verified guest files',dir);
    }
    if (small && !app && !recovery) console.log(cross?'Cross-tool build seconds':'Raw tool rebuild seconds', ((ticks.NEWP-ticks.READY)/18.2065).toFixed(2));
    console.log(variant,'batch',total,'ticks', (total/18.2065).toFixed(2),'s');
}
const expected = read('bootstrap/module.wasm');
for (const mode of emit ? '' : order) {
    const output = file(result,mode+'.WAS');
    if (!output?.equals(expected)) throw Error(mode+' output mismatch');
    const total = ticks[mode+'1']-ticks[mode+'0'];
    const clock = timed && file(result,mode+'.BIN');
    const core = timed ? clock.readUInt32LE(4)-clock.readUInt32LE(0) : null;
    if (!(total>0) || (timed && !(clock.length===8 && core>0 && core<=total))) throw Error('invalid clock');
    const fmt = n => n+' ticks ('+(n/18.2065).toFixed(2)+' s)';
    console.log(mode,output.length,'bytes verified, batch',fmt(total),timed?'core '+fmt(core):'');
}
