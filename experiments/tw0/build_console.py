"""Build a TW0 console kit. Python lowers only the initial bootstrap images."""
import argparse
from pathlib import Path

from run import ROOT, HERE, assemble, execute
from lower import lower


def build(folder):
    core = assemble('console')
    if len(core) >= 256:
        raise ValueError('console interpreter must fit below 256 bytes')

    def run(image, src):
        return execute(core, image, src, console=True)[0]

    seed = (ROOT/'bootstrap/module.wasm').read_bytes()
    bridge = run(lower(seed, 'console'), (ROOT/'bootstrap/bridge.tw').read_bytes())
    initial = lower(bridge, 'console')
    wasm = run(initial, (HERE/'translate.tw').read_bytes())
    first = lower(wasm, 'console')

    # Regenerate both tools and the monitor with guest code only.
    compiler = run(first, bridge)
    translator = run(first, run(compiler, (HERE/'translate.tw').read_bytes()))
    if compiler != initial or translator != first:
        raise ValueError('guest and reference translators disagree')
    monitor = run(translator, run(compiler, (HERE/'console.tw').read_bytes()))
    folder.mkdir(exist_ok=True, parents=True)
    for name, data in [('core.bin', core), ('bridge.tw0', compiler),
                       ('translate.tw0', translator), ('console.tw0', monitor)]:
        (folder/name).write_bytes(data)
        print(name, len(data), 'bytes')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    build(parser.parse_args().folder)
