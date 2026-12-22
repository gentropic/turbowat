"""Stage the DOS application compiler and a source-only menu build."""
import subprocess

from build18 import ROOT, loader, stage
from build36 import programs


def compiler(folder):
    folder.mkdir(parents=True, exist_ok=True)
    source = subprocess.check_output(['node','-e',
        "process.stdout.write(require('./tools/import38').frontend(true))"], cwd=ROOT)
    wasm = stage('twc.js',source,ROOT/'bootstrap/module.wasm')
    raw = stage('emit86.js',wasm,'-Oz')
    if len(raw)>=18*1024:
        raise ValueError('AWC exceeds the 18 KiB code slot')
    for ext, data in [('TW',source), ('WAS',wasm), ('BIN',raw)]:
        (folder/('AWC.'+ext)).write_bytes(data)
    for name in ('AWC','NEXT'):
        (folder/(name+'.EXE')).write_bytes(
            loader('C',3,system_drive=name=='AWC',application_tools=True))


if __name__ == '__main__':
    out = ROOT/'build/e38'
    compiler(out)
    programs(out)
