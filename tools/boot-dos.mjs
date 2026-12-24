// Boot two generations with DOSBox-X. Use fresh private images for each.
import fs from 'node:fs';
import path from 'node:path';
import {execFileSync} from 'node:child_process';

const args = process.argv.slice(2);
const work = args.includes('--work') ? ['--work'] : [];
const [kit,system,output,limit='120'] = args.filter(arg=>arg!=='--work');
if (!output || !process.env.DOSBOX || !/^[1-9][0-9]*$/.test(limit))
    throw Error('Set DOSBOX to DOSBox-X and run node tools/boot-dos.mjs KIT DOS2 NEW_DIRECTORY [SECONDS] [--work]');
const run = (...args)=>execFileSync(process.execPath,args,{stdio:'inherit',windowsHide:true});
const config = `[sdl]
autolock=false
[dosbox]
machine=cga
dos mem limit=48
[cpu]
core=normal
cycles=max
[mixer]
nosound=true
[dos]
floppy drive data rate limit=0
[autoexec]
imgmount 0 A.img -t floppy -fs none
imgmount 1 B.img -t floppy -fs none
boot -l a
`;
fs.mkdirSync(output);
const next = path.join(output,'guest-kit');
for (const generation of [1,2]) {
    const dir = path.join(output,'run'+generation);
    run('tools/dos-floppies.mjs',generation===1 ? kit : next,system,dir,'--probe',...work);
    const images = ['A.img'];
    for (let i=2; fs.existsSync(path.join(dir,'A'+i+'.img')); i++) images.push('A'+i+'.img');
    if (work.length) images.push('PLAN.img');
    for (const [index,image] of images.entries()) {
        const suffix = image==='PLAN.img' ? '-plan' : index ? String(index+1) : '';
        fs.writeFileSync(path.join(dir,'boot.conf'),config.replace('A.img',image));
        fs.copyFileSync(path.join(dir,image),path.join(dir,'before'+suffix+'.img'));
        const log = fs.openSync(path.join(dir,'emulator'+suffix+'.log'),'wx');
        console.log('Booting generation',generation,image,'at maximum cycles in',dir);
        try {
            execFileSync(process.env.DOSBOX,
                ['-silent','-nopromptfolder','-conf','boot.conf','-time-limit',limit],
                {cwd:dir,windowsHide:true,stdio:['ignore',log,log],
                 env:{...process.env,SDL_VIDEODRIVER:'dummy',SDL_AUDIODRIVER:'dummy'}});
        } finally {
            fs.closeSync(log);
        }
        if (index+1<images.length)
            run('tools/check-dos-floppies.mjs',kit,dir,'--handoff',String(index+1));
    }
    run('tools/check-dos-floppies.mjs',kit,dir,...(generation===1 ? [next] : []));
}
