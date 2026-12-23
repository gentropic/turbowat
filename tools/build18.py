"""Build the E18 small DOS loaders and seed their trusted E17 images."""
import argparse
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from build import ROOT, binutil, cmd

# Code reservations are independent of any particular output file length.
TOOLS = {'C': ('twc', 2672, 2624, 18), 'E': ('emit86', 608, 592, 16),
         'P': ('pack86', 36, 32, 4)}
STACK = 1024


def loader(tool, budget, *, small_code=False, speed_output=False, system_drive=False,
           application_tools=False, objects=False, named=False, packed=False, wide=False,
           segmented=False, incremental=False, elf_profile=None, slice54=False, timed57=False,
           compact58=False, phases64=False, paged64=False, phase_bytes=16896, compact66=False,
           emitter69=None):
    imports = application_tools and tool == 'C'
    if imports:
        if small_code or budget != 3:
            raise ValueError('AWC has a fixed code and data layout')
    elif budget not in (4, 8, 16, 32, 64):
        raise ValueError('unsupported data budget in KiB')
    if incremental and (tool!='M' or not objects):
        raise ValueError('E49 needs MKWAT with object input')
    if tool in ('L','S','M'):
        # AWL keeps its public symbols below the input block. MKWAT
        # reads the project list one byte at a time.
        base, slot, capacity = (512,32,4) if tool=='M' and not incremental else (2656,592,17)
    else:
        _, base, slot, capacity = TOOLS[tool]
    if small_code and tool == 'C':
        capacity = 17
    if imports:
        base = 2800
        if packed:
            base,slot = 2896,1296 if wide else 1168
    with TemporaryDirectory() as wd:
        opts = []
        data_bytes,code_bytes = budget*1024,capacity*1024
        if emitter69 is not None:
            if tool!='E' or budget!=4 or emitter69<70:
                raise ValueError('E69 needs the wide streaming emitter size')
            opts.extend(['--defsym','wide69=1'])
            base,slot = 1232,1216
            data_bytes = base+512+32+512
            code_bytes = (emitter69+16)&~15  # include room to read EOF
        if slice54:
            if not (imports and packed and wide):
                raise ValueError('E54 needs the E45 application compiler layout')
            code_bytes = 20*1024
        if timed57:
            if not slice54:
                raise ValueError('E57 requires the shared 20 KiB compiler slot')
            opts.extend(['--defsym', 'timed57=1'])
        if wide:
            opts.extend(['--defsym','wide=1'])
        if packed:
            opts.extend(['--defsym','packed=1'])
        if named or packed:
            opts.extend(['--defsym','named=1'])
        if objects:
            if (tool not in ('L','S') and not incremental) or budget!=4:
                raise ValueError('Unexpected object input layout')
            opts.extend(['--defsym','objects=1'])
            if incremental:
                opts.extend(['--defsym','incremental=1'])
            data_bytes,code_bytes = 3200,18240 if tool=='L' else 6144
        if compact66:
            if tool!='L' or not objects or segmented:
                raise ValueError('E66 requires the near object linker')
            # Move thirteen paragraphs from code to the helper directory.
            data_bytes,code_bytes = 3408,18032
        if segmented:
            if tool not in ('L','P') or budget!=4 or not named:
                raise ValueError('E47 requires a named AWL or AWP loader')
            opts.extend(['--defsym','segmented=1'])
            code_bytes = 17408 if objects else 8192
        if elf_profile is not None:
            if tool!='P' or budget!=4 or application_tools or elf_profile not in range(5):
                raise ValueError('E50 requires a cross-packager profile')
            opts.extend(['--defsym',f'elf_profile={elf_profile}'])
            code_bytes = 8192
        if imports:
            opts.extend(['--defsym', 'imports=1'])
        if application_tools:
            opts.extend(['--defsym', 'application_tools=1'])
        if system_drive:
            opts.extend(['--defsym', 'system_drive=1'])
        if speed_output:
            if tool != 'E':
                raise ValueError('only the emitter selects output mode')
            opts.extend(['--defsym', 'speed_output=1'])
        if compact58:
            if tool!='E' or speed_output:
                raise ValueError('E58 compact loads require the recovery emitter')
            opts.extend(['--defsym', 'compact58=1'])
        if phases64:
            if not (imports and packed and wide and named):
                raise ValueError('E64 needs the E45 compiler ABI')
            if phase_bytes<=0 or phase_bytes%16:
                raise ValueError('Phase slot must contain whole DOS paragraphs')
            opts.extend(['-I',ROOT/'src/adapters','--defsym','records=1','--defsym','phases64=1'])
            code_bytes = phase_bytes
            if paged64:
                opts.extend(['--defsym','paged=1'])
                base,data_bytes = 1472,1632
        for name, value in [('tool', ord(tool)), ('base', base), ('slot', slot),
                            ('capacity', code_bytes)]:
            opts.extend(['--defsym', f'{name}={value}'])
        cmd([binutil('as'), '--32', '--divide', *opts, ROOT/'src/adapters/small18.s',
             '-o', 'host.o'], wd)
        cmd([binutil('ld'), '-m', 'elf_i386', '--oformat', 'binary', '-Ttext', '0',
             '-e', '0', 'host.o', '-o', 'host.bin'], wd)
        host = (Path(wd)/'host.bin').read_bytes()
    if emitter69 is not None and 256+len(host)+data_bytes+code_bytes+STACK>23504:
        raise ValueError('E69 emitter exceeds the tested DOS 2 process budget')
    return dos_image(host, data_bytes, code_bytes)


def dos_image(host, data_bytes, code_bytes):
    n = len(host)+32
    ss = (len(host)+data_bytes+code_bytes)//16
    reserve = (data_bytes+code_bytes+STACK)//16
    return struct.pack('<14H4x', 0x5a4d, n%512, (n+511)//512, 0, 2, reserve, reserve,
                       ss, STACK, 0, 0, 0, 28, 0) + host


def stage(script, data, *args):
    return subprocess.check_output(['node', ROOT/'tools'/script, *args], input=data)


def seed(folder, budget=4):
    folder.mkdir(parents=True, exist_ok=True)
    for key, (name, _, _, capacity) in TOOLS.items():
        source = subprocess.check_output(['node', '-e',
            "process.stdout.write(require('./tools/output17').source(process.argv[1]))", name], cwd=ROOT)
        wasm = stage('twc.js', source)
        raw = stage('emit86.js', wasm, '-Oz')
        if len(raw) >= capacity*1024:
            raise ValueError('filter exceeds code slot')
        for ext, data in [('TW', source), ('WAS', wasm), ('BIN', raw), ('EXE', loader(key, budget))]:
            (folder/f'TW{key}.{ext}').write_bytes(data)
    (folder/'TWE2.EXE').write_bytes(loader('E', budget, speed_output=True))
    (folder/'MOD.TW').write_bytes((ROOT/'src/frontend/module.tw').read_bytes())
    # Keep the seed in place. The same loaders open the next generation's
    # code in the new working directory.
    batch = ['@echo off', 'if exist NEXT\\*.* goto failed', 'md NEXT']
    for key in TOOLS:
        batch += [f'TWC <TW{key}.TW >NEXT\\TW{key}.WAS', 'if errorlevel 1 goto failed',
                  f'TWE <NEXT\\TW{key}.WAS >NEXT\\TW{key}.BIN', 'if errorlevel 1 goto failed']
    batch += ['cd NEXT', 'if exist MOD.TW goto failed', '..\\TWC <..\\MOD.TW >MOD.WAS', 'if errorlevel 1 goto back',
              '..\\TWE <MOD.WAS >MOD.BIN', 'if errorlevel 1 goto back',
              '..\\TWP <MOD.BIN >MOD.EXE', 'if errorlevel 1 goto back',
              'cd ..', 'echo Rebuilt in NEXT', 'goto end', ':back', 'cd ..',
              ':failed', 'echo Rebuild failed or NEXT already exists', ':end', '']
    (folder/'REBUILD.BAT').write_bytes('\r\n'.join(batch).encode('ascii'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kib', type=int, default=4)
    seed(ROOT/'build/e18', parser.parse_args().kib)
