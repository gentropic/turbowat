"""Recover checked DOS and Linux toolchains from the original E50 seeds."""
from pathlib import Path
from tempfile import TemporaryDirectory

from build18 import ROOT, seed, stage
from build42 import linux_image, source
from build49 import build as project
from build50 import Trial, dos, linux
from build52 import source as guards
from build55 import source as shared
from build56 import build as filters


def emitter(*,live=False,wide=False):
    # Private -Oc selects E55's shared loads. Keep -Oz byte-compatible
    # with the resident compiler fixture and both E56 applications.
    text = guards('emit86', text=shared(True).decode(), dos=True,live=live,wide=wide).decode()
    for before, after in [
        ('3*(flag==0x324f2d)', '3*(flag==0x324f2d)+4*(flag==0x634f2d)'),
        ('mode==2', '((mode==2) | (mode==4))'),
        ('fn flush(state:i32,d:i32,dense:i32)', 'fn flush(state:i32,d:i32,dense:i32,share:i32)'),
        ('fetchSlot(d,dense)', 'fetchSlot(d,share)'),
        ('flush(state,saved,dense)', 'flush(state,saved,dense,mode==4)'),
    ]:
        if text.count(before) != (2 if before=='mode==2' else 1):
            raise ValueError(f'Unexpected emitter source at {before}')
        text = text.replace(before, after)
    return text.encode()


def build(folder,*,split=None,linux_frontend=None,dos_builder=dos):
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        base, app, checked = work/'seed', work/'project', work/'filters'
        seed(base)
        project(app)
        filters(checked)
        tools = app/'linux'
        # E54 reserves "scan". The private selector name is absent from Wasm.
        for path,reference in [(app/'AWS.TW',app/'AWS.WAS'),(tools/'aws64.tw',tools/'aws64.wasm')]:
            src = path.read_bytes().replace(b'scan(',b'walk(')
            if stage('slice54.js',src)!=reference.read_bytes():
                raise ValueError(f'Selector changed when renaming scan in {path.name}')
            path.write_bytes(src)
        for name,src in [('awc64',linux_frontend or source('frontend(true,false)','slice54')),
                         ('awe64',guards('emit64',text=(tools/'awe64.tw').read_text()))]:
            wasm = stage('twc.js',src,ROOT/'bootstrap/module.wasm')
            raw = stage('emit64.js',wasm,tools/'filters/emit64.wasm')
            (tools/(name+'.tw')).write_bytes(src)
            (tools/(name+'.wasm')).write_bytes(wasm)
            (tools/name).write_bytes(linux_image(tools,raw,objects=False))
        if not split:
            linux(Trial(folder/'linux'),base,app)

        # Keep the seed directory intact. Only the emitter built on B
        # understands both the compact load option and the DOS trap.
        src = emitter()
        wasm = stage('twc.js',src)
        raw = stage('emit86.js',wasm,'-Oz')
        if len(raw)>=16384:
            raise ValueError(f'Recovery emitter needs {len(raw)} bytes')
        for ext,data in [('TW',src),('WAS',wasm),('BIN',raw)]:
            (checked/('TWE.'+ext)).write_bytes(data)
        src = source('frontend()','slice54')
        (app/'AWC.TW').write_bytes(src)
        (app/'AWC.WAS').write_bytes(stage('twc.js',src))
        (app/'AWC.BIN').write_bytes((checked/'A/AWC.BIN').read_bytes())
        dos_builder(Trial(folder/'dos'),base,app,checked=checked,split=split)


if __name__=='__main__':
    build(ROOT/'build/e58')
