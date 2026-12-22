"""Stage a named library, a dependent unit and a consumer."""
import subprocess

from build18 import ROOT, stage
from build42 import toolset


def build(folder,units=None):
    toolset(folder,named=True,packed=units is not None)
    plan = b'LEFT\r\nRIGHT\r\nMAIN\r\n'
    (folder/'PROJECT.LST').write_bytes(plan)
    (folder/'BUILD.BAT').write_bytes(stage('mkwat.js',plan,folder/'MKWAT.WAS'))
    for name in plan.decode().splitlines():
        data = units[name] if units else (ROOT/'examples/exports'/(name.lower()+'.tw')).read_bytes()
        (folder/(name+'.TW')).write_bytes(data)
        (folder/(name+'.WAS')).write_bytes(stage('twc.js',data))
    raw = subprocess.check_output(['node',ROOT/'tests/backend/files42.js',folder/'AWL.WAS','256'],
                                  cwd=folder,input=plan)
    (folder/'APP.BIN').write_bytes(raw)
    (folder/'APP.EXE').write_bytes(stage('pack86.js',raw,folder/'AWP.wasm'))
    (folder/'APP.TXT').write_bytes(b'A')


if __name__=='__main__':
    build(ROOT/'build/e43')
