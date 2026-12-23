"""Stage a segmented DOS build with two long functions."""
import subprocess

from build18 import ROOT, loader, stage
from build38 import compiler
from build42 import source
from build46 import units


def toolset(folder,libraries=False,incremental=False):
    compiler(folder,profile='indices45')
    profile = 'incremental49' if incremental else 'library48' if libraries else 'files42'
    tools = [('AWL','L',source('linker()','segments47'),17408),
             ('AWP','P',source('packager()','segments47'),8192),
             ('MKWAT','M',source('mkwat()',profile),6144 if incremental else 4096)]
    if libraries:
        tools.append(('AWS','S',source('selector()','library48'),6144))
    for name,key,src,cap in tools:
        wasm = stage('twc.js',src,ROOT/'bootstrap/module.wasm')
        raw = stage('emit86.js',wasm,'-Oz')
        planner = incremental and key=='M'
        exe = loader(key,4,system_drive=True,application_tools=True,objects=planner or key in ('L','S'),
                     named=planner or key!='M',segmented=key in ('L','P'),incremental=planner)
        if len(raw)>=cap:
            raise ValueError(name+' exceeds code allocation')
        for ext,data in [('TW',src),('WAS',wasm),('BIN',raw),('EXE',exe)]:
            (folder/(name+'.'+ext)).write_bytes(data)


def build(folder):
    toolset(folder)
    sources = units(1580,2)
    plan = ('\r\n'.join(sources)+'\r\n').encode()
    (folder/'PROJECT.LST').write_bytes(plan)
    (folder/'BUILD.BAT').write_bytes(stage('mkwat.js',plan,folder/'MKWAT.WAS'))
    for name,src in sources.items():
        (folder/(name+'.TW')).write_bytes(src)
        (folder/(name+'.WAS')).write_bytes(stage('twc.js',src))
    raw = subprocess.check_output(['node',ROOT/'tests/backend/files42.js',folder/'AWL.WAS','256','655360'],
                                  cwd=folder,input=plan)
    (folder/'APP.BIN').write_bytes(raw)
    (folder/'APP.EXE').write_bytes(stage('pack47.js',raw,folder/'AWP.WAS'))
    (folder/'APP.TXT').write_bytes(b'A')


if __name__=='__main__':
    build(ROOT/'build/e47')
