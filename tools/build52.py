"""E52 experimental Wasm readers. Keep the E50 recovery sources unchanged."""
from build18 import ROOT, stage


def source(target, *, text=None, dos=False, live=False, wide=False):
    if text is None:
        text = (ROOT / 'src/backend' / f'{target}.tw').read_text()
    if dos and target != 'emit86':
        raise ValueError('DOS trap requires the 8086 emitter')

    def edit(before, after):
        nonlocal text
        if text.count(before) != 1:
            raise ValueError(f'Unexpected {target} source at {before!r}')
        text = text.replace(before, after)

    if target == 'emit86':
        # SUB low / SBB high already leaves the full unsigned borrow in CF.
        edit('0x55c0>>op', '0x57c0>>op')
        edit('70,71,72,74', '70,71,72,73,74')
        edit('cc = 12+(op>=76)', '''cc = 12+(op>=76)
            if op==73 { cc = 2 } // JB''')
        # E56 DOS filters terminate with status 253 on an explicit trap.
        trap = 'four(0xb8fd4ccd)\n                z = put(0x21)' if dos else 'put(0xcc)'
    elif target == 'emit64':
        edit('Signed comparisons', 'Comparisons')
        edit('(op<=72)', '(op<=73)')
        edit('if op==72 { cc = 0x9c }', '''if op==72 { cc = 0x9c }
        if op==73 { cc = 0x92 } // SETB''')
        # Share the existing bounds failure ABI, including stack restoration.
        body = '''    z = four(0x4c89dc48)
    z = put(0xb8)
    z = immediate(0)
    z = immediate(1)
    z = pair(0x5dc3)'''
        edit(body, '    z = trap()')
        edit('fn access(', 'fn trap() -> i32 {\n    let z = 0\n' + body +
             '\n    return z\n}\n\nfn access(')
        trap = 'trap()'
    else:
        raise ValueError(target)

    # Only accept terminal unreachable in a nested void arm. Consume its
    # mandatory end through normal control validation and branch patching.
    edit('            if op==16 {', f'''            if !op {{
                if !level | sp {{ z = fail(10) }}
                z = expect(11)
                z = {trap}
                op = 11
            }}
            if op==16 {{''')
    if live:
        # E68 allows this exact void guard above live expression operands.
        # Consume the whole pattern so neither arm can touch those operands.
        hot = ',hot' if target=='emit86' else ''
        cold = ',0' if hot else ''
        clear = 'hot = 0' if hot else ''
        call = 'level = control(op,level,sp'+hot+')'
        start = text.index(call)
        stop = text.index('sp = 0',start)+len('sp = 0')
        normal = text[start:stop]
        edit(normal, f'''if (op==4) & (sp>1) {{
                            level = control(4,level,1{hot})
                            z = expect(5)
                            level = control(5,level,0{cold})
                            z = expect(0)
                            z = expect(11)
                            z = {trap}
                            level = control(11,level,0{cold})
                            {clear}
                            sp = sp-1
                        }} else {{
                            {normal}
                        }}''')
    if wide:
        # E69 shares AWN's table layout. Bytes 292..544 hold arities,
        # 545..1050 hold entry offsets and 1051..1206 hold dense helpers.
        import re
        text = text.replace('bounded(48)','bounded(253)').replace('bounded(47)','bounded(252)')
        move = {340:545,341:546,436:1051}
        if 'load32(592)' in text:
            move.update({i:i+624 for i in range(592,609,4)})
        text = re.sub(r'\b(?:'+'|'.join(map(str,move))+r')\b',lambda m:str(move[int(m[0])]),text)
    return text.encode()


def build(folder, *, live=False, wide=False):
    folder.mkdir(parents=True, exist_ok=True)
    for target in ('emit86', 'emit64'):
        src = source(target,live=live,wide=wide)
        (folder / f'{target}.tw').write_bytes(src)
        (folder / f'{target}.wasm').write_bytes(stage('twc.js', src))


if __name__ == '__main__':
    build(ROOT / 'build/e52')
